"""Install beside the private pilot/service.py. Use its V7 model, filters and fallback."""
import json
import re
import sqlite3
import time
from contextlib import closing

DAY = 86400
PRIORITY = {"first": 0, "second": 1, "upload": 2, "tail": 3, "playing": 4, "background": 5}
LIMIT = 200
RESERVE = 45
BATCH = 40
CACHE_LIMIT = 50_000
TTL = 30 * DAY


def setup(db):
    db.executescript("""
        PRAGMA cache_size=-512;
        CREATE INDEX IF NOT EXISTS api_time ON api(at);
        CREATE INDEX IF NOT EXISTS by_age ON scores(at);
        CREATE TABLE IF NOT EXISTS metadata(version TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS first_block(
            job TEXT PRIMARY KEY,stamp REAL NOT NULL,eligible INTEGER NOT NULL,ready INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS pending(
            id TEXT PRIMARY KEY, priority INTEGER NOT NULL, stamp REAL NOT NULL, pos INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS priority_order ON pending(priority,stamp DESC,pos);
    """)


def ingest(db, folder, now):
    """Atomic files remain retryable until committed. A second request can only promote an ID."""
    for path in sorted(folder.glob("job-*.json"))[:128]:
        try:
            job = json.loads(path.read_text())
            stamp, lane, ids = job["at"], job["lane"], job["ids"]
            valid = (lane in PRIORITY and isinstance(ids, list) and len(ids) <= 120
                     and -5 <= now-stamp < 3600)
        except (ValueError, KeyError, TypeError):
            valid = False
        if valid:
            db.execute("BEGIN")
            with db:
                if lane == "first" and type(job.get("ready")) is int and 0 <= job["ready"] <= len(ids):
                    db.execute("INSERT OR IGNORE INTO first_block VALUES(?,?,?,?)",
                               (path.stem, stamp, len(ids), job["ready"]))
                db.executemany("""
                    INSERT INTO pending(id,priority,stamp,pos)
                    SELECT ?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM scores WHERE id=?)
                    ON CONFLICT(id) DO UPDATE SET priority=excluded.priority,
                        stamp=excluded.stamp,pos=excluded.pos
                    WHERE excluded.priority<pending.priority OR
                        (excluded.priority=pending.priority AND excluded.stamp>pending.stamp)
                """, ((vid, PRIORITY[lane], stamp, i, vid) for i, vid in enumerate(ids)
                      if isinstance(vid, str) and re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid)))
        path.unlink()
    db.execute("DELETE FROM pending WHERE stamp<=?", (now-3600,))


def budget(db, now):
    return db.execute("SELECT COUNT(*),coalesce(max(at),0) FROM api WHERE at>=?", (now-DAY,)).fetchone()


def allowed(db, now):
    count, last = budget(db, now)
    return count < LIMIT and now-last >= 3


def select_batch(db, now):
    count, last = budget(db, now)
    if count >= LIMIT or now-last < 3:
        return []
    rows = db.execute("""SELECT id,priority,stamp FROM pending
                         ORDER BY priority,stamp DESC,pos,id LIMIT ?""", (BATCH,)).fetchall()
    if not rows:
        return []
    if rows[0][1] > 2:
        if count >= LIMIT-RESERVE or now-last < 30:
            return []
        if len(rows) < BATCH and now-min(r[2] for r in rows) < 60:
            return []
    return [r[0] for r in rows]


def record(db, vid, stamp, leaf, route):
    db.execute("BEGIN")
    with db:
        db.execute("INSERT OR REPLACE INTO scores VALUES(?,?,?,?)", (vid, stamp, leaf, route))
        db.execute("DELETE FROM pending WHERE id=?", (vid,))


