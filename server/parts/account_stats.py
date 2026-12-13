# Statistics stay inside the authenticated account. Installations have random,
# account-scoped IDs. No video IDs, search terms or hardware identifiers.
import datetime as _dt
import sqlite3 as _sql
from contextlib import closing as _closing
from zoneinfo import ZoneInfo as _ZoneInfo, ZoneInfoNotFoundError as _NoZone


_STATS_SOURCES = ("subscriptions", "related", "interests", "discovery", "explore")
_STATS_MEDIA = ("video", "shorts", "music")
_STATS_COUNTS = ("views", "finished", "skipped", "shown", "opened", "repeat", "titles", "images", "attempts")
_STATS_COLUMNS = _STATS_MEDIA + _STATS_COUNTS + _STATS_SOURCES + ("shortViews", "sessions", "sponsor")
_STATS_LIMITS = {**dict.fromkeys(_STATS_COUNTS, 1), "seconds": 300, "sponsor": 36000}
_STATS_FIELDS = {"kind", "channel", "name", "source", *_STATS_LIMITS}
_STATS_GAP = 30 * 60
_STATS_RETRY = 2 * 86400


def _stats_zone():
    try:
        return _ZoneInfo("Europe/Rome")
    except _NoZone:   # Windows development hosts without an IANA database
        return _dt.timezone.utc


def _stats_db(directory):
    os.makedirs(directory, exist_ok=True)
    db = _sql.connect(os.path.join(directory, "statistics.sqlite3"), timeout=5)
    db.row_factory = _sql.Row
    counters = ", ".join(f"{key} INTEGER NOT NULL" for key in _STATS_COLUMNS)
    db.executescript(f"""
        CREATE TABLE IF NOT EXISTS collection(
            id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL, last_play INTEGER);
        CREATE TABLE IF NOT EXISTS batches(id TEXT PRIMARY KEY, received INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS received_at ON batches(received);
        CREATE TABLE IF NOT EXISTS hourly(
            day TEXT NOT NULL, hour INTEGER NOT NULL, {counters}, PRIMARY KEY(day,hour));
        CREATE TABLE IF NOT EXISTS channels(
            id TEXT PRIMARY KEY, name TEXT NOT NULL, first_day TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS plays(
            day TEXT NOT NULL, id TEXT NOT NULL, seconds INTEGER NOT NULL, views INTEGER NOT NULL,
            PRIMARY KEY(day,id));
        -- Keep the original account tables intact. Old clients and historical
        -- rows contribute to the account without guessing their installation.
        CREATE TABLE IF NOT EXISTS devices(
            id TEXT PRIMARY KEY, name TEXT NOT NULL, last_play INTEGER);
        CREATE TABLE IF NOT EXISTS device_aliases(
            id TEXT PRIMARY KEY, alias TEXT NOT NULL);
        -- Historical plays combine formats and cannot be split retrospectively.
        -- One row per device/day/channel. Empty device means a legacy client.
        CREATE TABLE IF NOT EXISTS video_plays(
            day TEXT NOT NULL, device TEXT NOT NULL, id TEXT NOT NULL,
            seconds INTEGER NOT NULL, views INTEGER NOT NULL, PRIMARY KEY(day,device,id));
        CREATE TABLE IF NOT EXISTS device_hourly(
            device TEXT NOT NULL, day TEXT NOT NULL, hour INTEGER NOT NULL, {counters},
            PRIMARY KEY(device,day,hour));
        CREATE TABLE IF NOT EXISTS device_channels(
            device TEXT NOT NULL, id TEXT NOT NULL, name TEXT NOT NULL, first_day TEXT NOT NULL,
            PRIMARY KEY(device,id));
        CREATE TABLE IF NOT EXISTS device_plays(
            device TEXT NOT NULL, day TEXT NOT NULL, id TEXT NOT NULL, seconds INTEGER NOT NULL, views INTEGER NOT NULL,
            PRIMARY KEY(device,day,id));
    """)
    return db


def _stats_enabled(db):
    row = db.execute("SELECT enabled FROM collection WHERE id=1").fetchone()
    return row is None or bool(row[0])


