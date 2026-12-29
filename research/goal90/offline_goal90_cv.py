"""Cross-fit topic arbitration on development videos. No labels from held-out channels."""

from research.goal90.offline_goal90_host import D

from threadpoolctl import threadpool_limits
import numpy as np

from sklearn.model_selection import GroupKFold
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.preprocessing import normalize
from sklearn.linear_model import LogisticRegression
from scipy.special import softmax
import json
import sys


def group_mean(x, g):
    s = np.zeros((g.max() + 1, x.shape[1]))
    np.add.at(s, g, x)
    return (s[g] - x) / np.maximum(1, np.bincount(g)[g, None] - 1)


def train(d, teacher=None):
    g = d["groups"]
    y = d["y"]
    n = len(g)
    assert len(set(g)) == 395 and n == 2000
    inputs = [d[k] for k in ("router", "lex", "knn")]
    mix = 0.6 * inputs[0] + 0.2 * inputs[1] + 0.2 * inputs[2]
    base = [mix, *inputs]
    if teacher is not None:
        assert np.array_equal(teacher["names"][:-1], d["names"]) and len(teacher["scores"]) == n
        z = teacher["scores"] ** 0.25
        base += [(z / z.sum(1, keepdims=True))[:, :25]]
        if "--six" in sys.argv:
            six = np.load(D / "public-six.npz")["scores"] ** 0.25
            assert len(six) == n
            base += [(six / six.sum(1, keepdims=True))[:, :25]]
    if "--semantic" in sys.argv:
        v = np.load(D / "semantic.npz")
        base.extend(
            v[key][:, :25] for key in ["semantic", "balanced", "near15", "near35", "prototype"]
        )
        d["emb"] = v["emb"]
    oof = np.zeros_like(mix)
    for tr, te in GroupKFold(5).split(mix, groups=g):
        assert not set(g[tr]) & set(g[te])

        def model(x, C):
            clf = LogisticRegression(C=C, max_iter=400).fit(x[tr], y[tr])
            result = np.zeros_like(mix)
            sel = clf.classes_ < 25
            result[te[:, None], clf.classes_[sel]] = clf.predict_proba(x[te])[:, sel]
            return result

        topics = np.column_stack([d["topics"], np.eye(32)[d["category"]]])
        t = model(topics, 1.0)
        e = model(normalize(d["emb"] - d["emb"][tr].mean(axis=0)), 10)
        oof[te] = (t[te] + e[te]) / 2
    # Inner features of the stack must be fitted solely on the outer training fold.
    pred = np.zeros_like(mix)
    for tr, te in GroupKFold(5).split(mix, groups=g):

        def make_features(indices, train):
            sim = (
                normalize(d["emb"][indices] - d["emb"][train].mean(axis=0))
                @ normalize(d["emb"][train] - d["emb"][train].mean(axis=0)).T
            )
            sim[g[indices, None] == g[train]] = -1
            targets = np.eye(26)[y[train], :25]
            near = softmax(15 * sim, axis=1) @ targets
            cat = (d["category"][indices, None] == d["category"][train]) & (
                g[indices, None] != g[train]
            )
            freq = normalize(cat.astype(float), norm="l1") @ targets
            features = [freq, near]
            for x in base:
                features.extend(
                    [
                        x[indices],
                        group_mean(x, g)[indices],
                        np.broadcast_to(x[indices].max(axis=1)[:, None], freq.shape),
                        x[indices].argsort().argsort(),
                    ]
                )
            features.extend(
                [
                    np.broadcast_to(np.arange(25), freq.shape),
                    np.broadcast_to(d["category"][indices, None], freq.shape),
                ]
            )
            return np.stack(features, axis=-1).reshape(len(indices) * 25, -1)

        x = make_features(tr, tr)
        z = make_features(te, tr)
        clf = HistGradientBoostingClassifier(
            max_iter=90,
            max_leaf_nodes=9,
            learning_rate=0.09,
            l2_regularization=2,
            early_stopping=False,
            random_state=0,
        )
        clf.fit(x, (y[tr, None] == np.arange(25)).ravel())
        pred[te] = clf.predict_proba(z)[:, 1].reshape(-1, 25)
    return {
        "mix": mix,
        **({"six": base[5]} if "--six" in sys.argv else {}),
        "meta": oof,
        "stack": pred,
        **({"qwen": base[4]} if teacher is not None else {}),
    }


def main():
    d = dict(np.load(D / "signals.npz"))
    teacher = np.load(D / "public.npz") if "--qwen" in sys.argv or "--six" in sys.argv else None
    all_scores = train(d, teacher)
    result = {}
    for name, x in all_scores.items():
        out = x.argmax(1)
        valid = np.flatnonzero(~d["veto"] & (d["category"] != 10) & (out != 17))
        rank = valid[np.argsort(-x[valid].max(axis=1), kind="stable")]
        result[name] = {}
        for size in (800, 1400, 1600, 1800):
            ix = rank[:size]
            hit = out[ix] == d["y"][ix]
            top3 = (x[ix].argsort()[:, -3:] == d["y"][ix, None]).any(axis=1)
            result[name][size] = dict(
                n=len(ix),
                hits=int(hit.sum()),
                top3=int(top3.sum()),
                agreement=round(float(hit.mean()), 4),
                music_family=int((d["y"][ix] == 17).sum()),
            )
        print(name, result[name][1800], flush=True)
    label = (
        "cvs"
        if "--semantic" in sys.argv
        else "cv6"
        if "--six" in sys.argv
        else "cvq"
        if teacher is not None
        else "cv"
    )
    (D / (label + ".json")).write_text(json.dumps(result, indent=2))
    np.savez_compressed(D / (label + ".npz"), **all_scores)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