def classify(s, ids, configured):
    # The existing transport reserves each HTTP attempt in the same persistent ledger
    # before it connects, including failed attempts. Only one process owns this DB.
    items = s.fetch(ids)
    jobs = []
    for vid in ids:
        row = s.public(items[vid]) if vid in items else None
        if row:
            jobs.append((vid, row))
        else:
            record(s.db, vid, time.time(), -1, "excluded")
    try:
        for i in range(0, len(jobs), 20):
            part = jobs[i:i+20]
            rows = [r for _, r in part]
            try:
                results, route = s.link.score(rows)
            except Exception:
                # link.score tries the Pi internally while IONOS is unavailable.
                # Only a failed classification during that outage resets the ramp.
                if s.link.nextprobe:
                    s.policy(time.time(), configured, fault=True)
                raise
            for (vid, row), res in zip(part, results):
                _, leaf, _ = s.link.apply(s.profile, json.dumps(row), res)
                record(s.db, vid, time.time(), leaf, route)
    finally:
        s.link.stop()


def expire(db, now):
    db.execute("DELETE FROM first_block WHERE stamp<=?", (now-TTL,))
    db.execute("DELETE FROM scores WHERE at<=?", (now-TTL,))
    db.execute("DELETE FROM scores WHERE id IN (SELECT id FROM scores ORDER BY at DESC LIMIT -1 OFFSET ?)",
               (CACHE_LIMIT,))


def export_index(db, folder):
    # Readers opened on an older inode can finish without blocking the writer.
    tmp = folder / "categories.next"
    with closing(sqlite3.connect(tmp)) as index:
        index.execute("PRAGMA cache_size=-512")
        with index:
            index.execute("DROP TABLE IF EXISTS categories")
            index.execute("CREATE TABLE categories(id TEXT PRIMARY KEY,leaf INTEGER,until REAL) WITHOUT ROWID")
            index.executemany("INSERT INTO categories VALUES(?,?,?)",
                              db.execute("SELECT id,leaf,at+? FROM scores WHERE leaf>=0", (TTL,)))
    tmp.replace(folder / "categories.db")


def check_version(db, version):
    db.execute("BEGIN")
    with db:
        if db.execute("SELECT version FROM metadata").fetchone() not in (None, (version,)):
            db.execute("DELETE FROM scores")
        db.execute("DELETE FROM metadata")
        db.execute("INSERT INTO metadata VALUES(?)", (version,))


def publish(s, now, percent):
    tmp = s.out / "current.tmp"
    tmp.write_text(json.dumps(dict(owner=s.owner, at=now, scores={}, index=1,
                                   labels=s.labels, percent=percent, prefetch=1)))
    tmp.replace(s.out / "current.json")


def permitted(s, now):
    path = s.out / "permit.json"
    if not path.exists():
        return False
    permit = json.loads(path.read_text())
    if permit["owner"] != s.owner or not 0 <= now-permit["at"] < 90:
        return False
    if permit["enabled"] is not True:
        s.db.execute("DELETE FROM pending")
        for job in s.out.glob("job-*.json"):
            job.unlink()
        return False
    return True


def run():
    import fcntl
    import hashlib
    import service as s

    lock = (s.R / "runner.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    setup(s.db)
    version = s.revision() + hashlib.sha256((s.R / "labels.json").read_bytes()).hexdigest()
    check_version(s.db, version)
    s.allowed = lambda now: allowed(s.db, now)
    heartbeat = 0
    while True:
        configured = int((s.R / "percent").read_text())
        if configured not in (0, 10, 25, 50, 100):
            raise ValueError("Invalid pilot percentage")
        try:
            now = time.time()
            percent = s.policy(now, configured)
            if now >= heartbeat:
                expire(s.db, now)
                if not heartbeat or not (s.out / "categories.db").exists():
                    export_index(s.db, s.out)
                publish(s, now, percent)
                heartbeat = now + 15
            if percent and permitted(s, now):
                ingest(s.db, s.out, now)
                ids = select_batch(s.db, now)
                if ids:
                    classify(s, ids, configured)
                    heartbeat = 0
                    continue
        except Exception as exc:
            s.link.stop()
            s.link.log("failure", error=type(exc).__name__)
            heartbeat = 0
            time.sleep(300)
        time.sleep(2)


if __name__ == "__main__":
    run()
