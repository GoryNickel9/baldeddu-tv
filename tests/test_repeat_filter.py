"""Cross-device Home cooldowns with synthetic time and isolated account storage."""
import hashlib
import unittest
from unittest.mock import patch

import test_personal as personal

DAY = 86400


class RepeatFilter(unittest.TestCase):
    profile = personal.PersonalTests.profile
    action = personal.PersonalTests.action
    settings = personal.PersonalTests.settings
    item = personal.PersonalTests.item

    def setUp(self):
        personal.PersonalTests.setUp(self)
        self.settings(ignore=True)
        self.now = 1800000000
        self.seq = 0
        self.v = self.item(title="ABC")
        self.clock = patch.object(self.s.time, "time", side_effect=lambda: self.now)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def send(self, event, android=False):
        self.seq += 1
        status, _ = self.s.account_stats_post({
            "account": "example", "batch": f"batch{self.seq:016d}", "events": [event],
            "device": ("b" if android else "a") * 32, "deviceName": "Test"})
        self.assertEqual(status, 200)

    def show(self, surface="all", android=False, **changes):
        token = f"{self.seq + 1:032x}"
        event = dict(kind="home", shown=1, impression=token, platform="android" if android else "web",
                     algorithm="v1", position=1, format="shorts" if surface == "shorts" else "video",
                     item=hashlib.sha256(("example:" + self.v["id"]).encode()).hexdigest(),
                     surface=surface, source="interests")
        self.send(dict(event, **changes), android)
        return token

    def scored(self, kind="long", base=10):
        d = self.profile(kind)
        self.s._miss_load(d, [self.v])
        return self.s._personal_score(d, self.v, base, self.now)[0]

    def test_device_dedup_penalty_pause_open_and_format_isolation(self):
        self.show()
        self.now += 1199
        self.show("new", android=True)
        self.assertEqual(self.scored(), 10)
        self.now += 1
        self.show(android=True)
        self.assertEqual(self.scored(), 7)
        self.assertEqual(self.scored(base=-10), -13)
        self.assertEqual(self.scored("short"), 10)
        self.now += 1200
        token = self.show()
        self.assertIsNone(self.scored())
        self.send(dict(kind="home", opened=1, impression=token))
        self.assertEqual(self.scored(), 10)
        for _ in range(3):
            self.show("shorts")
            self.now += 1200
        self.assertIsNone(self.scored("short"))
        self.assertEqual(self.scored(), 10)

    def test_rolling_thresholds_do_not_shorten_when_old_events_expire(self):
        # Three in a day, two after the pause, then three after the second pause.
        start = self.now
        for offset in (0, 1200, 2400, DAY + 2400, DAY + 3600, 4*DAY + 3600, 7*DAY + 3600, 8*DAY + 3600):
            self.now = start + offset
            self.assertIsNotNone(self.scored())
            self.show()
            pause = {2400: DAY, DAY+3600: 3*DAY, 8*DAY+3600: 14*DAY}.get(offset)
            if pause:
                self.assertIsNone(self.scored())
                self.now += pause - 1
                self.assertIsNone(self.scored())
                self.now += 1
                self.assertIsNotNone(self.scored())
        self.assertEqual(self.scored(), 10)

    def test_home_and_shorts_rank_omit_only_the_paused_item(self):
        for _ in range(3):
            self.show()
            self.show("shorts")
            self.now += 1200
        other = self.item(2, authorId=self.v["authorId"])
        watched = self.item(3)
        items = [self.v, other, watched]
        skip = {watched["id"]}
        long = self.profile("long")
        self.s._miss_load(long, items)
        lib = dict(skip=skip, subs=set(), blocked=set(), started=set())
        for mix in (None, self.s.HOME_MIX_DEFAULT):
            ranked = self.s.home_rank(long, dict(lib, mix=mix), [items], 20, now=self.now)
            self.assertEqual([v["id"] for v in ranked], [other["id"]])
        short = self.profile("short")
        self.s._miss_load(short, items)
        ranked = self.s.shorts_rank(short, items, 20, skip=skip, now=self.now)
        self.assertEqual([v["id"] for v in ranked], [other["id"]])

    def test_empty_server_result_does_not_trigger_local_home(self):
        for _ in range(3):
            self.show()
            self.now += 1200
        s = self.s
        s.rec_set({"mixEnabled": False})
        with (
            patch.object(s, "home_candidates", return_value=[[self.v]]),
            patch.object(s, "_yt_load", return_value=self.lib),
            patch.object(s, "ytlib_query", return_value={"items": []}),
        ):
            status, body = s.home_next({})
            self.assertEqual(status, 200)
            self.assertEqual(body["items"], [])
            self.assertTrue(body["mixActive"])
            self.now += DAY
            self.assertEqual([x["id"] for x in s.home_next({})[1]["items"]], [self.v["id"]])

    def test_pause_stats_clears_and_does_not_resume_old_penalty(self):
        for _ in range(2):
            self.show()
            self.now += 1200
        self.assertEqual(self.scored(), 7)
        for enabled in (False, True):
            self.assertEqual(self.s.account_stats_post({"account": "example", "enabled": enabled})[0], 200)
        self.assertEqual(self.scored(), 10)

    def test_distant_appearances_do_not_trigger_burst_rules(self):
        for _ in range(8):
            self.show()
            self.assertIsNotNone(self.scored())
            self.now += 2 * DAY
        self.now += 14 * DAY
        self.assertEqual(self.scored(), 10)

    def test_protected_surfaces_and_clear(self):
        for surface in ("group", "recent", "discover"):
            self.show(surface)
        self.show(source="continue")
        self.now += 1200
        self.show(format="live")
        self.now += 1200
        self.show()
        self.assertEqual(self.scored(), 10)
        self.now += 1200
        self.show()
        self.assertEqual(self.scored(), 7)
        self.action("clear")
        self.assertEqual(self.scored(), 10)

    def test_opt_out_and_account_boundary(self):
        self.settings(ignore=False)
        for _ in range(3):
            self.show()
            self.now += 1200
        self.settings(ignore=True)
        self.assertEqual(self.scored(), 10)
        for _ in range(3):
            self.show()
            self.now += 1200
        self.assertIsNone(self.scored())
        with patch.object(self.s._req, "user", "other"):
            self.assertEqual(self.scored(), 10)
        self.settings(ignore=False)
        self.settings(ignore=True)
        self.assertEqual(self.scored(), 10)
