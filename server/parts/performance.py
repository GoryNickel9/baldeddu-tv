"""Short-lived playback metrics. Never store account or media identifiers here."""
from collections import deque as _PerfQueue
import shutil as _perf_disk
import http.client as _perf_http

_PERF_CAP = 8192
_PERF_TTL = 3600
_PERF_INTERVAL = 5
_PERF_METHODS = ("direct", "hls", "sabr", "local", "unknown")
_PERF_KINDS = ("video", "shorts", "live")
_PERF_CLIENTS = ("web", "android")
_PERF_PHASES = ("metadata", "manifest", "segment", "playFrame", "firstFrame")
_STARTUP_PHASES = ("metadata", "setup", "native", "preload", "manifest", "tracks", "segment", "play")
_FAILURE_LIMIT = 10
_perf_events = _PerfQueue(maxlen=_PERF_CAP)
_perf_samples = _PerfQueue(maxlen=61)
_perf_lock = threading.Lock()
_perf_since = time.monotonic()


def _startup_valid(event, detail):
    if not isinstance(detail, dict):
        return False
    age = detail.get("cacheAge", "miss")
    if age != "miss" and not (type(age) is int and 0 <= age < VID_STALE):
        return False
    if event == "start":
        return set(detail) == {"cacheAge"}
    if event not in ("failed", "timeout") or detail.get("phase") not in _STARTUP_PHASES:
        return False
    if "cacheAge" in detail and detail["phase"] in ("metadata", "setup", "native", "preload"):
        return False
    bounds = {"http": (400, 599), "shaka": (1000, 9999), "edge": (1000, 1999)}
    if "edge" in detail and detail.get("http") != 530:
        return False
    return (set(detail) <= {"phase", "cacheAge", *bounds}
            and all(key not in detail or (type(detail[key]) is int and lo <= detail[key] <= hi)
                    for key, (lo, hi) in bounds.items()))


def _perf_valid(e):
    if e.get("format") not in _PERF_KINDS:
        return False
    fields = {"kind", "format", "event"}
    # Older browsers omit client. Never infer it from device names or user agents.
    if "client" in e:
        if e["client"] not in _PERF_CLIENTS:
            return False
        fields.add("client")
    if e["format"] == "shorts" and e.get("event") in ("used", "discarded"):
        return set(e) == fields
    if e.get("event") == "timings":
        timings = e.get("timings")
        return (e.get("client", "web") == "web" and set(e) == fields | {"method", "timings"}
                and e["method"] in _PERF_METHODS and isinstance(timings, dict) and bool(timings)
                and all(k in _PERF_PHASES and type(v) is int and 0 <= v <= 3600000
                        for k, v in timings.items()))
    if type(e.get("ms")) is not int or not 0 <= e["ms"] <= 3600000:
        return False
    if "diagnostic" in e:
        if e.get("client", "web") != "web" or not _startup_valid(e.get("event"), e["diagnostic"]):
            return False
        fields.add("diagnostic")
    fields.add("ms")
    if e.get("event") in ("failed", "timeout"):
        return (e.get("client", "web") == "web" and set(e) == fields | {"method"}
                and e["method"] in _PERF_METHODS)
    if e.get("event") == "start":
        return set(e) == fields | {"method"} and e["method"] in _PERF_METHODS
    if "method" in e:
        if e["method"] not in _PERF_METHODS:
            return False
        fields.add("method")
    return e.get("event") == "stall" and set(e) == fields and e["ms"] > 0


def _perf_trim(now):
    while _perf_events and now - _perf_events[0][0] >= _PERF_TTL:
        _perf_events.popleft()


def perf_record(events):
    # Called only after a consented, validated batch has committed exactly once.
    with _perf_lock:
        now = time.monotonic()
        _perf_trim(now)
        _perf_events.extend((now, e["format"], e["event"], e.get("timings", e.get("ms")), e.get("method"),
                             e.get("client", "web"), e.get("diagnostic")) for e in events)


