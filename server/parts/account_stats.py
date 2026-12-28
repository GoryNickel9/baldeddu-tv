# Statistics stay inside the authenticated account. Installations have random,
# account-scoped IDs. No video IDs, search terms or hardware identifiers.
import datetime as _dt
import hashlib as _stats_hash
import sqlite3 as _sql
from contextlib import closing as _closing
from zoneinfo import ZoneInfo as _ZoneInfo, ZoneInfoNotFoundError as _NoZone


_STATS_SOURCES = ("subscriptions", "related", "interests", "discovery", "explore")
_STATS_MEDIA = ("video", "shorts")
_STATS_COUNTS = ("views", "finished", "skipped", "shown", "opened", "repeat", "titles", "images", "attempts")
_STATS_COLUMNS = _STATS_MEDIA + _STATS_COUNTS + _STATS_SOURCES + ("shortViews", "sessions", "sponsor")
_STATS_LIMITS = {**dict.fromkeys(_STATS_COUNTS, 1), "seconds": 300, "sponsor": 36000}
_STATS_FIELDS = {"kind", "channel", "name", "source", *_STATS_LIMITS}
_STATS_GAP = 30 * 60
_STATS_RETRY = 2 * 86400
_REC_WINDOW = 20 * 60
_REC_RETENTION = 48 * 3600
_REC_SOURCES = (*_STATS_SOURCES, "unknown", "trending", "continue", "shorts")
_REC_FIELDS = {"kind", "shown", "item", "impression", "surface", "platform",
               "source", "position", "format", "algorithm"}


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
        PRAGMA foreign_keys=ON;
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
        -- Only aggregate rows survive the attribution window.
        CREATE TABLE IF NOT EXISTS rec_daily(
            id INTEGER PRIMARY KEY, day TEXT NOT NULL, device TEXT NOT NULL,
            surface TEXT NOT NULL, platform TEXT NOT NULL, source TEXT NOT NULL,
            format TEXT NOT NULL, algorithm TEXT NOT NULL, shown INTEGER NOT NULL,
            opened INTEGER NOT NULL DEFAULT 0, repeat INTEGER NOT NULL, positionSum INTEGER NOT NULL,
            seconds INTEGER NOT NULL DEFAULT 0,
            UNIQUE(day,device,surface,platform,source,format,algorithm));
        CREATE TABLE IF NOT EXISTS rec_windows(
            id INTEGER PRIMARY KEY, received INTEGER NOT NULL, hour INTEGER NOT NULL,
            item BLOB NOT NULL, surface TEXT NOT NULL, daily INTEGER NOT NULL REFERENCES rec_daily(id),
            opened INTEGER NOT NULL DEFAULT 0);
        CREATE INDEX IF NOT EXISTS rec_expiry ON rec_windows(received);
        CREATE INDEX IF NOT EXISTS rec_last ON rec_windows(item,surface,received);
        CREATE TABLE IF NOT EXISTS rec_links(
            impression BLOB PRIMARY KEY, device TEXT NOT NULL, opened INTEGER NOT NULL DEFAULT 0,
            exposure INTEGER NOT NULL REFERENCES rec_windows(id) ON DELETE CASCADE);
        CREATE INDEX IF NOT EXISTS rec_alias ON rec_links(exposure);
        CREATE TABLE IF NOT EXISTS rec_platform_receipts(
            impression BLOB PRIMARY KEY REFERENCES rec_links(impression) ON DELETE CASCADE,
            received INTEGER NOT NULL, platform TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS rec_misses(
            fingerprint BLOB NOT NULL, received INTEGER NOT NULL, until_time INTEGER NOT NULL,
            PRIMARY KEY(fingerprint,received)) WITHOUT ROWID;
        CREATE INDEX IF NOT EXISTS rec_miss_expiry ON rec_misses(received);
    """)
    return db


def _stats_enabled(db):
    row = db.execute("SELECT enabled FROM collection WHERE id=1").fetchone()
    return row is None or bool(row[0])


def _stats_valid(e):
    if not isinstance(e, dict):
        return False
    if e.get("kind") == "performance":
        return _perf_valid(e)
    if "impression" in e:
        if not isinstance(e["impression"], str) or not re.fullmatch("[a-f0-9]{32}", e["impression"]):
            return False
        if e.get("kind") == "home":
            if e.keys() == {"kind", "opened", "impression"}:
                return type(e["opened"]) is int and e["opened"] == 1
            return (e.keys() == _REC_FIELDS and type(e["shown"]) is int and e["shown"] == 1
                    and isinstance(e["item"], str) and re.fullmatch("[a-f0-9]{64}", e["item"]) is not None
                    and e["surface"] in ("all", "group", "discover", "recent", "new", "shorts")
                    and e["platform"] in ("web", "android", "desktop") and e["source"] in _REC_SOURCES
                    and e["format"] in ("video", "shorts", "live") and e["algorithm"] == "v1"
                    and type(e["position"]) is int and 1 <= e["position"] <= 100000)
        if e.get("kind") not in ("video", "shorts") or not e.keys() <= {
                "kind", "channel", "name", "views", "finished", "skipped", "seconds", "impression"}:
            return False
    elif not e.keys() <= _STATS_FIELDS:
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


# Separate from the 48-hour analytics links. Only opted-in automatic
# recommendations contribute. No impression, surface, device or channel is stored.
_MISS_RULES = ((8, 14, 14), (5, 7, 3), (3, 1, 1))
_MISS_TTL = 14 * 86400


def _miss_key(item, short):
    return _stats_hash.sha256((b"short:" if short else b"video:") + item).digest()


def _miss_enabled(state):
    return (isinstance(state, dict) and FORMAT_KEY in state and state.get("learn", True)
            and state.get("home") and _personal_settings(state.get(PERSONAL_SCOPE, {}))["ignore"])


def _miss_record(db, event, now):
    if (event["surface"] not in ("all", "new", "shorts") or event["source"] == "continue"
            or event["format"] == "live"):
        return
    key = _miss_key(bytes.fromhex(event["item"]), event["format"] == "shorts")
    history = [r[0] for r in db.execute(
        "SELECT received FROM rec_misses WHERE fingerprint=? AND received>? ORDER BY received DESC LIMIT 7",
        (key, now - _MISS_TTL))]
    if history and now - history[0] < _REC_WINDOW:
        return
    # Freeze the deadline at the triggering impression. Older appearances may
    # leave the counting window before the resulting suspension ends.
    until = 0
    for threshold, days, pause in _MISS_RULES:
        if len(history) >= threshold - 1 and now - history[threshold - 2] < days * 86400:
            until = now + pause * 86400
            break
    db.execute("INSERT INTO rec_misses VALUES(?,?,?)", (key, now, until))


def _miss_clear():
    directory = _udir(_uid())
    if directory and os.path.isfile(os.path.join(directory, "statistics.sqlite3")):
        with _closing(_stats_db(directory)) as db, db:
            db.execute("DELETE FROM rec_misses")


def _miss_load(d, candidates):
    """Attach penalties to this ranking request only, never to the saved profile."""
    p = d.get("_personal")
    user = _uid()
    directory = _udir(user)
    if not directory or not p or not p["cfg"]["ignore"] or not d.get("home") or not d.get("learn"):
        return
    if not os.path.isfile(os.path.join(directory, "statistics.sqlite3")):
        return
    now = int(time.time())
    short = p["kind"] == "short"
    keys = {_miss_key(_stats_hash.sha256(f"{user}:{v['id']}".encode()).digest(), short): v["id"]
            for v in candidates if v and v.get("id")}
    penalties = {}
    try:
        with _closing(_stats_db(directory)) as db, db:
            if not _stats_enabled(db):
                return
            _stats_expire_links(db, now)
            fingerprints = list(keys)
            for i in range(0, len(keys), 500):
                chunk = fingerprints[i:i + 500]
                marks = ",".join("?" for _ in chunk)
                for key, count, until in db.execute(
                    f"SELECT fingerprint,COUNT(*),MAX(until_time) FROM rec_misses "
                    f"WHERE fingerprint IN ({marks}) AND received>? GROUP BY fingerprint", (*chunk, now - _MISS_TTL)):
                    penalties[keys[key]] = (count, until)
        p["misses"] = penalties
    except (OSError, _sql.Error) as exc:
        log("home", "Repeat filter unavailable: " + type(exc).__name__)


def _stats_expire_links(db, now):
    expiry = (now - _MISS_TTL,)
    if db.execute("SELECT 1 FROM rec_misses WHERE received<=? LIMIT 1", expiry).fetchone():
        db.execute("DELETE FROM rec_misses WHERE received<=?", expiry)
    # Also run on reads, so a client that stops uploading cannot revive old links.
    # The expiry index avoids taking a write lock in the usual read-only case.
    cutoff = (now - _REC_RETENTION,)
    if db.execute("SELECT 1 FROM rec_windows WHERE received<=? LIMIT 1", cutoff).fetchone():
        db.execute("DELETE FROM rec_windows WHERE received<=?", cutoff)


def _stats_impression(db, event, now, day, hour, device):
    """First eligible card owns a 20-minute window across the account's devices.

    The server clock at receipt is authoritative. Duplicate cards can still open
    the same exposure, but neither a retry nor another card extends its lifetime.
    """
    token = bytes.fromhex(event["impression"])
    if db.execute("SELECT 1 FROM rec_links WHERE impression=?", (token,)).fetchone():
        return None
    item, surface = bytes.fromhex(event["item"]), event["surface"]
    prior = db.execute("""SELECT id,received FROM rec_windows WHERE item=? AND surface=?
                          ORDER BY received DESC LIMIT 1""", (item, surface)).fetchone()
    if prior and now - prior["received"] < _REC_WINDOW:
        exposure = prior["id"]
        counts = None
    else:
        dimensions = (day, device, surface, event["platform"], event["source"], event["format"], event["algorithm"])
        repeated = int(prior is not None)
        db.execute("""INSERT INTO rec_daily(day,device,surface,platform,source,format,algorithm,shown,repeat,positionSum)
                      VALUES(?,?,?,?,?,?,?,1,?,?) ON CONFLICT(day,device,surface,platform,source,format,algorithm)
                      DO UPDATE SET shown=shown+1,repeat=repeat+excluded.repeat,positionSum=positionSum+excluded.positionSum""",
                   (*dimensions, repeated, event["position"]))
        exposure = db.execute("""INSERT INTO rec_windows(received,hour,item,surface,daily)
                                 SELECT ?,?,?,?,id FROM rec_daily WHERE day=? AND device=? AND surface=?
                                 AND platform=? AND source=? AND format=? AND algorithm=?""",
                              (now, hour, item, surface, *dimensions)).lastrowid
        counts = dict(shown=1, repeat=repeated, source=event["source"])
    db.execute("INSERT INTO rec_links(impression,device,exposure) VALUES(?,?,?)", (token, device, exposure))
    # Keep the sending platform even when another device owns this window.
    # The existing link expiry and consent reset also delete the receipt.
    if event["format"] == "video" and event["source"] not in ("continue", "shorts"):
        db.execute("INSERT INTO rec_platform_receipts VALUES(?,?,?)", (token, now, event["platform"]))
    return counts


def _stats_follow_link(db, event, device):
    """Attribute an opening once. Playback remains ordinary watch time as well."""
    token = bytes.fromhex(event["impression"])
    row = db.execute("""SELECT l.exposure,l.opened,w.daily,w.hour,w.item,w.received,d.day,d.device,d.format
                        FROM rec_links l JOIN rec_windows w ON l.exposure=w.id JOIN rec_daily d ON w.daily=d.id
                        WHERE l.impression=? AND l.device=?""", (token, device)).fetchone()
    if not row:
        return
    if event["kind"] != "home":
        if row["opened"] and event.get("seconds") and (row["format"] == "shorts") == (event["kind"] == "shorts"):
            db.execute("UPDATE rec_daily SET seconds=seconds+? WHERE id=?", (event["seconds"], row["daily"]))
        return
    if row["opened"]:
        return
    db.execute("DELETE FROM rec_misses WHERE fingerprint=? AND received<=?",
               (_miss_key(row["item"], row["format"] == "shorts"), row["received"]))
    db.execute("UPDATE rec_links SET opened=1 WHERE impression=?", (token,))
    if db.execute("UPDATE rec_windows SET opened=1 WHERE id=? AND opened=0", (row["exposure"],)).rowcount:
        db.execute("UPDATE rec_daily SET opened=opened+1 WHERE id=?", (row["daily"],))
        # Keep older clients' hourly counters consistent even across midnight.
        pair = (row["day"], row["hour"])
        db.execute("UPDATE hourly SET opened=opened+1 WHERE day=? AND hour=?", pair)
        if row["device"]:
            db.execute("UPDATE device_hourly SET opened=opened+1 WHERE day=? AND hour=? AND device=?",
                       (*pair, row["device"]))


def _stats_accumulate(db, events, now, device="", device_name=""):
    local = _dt.datetime.fromtimestamp(now, _stats_zone())
    day = local.date().isoformat()
    totals = dict.fromkeys(_STATS_COLUMNS, 0)
    by_channel, videos = {}, {}
    collect_misses = None
    for event in events:
        kind, cid = event["kind"], event.get("channel")
        if kind == "home" and "impression" in event:
            if not event.get("shown"):
                continue
            card = event
            event = _stats_impression(db, event, now, day, local.hour, device)
            if not event:
                continue
            if collect_misses is None:
                collect_misses = _miss_enabled(jload(_shorts_file(), {}))
            if collect_misses:
                _miss_record(db, card, now)
        for key in (*_STATS_COUNTS, "sponsor"):
            totals[key] += event.get(key, 0)
        if event.get("shown") and event.get("source") in _STATS_SOURCES:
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
    # Earlier databases require a third media counter with no default.
    # Supply zero on new rows, leaving historical counters intact on conflict.
    legacy = any(row[1] == "music" for row in db.execute(f"PRAGMA table_info({prefix}hourly)"))
    fields = ",".join(_STATS_COLUMNS) + (",music" if legacy else "")
    inc = ",".join(f"{key}={key}+excluded.{key}" for key in _STATS_COLUMNS)
    marks = ",".join("?" for _ in _STATS_COLUMNS) + (",0" if legacy else "")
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
            "SELECT COALESCE(SUM(video + shorts), 0) FROM hourly WHERE day=?", (day,)
        ).fetchone()[0]
        result.update(today=day, todaySeconds=seconds, androidPerformance=True, startupFailures=True,
                      startupTimings=True, startupDiagnostics=True)
    return result


def account_stats_post(body):
    user = _uid()
    directory = _udir(user)
    if not directory or not isinstance(body, dict) or body.get("account") != user:
        return 403, {"error": "Sign in to the same account"}
    diagnostics = []
    playing = False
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
                    db.execute("DELETE FROM rec_windows")
                    db.execute("DELETE FROM rec_misses")
                db.execute("""INSERT INTO collection VALUES(1,?,NULL)
                              ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled,
                              last_play=NULL WHERE enabled!=excluded.enabled""", (body["enabled"],))
            elif _stats_enabled(db):
                db.execute("DELETE FROM batches WHERE received < ?", (now - _STATS_RETRY,))
                if db.execute("INSERT OR IGNORE INTO batches VALUES(?,?)", (batch, now)).rowcount:
                    _stats_expire_links(db, now)
                    diagnostics = [e for e in events if e["kind"] == "performance"]
                    events = [e for e in events if e["kind"] != "performance"]
                    if events:
                        _stats_accumulate(db, events, now, device, name.strip())
                        playing = any(e["kind"] == "video" and e.get("seconds", 0) > 0 for e in events)
                    # Write all hourly windows before attributing same-batch opens.
                    for event in events:
                        if "impression" in event and not event.get("shown"):
                            _stats_follow_link(db, event, device)
            result = dict(_stats_control(db, user, now), ok=True)
        if diagnostics:
            perf_record(diagnostics)
        if playing:
            _prepare_playing(user, now)
        return 200, result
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
    recommendations = [dict(row) for row in db.execute(f"""
        SELECT surface,platform,source,format,algorithm,SUM(shown) AS shown,SUM(opened) AS opened,
               SUM(repeat) AS repeat,SUM(positionSum) AS positionSum,SUM(seconds) AS seconds
        FROM rec_daily WHERE {scope}day>=? AND day<?
        GROUP BY surface,platform,source,format,algorithm
        ORDER BY shown DESC,surface,platform,source,format,algorithm""", args)]
    return dict(totals=totals, hours=hours, weekdays=weekdays, channels=top, recommendations=recommendations)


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
            _stats_expire_links(db, int(time.time()))
            if not db.in_transaction:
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
        # Count calendar dates, including days with no playback. Monday is index 0.
        days = (end - start).days
        weeks, extra = divmod(days, 7)
        weekday_counts = [weeks] * 7
        for offset in range(extra):
            weekday_counts[(start.weekday() + offset) % 7] += 1
        return 200, dict(account=user, enabled=enabled, period=period, since=since, days=days,
                         weekdayCounts=weekday_counts,
                         previous=prior, recent=recent, device=device, devices=devices, **current)
    except (OSError, _sql.Error):
        return 503, {"error": "Statistics temporarily unavailable"}
