import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
import time
from unittest.mock import patch


class FormatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, HT_STATE=tmp.name, HT_YT_PROXY="", HT_WARP_ROTATE="0")
        env.start()
        self.addCleanup(env.stop)
        path = Path(__file__).resolve().parents[1] / "server/tubehaus_server.py"
        spec = importlib.util.spec_from_file_location("test_split_srv", path)
        self.s = s = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s)
        self.addCleanup(s.HOME_POOL.shutdown)
        self.addCleanup(s._PERSONAL_FETCH.shutdown)
        s.ACCOUNTS, s.PUBLIC_MODE, s.GUESTS = True, False, False
        s._req.user = "example"
        self.cid = "UC" + "k" * 22
        self.alt = "UC" + "b" * 22
        self.lib = {"blocked": {}, "dislikes": [], "pos": {}}
        s.rec_set({"home": True, "learn": True})
        self.seed = {"long": {"ch": {self.cid: 2.5}, "kw": {"pasta": 0.8}}, "short": {"ch": {}, "kw": {}}}
        prepared = s._rec_initial(s._sh_load(), self.seed)
        s.jsave(s._shorts_file(), prepared)

    def profile(self, kind):
        return self.s._format_for(self.s._sh_load(), kind)

    def signal(self, kind, seconds, ident="1"):
        return self.s.rec_signal(
            dict(
                kind=kind,
                id=ident * 11,
                ev=kind + ident,
                watched=seconds,
                authorId=self.cid,
                len=30 if kind == "short" else 600,
                title="Una ricetta",
                keywords=["pasta"],
            )
        )

    def test_opt_in_and_opt_out(self):
        s = self.s
        s.rec_set({"separateProfiles": False})
        self.assertNotIn("personal", s.rec_get()[1])
        self.assertEqual(s.rec_set({"separateProfiles": 1})[0], 400)
        self.assertEqual(s.rec_set({"separateProfiles": False, "useHistory": True})[0], 400)
        s.rec_set({"home": False})
        self.assertEqual(s.rec_set({"separateProfiles": True})[0], 409)
        s.rec_set({"home": True})
        with patch.object(s, "_yt_load", side_effect=AssertionError("unexpected history read")):
            code, initial = s.rec_set({"separateProfiles": True})
        self.assertEqual(code, 200)
        self.assertIn("personal", initial)
        self.assertFalse(initial["personal"]["settings"]["ignore"])
        self.assertFalse(s._sh_load()[s.FORMAT_KEY]["history"])
        self.signal("long", 588)
        before = s._sh_load()
        self.assertGreater(before["ch"][self.cid], 0)
        code, final = s.rec_set({"separateProfiles": False})
        self.assertEqual(code, 200)
        self.assertNotIn("personal", final)
        self.assertNotIn("homeMix", final)
        self.assertEqual(s._sh_load()["ch"], before["ch"])
        self.assertNotIn(s.FORMAT_KEY, s._sh_load())
        self.assertNotIn(s.PERSONAL_SCOPE, s._sh_load())

    def test_optional_history_seed_is_idempotent(self):
        s = self.s
        s.rec_set({"separateProfiles": False})
        library = s._yt_load()
        library["hist"] = [
            dict(id=str(n) * 11, authorId=self.cid if n < 4 else self.alt, title="Pasta cooking")
            for n in (1, 2, 3, 4, 4)
        ]
        s.jsave(s._ytlib_file(), library)
        self.assertEqual(s.rec_set({"separateProfiles": True, "useHistory": True})[0], 200)
        before = s._sh_load()[s.FORMAT_KEY]
        self.assertIn(self.cid, before["history"]["long"]["ch"])
        self.assertNotIn(self.alt, before["history"]["long"]["ch"])
        self.assertIn("pasta", before["history"]["long"]["kw"])
        self.assertNotIn("pasta", self.profile("long")["query_kw"])
        s.rec_set({"separateProfiles": True})
        self.assertEqual(s._sh_load()[s.FORMAT_KEY], before)

    def test_recover_incomplete_profile_and_expose_opt_in_only(self):
        s = self.s
        self.assertTrue(s.ytlib_get()["rec"]["separateProfiles"])
        self.assertNotIn("personal", s.ytlib_get()["rec"])
        d = s._sh_load()
        del d[s.FORMAT_KEY]["long"]
        s.jsave(s._shorts_file(), d)
        self.assertNotIn("separateProfiles", s.ytlib_get()["rec"])
        self.assertNotIn("personal", s.rec_get()[1])
        self.assertEqual(self.signal("long", 560)[1]["applied"], 1)

    def test_installed_profile_fallbacks_survive_upgrade(self):
        s = self.s
        d = s._sh_load()
        d[s.FORMAT_KEY].pop("explicitSettings", None)
        d["personal_v4"] = {"short": {"cooking": 3}, "long": {"pasta": 2}}
        s.jsave(s._shorts_file(), d)
        cfg = s.rec_get()[1]["personal"]["settings"]
        self.assertEqual((cfg["long"], cfg["short"], cfg["ignore"]), (80, 80, True))
        at = d[s.FORMAT_KEY]["at"]
        self.assertEqual(s._format_for(s._sh_load(), "long", now=at)["kw"]["pasta"], 2.8)
        d["personal_v4"]["settings"] = dict(cfg, long=10, ignore=False)
        s.jsave(s._shorts_file(), d)
        self.assertEqual(s.rec_get()[1]["personal"]["settings"], d["personal_v4"]["settings"])

    def test_skip_isolated_and_deduplicated(self):
        self.assertEqual(self.signal("short", 1)[1]["applied"], 1)
        self.assertEqual(self.signal("short", 1)[1]["dup"], 1)
        self.assertEqual(self.profile("short")["ch"][self.cid], -1)
        self.assertGreater(self.profile("long")["ch"][self.cid], 2.49)
        self.assertEqual(len(self.profile("short")["seen"]), 1)
        self.assertNotIn("pasta", self.profile("long")["query_kw"])

    def test_inverse_skip_and_positive_signals_remain_separate(self):
        self.signal("long", 4)
        self.assertLess(self.profile("long")["ch"][self.cid], 0)
        self.assertNotIn(self.cid, self.profile("short")["ch"])
        for i in range(2, 8):
            self.signal("short", 30, str(i))
        self.assertLess(self.profile("long")["ch"][self.cid], 0)
        s = self.s
        s.rec_reset()
        for i in range(3, 9):
            self.signal("long", 590, str(i))
        self.assertNotIn(self.cid, self.profile("short")["ch"])
        self.assertNotIn("pasta", self.profile("short")["kw"])

    def test_switch_reset_decay_and_other_accounts(self):
        s = self.s
        self.signal("long", 595)
        d = s._sh_load()
        s._sh_decay(d, d["decayed"] + 86400)
        self.assertAlmostEqual(d[s.FORMAT_KEY]["long"]["ch"][self.cid], 0.97)
        s.rec_set({"learn": False})
        before = Path(s._shorts_file()).read_bytes()
        self.assertTrue(self.signal("short", 30)[1]["off"])
        self.assertEqual(before, Path(s._shorts_file()).read_bytes())
        s.rec_set({"learn": True, "home": False})
        self.assertEqual(self.signal("long", 595, "9")[1]["skipped"], 1)
        self.assertEqual(s.home_next({})[0], 409)
        s.rec_reset()
        for k in ("short", "long"):
            self.assertFalse(self.profile(k)["ch"])
            self.assertFalse(self.profile(k)["kw"])
        self.assertFalse(self.profile("short")["seen"])
        s._req.user = "other"
        orig = s._sh_load()
        self.assertIs(s._format_for(orig, "long"), orig)
        self.assertNotIn(s.FORMAT_KEY, orig)

    def test_seed_and_no_leakage(self):
        rows = [(str(i).zfill(11), self.cid, "#Shorts #cucina") for i in range(6)]
        rows += [(str(i).zfill(11), self.alt, "Pasta fatta in casa") for i in range(6, 16)]
        rows.append(("a" * 11, "UC" + "x" * 22, "Just a single view"))
        history, counts = self.s._rec_prior(rows, self.lib)
        self.assertEqual(counts, {"long": 11, "short": 6})
        self.assertIn(self.cid, history["short"]["ch"])
        self.assertEqual(set(history["long"]["ch"]), {self.alt})
        self.assertNotIn(self.alt, history["short"]["ch"])
        self.lib["blocked"][self.cid] = "blocked"
        self.assertFalse(self.s._rec_prior(rows, self.lib)[0]["short"]["ch"])
        self.assertGreater(
            self.s._rec_prior(rows, self.lib)[0]["long"]["ch"][self.alt],
            self.s._rec_prior(rows, self.lib, mix={self.alt: 0.0})[0]["long"]["ch"][self.alt],
        )

    def test_legacy_record_and_ranking(self):
        s = self.s
        self.signal("long", 585)
        self.assertEqual(self.profile("long")["ch"][self.cid] > 3, True)
        self.assertNotIn(self.cid, self.profile("short")["ch"])
        state = s._sh_load()
        self.assertEqual(state["ch"][self.cid], 1.0)
        ts = state[s.FORMAT_KEY]["at"]
        self.assertAlmostEqual(s._format_for(state, "long", ts + 60 * 86400)["ch"][self.cid], 2.25)
        s.yt_feed["updated"] = time.time()
        s._home_chan = lambda *_: []
        s._home_search = lambda *_: []
        s._home_trend = lambda *_: []
        self.assertEqual(s.home_next({"trend": "0", "rel": "0"})[0], 200)

    def test_cold_channel_nonblocking(self):
        s = self.s
        from threading import Event

        go = Event()
        s._sh_channel = lambda *_: (go.wait(timeout=2), [1])[1]
        try:
            self.assertEqual(s._format_cached_channel(self.cid), [])
            self.assertEqual(s._format_cached_channel(self.cid), [])
            self.assertEqual(len(s.home_busy), 1)
        finally:
            go.set()
        s.HOME_POOL.shutdown()
        self.assertEqual(s._format_cached_channel(self.cid), [1])