def _perf_summary(events, *, recent=False):
    starts, stalls = [], []
    phases = {k: [] for k in _PERF_PHASES}
    methods = dict.fromkeys(_PERF_METHODS, 0)
    used = discarded = failures = timeouts = 0
    cache = {k: dict(starts=0, failures=0) for k in ("miss", "fresh", "aging")}
    errors = _PerfQueue(maxlen=_FAILURE_LIMIT)
    for received, fmt, event, value, method, _, detail in events:
        if detail and "cacheAge" in detail:
            age = detail["cacheAge"]
            bucket = "miss" if age == "miss" else "fresh" if age <= VID_FRESH else "aging"
            cache[bucket]["starts" if event == "start" else "failures"] += 1
        if recent and detail and event in ("failed", "timeout"):
            errors.append((received, dict(detail, format=fmt, method=method, ms=value, timeout=event == "timeout")))
        if event == "timings":
            for key, elapsed in value.items():
                phases[key].append(elapsed)
            continue
        ms = value
        if event == "start":
            starts.append(ms)
            methods[method] += 1
        elif event in ("failed", "timeout"):
            failures += 1
            timeouts += int(event == "timeout")
        elif event == "stall":
            stalls.append(ms)
        elif event == "used":
            used += 1
        elif event == "discarded":
            discarded += 1
    starts.sort()
    bins = [0] * 5
    for ms in starts:
        bins[sum(ms >= edge for edge in (500, 1000, 2000, 4000))] += 1
    n = len(starts)
    # A cached segment or an unavailable frame callback has no sample.
    timings = {k: dict(samples=len(v), meanMs=round(sum(v) / len(v), 1))
               for k, v in phases.items() if v}
    result = dict(starts=n, failures=failures, timeouts=timeouts, timings=timings, dashCache=cache,
                  bins=bins, meanMs=round(sum(starts) / n) if n else None,
                  p95Ms=starts[(95 * n - 1) // 100] if n else None,  # nearest rank
                  stalls=len(stalls), stallMs=sum(stalls), methods=methods,
                  used=used, discarded=discarded)
    if errors:
        now = time.monotonic()
        result["recentFailures"] = [dict(error, ageSeconds=max(0, int(now - received)))
                                    for received, error in reversed(errors)]
    return result


def _perf_groups(rows, *, recent=False):
    return {k: _perf_summary((r for r in rows if r[1] == k), recent=recent) for k in _PERF_KINDS}


def _perf_clients(rows, *, recent=False):
    result = {}
    for client in _PERF_CLIENTS:
        subset = [r for r in rows if r[5] == client]
        result[client] = dict(_perf_groups(subset, recent=recent), all=_perf_summary(subset, recent=recent))
    return result


def _perf_sabr_playback(rows, *, recent=False):
    # Legacy stall events lack a method. Never attribute those to the last
    # start in a process-wide queue shared by concurrent players.
    selected = [r for r in rows if r[4] == "sabr"]
    return dict(groups=dict(_perf_groups(selected, recent=recent), all=_perf_summary(selected, recent=recent)),
                clients=_perf_clients(selected, recent=recent))


def _perf_read(path):
    with open(path, encoding="ascii", errors="replace") as f:
        return f.read(65536)


def _perf_sample(prev=None):
    # /proc/stat and meminfo describe the Linux host. Network counters are
    # limited to the process network namespace (the server container in Docker).
    now = time.monotonic()
    sample = dict(cpu=None, ram=None, ramTotal=None, rx=None, tx=None, free=None, disk=None)
    raw = {"at": now}
    try:
        ticks = list(map(int, _perf_read("/proc/stat").splitlines()[0].split()[1:9]))
        raw.update(total=sum(ticks), idle=ticks[3] + ticks[4])
        if prev and "total" in prev:
            elapsed = raw["total"] - prev["total"]
            idle = raw["idle"] - prev["idle"]
            if elapsed > 0 and 0 <= idle <= elapsed:
                sample["cpu"] = round(100 * (elapsed - idle) / elapsed, 1)
    except (OSError, ValueError, IndexError):
        pass
    try:
        mem = {line.split(":")[0]: int(line.split()[1]) * 1024
               for line in _perf_read("/proc/meminfo").splitlines()
               if line.startswith(("MemTotal:", "MemAvailable:"))}
        sample.update(ram=mem["MemTotal"] - mem["MemAvailable"], ramTotal=mem["MemTotal"])
    except (OSError, IndexError, KeyError, ValueError):
        pass
    try:
        rows = [line.split(":")[1].split() for line in _perf_read("/proc/net/dev").splitlines()
                if ":" in line and line.split(":")[0].strip() != "lo"]
        for key, col in (("rx", 0), ("tx", 8)):
            raw[key] = sum(int(row[col]) for row in rows)
            if prev and key in prev and now > prev["at"] and raw[key] >= prev[key]:
                sample[key] = round((raw[key] - prev[key]) / (now - prev["at"]))
    except (OSError, IndexError, ValueError):
        pass
    try:
        disk = _perf_disk.disk_usage(STATE)
        sample.update(free=disk.free, disk=disk.total)
    except OSError:
        pass
    return raw, sample


_perf_sabr = None


def _sabr_sample():
    if not _sabr["ok"] or _sabr["proc"] is None:
        return None
    options = dict(warm=env("HT_SABR_WARM") == "1", fast=env("HT_SABR_FAST") == "1")
    request = urllib.request.Request(f"http://127.0.0.1:{SABR_PORT}/options", json.dumps(options).encode(),
                                     {"X-Local-Sampler": "1", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=0.5) as response:
            result = json.loads(response.read(1024))
        keys = ("warmed", "warmErrors", "standard", "fast", "fallback")
        if all(type(result[k]) is int and result[k] >= 0 for k in keys):
            return {k: result[k] for k in keys}
    except (OSError, ValueError, TypeError, KeyError, _perf_http.HTTPException):
        pass
    return None


# A local operator can request one day of aggregates. No HTTP endpoint can
# enable the capture or read its files. The start time survives restarts.
def _perf_capture(now, wall):
    folder = os.path.join(STATE, "performance-24h")
    try:
        with open(os.path.join(folder, "start"), encoding="ascii") as f:
            start = int(f.read(32))
    except FileNotFoundError:
        return
    if start <= 0 or wall < start:
        return
    step, duration = 300, 86400
    elapsed = wall - start
    if elapsed > duration + 2 * step:
        return
    end = min(duration, int(elapsed // step) * step)
    path = os.path.join(folder, f"{start + end}.json")
    if os.path.exists(path):
        return
    # Mark gaps rather than fabricating a full interval after downtime.
    upper = now - (elapsed - end)
    lower = upper - step
    if end and upper < _perf_since:
        return
    with _perf_lock:
        rows = [r for r in _perf_events if lower <= r[0] < upper] if end else []
        samples = [s for t, s in _perf_samples if lower <= t < upper] if end else []
        capped = len(_perf_events) == _PERF_CAP and _perf_events[0][0] > lower
    resources = {}
    for key in ("cpu", "ram", "ramTotal", "free", "rx", "tx"):
        values = [s[key] for s in samples if s.get(key) is not None]
        if values:
            resources[key] = dict(mean=round(sum(values) / len(values), 2), peak=max(values), minimum=min(values))
    jsave(path, dict(start=start, end=start + end, uptime=round(now - _perf_since),
                     partial=bool(end and lower < _perf_since), capped=capped, samples=len(samples),
                     resources=resources, sabr=_perf_sabr, groups=_perf_groups(rows), clients=_perf_clients(rows),
                     sabrPlayback=_perf_sabr_playback(rows),
                     warm=env("HT_SABR_WARM") == "1", fast=env("HT_SABR_FAST") == "1",
                     smart=env("HT_SMART_DOWNLOADS") == "1"))


def performance_loop():
    global _perf_sabr
    prev = None
    while True:
        _perf_sabr = _sabr_sample()
        prev, sample = _perf_sample(prev)
        with _perf_lock:
            _perf_trim(prev["at"])
            _perf_samples.append((prev["at"], sample))
        try:
            _perf_capture(time.monotonic(), time.time())
        except (OSError, ValueError) as exc:
            log("performance", f"capture unavailable: {type(exc).__name__}", every=300)
        time.sleep(_PERF_INTERVAL)


def performance_report(minutes):
    with _perf_lock:
        now = time.monotonic()
        _perf_trim(now)
        events = [row for row in _perf_events if now - row[0] < minutes * 60]
        samples = [dict(s, age=round(now - t)) for t, s in _perf_samples if now - t <= 300]
    return dict(minutes=minutes, uptime=round(now - _perf_since), capped=len(events) == _PERF_CAP,
                groups=dict(_perf_groups(events, recent=True), all=_perf_summary(events, recent=True)),
                clients=_perf_clients(events, recent=True), samples=samples, sabr=_perf_sabr,
                sabrPlayback=_perf_sabr_playback(events, recent=True))


def performance_configured():
    return bool(ACCOUNTS or (_CFG.get("admin_hash") and _CFG.get("admin_salt")) or (PUBLIC_MODE and ADMIN_TOKEN))


def performance_access(user, password, ip):
    # The settings page can be open on a private installation without login.
    # A missing admin identity must never grant diagnostics access.
    if not performance_configured():
        return "owner"
    return settings_access(user, password, ip)
