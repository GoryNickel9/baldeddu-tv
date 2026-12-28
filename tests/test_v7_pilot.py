"""Verify the opt-in Home classifier without network access or real accounts."""
import tempfile
import unittest
from unittest.mock import patch

from test_server import ts


class Pilot(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        config = patch.multiple(ts, STATE=state.name, ACCOUNTS=True, PUBLIC_MODE=False)
        config.start()
        self.addCleanup(config.stop)
        user = patch.object(ts._req, "user", "alice", create=True)
        user.start()
        self.addCleanup(user.stop)
        self.path = state.name + "/.btv-v7-pilot/alice/"
        self.video = dict(id="aaaaaaaaaaa", len=600)
        self.model = dict(kind="long", preview=True, parents={"1": "c:AI"},
                          labels={"1": "Models", "c:AI": "AI"}, manual={},
                          excluded=set(), values={"1": 4})
        self.profile = {"_taxonomy": self.model}
        self.snapshot = dict(owner="alice", percent=100, at=100,
                             scores={self.video["id"]: ["1", "Models", "c:AI"]})
        ts.jsave(self.path + "current.json", self.snapshot)
        ts.jsave(ts._ytlib_file(), dict(hist=[self.video]))

    def test_only_live_owner_with_history(self):
        self.assertIsNotNone(ts._pilot_home(self.profile, 101))
        self.assertIsNone(ts._pilot_home(self.profile, 221))
        with patch.object(ts._req, "user", "other"):
            self.assertIsNone(ts._pilot_home(self.profile, 101))
        with patch.dict(self.model, kind="short"):
            self.assertIsNone(ts._pilot_home(self.profile, 101))
        with patch.dict(self.model, preview=False):
            self.assertIsNone(ts._pilot_home(self.profile, 101))
        ts.jsave(ts._ytlib_file(), dict(hist=[]))
        self.assertIsNone(ts._pilot_home(self.profile, 101))

    def test_missing_stopped_or_invalid_snapshot(self):
        for value in ({}, dict(self.snapshot, owner="other"), dict(self.snapshot, percent=0),
                      dict(self.snapshot, scores=None)):
            ts.jsave(self.path + "current.json", value)
            self.assertIsNone(ts._pilot_home(self.profile, 101))

    def test_compatibility_and_fallback(self):
        pilot = ts._pilot_home(self.profile, 101)
        self.assertEqual(ts._pilot_interest(pilot, self.model, self.video)[0], 3)
        for changes in (dict(short=True), dict(live=True), dict(id="bbbbbbbbbbb")):
            self.assertIsNone(ts._pilot_interest(pilot, self.model, dict(self.video, **changes)))
        for edits in (dict(manual={"1": None}), dict(excluded={"1"}), dict(parents={})):
            self.assertIsNone(ts._pilot_interest(pilot, dict(self.model, **edits), self.video))
        ranked = [(1, self.video), (2, dict(self.video, id="bbbbbbbbbbb", short=True))]
        ts._pilot_queue(pilot, ranked, set())
        self.assertEqual(ts.jload(self.path + "home.json", {})["ids"], [self.video["id"]])
