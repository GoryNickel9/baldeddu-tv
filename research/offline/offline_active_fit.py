"""Retrain identical video-only E5 classifiers on matched additional labels."""

import os
import warnings
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.preprocessing import normalize
from sklearn.linear_model import LogisticRegression
from research.offline.offline_joint_compare import read, datasets, LAB, save
from research.offline.offline_neighbours113 import train_data
from research.offline.offline_e5 import vectors
from research.offline.offline_active_fetch import D


def main():
    warnings.simplefilter("error", ConvergenceWarning)
    blocks = datasets()
    rows, train = train_data(blocks)
    blocks.pop("train")
    keys = sum(blocks.values(), [])
    with np.load(LAB / "four113.npz", allow_pickle=False) as data:
        leaves = data["leaves"]
    labels = read(D / "labels.json")
    groups = read(D / "selection.json")["picked"]
    assert set(labels) == set(groups) and not set(labels) & set(rows)
    rows.update(read(D / "pool.json"))
    summary = {}
    for arm in ("random", "active"):
        extra = {k: str(labels[k]) for k in groups if groups[k] == arm and str(labels[k]) in leaves}
        both = {**train, **extra}
        summary[arm] = dict(requested=list(groups.values()).count(arm), used=len(extra))
        assert not set(both) & set(keys)
        x = vectors([rows[k] for k in list(both) + keys])
        n = len(both)
        center = x[:n].mean(axis=0)
        z = normalize(x - center).astype(np.float64)
        model = LogisticRegression(
            C=10, solver="lbfgs", max_iter=600, tol=1e-5, random_state=0
        ).fit(z[:n], list(both.values()))
        assert np.array_equal(model.classes_, leaves)
        prob = model.predict_proba(z[n:])
        assert np.allclose(prob.sum(axis=1), 1)
        np.savez_compressed(
            D / (arm + ".npz"),
            prob=prob,
            center=center,
            coef=model.coef_,
            bias=model.intercept_,
            leaves=leaves,
        )
        print(arm, summary[arm], flush=True)
    save(D / "used.json", summary)


if __name__ == "__main__":
    os.umask(0o077)
    main()
