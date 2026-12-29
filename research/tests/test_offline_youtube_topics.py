import unittest
from unittest.mock import patch, MagicMock
import numpy as np
from research.offline.offline_youtube_topics import learn, fold
from research.offline.offline_youtube_topics_fetch import names, get_topics


class TopicTest(unittest.TestCase):
    def test_isolation(self):
        for y in (0, 1):
            votes = learn([["t"]] * 5, ["a", "a", "b", "c", "d"], [y, y, 0, 1, 1], 2)
            np.testing.assert_allclose(votes[0], [1 / 3, 2 / 3])
            np.testing.assert_array_equal(votes[0], votes[1])

    def test_twofold(self):
        channels = list(map(str, range(40)))
        labels = [fold(c) for c in channels]
        votes = learn([["x"]] * 40, channels, labels, 2, "twofold")
        for y, vec in zip(labels, votes):
            self.assertEqual(vec.argmax(), 1 - y)
            self.assertGreater(vec.min(), 0)

    def test_support(self):
        self.assertIsNone(learn([["x"]] * 4, list("abbc"), [0] * 4, 2)[0])
        self.assertIsNone(learn([["x"]] * 5, list("abcde"), [0, 0, 0, 1, 1], 2)[0])
        self.assertIsNone(learn([[]], ["a"], [0], 2)[0])

    def test_one_vote_per_channel(self):
        vec = learn([["x"]] * 6, list("abbbcd"), [0, 0, 0, 0, 1, 1], 2)[0]
        np.testing.assert_allclose(vec, [1 / 3, 2 / 3])

    def test_url(self):
        self.assertEqual(
            names(["https://en.wikipedia.org/wiki/Test_A"] * 2 + ["https://example.org/wiki/B"]),
            ["Test A"],
        )

    @patch("research.offline.offline_youtube_topics_fetch.urlopen")
    def test_batches(self, request):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"items":[]}'
        request.return_value = response
        self.assertEqual(get_topics("channels", list(map(str, range(82))), "dummy"), {})
        self.assertEqual(request.call_count, 2)
        self.assertNotIn("dummy", request.call_args.args[0].full_url)
