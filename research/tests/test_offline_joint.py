import unittest
from unittest.mock import patch
import numpy as np
from research.offline.offline_joint_compare import (
    combine,
    choice,
    filter_votes,
    topic_features,
    calibrate,
    _partitions,
    split,
)


@patch("research.offline.offline_joint_compare.reserved_labels", return_value={"reserved"})
class TestJoint(unittest.TestCase):
    def test_isolation(self, _reserved):
        ids = {str(i): [f"Video {i}", "Channel", "leaf"] for i in range(100)}
        train = next(k for k in ids if split(ids[k]) >= 2)
        cal = next(k for k in ids if split(ids[k]) == 1)
        prior, fresh = [k for k in ids if split(ids[k]) == 0][:2]
        part = dict(train=[train], cal=[cal], fresh=[fresh])
        blocks = _partitions(part, [prior], {}, {}, ids, lambda row: "")
        self.assertEqual(blocks, dict(part, prior=[prior]))
        with self.assertRaises(AssertionError):
            _partitions(part, [fresh], {}, {}, ids, lambda row: "")

    def test_features(self, _reserved):
        api = {
            "videos": {"x": {"channel": "id", "topics": ["A", "A"], "title": "unused"}},
            "channels": {"id": ["B"]},
        }
        self.assertEqual(topic_features("x", api), ["c:B", "v:A"])
        self.assertEqual(topic_features("y", api), [])

    def test_abstain(self, _reserved):
        p, g = choice(np.array([[0.0, 0.0], [0.5, 0.5]]), ["a", "b"])
        self.assertFalse(any(p))

    def test_blend(self, _reserved):
        x = np.array([[0.4, 0.6], [0.4, 0.6]])
        z = np.array([[0.99, 0.01], [0.0, 0.0]])
        s = combine(x, z, np.array([True, False]))
        self.assertGreater(s[0, 0], s[0, 1])
        np.testing.assert_array_equal(s[1], x[1])

    def test_exclusion(self, _reserved):
        x, r = filter_votes(np.array(["reserved", "ok"]), np.ones(2), 0.6)
        self.assertEqual(r, 1)
        self.assertEqual(x.tolist(), ["", "ok"])

    def test_cut(self, _reserved):
        p = np.array(["x"] * 60)
        g = np.array([0.50] * 10 + [0.9] * 50)
        self.assertEqual(calibrate(p, g, np.array(["y"] * 10 + ["x"] * 50)), 0.51)
        self.assertIsNone(calibrate(p, g, np.array(["y"] * 60)))
        self.assertFalse(any(filter_votes(p, g, None)[0]))
