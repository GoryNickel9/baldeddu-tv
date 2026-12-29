"""Sequential evaluation on frozen ordinary-video samples with revised references."""

import os
import warnings
from collections import Counter
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize
from research.offline.offline_balanced_sample import ids, parents, RESERVED
from research.offline.offline_joint_compare import (
    ROOT,
    LAB,
    read,
    save,
    identity,
    datasets,
    choice,
    filter_votes,
    calibrate,
    metrics,
)
from research.offline.offline_strategy_fit import leaf_model
from research.offline.offline_video_leaf_fit import features
from research.offline.offline_review37_fit import best, paired
from research.offline.offline_e5 import vectors


def main():
    warnings.simplefilter("error", ConvergenceWarning)
    tax = read(ROOT / "approved113.json")["voci"]
    mapping = {
        str(o["id"]): str(v["id"]) for v in tax if v["ruolo"] == "Interesse" for o in v["origine"]
    }
    rare = {str(v["id"]) for v in tax if v["azione"] == "Più esempi"} | {"109"}
    blocks = datasets()
    source = blocks.pop("train")
    keys = sum(blocks.values(), [])
    ref = read(ROOT / "validation113/labels.json")
    assert set(keys) == set(ref) and len(keys) == 4599
    truth = np.array([str(ref[k]) for k in keys])
    eligible = np.isin(truth, list(mapping))
    assert set(truth[~eligible]) <= {"0", "117", "118"}
    block = np.repeat(list(blocks), list(map(len, blocks.values())))
    cal = block == "cal"
    update = read(ROOT / "review37/labels.json")
    assert set(update) <= set(source)
    train = {
        k: mapping[str(update.get(k, ids[k][2]))]
        for k in source
        if str(update.get(k, ids[k][2])) in mapping
    }
    assert len(train) == 8604
    with np.load(LAB / "strategy-input.npz", allow_pickle=False) as data:
        raw = choice(data["direct"][data["block"] != "weight"], data["leaves"])[0]
    gate = np.array([bool(x) and parents[x] not in RESERVED for x in raw])
    with np.load(LAB / "review37-input.npz", allow_pickle=False) as data:
        leaves = data["leaves"]
        old = data["direct"]
    family = np.array([parents[x] for x in leaves])
    branches = np.unique(family)

    def parent(p):
        return np.array([parents.get(x, "") for x in p])

    reference = parent(truth)
    base = choice(old, leaves)[0]
    report = dict(methods={}, costs={}, growth={})

    def evaluate(name, score, margin=None):
        p, g = choice(score, leaves)
        if margin is not None:
            g = np.minimum(g, margin)
        safe = np.where(gate & ~np.isin(parent(p), list(RESERVED)), p, "")
        cut = calibrate(safe[cal], g[cal], truth[cal])
        r = dict(cut=cut, best_cal=best(safe[cal], g[cal], truth[cal]))
        for key in blocks:
            m = block == key
            e = m & eligible

            def measured(cut):
                out = filter_votes(safe, g, cut)[0]
                return dict(
                    **metrics(truth[m], out[m]),
                    excluded=int((m & ~eligible & (out != "")).sum()),
                )

            r[key] = dict(
                raw=metrics(truth[e], p[e]),
                category=metrics(reference[e], parent(p)[e]),
                rare=paired(truth, base, p, e & np.isin(truth, list(rare))),
                paired=paired(truth, base, p, e),
                fixed=measured(0.83),
                calibrated=measured(cut),
            )
        report["methods"][name] = r
        save(LAB / "four113.json", report)
        print(
            name,
            cut,
            [
                (
                    r[k]["raw"]["correct"],
                    r[k]["raw"]["n"],
                    r[k]["fixed"]["local"],
                    r[k]["fixed"]["correct"],
                )
                for k in blocks
            ],
            flush=True,
        )

    evaluate("original", old)
    api = read(LAB / "api.json")
    before = Counter(train.values())
    seen = set(map(identity, ids.values()))
    added = {}
    for folder in ["validation113", "rare113", "digital113", "art113", "artmore113"]:
        d = ROOT / folder
        report["costs"][folder] = read(d / "summary.json")["charged"]
        if folder == "validation113":
            continue
        pool = read(d / "pool.json")
        labels = read(d / "labels.json")
        extra = read(d / "api.json")
        assert set(labels) == set(pool) == set(extra["videos"])
        for k, row in pool.items():
            label = str(labels[k])
            if label not in rare or k in ids or identity(row) in seen:
                continue
            seen.add(identity(row))
            added[k] = label
            ids[k] = row
            train[k] = label
            api["videos"][k] = extra["videos"][k]
        for c, v in extra["channels"].items():
            api["channels"].setdefault(c, v)
    assert not set(keys) & set(train)
    after = Counter(train.values())
    report["growth"] = {i: [before[i], after[i]] for i in sorted(rare, key=int)}
    assert all(after[i] > before[i] for i in rare)
    report["train"] = len(train)
    print("added", len(added), min(after.values()), flush=True)
    X, q = features(list(train), blocks, api, read(ROOT / "priority-test" / "balanced-api.json"))
    y = np.array(list(train.values()))
    flat = leaf_model(X, y)
    assert np.array_equal(flat.classes_, leaves)
    lexical = flat.predict_proba(q)
    evaluate("expanded", lexical)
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
    evaluate("e5", semantic)
    mixed = (lexical + semantic) / 2
    evaluate("mixed", mixed)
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
    evaluate("specialists", routed, gap)
    evaluate("soft_specialists", special * prob[:, np.searchsorted(branches, family)])
    np.savez_compressed(
        LAB / "four113.npz",
        leaves=leaves,
        lexical=lexical,
        semantic=semantic,
        special=special,
        prob=prob,
        branches=branches,
    )


if __name__ == "__main__":
    os.umask(0o077)
    main()
