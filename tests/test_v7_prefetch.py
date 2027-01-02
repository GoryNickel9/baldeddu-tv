import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from test_server import ts

spec = importlib.util.spec_from_file_location("preparation", Path(__file__).resolve().parents[1] / "scripts/v7_prefetch.py")
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class Queue(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.connect()
        self.db.executescript("""
            CREATE TABLE api(n INTEGER PRIMARY KEY,at REAL,size INTEGER,code INTEGER);
            CREATE TABLE scores(id TEXT PRIMARY KEY,at REAL,leaf INTEGER,route TEXT);
        """)
        worker.setup(self.db)
        self.now = 200000

    def connect(self):
        db = sqlite3.connect(self.root / "cache.db", isolation_level=None)
        self.addCleanup(db.close)
        return db

    def job(self, lane, nums):
        path = self.root / ("job-" + lane + ".json")
        path.write_text(json.dumps(dict(lane=lane, at=self.now, ids=[str(i).zfill(11) for i in nums])))

    def test_merge_and_restart(self):
        self.job("background", [1, 2, 3])
        self.job("second", [3, 5])
        self.job("upload", [6, 3])
        self.job("tail", [7])
        self.job("first", [2, 4])
        worker.ingest(self.db, self.root, self.now)
        new = self.connect()
        self.assertEqual(list(map(int, worker.select_batch(new, self.now))), [2, 4, 3, 5, 6, 7, 1])
        worker.record(new, str(2).zfill(11), self.now, 0, "ionos")
        self.job("first", [2])
        worker.ingest(new, self.root, self.now)
        self.assertEqual(len(worker.select_batch(new, self.now)), 6)
        worker.ingest(new, self.root, self.now+3601)
        self.assertEqual(worker.select_batch(new, self.now+3601), [])

    def test_first_block_only_counts_categories_ready_when_ranked(self):
        pilot = (str(self.root), dict(prefetch=1, scores={str(1).zfill(11): [1], str(25).zfill(11): [1]}))
        videos = [dict(id=str(n).zfill(11), len=500) for n in range(50)]
        with patch.object(ts.time, "time", return_value=self.now):
            ts._pilot_result(pilot, videos, [], set())
        worker.ingest(self.db, self.root, self.now)
        self.assertEqual(self.db.execute("SELECT eligible,ready FROM first_block").fetchall(), [(20, 1)])

    def test_capacity_ttl_and_lookup(self):
        worker.check_version(self.db, "v7")
        self.db.execute("BEGIN")
        with self.db:
            self.db.executemany("INSERT INTO scores VALUES(?,?,0,'ionos')",
                                ((str(i).zfill(11), i) for i in range(50001)))
        worker.expire(self.db, self.now)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM scores").fetchone()[0], 50000)
        worker.export_index(self.db, self.root)
        data = {"labels": [["1", "Models", "c:AI"]]}
        pools = [[{"id": str(i).zfill(11)} for i in range(402)]]
        result = ts._prepare_lookup(self.root, data, pools, self.now)
        self.assertEqual(len(result), 401)
        self.assertNotIn("00000000000", result)
        self.assertFalse(ts._prepare_lookup(self.root, data, pools, worker.TTL+402))
        worker.expire(self.db, worker.TTL+49999)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM scores").fetchone()[0], 1)
        worker.check_version(self.db, "v7")
        worker.export_index(self.db, self.root)
        self.assertTrue(ts._prepare_lookup(self.root, data, [[{"id": "00000050000"}]], worker.TTL))
        worker.check_version(self.db, "changed")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM scores").fetchone()[0], 0)
        (self.root / "categories.db").write_bytes(b"corrupt")
        self.assertFalse(ts._prepare_lookup(self.root, data, pools, self.now))

    def test_rolling_limit_includes_failed_attempts(self):
        self.job("background", range(80))
        worker.ingest(self.db, self.root, self.now)
        self.assertEqual(len(worker.select_batch(self.db, self.now)), 40)
        self.db.executemany("INSERT INTO api(at,code) VALUES(?,0)", [(self.now-100,)]*155)
        self.assertFalse(worker.select_batch(self.db, self.now))
        self.job("first", [99])
        worker.ingest(self.db, self.root, self.now)
        self.assertTrue(worker.select_batch(self.db, self.now))
        self.db.executemany("INSERT INTO api(at,code) VALUES(?,403)", [(self.now-100,)]*45)
        for t in (self.now, self.now+86300):
            self.assertFalse(worker.allowed(self.db, t))
            self.assertFalse(worker.select_batch(self.db, t))
        self.assertTrue(worker.allowed(self.db, self.now+86301))

    def test_end_to_end_and_revocation(self):
        s = SimpleNamespace(owner="alice", out=self.root, db=self.db,
                            labels=[["1", "Models", "c:AI"]], link=Mock(), profile=Mock(),
                            policy=Mock(), public=lambda x: x)
        path = str(self.root / "permit.json")
        self.assertFalse(worker.permitted(s, self.now))
        ts.jsave(path, dict(owner="alice", at=self.now, enabled=True))
        self.assertTrue(worker.permitted(s, self.now))
        self.assertFalse(worker.permitted(s, self.now+90))
        s.fetch = lambda ids: {vid: [1] for vid in ids}
        s.link.score.return_value = ([1], "pi")
        s.link.apply.return_value = [1, 0, 1]
        self.job("first", [9])
        worker.ingest(self.db, self.root, self.now)
        with patch.object(worker.time, "time", return_value=self.now):
            worker.classify(s, worker.select_batch(self.db, self.now), 10)
        s.policy.assert_not_called()
        worker.export_index(self.db, s.out)
        worker.publish(s, self.now, 10)
        data = ts.jload(str(self.root / "current.json"), {})
        vid = str(9).zfill(11)
        self.assertEqual(ts._prepare_lookup(s.out, data, [[dict(id=vid)]], self.now), {vid: s.labels[0]})
        self.job("first", [1])
        worker.ingest(self.db, self.root, self.now)
        self.job("playing", [2])
        ts.jsave(path, dict(owner="alice", at=self.now, enabled=False))
        self.assertFalse(worker.permitted(s, self.now))
        self.assertFalse(worker.select_batch(self.db, self.now))
        self.assertFalse(list(self.root.glob("job-*.json")))

    def test_only_failed_fallback_resets_progress(self):
        for unavailable in (False, True):
            with self.subTest(unavailable=unavailable):
                s = SimpleNamespace(db=self.db, link=Mock(), policy=Mock(),
                                    fetch=lambda ids: {"v": [1]}, public=lambda x: x)
                s.link.nextprobe = self.now + 30 if unavailable else 0
                s.link.score.side_effect = TimeoutError()
                with patch.object(worker.time, "time", return_value=self.now):
                    with self.assertRaises(TimeoutError):
                        worker.classify(s, ["v"], 10)
                if unavailable:
                    s.policy.assert_called_once_with(self.now, 10, fault=True)
                else:
                    s.policy.assert_not_called()
                s.link.stop.assert_called_once()
                self.assertEqual(self.db.execute("SELECT COUNT(*) FROM scores").fetchone()[0], 0)
