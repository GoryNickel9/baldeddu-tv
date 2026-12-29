import unittest
from unittest.mock import patch
import numpy as np
from research.offline.offline_strategy_compare import (
    category_scores,
    conditional,
    dynamic_weights,
    choice,
    calibrate,
)


class StrategyTest(unittest.TestCase):
    def setUp(self):
        self.j = np.array([[0.9, 0.1], [0.2, 0.8], [0.8, 0.2], [0.6, 0.4]])
        self.t = np.array([[0.4, 0.6], [0.1, 0.9], [0.0, 0.0], [0.5, 0.5]])
        self.labels = np.array(["A", "B"])

    def test_abstain(self):
        a = category_scores(self.j, self.t, np.array([0.6, 0.4]), self.labels)
        for k in ("mutual", "dynamic_mutual"):
            self.assertEqual(choice(a[k], self.labels)[0].tolist(), ["", "B", "", ""])
        np.testing.assert_array_equal(a["dynamic"][2], self.j[2])
        np.testing.assert_allclose(a["dynamic"].sum(axis=1), 1)

    def test_weight(self):
        w = dynamic_weights(self.j, self.t, np.array(["A", "B", "A", "A"]), self.labels)
        self.assertTrue(np.all((w >= 0.2) & (w <= 0.90)))
        self.assertGreater(w[0], 0.5)

    def test_route(self):
        parents = {"leaf1": "A", "leaf2": "A", "leaf3": "B"}
        leaves = np.array(list(parents))
        families = np.array([parents[x] for x in leaves])
        label = families[0]
        a = np.zeros((3, len(leaves)))
        a[:, 0] = 0.5
        a[:, np.where(families != label)[0][0]] = 1.0
        a[2, np.where(families == label)[0][1]] = 0.5
        out, _ = conditional(
            a, leaves, np.array([label, "", label]), families, parent_by_leaf=parents
        )
        self.assertEqual(out.tolist(), [leaves[0], "", ""])

    @patch("research.offline.offline_joint_compare.reserved_labels", return_value={"reserved"})
    def test_minimum(self, _reserved):
        labels = np.array(["1"] * 49)
        self.assertIsNone(calibrate(labels, np.ones(49), labels))
