"""Verify the admin API, opt-in ingestion and process-local performance counters."""
from collections import deque
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from test_server import ts


def event(kind="start", fmt="shorts", **data):
    return dict(kind="performance", format=fmt, event=kind, **data)


class Performance(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        config = patch.multiple(ts, STATE=state.name, ACCOUNTS=True, PUBLIC_MODE=False,
                                GUESTS=True, setup={"needed": False}, _perf_samples=deque(),
                                _perf_events=deque(maxlen=ts._PERF_CAP), _CFG={},
                                USERS=state.name + "/users.json", SESSION_KEY=state.name + "/session.key")
        config.start()
        self.addCleanup(config.stop)

    def test_api_checks_every_read(self):
        users = {"alice": {"gen": 1, "created": 10}, "bob": {"gen": 1, "created": 20}}
        Path(ts.USERS).write_text(json.dumps(users), encoding="utf-8")

        def headers(user):
            return {"Cookie": f"{ts.COOKIE}={ts.session_make(user, 1)}"} if user else {}

        def get(user, query=""):
            c = HTTPConnection(*server.server_address, timeout=5)
            try:
                c.request("GET", "/api/p/server/performance" + query,
                          headers=headers(user))
                r = c.getresponse()
                self.assertIn("no-store", r.getheader("Cache-Control", ""))
                data = json.loads(r.read())
                if r.status != 200:
                    self.assertNotIn("samples", data)
                    self.assertNotIn("groups", data)
                return r.status, data
            finally:
                c.close()

        with ts.Server(("127.0.0.1", 0), ts.H) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                self.assertEqual(get(None)[0], 401)
                self.assertEqual(get("bob")[0], 403)
                self.assertEqual(get("alice", "?minutes=999")[0], 400)
                status, data = get("alice", "?minutes=15")
                self.assertEqual((status, data["minutes"]), (200, 15))
                self.assertIsNone(data["groups"]["all"]["p95Ms"])
                # A non-owner can contribute a consented batch, but never read the report.
                c = HTTPConnection(*server.server_address, timeout=5)
                try:
                    body = dict(account="bob", batch="unique-batch-12345",
                                events=[event(ms=250, method="sabr"), dict(kind="shorts", views=1)])
                    c.request("POST", "/api/p/yt/stats", json.dumps(body),
                              {**headers("bob"), "Content-Type": "application/json"})
                    r = c.getresponse()
                    self.assertEqual(r.status, 200, r.read())
                finally:
                    c.close()
                self.assertEqual(get("alice")[1]["groups"]["shorts"]["meanMs"], 250)
                ts._CFG["owner"] = "bob"
                self.assertEqual(get("alice")[0], 403)
                self.assertEqual(get("bob")[0], 200)
                with patch.object(ts, "ACCOUNTS", False):
                    self.assertEqual(get(None)[0], 403)
            finally:
                server.shutdown()

    def test_admin_identity_required(self):
        def access(password=""):
            return ts.performance_access(None, password, "127.0.0.1")
        with patch.multiple(ts, ACCOUNTS=False, _too_many=lambda *a: False):
            self.assertEqual(access("anything"), "owner")
            with patch.multiple(ts, PUBLIC_MODE=True, ADMIN_TOKEN="test-secret"):
                self.assertEqual(access("wrong"), "password")
                self.assertEqual(access("test-secret"), "ok")
            salt = "ab" * 16
            ts._CFG.update(admin_hash=ts._admin_hash("test", salt), admin_salt=salt)
            self.assertEqual(access(), "password")
            self.assertEqual(access("bad"), "wrong")
            self.assertEqual(access("test"), "ok")

    def test_consent_validation_and_retries(self):
        start = event(ms=100, method="sabr")
        for bad in [dict(start, video="private"), dict(start, ms=True), dict(start, ms=-1),
                    dict(start, method="url"), event("used", "live"), event("stall", ms=0),
                    dict(start, client=None), dict(start, client="phone-id"), dict(start, client=[])]:
            self.assertFalse(ts._stats_valid(bad))
        batch = dict(account="alice", batch="unique-batch-12345", events=[start])
        with patch.object(ts._req, "user", "alice", create=True):
            for enabled in (False, True):
                self.assertEqual(ts.account_stats_post(dict(account="alice", enabled=enabled))[0], 200)
                for _ in range(2):
                    self.assertEqual(ts.account_stats_post(batch)[0], 200)
                self.assertEqual(len(ts._perf_events), int(enabled))
            self.assertNotIn("alice", json.dumps(ts.performance_report(60)))

    def test_android_and_browser_shared_batch_isolation(self):
        events = [event(fmt="video", ms=100, method="direct"),
                  event(ms=300, method="sabr", client="web"),
                  event(fmt="video", ms=620, method="sabr", client="android"),
                  event(ms=220, method="hls", client="android"),
                  event("stall", ms=80, client="android", method="hls"), event("used", client="android"),
                  event("stall", "video", ms=60, client="android", method="sabr"),
                  event("stall", "video", ms=200),
                  event("discarded"), dict(kind="shorts", views=1, seconds=17)]
        batch = dict(account="alice", batch="unique-batch-12345", events=events)
        with patch.object(ts._req, "user", "alice", create=True):
            self.assertTrue(ts.account_stats_get({"control": "1"})[1]["androidPerformance"])
            for _ in range(2):
                self.assertEqual(ts.account_stats_post(batch)[0], 200)
            self.assertEqual(ts.account_stats_get({"control": "1"})[1]["todaySeconds"], 17)
            ts.account_stats_post(dict(account="alice", enabled=False))
            self.assertNotIn("androidPerformance", ts.account_stats_get({"control": "1"})[1])
            ts.account_stats_post(dict(batch, batch="new-ignored-batch-2"))
        report = ts.performance_report(60)
        web, app = (report["clients"][key] for key in ("web", "android"))
        self.assertEqual((web["video"]["meanMs"], app["video"]["meanMs"]), (100, 620))
        self.assertEqual((web["shorts"]["p95Ms"], app["shorts"]["p95Ms"]), (300, 220))
        self.assertEqual((web["shorts"]["stallMs"], app["shorts"]["stallMs"]), (0, 80))
        self.assertEqual((web["shorts"]["discarded"], app["shorts"]["used"]), (1, 1))
        self.assertEqual((web["video"]["methods"]["sabr"], app["video"]["methods"]["sabr"]), (0, 1))
        self.assertEqual(report["groups"]["all"]["starts"], 4)
        self.assertEqual(report["groups"]["all"]["p95Ms"], 620)
        sabr = report["sabrPlayback"]
        self.assertEqual(sabr["groups"]["all"]["starts"], 2)
        self.assertEqual(sabr["groups"]["all"]["stallMs"], 60)
        self.assertEqual(sabr["clients"]["web"]["video"]["stallMs"], 0)
        self.assertEqual(sabr["clients"]["android"]["video"]["stallMs"], 60)
        self.assertNotIn("alice", json.dumps(report))

    def test_startup_timings_validate_and_average_only_observed_web_phases(self):
        a = event("timings", method="sabr", timings={"metadata": 40, "manifest": 80, "segment": 100,
                                                     "playFrame": 20, "firstFrame": 310})
        b = event("timings", method="direct", timings={"metadata": 0, "firstFrame": 50})
        self.assertTrue(ts._stats_valid(a))
        for invalid in [dict(a, client="android"), dict(a, method="invalid"), dict(a, id="secret"),
                        *(dict(a, timings=v) for v in (None, {}, [], {"url": 10}, {"segment": -1},
                                                      {"metadata": True}, {"playFrame": 3600001}))]:
            self.assertFalse(ts._stats_valid(invalid))
        with patch.object(ts._req, "user", "alice", create=True):
            self.assertTrue(ts.account_stats_get({"control": "1"})[1]["startupTimings"])
            batch = dict(account="alice", batch="timings-test-12345", events=[a, b, event(ms=100, method="direct")])
            for _ in range(2):
                self.assertEqual(ts.account_stats_post(batch)[0], 200)
        report = ts.performance_report(15)
        row = report["clients"]["web"]["shorts"]
        self.assertEqual((row["starts"], row["meanMs"]), (1, 100))
        self.assertEqual(row["timings"]["metadata"], dict(samples=2, meanMs=20))
        self.assertEqual(row["timings"]["manifest"], dict(samples=1, meanMs=80))
        self.assertEqual(row["timings"]["firstFrame"], dict(samples=2, meanMs=180))
        self.assertEqual(report["sabrPlayback"]["groups"]["all"]["timings"]["metadata"]["meanMs"], 40)
        self.assertEqual(report["clients"]["android"]["all"]["timings"], {})

    def test_failed_starts_are_web_only_deduplicated_and_not_successes(self):
        timeout = event("timeout", ms=5020, method="sabr")
        failed = event("failed", ms=200, method="unknown")
        for bad in [dict(timeout, url="private"), dict(failed, client="android"),
                    dict(timeout, method="private"), dict(failed, ms=-1), event("timeout", ms=1)]:
            self.assertFalse(ts._stats_valid(bad))
        with patch.object(ts._req, "user", "alice", create=True):
            self.assertTrue(ts.account_stats_get({"control": "1"})[1]["startupFailures"])
            batch = dict(account="alice", batch="unique-batch-12345",
                         events=[timeout, failed, event(ms=42, method="direct")])
            for _ in range(2):
                self.assertEqual(ts.account_stats_post(batch)[0], 200)
        report = ts.performance_report(15)
        shorts = report["clients"]["web"]["shorts"]
        self.assertEqual((shorts["starts"], shorts["meanMs"], shorts["p95Ms"]), (1, 42, 42))
        self.assertEqual((shorts["failures"], shorts["timeouts"], shorts["stalls"]), (2, 1, 0))
        self.assertEqual(report["sabrPlayback"]["groups"]["all"]["failures"], 1)
        self.assertEqual(report["clients"]["android"]["all"]["failures"], 0)
        self.assertEqual(report["groups"]["video"]["failures"], 0)

    def test_startup_diagnostics_separate_origin_failures_from_cache_age(self):
        def sample(kind, **fields):
            return event(kind, "video", ms=312, method="direct", diagnostic=fields)

        failed = sample("failed", phase="segment", shaka=1001, http=403, cacheAge=4915)
        edge = sample("failed", phase="metadata", http=530, edge=1033)
        batch = [sample("start", cacheAge=0), sample("start", cacheAge=ts.VID_FRESH),
                 sample("start", cacheAge=ts.VID_FRESH + 1), sample("start", cacheAge="miss"),
                 failed, edge, event("failed", "video", ms=10, method="unknown")]
        for item in batch:
            self.assertTrue(ts._stats_valid(item))
        for invalid in [dict(failed, client="android"), dict(edge, diagnostic=None),
                        sample("start", phase="metadata"), sample("failed", phase="https://private"),
                        sample("failed", phase="play", http=403, edge=1033),
                        *(dict(failed, diagnostic={**failed["diagnostic"], k: v}) for k, v in
                          [("url", "secret"), ("http", True), ("http", 600), ("shaka", "1001"),
                           ("cacheAge", -1), ("cacheAge", ts.VID_STALE), ("phase", [])])]:
            self.assertFalse(ts._stats_valid(invalid))
        with patch.object(ts._req, "user", "alice", create=True):
            self.assertTrue(ts.account_stats_get({"control": "1"})[1]["startupDiagnostics"])
            for _ in range(2):
                self.assertEqual(ts.account_stats_post(dict(account="alice", batch="startup-diag-12345", events=batch))[0], 200)
        report = ts.performance_report(15)
        web = report["clients"]["web"]["video"]
        self.assertEqual(web["failures"], 3)
        self.assertEqual(web["dashCache"], dict(miss=dict(starts=1, failures=0), fresh=dict(starts=2, failures=0),
                                                aging=dict(starts=1, failures=1)))
        self.assertEqual([d["http"] for d in web["recentFailures"]], [530, 403])
        self.assertNotIn("cacheAge", web["recentFailures"][0])
        self.assertNotIn("recentFailures", report["sabrPlayback"]["groups"]["all"])
        self.assertNotIn("recentFailures", report["clients"]["android"]["all"])
        self.assertNotIn("recentFailures", ts._perf_summary(ts._perf_events))
        ts.perf_record([edge] * 12)
        self.assertEqual(len(ts.performance_report(60)["groups"]["all"]["recentFailures"]), 10)

    def test_percentiles_formats_expiry_and_limits(self):
        with patch.object(ts.time, "monotonic", return_value=5000) as clock:
            ts.perf_record([event(ms=i * 250, method="direct") for i in range(1, 21)])
            ts.perf_record([event("stall", "live", ms=330), event("used"), event("discarded")])
            groups = ts.performance_report(15)["groups"]
            g = groups["shorts"]
            self.assertEqual((g["meanMs"], g["p95Ms"], g["bins"]), (2625, 4750, [1, 2, 4, 8, 5]))
            self.assertEqual((g["used"], g["discarded"], g["methods"]["direct"]), (1, 1, 20))
            self.assertEqual((g["stalls"], groups["all"]["stallMs"]), (0, 330))
            clock.return_value += 900
            self.assertEqual(ts.performance_report(15)["groups"]["all"]["starts"], 0)
            self.assertEqual(ts.performance_report(60)["groups"]["all"]["starts"], 20)
            clock.return_value += 2700
            self.assertEqual(ts.performance_report(60)["groups"]["all"]["starts"], 0)
            self.assertFalse(ts._perf_events)
            ts.perf_record([event("used")] * (ts._PERF_CAP + 1))
            self.assertTrue(ts.performance_report(60)["capped"])
            self.assertEqual(len(ts._perf_events), ts._PERF_CAP)

    def test_capture_is_local_opt_in_disjoint_and_time_limited(self):
        folder = Path(ts.STATE) / "performance-24h"
        ts._perf_capture(50, 1000)
        self.assertFalse(folder.exists())
        folder.mkdir()
        (folder / "start").write_text("1000")
        with patch.object(ts, "_perf_since", 50):
            ts._perf_capture(52, 1002)
            ts._perf_samples.append((60, dict(cpu=55, tx=130)))
            ts._perf_events.extend([(51, "shorts", "start", 620, "sabr", "android", None),
                                    (52, "shorts", "timeout", 5000, "direct", "web", {"phase": "play"}),
                                    (350, "video", "start", 500, "direct", "web", {"cacheAge": 4915})])
            ts._perf_capture(352, 1302)
            ts._perf_capture(353, 1303)
            ts._perf_capture(650, 1600)
            ts._perf_capture(86455, 87405)
            ts._perf_capture(87300, 88250)
        self.assertEqual(len(list(folder.glob("*.json"))), 4)
        first = json.loads((folder / "1300.json").read_text())
        self.assertNotIn("recentFailures", json.dumps(first))
        self.assertEqual(first["resources"]["cpu"]["mean"], 55)
        self.assertEqual(first["groups"]["shorts"]["starts"], 1)
        self.assertEqual(first["clients"]["android"]["shorts"]["starts"], 1)
        self.assertEqual(first["clients"]["web"]["shorts"]["starts"], 0)
        self.assertEqual(first["clients"]["web"]["shorts"]["timeouts"], 1)
        self.assertEqual(first["groups"]["shorts"]["failures"], 1)
        self.assertEqual(first["sabrPlayback"]["clients"]["android"]["shorts"]["starts"], 1)
        self.assertEqual(first["groups"]["video"]["starts"], 0)
        second = json.loads((folder / "1600.json").read_text())
        self.assertEqual(second["clients"]["web"]["video"]["dashCache"]["aging"]["starts"], 1)
        self.assertEqual(second["groups"]["video"]["starts"], 1)
        self.assertTrue((folder / "87400.json").is_file())

    def test_resources(self):
        mem = "MemTotal: 100 kB\nMemAvailable: 45 kB"
        prev = dict(at=10, total=100, idle=30, rx=10, tx=20)
        net = "lo: 600 0 0 0 0 0 0 0 900\neth0: 160 0 0 0 0 0 0 0 120"
        with patch.object(ts.time, "monotonic", return_value=15), patch.object(
                ts, "_perf_read", side_effect=["cpu 90 0 20 85 5 0 0 0", mem, net]):
            _, s = ts._perf_sample(prev)
        self.assertEqual((s["cpu"], s["ram"], s["rx"], s["tx"]), (40, 55 * 1024, 30, 20))
        self.assertGreater(s["disk"], 0)
        with patch.object(ts, "_perf_read", side_effect=OSError):
            _, s = ts._perf_sample()
            for k in ("cpu", "ram", "rx", "tx"):
                self.assertIsNone(s[k])
