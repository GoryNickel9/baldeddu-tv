"""Rebuild the frozen estimators from training only. Fail if prior scores differ."""

import os
import time
import warnings
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.preprocessing import normalize
from sklearn.linear_model import LogisticRegression
from research.offline.offline_balanced_sample import ids, RESERVED
from research.offline.offline_joint_compare import ROOT, LAB, read, datasets, choice
from research.offline.offline_strategy_fit import leaf_model
from research.offline.offline_video_leaf_fit import features
from research.offline.offline_neighbours113 import train_data, neighbours, family
from research.offline.offline_e5 import vectors
from research.offline.offline_blind_sample import D


def main():
    warnings.simplefilter("error", ConvergenceWarning)
    blocks = datasets()
    rows, train = train_data(blocks)
    source = blocks.pop("train")
    api = read(LAB / "api.json")
    prev = read(ROOT / "priority-test/balanced-api.json")
    origin = list(source)
    X, q = features(origin, blocks, api, prev)
    veto = leaf_model(X, np.array([ids[k][2] for k in origin]))
    with np.load(LAB / "strategy-input.npz", allow_pickle=False) as data:
        assert np.array_equal(veto.classes_, data["leaves"])
        assert np.allclose(veto.predict_proba(q), data["direct"][data["block"] != "weight"])
    print("gate verified", flush=True)
    ids.update(rows)
    for f in ("rare113", "digital113", "art113", "artmore113"):
        ext = read(ROOT / f / "api.json")
        api["videos"].update(ext["videos"])
        for c, v in ext["channels"].items():
            api["channels"].setdefault(c, v)
    X, q = features(list(train), blocks, api, prev)
    y = np.array(list(train.values()))
    flat = leaf_model(X, y)
    leaves = flat.classes_
    with np.load(LAB / "four113.npz", allow_pickle=False) as f:
        d = dict(f)
    assert np.array_equal(leaves, d["leaves"])
    assert np.allclose(flat.predict_proba(q), d["lexical"])
    joined = vectors([ids[k] for k in list(train) + sum(blocks.values(), [])])
    center = joined[: len(y)].mean(axis=0)
    z = normalize(joined - center).astype(np.float64)
    A, B = z[: len(y)], z[len(y) :]

    def logistic(x, t):
        return LogisticRegression(C=10, solver="lbfgs", max_iter=600, tol=1e-5, random_state=0).fit(
            x, t
        )

    group = family(y)
    pmodel = logistic(X, group)
    emodel = logistic(A, group)
    branches = d["branches"]
    assert np.array_equal(pmodel.classes_, branches) and np.array_equal(emodel.classes_, branches)
    assert np.allclose((pmodel.predict_proba(q) + emodel.predict_proba(B)) / 2, d["prob"])
    specialists = []
    for c in branches:
        m = group == c
        cols = family(leaves) == c
        if cols.sum() == 1:
            continue
        a = leaf_model(X[m], y[m])
        b = logistic(A[m], y[m])
        assert np.array_equal(a.classes_, leaves[cols]) and np.array_equal(b.classes_, leaves[cols])
        assert np.allclose((a.predict_proba(q) + b.predict_proba(B)) / 2, d["special"][:, cols])
        specialists.append((cols, a, b))
    print("router and specialist scores verified", flush=True)
    for _ in range(120):
        if (D / "pool.json").exists():
            break
        time.sleep(5)
    pool = read(D / "pool.json")
    meta = read(D / "meta.json")
    keys = list(pool)
    assert len(keys) == 2000 and not set(keys) & set(rows)
    ids.update(pool)
    rows.update(pool)
    original = read(LAB / "api.json")
    original["videos"].update(meta)
    api["videos"].update(meta)
    new = {"blind": keys}
    _, query = features(origin, new, original, prev)
    gate = ~np.isin(family(choice(veto.predict_proba(query), veto.classes_)[0]), ["", *RESERVED])
    _, q = features(list(train), new, api, prev)
    emb = vectors(list(pool.values()))
    B = normalize(emb - center).astype(np.float64)
    prob = (pmodel.predict_proba(q) + emodel.predict_proba(B)) / 2
    special = np.ones((len(keys), len(leaves)))
    for cols, a, b in specialists:
        special[:, cols] = (a.predict_proba(q) + b.predict_proba(B)) / 2
    knn = neighbours(rows, train, keys, leaves)[31]
    np.savez_compressed(
        D / "query.npz",
        gate=gate,
        emb=emb,
        prob=prob,
        special=special,
        knn=knn,
        lexical=flat.predict_proba(q),
        leaves=leaves,
        branches=branches,
        keys=keys,
    )
    print("ready", len(keys))


if __name__ == "__main__":
    os.umask(0o077)
    main()