def _stats_valid(e):
    if not isinstance(e, dict) or not e.keys() <= _STATS_FIELDS:
        return False
    if e.get("kind") not in (*_STATS_MEDIA, "features", "home"):
        return False
    for key, limit in _STATS_LIMITS.items():
        v = e.get(key, 0)
        if type(v) is not int or not 0 <= v <= limit:
            return False
    cid, name = e.get("channel", ""), e.get("name", "")
    if not isinstance(cid, str) or (cid and not re.fullmatch(r"UC[\w-]{22}", cid, re.ASCII)):
        return False
    if not isinstance(name, str) or len(name) > 120 or any(ord(c) < 32 or 0xd800 <= ord(c) <= 0xdfff for c in name):
        return False
    if e.get("source", "") not in ("", *_STATS_SOURCES):
        return False
    if e["kind"] not in _STATS_MEDIA and any(e.get(k) for k in ("seconds", "views", "finished", "skipped")):
        return False
    return True


def _stats_accumulate(db, events, now, device="", device_name=""):
    local = _dt.datetime.fromtimestamp(now, _stats_zone())
    day = local.date().isoformat()
    totals = dict.fromkeys(_STATS_COLUMNS, 0)
    by_channel, videos = {}, {}
    for event in events:
        kind, cid = event["kind"], event.get("channel")
        for key in (*_STATS_COUNTS, "sponsor"):
            totals[key] += event.get(key, 0)
        if event.get("shown") and event.get("source"):
            totals[event["source"]] += 1
        if kind in _STATS_MEDIA:
            seconds, views = event.get("seconds", 0), event.get("views", 0)
            totals[kind] += seconds
            if kind == "shorts":
                totals["shortViews"] += views
            if cid and (seconds or views):
                row = by_channel.setdefault(cid, ["", 0, 0])
                row[0] = event.get("name", "").strip() or row[0]
                row[1] += seconds
                row[2] += views
                if kind == "video":
                    video = videos.setdefault(cid, [0, 0])
                    video[0] += seconds
                    video[1] += views
    if not any(totals.values()):
        return
    _stats_add_window(db, totals, by_channel, now, day, local.hour)
    db.executemany("""INSERT INTO video_plays VALUES(?,?,?,?,?)
                       ON CONFLICT(day,device,id) DO UPDATE SET
                       views=views+excluded.views, seconds=seconds+excluded.seconds""",
                   ((day, device, cid, seconds, views) for cid, (seconds, views) in videos.items()))
    if device:
        db.execute("""INSERT INTO devices(id,name) VALUES(?,?)
                      ON CONFLICT(id) DO UPDATE SET name=excluded.name WHERE name!=excluded.name""",
                   (device, device_name))
        _stats_add_window(db, totals.copy(), by_channel, now, day, local.hour, device)


def _stats_add_window(db, totals, by_channel, now, day, hour, device=""):
    # A phone and a browser can each begin playback in the same account session.
    # Derive session starts independently at each level, inside one transaction.
    prefix, key, placeholder, params = ("device_", "device,", "?,", (device,)) if device else ("", "", "", ())
    if totals["views"] or any(totals[k] for k in _STATS_MEDIA):
        if device:
            last = db.execute("SELECT last_play FROM devices WHERE id=?", params).fetchone()
            db.execute("UPDATE devices SET last_play=? WHERE id=?", (now, device))
        else:
            last = db.execute("SELECT last_play FROM collection WHERE id=1").fetchone()
            db.execute("""INSERT INTO collection VALUES(1,1,?)
                          ON CONFLICT(id) DO UPDATE SET last_play=excluded.last_play""", (now,))
        totals["sessions"] = int(not last or last[0] is None or now - last[0] >= _STATS_GAP)
    # Names and totals only. Repeated reports for an hour share one row.
    fields = ",".join(_STATS_COLUMNS)
    inc = ",".join(f"{key}={key}+excluded.{key}" for key in _STATS_COLUMNS)
    marks = ",".join("?" for _ in _STATS_COLUMNS)
    db.execute(f"""INSERT INTO {prefix}hourly({key}day,hour,{fields}) VALUES({placeholder}?,?,{marks})
                   ON CONFLICT({key}day,hour) DO UPDATE SET {inc}""", (*params, day, hour, *totals.values()))
    for cid, (name, seconds, views) in by_channel.items():
        db.execute(f"""INSERT INTO {prefix}channels VALUES({placeholder}?,?,?) ON CONFLICT({key}id)
                       DO UPDATE SET name=excluded.name WHERE excluded.name != ''""", (*params, cid, name, day))
        db.execute(f"""INSERT INTO {prefix}plays VALUES({placeholder}?,?,?,?) ON CONFLICT({key}day,id)
                       DO UPDATE SET views=views+excluded.views, seconds=seconds+excluded.seconds""",
                   (*params, day, cid, seconds, views))


