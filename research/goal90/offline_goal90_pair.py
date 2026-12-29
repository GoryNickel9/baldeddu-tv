"""Pairwise reranker. Never use development labels to construct the candidate list."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_topics import score, build
from research.goal90.offline_goal90_stack import extra
from research.goal90.offline_goal90_cv import group_mean
import json
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from threadpoolctl import threadpool_limits


def rank(X, candidates, y, g):
    n, k = candidates.shape
    result = {name: np.zeros((n, 25)) for name in ["pair", "linear", "combined"]}
    ix = np.arange(n)
    left, right = np.where(~np.eye(k, dtype=bool))
    top = X[ix[:, None], candidates]
    diff = top[:, left] - top[:, right]
    pair = np.concatenate([diff, top[:, left], top[:, right]], axis=2)
    for tr, te in GroupKFold(5).split(candidates, groups=g):
        assert not set(g[tr]) & set(g[te])
        truth = y[tr, None] == candidates[tr]
        valid = truth[:, left] | truth[:, right]
        test = pair[te].reshape(-1, pair.shape[2])
        cls = HistGradientBoostingClassifier(
            max_iter=100,
            max_leaf_nodes=8,
            l2_regularization=4,
            learning_rate=0.08,
            early_stopping=False,
            random_state=0,
        )
        cls.fit(pair[tr][valid], truth[:, left][valid])
        prob = cls.predict_proba(test)[:, 1].reshape(len(te), k, k - 1)
        nonlinear = np.log(prob.clip(1e-6)).sum(axis=2)
        scaler = StandardScaler()
        fit = scaler.fit_transform(diff[tr][valid])
        reg = LogisticRegression(C=0.015, max_iter=400).fit(fit, truth[:, left][valid])
        linear = reg.predict_proba(scaler.transform(diff[te].reshape(-1, diff.shape[2])))[
            :, 1
        ].reshape(len(te), k, k - 1)
        lin = np.log(linear.clip(1e-6)).sum(axis=2)
        for key, z in [
            ("pair", nonlinear),
            ("linear", lin),
            ("combined", 0.5 * nonlinear + 0.5 * lin),
        ]:
            result[key][te[:, None], candidates[te]] = np.exp(z)
    return result


def main():
    d = dict(np.load(D / "signals.npz"))
    root = ROOT / "unseen2000"
    labels = json.loads((root / "labels.json").read_bytes())
    keys = np.load(root / "query.npz")["keys"]
    meta = json.loads((root / "meta.json").read_bytes())
    chan = json.loads((root / "channel_topics.json").read_bytes())
    videos = [meta[k] for k in keys]
    music = np.array([str(labels[k]) == "117" for k in keys])
    rows = json.loads((D / "public.json").read_bytes())
    h = dict(np.load(D / "historical.npz"))
    suffix = "pair"
    if (D / "semantic.npz").exists():
        s = dict(np.load(D / "semantic.npz"))
        s.pop("emb")
        h.update({"sem_" + name: x for name, x in s.items()})
        suffix = "pairsem"
    raw = build(d, rows, videos, chan, "both")
    features = np.concatenate([raw, extra(rows, d, h.values())], axis=2)
    mix = 0.6 * d["router"] + 0.2 * d["lex"] + 0.2 * d["knn"]
    a = np.mean([p[:, :25] for p in h.values()], axis=0) + mix
    votes = a + 0.5 * group_mean(a, d["groups"]) + 0.11 * (raw[:, :, 19] + raw[:, :, 23])
    choices = np.argsort(-votes, axis=1, kind="stable")[:, :6]
    print("candidate recall", (choices == d["y"][:, None]).any(axis=1).sum(), flush=True)
    preds = rank(features, choices, d["y"], d["groups"])
    result = {}
    for name, p in preds.items():
        result[name] = score(d, p, music)
        print(name, result[name]["1800"], flush=True)
    (D / ("cv" + suffix + ".json")).write_text(json.dumps(result, indent=2))
    np.savez_compressed(D / ("cv" + suffix + ".npz"), **preds)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
