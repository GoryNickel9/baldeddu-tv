"""Sequential evaluation on frozen ordinary-video samples with revised references."""

import os
import warnings
from collections import Counter
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize
from research.offline.offline_balanced_sample import ids
from research.offline.offline_joint_compare import ROOT, LAB, read, save, datasets, choice
from research.offline.offline_strategy_fit import leaf_model
from research.offline.offline_video_leaf_fit import features
from research.offline.offline_e5 import vectors

from research.offline.offline_neighbours113 import train_data, neighbours, family as parent
from research.offline.offline_active_fetch import D
import hashlib


def main():
    warnings.simplefilter("error", ConvergenceWarning)
    rows, train = train_data(datasets())
    up = read(D / "uploads.json")
    rows.update(up["rows"])
    api = read(LAB / "api.json")
    api["videos"].update(up["meta"])
    for f in ("rare113", "digital113", "art113", "artmore113"):
        extra = read(ROOT / f / "api.json")
        api["videos"].update(extra["videos"])
        for c, v in extra["channels"].items():
            api["channels"].setdefault(c, v)
    keys = [k for k, u in up["use"].items() if u == "pool"]
    blocks = {"pool": keys}
    leaves = np.unique(list(train.values()))
    family = parent(leaves)
    branches = np.unique(family)
    ids.update(rows)
    X, q = features(list(train), blocks, api, read(ROOT / "priority-test" / "balanced-api.json"))
    y = np.array(list(train.values()))
    flat = leaf_model(X, y)
    assert np.array_equal(flat.classes_, leaves)
    lexical = flat.predict_proba(q)

    joined = vectors([ids[k] for k in list(train) + keys])
    z = normalize(joined - joined[: len(y)].mean(axis=0)).astype(np.float64)
    A, B = z[: len(y)], z[len(y) :]

    def logistic(x, t):
        return LogisticRegression(C=10, solver="lbfgs", max_iter=600, tol=1e-5, random_state=0).fit(
            x, t
        )

    model = logistic(A, y)
    assert np.array_equal(model.classes_, leaves)
    semantic = model.predict_proba(B)

    mixed = (lexical + semantic) / 2

    # Independent specialists trained inside each true training branch.
    # Route only by predicted probabilities, never by evaluation labels.
    group = parent(y)
    pmodel = logistic(X, group)
    emodel = logistic(A, group)
    assert np.array_equal(pmodel.classes_, branches) and np.array_equal(emodel.classes_, branches)
    prob = (pmodel.predict_proba(q) + emodel.predict_proba(B)) / 2
    path, gap = choice(prob, branches)
    special = np.zeros_like(mixed)
    for c in branches:
        m = group == c
        cols = family == c
        if cols.sum() == 1:
            special[:, cols] = 1
            continue
        a = leaf_model(X[m], y[m])
        b = logistic(A[m], y[m])
        assert np.array_equal(a.classes_, leaves[cols]) and np.array_equal(b.classes_, leaves[cols])
        special[:, cols] = (a.predict_proba(q) + b.predict_proba(B)) / 2
        assert np.allclose(special[:, cols].sum(axis=1), 1)
    routed = np.where(family[None, :] == path[:, None], special, 0)
    knn = neighbours(rows, train, keys, leaves)[31]
    preds = np.array([choice(x, leaves)[0] for x in (lexical, semantic, knn, routed)])
    gaps = np.array([choice(x, leaves)[1] for x in (lexical, semantic, knn, routed)])
    unique = np.array([len(set(x) - {""}) for x in preds.T])
    rng = np.random.default_rng(20261215)
    # Match the random control by channel, without exposing labels to selection.
    picked = {}
    stats = {}
    for c in sorted(set(up["meta"][k]["channel"] for k in keys)):
        ix = [i for i, k in enumerate(keys) if up["meta"][k]["channel"] == c]
        n = min(3, len(ix) // 2)
        if not n:
            continue
        control = rng.choice(ix, size=n, replace=False)
        active = sorted(set(ix) - set(control), key=lambda i: (-unique[i], gaps[:, i].mean(), i))[
            :n
        ]
        for tag, group0 in [("random", control), ("active", active)]:
            for i in group0:
                picked[keys[i]] = tag
                stats[keys[i]] = int(unique[i])
    assert len(picked) > 100
    save(D / "selection.json", dict(picked=picked, distinct=stats))
    order = sorted(picked, key=lambda k: hashlib.sha256(k.encode()).digest())
    save(D / "pool.json", {k: rows[k] for k in order})
    for t in ("random", "active"):
        print(t, Counter(stats[k] for k in picked if picked[k] == t))


if __name__ == "__main__":
    os.umask(0o077)
    main()
