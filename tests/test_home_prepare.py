import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_server import ts


class Prepare(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for ctx in (patch.multiple(ts, STATE=tmp.name, ACCOUNTS=True, PUBLIC_MODE=False),
                    patch.object(ts._req, "user", "alice", create=True)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.pilot = (tmp.name, {"prefetch": 1})
        self.profile = {"_taxonomy": {"excluded": set(), "kind": "long", "preview": True}}
        self.video = {"id": "abcdefghijk", "len": 400, "authorId": "c", "title": "test"}

    def test_idle_without_consent(self):
        with patch.object(ts, "home_candidates") as fetch:
            ts._prepare_account(123, {})
            fetch.assert_not_called()

    def test_only_accepted_video_seconds_trigger_preparation(self):
        (self.root / ".btv-v7-pilot" / "alice").mkdir(parents=True)
        with patch.dict(ts._prepare_activity, {}, clear=True):
            def send(kind, seconds, i):
                body = dict(account="alice", batch="batch-%016d" % i,
                            events=[dict(kind=kind, seconds=seconds)])
                self.assertEqual(ts.account_stats_post(body)[0], 200)
            send("shorts", 10, 1)
            send("video", 10, 1)
            self.assertFalse(ts._prepare_activity)
            send("video", 10, 2)
            now = ts._prepare_activity["alice"]
            state = dict(next=now+1200)
            self.assertEqual(ts._prepare_due(state, "alice", now), "playing")
            self.assertIsNone(ts._prepare_due(state, "other", now))
            self.assertIsNone(ts._prepare_due(state, "alice", now+95))
            state.update(again=now+300)
            self.assertIsNone(ts._prepare_due(state, "alice", now+20))

    def test_sources_and_exclusions(self):
        def video(i, **fields):
            return dict(self.video, id=str(i).zfill(11), **fields)
        lib = dict(hist=[video(1)], blocked=["bad"])
        pools = [[video(1), video(2), video(3, short=True), video(4, live=True)],
                 [video(5), video(6, authorId="bad"), video(7, len=180), video(2)]]
        ids = ts._prepare_candidates(self.profile, lib, ts._home_view(lib), pools)
        self.assertEqual(ids, [video(5)["id"], video(2)["id"]])
        ts._prepare_emit(self.pilot, "background", ids)
        self.assertEqual(len(list(self.root.glob("job-*.json"))), 1)
        self.assertFalse((self.root / "home.json").exists())

    def test_prepare_does_not_rank_or_learn(self):
        state = dict(learn=True, home=True)
        state.update({ts.FORMAT_KEY: {}, ts.TAX_KEY: {}})
        ts.jsave(ts._shorts_file(), state)
        schedule = {}
        with patch.object(ts, "_format_for", return_value=self.profile), \
             patch.object(ts, "_pilot_home", return_value=self.pilot), \
             patch.object(ts, "home_candidates", return_value=[[self.video]]), \
             patch.object(ts, "home_rank") as rank:
            ts._prepare_account(100, schedule)
            rank.assert_not_called()
        self.assertEqual(schedule["next"], 1300)
        self.assertEqual(ts.jload(ts._shorts_file(), {}), state)
        self.assertFalse((self.root / "home.json").exists())

    def test_new_subscription_without_second_network_request(self):
        state = dict(learn=True, home=True)
        state.update({ts.FORMAT_KEY: {}, ts.TAX_KEY: {}})
        ts.jsave(ts._shorts_file(), state)
        ts.jsave(ts._ytlib_file(), {"subs": {"c": {}, "blocked": {}}, "blocked": {"blocked": {}}})
        schedule = dict(channels={"c"}, next=1000)
        fresh = dict(self.video, published=95)
        items = {"c": [fresh, dict(fresh, id="bbbbbbbbbbb", short=True),
                       dict(fresh, id="ccccccccccc", upcoming=True)],
                 "blocked": [dict(fresh, id="ddddddddddd", authorId="blocked")]}
        with patch.dict(ts.yt_feed, items=items), patch.object(ts, "_format_for", return_value=self.profile), \
             patch.object(ts, "_pilot_home", return_value=self.pilot), patch.object(ts, "home_candidates") as fetch:
            self.assertEqual(ts._prepare_due(schedule, "alice", 100), "upload")
            ts._prepare_account(100, schedule, "upload")
            self.assertIsNone(ts._prepare_due(schedule, "alice", 105))
            fetch.assert_not_called()
        job = ts.jload(str(next(self.root.glob("job-*.json"))), {})
        self.assertEqual(job["lane"], "upload")
        self.assertEqual(job["ids"], [fresh["id"]])
