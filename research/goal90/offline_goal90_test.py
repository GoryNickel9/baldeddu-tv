"""Invariant checks executed in the Raspberry lab."""

import unittest
from research.goal90.offline_goal90_gate import passes, validate


class TestGate(unittest.TestCase):
    def test_exact_threshold(self):
        self.assertTrue(passes(2000, 1800, 1620))
        self.assertTrue(passes(2000, 2000, 1800))
        self.assertFalse(passes(2000, 1801, 1620))
        self.assertFalse(passes(2000, 1799, 1799))
        self.assertFalse(passes(2000, 1800, 1619))
        self.assertFalse(passes(2000, 0, 0))

    def test_wrong_denominators(self):
        for args in [(1999, 1800, 1620), (2000, 1800, 1801), (2000, 2001, 1900)]:
            with self.assertRaises(ValueError):
                passes(*args)

    def test_complete_predictions(self):
        ids = list(range(2000))
        ok = [True] * 1800 + [False] * 200
        data = {i: "A" if ok[i] else None for i in ids}
        self.assertEqual(validate(data, ids, ok, {"A"}), 1800)
        for problem in [
            {**data, 1800: "A"},
            {**data, 1: "music"},
            {**data, 1: None},
            {**data, 2001: "A"},
        ]:
            with self.assertRaises(ValueError):
                validate(problem, ids, ok, {"A"})


if __name__ == "__main__":
    unittest.main()
