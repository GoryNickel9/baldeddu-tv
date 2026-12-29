import unittest

import numpy as np
from research.offline.offline_video_extended_fetch import parse
from research.offline.offline_video_extended import fields, CONTEXT_WEIGHTS, confirm


class ExtendedTest(unittest.TestCase):
    def test_timeline(self):
        r = parse(
            "descrizione\n0:00 Inizio\n01:11 Tema\n1:15:12 Fine\nhttps://example.org",
            {},
        )
        self.assertEqual(r["description"], "descrizione")
        self.assertEqual(r["chapters"], ["Inizio", "Tema", "Fine"])
        self.assertEqual(r["origin"], "description")

    def test_bad_timeline(self):
        self.assertFalse(parse("0:00 a\n0:04 b\n0:33 c", {})["chapters"])

    def test_structured(self):
        data = [
            {
                "chapterRenderer": {
                    "title": {"simpleText": str(t)},
                    "timeRangeStartMillis": t,
                }
            }
            for t in (0, 10000, 30000)
        ]
        r = parse("0:00 a\n0:20 b\n0:33 c", data * 2)
        self.assertEqual(r["chapters"], ["0", "10000", "30000"])

    def test_full_fields(self):
        s = "tema " * 100 + "ultimo"
        f = fields(dict(description=s, hashtags=["a", "b", "a"], tags=["c"], chapters=["d"]))
        self.assertEqual(" ".join(f["description"]), s)
        self.assertEqual(f["hashtags"], ["a b"])
        self.assertEqual(f["chapters"], ["d"])
        self.assertTrue(all(len(x) <= 160 for x in f["description"]))

    def test_chapter_votes(self):
        base = np.array([[0.6, 0.4]] * 3)
        rows = [
            {},
            {"chapters": np.array([0.01, 0.99])},
            {"chapters": np.array([0.99, 0.01])},
        ]
        out = confirm(base, rows, weights=CONTEXT_WEIGHTS)
        np.testing.assert_array_equal(out[:2], base[:2])
        self.assertGreater(out[2, 0], 0.6)