def _stats_control(db, user, now):
    """Report confirmed account time, including this transaction, never device subtotals."""
    result = {"account": user, "enabled": _stats_enabled(db)}
    if result["enabled"]:
        day = _dt.datetime.fromtimestamp(now, _stats_zone()).date().isoformat()
        seconds = db.execute(
            "SELECT COALESCE(SUM(video + shorts + music), 0) FROM hourly WHERE day=?", (day,)
        ).fetchone()[0]
        result.update(today=day, todaySeconds=seconds)
    return result


def account_stats_post(body):
    user = _uid()
    directory = _udir(user)
    if not directory or not isinstance(body, dict) or body.get("account") != user:
        return 403, {"error": "Sign in to the same account"}
    toggle = set(body) == {"account", "enabled"} and type(body["enabled"]) is bool
    rename = set(body) == {"account", "device", "alias"}
    if rename:
        device, alias = body["device"], body["alias"]
        if (not isinstance(device, str) or not re.fullmatch(r"[a-f0-9]{32}", device)
                or not isinstance(alias, str) or len(alias) > 48
                or any(not c.isprintable() for c in alias)):
            return 400, {"error": "Invalid device name"}
        alias = alias.strip()
    elif not toggle:
        batch, events = body.get("batch"), body.get("events")
        fields = {"account", "batch", "events"}
        device, name = body.get("device", ""), body.get("deviceName", "")
        if "device" in body or "deviceName" in body:
            fields.update(("device", "deviceName"))
            if (not isinstance(device, str) or not re.fullmatch(r"[a-f0-9]{32}", device)
                    or not isinstance(name, str) or not re.fullmatch(r"[\w .()-]{1,48}", name) or not name.strip()):
                return 400, {"error": "Invalid statistics device"}
        if (set(body) != fields or not isinstance(batch, str)
                or not re.fullmatch(r"[a-zA-Z0-9_-]{16,64}", batch)
                or not isinstance(events, list) or not 1 <= len(events) <= 100
                or not all(_stats_valid(e) for e in events)):
            return 400, {"error": "Invalid statistics"}
    try:
        with _closing(_stats_db(directory)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            if rename:
                if not db.execute("SELECT 1 FROM devices WHERE id=?", (device,)).fetchone():
                    return 404, {"error": "Unknown device"}
                if alias:
                    db.execute("""INSERT INTO device_aliases VALUES(?,?)
                                  ON CONFLICT(id) DO UPDATE SET alias=excluded.alias""", (device, alias))
                else:
                    db.execute("DELETE FROM device_aliases WHERE id=?", (device,))
            elif toggle:
                if not body["enabled"]:
                    db.execute("UPDATE devices SET last_play=NULL")
                db.execute("""INSERT INTO collection VALUES(1,?,NULL)
                              ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled,
                              last_play=NULL WHERE enabled!=excluded.enabled""", (body["enabled"],))
            elif _stats_enabled(db):
                db.execute("DELETE FROM batches WHERE received < ?", (now - _STATS_RETRY,))
                if db.execute("INSERT OR IGNORE INTO batches VALUES(?,?)", (batch, now)).rowcount:
                    _stats_accumulate(db, events, now, device, name.strip())
            return 200, dict(_stats_control(db, user, now), ok=True)
    except (OSError, _sql.Error):
        return 503, {"error": "Statistics temporarily unavailable"}


def _stats_start(end, period):
    # Half-open calendar intervals. The current bucket includes today.
    if period == "12m":
        return end.replace(year=end.year - 1, day=28 if (end.month, end.day) == (2, 29) else end.day)
    return end - _dt.timedelta(days={"today": 1, "7d": 7, "30d": 30}[period])


def _stats_window(db, start, end, subs, device=""):
    begin, stop = start.isoformat(), end.isoformat()
    prefix, device_key, scope = ("device_", "device,", "device=? AND ") if device else ("", "", "")
    args = (device, begin, stop) if device else (begin, stop)
    totals = dict.fromkeys(_STATS_COLUMNS, 0)
    hours, weekdays = [0] * 24, [0] * 7
    for row in db.execute(f"SELECT * FROM {prefix}hourly WHERE {scope}day>=? AND day<?", args):
        for key in _STATS_COLUMNS:
            totals[key] += row[key]
        watched = sum(row[k] for k in _STATS_MEDIA)
        hours[row["hour"]] += watched
        weekdays[_dt.date.fromisoformat(row["day"]).weekday()] += watched
    totals.update(seconds=sum(hours), ignored=max(0, totals["shown"] - totals["opened"]),
                  channels=0, newChannels=0, subscribedSeconds=0, otherSeconds=0)
    top = []
    for row in db.execute(f"""SELECT id,name,first_day,SUM(seconds) AS duration,SUM(views) AS started
            FROM {prefix}plays JOIN {prefix}channels USING({device_key}id) WHERE {scope}day>=? AND day<? GROUP BY id
            ORDER BY duration DESC,started DESC,id""", args):
        subscribed = row["id"] in subs
        totals["channels"] += 1
        totals["newChannels"] += int(row["first_day"] >= begin)
        totals["subscribedSeconds" if subscribed else "otherSeconds"] += row["duration"]
    for row in db.execute(f"""SELECT id,name,SUM(seconds) AS duration,SUM(views) AS started
            FROM video_plays JOIN {prefix}channels USING({device_key}id)
            WHERE {scope}day>=? AND day<? GROUP BY id
            ORDER BY duration DESC,started DESC,id LIMIT 25""", args):
        top.append(dict(id=row["id"], name=row["name"] or row["id"], seconds=row["duration"],
                        views=row["started"], subscribed=row["id"] in subs))
    return dict(totals=totals, hours=hours, weekdays=weekdays, channels=top)


def account_stats_get(qs):
    user = _uid()
    directory = _udir(user)
    if not directory:
        return 403, {"error": "Sign in to see statistics"}
    device = qs.get("device", "")
    if not isinstance(device, str) or device and not re.fullmatch(r"[a-f0-9]{32}", device):
        return 400, {"error": "Invalid statistics device"}
    period = qs.get("period", "7d")
    if period not in ("today", "7d", "30d", "12m", "all"):
        return 400, {"error": "Unknown period"}
    try:
        with _closing(_stats_db(directory)) as db, db:
            db.execute("BEGIN")
            if qs.get("control") == "1":
                return 200, _stats_control(db, user, time.time())
            enabled = _stats_enabled(db)
            today = _dt.datetime.fromtimestamp(time.time(), _stats_zone()).date()
            end = today + _dt.timedelta(days=1)
            devices = [dict(row) for row in db.execute("""
                SELECT id,COALESCE(alias,name) AS name FROM devices
                LEFT JOIN device_aliases USING(id) ORDER BY 2,id""")]
            if device:
                since = db.execute("SELECT MIN(day) FROM device_hourly WHERE device=?", (device,)).fetchone()[0]
            else:
                since = db.execute("SELECT MIN(day) FROM hourly").fetchone()[0]
            start = _dt.date.fromisoformat(since or today.isoformat()) if period == "all" else _stats_start(end, period)
            with yt_lock:
                subs = set(_yt_load()["subs"])
            current = _stats_window(db, start, end, subs, device)
            prior = None if period == "all" else _stats_window(db, _stats_start(start, period), start, subs, device)["totals"]
        recent = None
        if not device:
            with sh_lock:
                state = _sh_load()
                recent = _personal_metrics(state) if FORMAT_KEY in state else None
        return 200, dict(account=user, enabled=enabled, period=period, since=since, days=(end - start).days,
                         previous=prior, recent=recent, device=device, devices=devices, **current)
    except (OSError, _sql.Error):
        return 503, {"error": "Statistics temporarily unavailable"}
