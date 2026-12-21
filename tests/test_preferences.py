import os
import tempfile
import unittest
from unittest.mock import patch

from test_server import ts


class SharedPreferences(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        config = patch.multiple(ts, STATE=state.name, ACCOUNTS=True, PUBLIC_MODE=False)
        config.start()
        self.addCleanup(config.stop)
        user = patch.object(ts._req, "user", "alice", create=True)
        user.start()
        self.addCleanup(user.stop)

    def exchange(self, **params):
        status, response = ts.sync_preferences({"account": ts._req.user, **params})
        self.assertEqual(status, 200)
        return response["values"]

    def test_channel_bells(self):
        self.exchange(seed={"bellRules": {"A": "none"}})
        self.exchange(seed={"bellRules": {"A": "all", "B": "none"}})
        self.exchange(changes={"bellRules": {"B": "auto:poker|live"}})
        self.assertEqual(self.exchange()["bellRules"], {"A": "none", "B": "auto:poker|live"})
        for value in ["invalid", "auto:abc", "auto:" + "x" * 121 + "|", 5]:
            self.assertEqual(ts.sync_preferences({"account": "alice", "changes": {"bellRules": {"A": value}}})[0], 400)
        with patch.object(ts._req, "user", "bob"):
            self.assertNotIn("bellRules", self.exchange())

    def test_home_and_subscription_layout(self):
        layout = {"homeOff": True, "subsHideAll": True}
        self.assertEqual(self.exchange(changes=layout), layout)
        self.assertEqual(self.exchange(changes={"homeOff": False}), {**layout, "homeOff": False})

    def test_seed_does_not_replace_existing_settings(self):
        self.exchange(seed={"autoplay": False, "quality": "720"})
        self.exchange(seed={"autoplay": True, "dearrow": True})
        self.exchange(changes={"dearrow": False})
        self.assertEqual(self.exchange(changes={"quality": "1080"}), {
            "autoplay": False, "dearrow": False, "hideThumbs": True, "quality": "1080"})
        ts._req.user = "bob"
        self.assertEqual(self.exchange(), {})
        self.assertEqual(ts.sync_preferences({"account": "alice"})[0], 403)

    def test_manual_sponsor_categories_sync_and_retired_fields_are_ignored(self):
        values = self.exchange(seed={"homeMusic": False, "hideMusic": True},
                               changes={"sponsorIgnore": ["intro", "poi_highlight"], "sponsorCats": ["sponsor"]})
        self.assertEqual(values, {"sponsorIgnore": ["intro", "poi_highlight"], "sponsorCats": ["sponsor"]})

    def test_common_controls_can_migrate_without_changing_a_saved_value(self):
        self.exchange(seed={"homeTrending": False})
        values = self.exchange(seed={"homeTrending": True, "homeStart": "recent", "homeFocused": True},
                               changes={"breakMinutes": 45, "dailyMinutes": 90, "hideComments": True})
        self.assertEqual(values, {"homeTrending": False, "homeStart": "recent", "homeFocused": True,
                                  "breakMinutes": 45, "dailyMinutes": 90, "hideComments": True})

    def test_dearrow_locks_originals_in_legacy_writes(self):
        self.assertTrue(self.exchange(seed={"dearrow": True, "hideThumbs": False})["hideThumbs"])
        self.assertEqual(self.exchange(changes={"hideThumbs": False}), {"dearrow": False, "hideThumbs": False})
        self.assertEqual(self.exchange(changes={"hideThumbs": True}), {"dearrow": False, "hideThumbs": True})
        self.assertTrue(self.exchange(changes={"dearrow": True})["hideThumbs"])
        self.assertTrue(self.exchange(changes={"dearrow": False})["hideThumbs"])
        self.assertFalse(self.exchange(changes={"hideThumbs": False})["hideThumbs"])

    def test_glass_theme_and_legacy_preferences(self):
        self.assertEqual(self.exchange(seed={"theme": "spatial", "ambient": False}), {"theme": "spatial"})
        self.assertEqual(self.exchange(changes={"theme": "system", "dislikes": True}),
                         {"theme": "spatial", "dislikes": True})
        self.assertEqual(self.exchange(changes={"theme": "light"})["theme"], "light")

    def test_private_accounts_only(self):
        for ts.ACCOUNTS, ts.PUBLIC_MODE, ts._req.user in (
                (True, True, "alice"), (False, False, None), (True, False, None)):
            self.assertEqual(ts.sync_preferences({"account": ts._req.user})[0], 403)
        self.assertEqual(os.listdir(ts.STATE), [])

    def test_reject_invalid_settings_atomically(self):
        for key, value in [("serverToken", "secret"), ("daDataServer", "https://example.com"),
                           ("daPrivateVotes", True), ("daLines", 10), ("daSaturation", True),
                           ("capSize", -5), ("daThresholds", {"funny": 101}), ("speed", float("nan")),
                           ("watchedHome", True), ("showWatchedRelated", True), ("homeStart", "watched"),
                           ("smart", False), ("speedPerChannel", True), ("hideLogo", True), ("watchedLists", "hide"), ("dailyMinutes", 1441),
                           ("fx", {"eq": True}), ("autoplay", 1), ("sponsorCats", ["x"])]:
            with self.subTest(key=key):
                self.assertEqual(ts.sync_preferences({
                    "account": "alice", "changes": {"homeTrending": False, key: value}})[0], 400)
                self.assertEqual(self.exchange(), {})
