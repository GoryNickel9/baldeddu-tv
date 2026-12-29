"""Offline ordinary-video taxonomy replay. Reuse frozen routing and branch vetoes."""

import os
import warnings
from collections import Counter
import numpy as np
from scipy.sparse import hstack
from sklearn.exceptions import ConvergenceWarning
from sklearn.feature_extraction.text import TfidfVectorizer
from research.offline.offline_strategy_fit import leaf_model
from research.offline.offline_strategy_compare import category_scores, conditional
from research.offline.offline_balanced_sample import ids, parents, RESERVED
from research.offline.offline_joint_compare import (
    ROOT,
    LAB,
    read,
    save,
    datasets,
    tokens,
    topic_features,
    _linear_tokens,
    choice,
    filter_votes,
    calibrate,
    metrics,
)


def fit(old, mapping):
    blocks = datasets()
    train = [k for k in blocks.pop("train") if ids[k][2] in mapping]
    assert len(train) == 8974
    keys = sum(blocks.values(), [])
    assert np.array_equal(old["actual"], [ids[k][2] for k in keys])
    assert np.array_equal(old["block"], np.repeat(list(blocks), list(map(len, blocks.values()))))
    api = read(LAB / "api.json")
    prev = read(ROOT / "priority-test" / "balanced-api.json")
    text = TfidfVectorizer(analyzer=tokens, binary=True, min_df=2, max_features=12000)
    topics = TfidfVectorizer(analyzer=tokens, binary=True, min_df=2)
    X = hstack(
        [
            text.fit_transform([_linear_tokens(ids[k]) for k in train]),
            topics.fit_transform([topic_features(k, api) for k in train]),
        ],
        format="csr",
    )
    query = hstack(
        [
            text.transform([_linear_tokens(ids[k]) for k in keys]),
            topics.transform(
                [
                    topic_features(k, prev if name == "prior" else api)
                    for name, b in blocks.items()
                    for k in b
                ]
            ),
        ],
        format="csr",
    )
    leaf = np.array([mapping[ids[k][2]] for k in train])
    y = np.array([parents[x] for x in leaf])
    flat = leaf_model(X, leaf)
    leaves = flat.classes_
    assert len(leaves) == 113
    direct = flat.predict_proba(query)
    siblings = np.zeros_like(direct)
    for group in sorted(set(y)):
        mask = y == group
        labels = np.unique(leaf[mask])
        cols = np.searchsorted(leaves, labels)
        siblings[:, cols] = (
            1.0 if len(labels) == 1 else leaf_model(X[mask], leaf[mask]).predict_proba(query)
        )
        assert np.allclose(siblings[:, cols].sum(axis=1), 1)
    assert np.allclose(direct.sum(axis=1), 1)
    np.savez_compressed(
        LAB / "approved113-input.npz", leaves=leaves, direct=direct, siblings=siblings
    )
    return dict(leaves=leaves, direct=direct, siblings=siblings)


def main():
    warnings.simplefilter("error", ConvergenceWarning)
    tax = read(ROOT / "approved113.json")
    assert tax["profilo"] == "video"
    mapping = {
        str(o["id"]): str(v["id"])
        for v in tax["voci"]
        if v["ruolo"] == "Interesse"
        for o in v["origine"]
    }
    assert all(parents[x] == parents[y] for x, y in mapping.items())
    with np.load(LAB / "strategy-input.npz", allow_pickle=False) as data:
        mask = data["block"] != "weight"
        old = {k: data[k] if k in ("classes", "leaves") else data[k][mask] for k in data.files}
    assert set(old["leaves"]) - set(mapping) == {"117", "118"}
    new = fit(old, mapping)
    pol = read(LAB / "strategy-cuts.json")
    classes = old["classes"]
    route = category_scores(
        old["joint"],
        old["thematic"],
        np.array([pol["weights"][c] for c in classes]),
        classes,
    )
    orig = old["actual"]

    def remap(a):
        return np.array([mapping.get(x, x) for x in a])

    truth = remap(orig)
    eligible = np.isin(orig, list(mapping))
    blocks = old["block"]
    cal = blocks == "cal"
    results = dict(
        source=tax["sha256Decisioni"],
        train=8974,
        counts=Counter(blocks.tolist()),
        arms={},
    )
    for arm in ["direct", *route]:
        if arm != "direct":
            parent = filter_votes(*choice(route[arm], classes), pol["category"][arm])[0]

        def predict(data):
            leaves = data["leaves"]
            if arm == "direct":
                return choice(data["direct"], leaves)
            return conditional(
                data["siblings"], leaves, parent, np.array([parents[x] for x in leaves])
            )

        base, g = predict(old)
        candidate, h = predict(new)

        # Match the previous conservative veto including theatre/dance.
        def allowed(p):
            return np.array([bool(x) and parents[x] not in RESERVED for x in p])

        gate = allowed(base) if arm == "direct" else parent != ""
        scores = {}
        for tag, p, gap, target in [
            ("old", base, g, orig),
            ("mapped", remap(base), g, truth),
            ("trained", candidate, h, truth),
        ]:
            safe = np.where(gate & allowed(p), p, "")
            cut = calibrate(safe[cal], gap[cal], target[cal])
            if tag == "old":
                assert cut == pol["leaf"][arm]
            rec = dict(cut=cut)
            for name in ("cal", "prior", "fresh"):
                m = blocks == name
                e = m & eligible

                def score(threshold):
                    out = filter_votes(safe, gap, threshold)[0]
                    assert not any(x and parents[x] in RESERVED for x in out)
                    return {
                        **metrics(target[m], out[m]),
                        "music": int(((out != "") & m & (orig == "117")).sum()),
                        "format": int(((out != "") & m & (orig == "118")).sum()),
                    }

                rec[name] = dict(
                    raw=metrics(target[e], p[e]),
                    calibrated=score(cut),
                    fixed=score(0.83),
                )
                if tag == "trained":
                    before = remap(base) == truth
                    after = p == truth
                    rec[name].update(
                        gained=int((e & ~before & after).sum()),
                        lost=int((e & before & ~after).sum()),
                    )
                if tag == "old" and name != "cal":
                    ref = read(LAB / "strategy-report.json")[name]["leaf"][arm]
                    for mode in ("fixed", "calibrated"):
                        assert all(
                            rec[name][mode][k] == v for k, v in ref[mode]["accepted"].items()
                        )
            scores[tag] = rec
        results["arms"][arm] = scores
    save(LAB / "approved113-report.json", results)
    for arm, a in results["arms"].items():
        print(
            arm,
            [
                (
                    v["cut"],
                    [
                        (
                            v[n]["raw"]["correct"],
                            v[n]["fixed"]["local"],
                            v[n]["fixed"]["correct"],
                        )
                        for n in ("cal", "prior", "fresh")
                    ],
                )
                for v in a.values()
            ],
        )


if __name__ == "__main__":
    os.umask(0o077)
    main()
