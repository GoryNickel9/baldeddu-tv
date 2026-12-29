"""Run in the offline video laboratory."""

import unittest
import numpy as np
from research.offline.offline_video_context import combine, uploads, describe, confirm


class ContextTest(unittest.TestCase):
    def test_sibling_filter(self):
        titles = {
            "a": "newer",
            "b": "main",
            "c": "copy",
            "d": "other",
            "e": "clip #Shorts",
        }
        titles.update({str(i): "upload " + str(i) for i in range(10)})
        titles["duplicate"] = "Upload 2"
        rows = uploads({"titles": titles}, "b", {"d"}, {"copy"})
        self.assertEqual(rows, ["upload " + str(i) for i in range(10)])

    def test_support(self):
        titles = {str(i): str(i) for i in range(25)}
        self.assertEqual(len(uploads({"titles": titles}, "outside", set(), set())), 20)
        self.assertFalse(uploads({"titles": titles, "description": "x"}, "15", set(), set()))

    def test_missing(self):
        base = np.array([[0.25, 0.25], [0.6, 0.4]])
        result = combine(base, [{}, {"channel": np.array([0.8, 0.2])}])
        np.testing.assert_array_equal(result[0], base[0])
        self.assertAlmostEqual(result[1].sum(), 1)
        self.assertGreater(result[1, 0], 0.6)
        self.assertEqual(describe({"error": "unavailable"}), "")

    def test_confirm(self):
        same = np.array([0.85, 0.15])
        other = same[::-1]
        tie = np.array([0.5, 0.5])
        base = np.array([[0.6, 0.4]] * 5 + [tie])
        evidence = [
            {"metadata": same, "channel": other},
            {"metadata": same},
            {"channel": other},
            {"channel": tie},
            {"metadata": same, "channel": same},
            {"metadata": same, "channel": same},
        ]
        any_vote = confirm(base, evidence)
        both = confirm(base, evidence, True)
        np.testing.assert_array_equal(any_vote[0], any_vote[1])
        np.testing.assert_array_equal(any_vote[[2, 3, 5]], base[[2, 3, 5]])
        np.testing.assert_array_equal(both[:4], base[:4])
        self.assertGreater(both[4, 0], any_vote[0, 0])
        self.assertGreater(any_vote[0, 0], 0.6)
        np.testing.assert_array_equal(both[5], tie)

    def test_random_margins(self):
        rng = np.random.default_rng(42)
        base = rng.dirichlet(np.ones(6), 1000)
        evidence = [dict(metadata=a, channel=b) for a, b in rng.dirichlet(np.ones(6), (1000, 2))]

        def gap(x):
            order = np.sort(x, axis=1)
            return order[:, -1] - order[:, -2]

        for strict in (False, True):
            result = confirm(base, evidence, strict)
            np.testing.assert_array_equal(result.argmax(axis=1), base.argmax(axis=1))
            self.assertTrue(np.all(gap(result) >= gap(base)))

    def test_metadata(self):
        self.assertEqual(
            describe(
                dict(
                    category="Sports",
                    hashtags=["a"],
                    tags=["a", "b"],
                    description="video",
                )
            ),
            "Sports a b video",
        )


if __name__ == "__main__":
    unittest.main()
