import unittest
import numpy as np
from research.offline.offline_priority_compare import calibrate, signal, topic_map, fold


class Priority(unittest.TestCase):
    def test_channel_partition(self):
        channels = [str(i) for i in range(50)]
        mapping = topic_map([["a"]] * 50, channels, [fold(c) for c in channels], 2)
        for c in channels:
            self.assertEqual(mapping[fold(c)]["a"][0].argmax(), 1 - fold(c))

    def test_specialization(self):
        vec = np.array([0.92, 0.08])
        m = {
            "a": (vec, 5, 0.80),
            "b": (vec[::-1], 9, 0.99),
            "c": (vec, 4, 1.0),
            "d": (vec, 25, 0.75),
        }
        self.assertIsNone(signal(["a", "b"], m, True, False))
        self.assertIsNone(signal(["c", "d"], m, True, False))
        np.testing.assert_array_equal(signal(["a"], m, True, False), vec)

    def test_generic(self):
        m = {"Hobby": (np.array([0.9, 0.1]), 50, 0.9)}
        self.assertIsNone(signal(["Hobby"], m, True, True))
        np.testing.assert_allclose(signal(["Hobby"], m, False, True), [0.6, 0.4])
        self.assertIsNone(signal([], m, False, True))

    def test_small(self):
        self.assertEqual(
            calibrate(np.array(["a"] * 9), np.ones(9), np.array(["b"] * 9), ["a"], 0.83)["a"],
            0.83,
        )

    def test_cut(self):
        r = calibrate(
            np.array(["a"] * 12),
            np.array([0.65] * 2 + [0.88] * 10),
            np.array(["b"] * 2 + ["a"] * 10),
            ["a"],
            0.64,
        )
        self.assertEqual(r["a"], 0.70)
