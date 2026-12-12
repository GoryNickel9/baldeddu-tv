# Aggregate by authenticated account. No video IDs, search terms or device IDs.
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


def _stats_accumulate(db, events, now):
    local = _dt.datetime.fromtimestamp(now, _stats_zone())
    day = local.date().isoformat()
    totals = dict.fromkeys(_STATS_COLUMNS, 0)
    by_channel = {}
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
    if not any(totals.values()):
        return
    if totals["views"] or any(totals[k] for k in _STATS_MEDIA):
        last = db.execute("SELECT last_play FROM collection WHERE id=1").fetchone()
        totals["sessions"] = int(not last or last[0] is None or now - last[0] >= _STATS_GAP)
        db.execute("""INSERT INTO collection VALUES(1,1,?)
                      ON CONFLICT(id) DO UPDATE SET last_play=excluded.last_play""", (now,))
    # Names and totals only. Repeated reports for an hour share one row.
    fields = ",".join(_STATS_COLUMNS)
    inc = ",".join(f"{key}={key}+excluded.{key}" for key in _STATS_COLUMNS)
    marks = ",".join("?" for _ in _STATS_COLUMNS)
    db.execute(f"""INSERT INTO hourly(day,hour,{fields}) VALUES(?,?,{marks})
                   ON CONFLICT(day,hour) DO UPDATE SET {inc}""", (day, local.hour, *totals.values()))
    for cid, (name, seconds, views) in by_channel.items():
        db.execute("""INSERT INTO channels VALUES(?,?,?) ON CONFLICT(id)
                      DO UPDATE SET name=excluded.name WHERE excluded.name != ''""", (cid, name, day))
        db.execute("""INSERT INTO plays VALUES(?,?,?,?) ON CONFLICT(day,id)
                      DO UPDATE SET views=views+excluded.views, seconds=seconds+excluded.seconds""",
                   (day, cid, seconds, views))


def account_stats_post(body):
    user = _uid()
    directory = _udir(user)
    if not directory or not isinstance(body, dict) or body.get("account") != user:
        return 403, {"error": "Sign in to the same account"}
    toggle = set(body) == {"account", "enabled"} and type(body["enabled"]) is bool
    if not toggle:
        batch, events = body.get("batch"), body.get("events")
        if (set(body) != {"account", "batch", "events"} or not isinstance(batch, str)
                or not re.fullmatch(r"[a-zA-Z0-9_-]{16,64}", batch)
                or not isinstance(events, list) or not 1 <= len(events) <= 100
                or not all(_stats_valid(e) for e in events)):
            return 400, {"error": "Invalid statistics"}
    try:
        with _closing(_stats_db(directory)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if toggle:
                db.execute("""INSERT INTO collection VALUES(1,?,NULL)
                              ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled,
                              last_play=NULL WHERE enabled!=excluded.enabled""", (body["enabled"],))
            elif _stats_enabled(db):
                now = int(time.time())
                db.execute("DELETE FROM batches WHERE received < ?", (now - _STATS_RETRY,))
                if db.execute("INSERT OR IGNORE INTO batches VALUES(?,?)", (batch, now)).rowcount:
                    _stats_accumulate(db, events, now)
            return 200, {"ok": True, "account": user, "enabled": _stats_enabled(db)}
    except (OSError, _sql.Error):
        return 503, {"error": "Statistics temporarily unavailable"}


def _stats_start(end, period):
    # Half-open calendar intervals. The current bucket includes today.
    if period == "12m":
        return end.replace(year=end.year - 1, day=28 if (end.month, end.day) == (2, 29) else end.day)
    return end - _dt.timedelta(days={"today": 1, "7d": 7, "30d": 30}[period])


def _stats_window(db, start, end, subs):
    begin, stop = start.isoformat(), end.isoformat()
    totals = dict.fromkeys(_STATS_COLUMNS, 0)
    hours, weekdays = [0] * 24, [0] * 7
    for row in db.execute("SELECT * FROM hourly WHERE day>=? AND day<?", (begin, stop)):
        for key in _STATS_COLUMNS:
            totals[key] += row[key]
        watched = sum(row[k] for k in _STATS_MEDIA)
        hours[row["hour"]] += watched
        weekdays[_dt.date.fromisoformat(row["day"]).weekday()] += watched
    totals.update(seconds=sum(hours), ignored=max(0, totals["shown"] - totals["opened"]),
                  channels=0, newChannels=0, subscribedSeconds=0, otherSeconds=0)
    top = []
    for row in db.execute("""SELECT id,name,first_day,SUM(seconds) AS duration,SUM(views) AS started
            FROM plays JOIN channels USING(id) WHERE day>=? AND day<? GROUP BY id
            ORDER BY duration DESC,started DESC,id""", (begin, stop)):
        subscribed = row["id"] in subs
        totals["channels"] += 1
        totals["newChannels"] += int(row["first_day"] >= begin)
        totals["subscribedSeconds" if subscribed else "otherSeconds"] += row["duration"]
        if len(top) < 25:
            top.append(dict(id=row["id"], name=row["name"] or row["id"], seconds=row["duration"],
                            views=row["started"], subscribed=subscribed))
    return dict(totals=totals, hours=hours, weekdays=weekdays, channels=top)


def account_stats_get(qs):
    user = _uid()
    directory = _udir(user)
    if not directory:
        return 403, {"error": "Sign in to see statistics"}
    period = qs.get("period", "7d")
    if period not in ("today", "7d", "30d", "12m", "all"):
        return 400, {"error": "Unknown period"}
    try:
        with _closing(_stats_db(directory)) as db, db:
            db.execute("BEGIN")
            enabled = _stats_enabled(db)
            if qs.get("control") == "1":
                return 200, dict(account=user, enabled=enabled)
            today = _dt.datetime.fromtimestamp(time.time(), _stats_zone()).date()
            end = today + _dt.timedelta(days=1)
            since = db.execute("SELECT MIN(day) FROM hourly").fetchone()[0]
            start = _dt.date.fromisoformat(since or today.isoformat()) if period == "all" else _stats_start(end, period)
            with yt_lock:
                subs = set(_yt_load()["subs"])
            current = _stats_window(db, start, end, subs)
            prior = None if period == "all" else _stats_window(db, _stats_start(start, period), start, subs)["totals"]
        with sh_lock:
            state = _sh_load()
            recent = _personal_metrics(state) if FORMAT_KEY in state else None
        return 200, dict(account=user, enabled=enabled, period=period, since=since, days=(end - start).days,
                         previous=prior, recent=recent, **current)
    except (OSError, _sql.Error):
        return 503, {"error": "Statistics temporarily unavailable"}
