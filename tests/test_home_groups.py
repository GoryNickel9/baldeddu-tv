"""Private groups are scoped to the signed-in account before limiting its Home feed."""
import time
import unittest
from unittest.mock import patch

from test_server import ts


class HomeGroups(unittest.TestCase):
    def setUp(self):
        self.popular = "UC" + "a" * 22
        self.quiet = "UC" + "b" * 22
        self.gone = "UC" + "c" * 22
        self.name = "Caffè & film + serie"
        self.lib = {
            "subs": {self.popular: {}, self.quiet: {}},
            "groups": [{"name": self.name, "channels": [self.quiet, self.gone]},
                       {"name": "Empty", "channels": []}],
        }

        def video(cid, i):
            return dict(id=str(i).zfill(11), authorId=cid, published=i)

        items = {self.popular: [video(self.popular, i) for i in range(10, 420)],
                 self.quiet: [video(self.quiet, 1), video(self.quiet, 3)],
                 self.gone: [video(self.gone, 5)]}
        live = {}
        for cid, i in [(self.popular, 8), (self.quiet, 7), (self.gone, 9)]:
            v = dict(video(cid, i), live=True)
            live[cid] = {"live": [v], "seen": {v["id"]: i}}

        patcher = patch.multiple(ts, _yt_load=lambda: self.lib, feed_live=live,
                                 yt_feed=dict(items=items, updated=time.time(), running=False))
        patcher.start()
        self.addCleanup(patcher.stop)

    def feed(self, **qs):
        return ts.ytlib_query("/api/p/yt/feed", qs)["items"]

    def test_group_before_limit_preserves_order_and_filters_streams(self):
        unfiltered = self.feed()
        self.assertEqual(len(unfiltered), 400)
        self.assertNotIn(3, [v["published"] for v in unfiltered])
        selected = self.feed(g=self.name)
        self.assertEqual([v["published"] for v in selected], [7, 3, 1])
        self.assertTrue(all(v["authorId"] == self.quiet for v in selected))
        self.assertTrue(selected[0]["live"])
        self.assertEqual(self.feed(), unfiltered)

    def test_ungrouped_is_filtered_before_the_feed_limit(self):
        self.lib["groups"][0]["channels"] = [self.popular]
        self.assertEqual([v["published"] for v in self.feed(g="\0")], [7, 3, 1])
        self.lib["groups"][0]["channels"].append(self.quiet)
        self.assertEqual(self.feed(g="\0"), [])
        self.assertEqual(ts._yt_groups([{"name": "\0", "channels": []}]), [])

    def test_missing_empty_and_unsubscribed_do_not_show_other_channels(self):
        for name in ("", "Removed", "Empty"):
            self.assertEqual(self.feed(g=name), [])
        self.lib["subs"].pop(self.quiet)
        self.assertEqual(self.feed(g=self.name), [])
        self.assertTrue(self.feed())

    def test_deleted_or_renamed_group_is_not_cached(self):
        self.assertTrue(self.feed(g=self.name))
        self.lib["groups"] = []
        self.assertEqual(self.feed(g=self.name), [])


if __name__ == "__main__":
    unittest.main()
