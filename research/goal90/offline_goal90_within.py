"""Separate channel and individual evidence with cross-fitted within-channel contrasts."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
import numpy as np
from scipy.linalg import solve
from scipy.special import softmax
import json, resource


def center(x, g):
    means = np.zeros((g.max() + 1, x.shape[1]), np.float32)
    np.add.at(means, g, x)
    means /= np.bincount(g)[:, None]
    return x - means[g]


def normal(x):
    return x / np.linalg.norm(x, axis=1, keepdims=True).clip(min=1e-6)


def main():
    s = dict(np.load(D / "signals.npz"))
    y, g = s["y"], s["groups"]
    K = np.zeros((len(y), len(y)), np.float32)
    for f, k, w in [
        ("semantic", "emb", 0.48),
        ("anchors", "title_emb", 0.23),
        ("signals", "emb", 0.10),
        ("details", "tags_emb", 0.06),
        ("details", "desc_emb", 0.05),
        ("signals", "topics", 0.08),
    ]:
        x = np.load(D / (f + ".npz"))[k].astype(np.float32)
        z = normal(x - x.mean(0))
        K += w * (z @ z.T)
    K *= 0.85 + 0.15 * K
    contrast = center(center(K, g).T, g).T
    one = np.eye(26, dtype=np.float32)[y]
    delta = np.zeros_like(one)
    simple = np.zeros_like(one)
    coherence = np.zeros(len(y))
    for group in np.unique(g):
        ix = np.flatnonzero(g == group)
        if len(ix) > 1:
            coherence[ix] = (K[np.ix_(ix, ix)].sum(1) - K[ix, ix]) / (len(ix) - 1)
    for tr, te in folds(g):
        target = center(one[tr], np.unique(g[tr], return_inverse=True)[1])
        for mat, truth, out in [(contrast, target, delta), (K, one[tr], simple)]:
            A = mat[np.ix_(tr, tr)]
            A.flat[:: len(tr) + 1] += 0.22
            out[te] = mat[np.ix_(te, tr)] @ solve(A, truth, assume_a="pos")
    assert np.isfinite(delta).all() and np.max(np.abs(center(delta, g) - delta)) < 1e-4
    base = np.load(D / "cvbank.npz")["control_log"]
    power = np.clip((0.36 - coherence) / 0.32, 0, 1)[:, None]
    # Reduce trust in the channel when the other videos have unrelated subjects.
    prob = softmax(6 * simple, axis=1)[:, :25]
    confidence = base.max(1, keepdims=True)
    out = {}
    for name, evidence in [
        ("contrast", delta[:, :25]),
        ("adaptive", delta[:, :25] * power),
        ("solo", prob * power),
        ("mixed", (0.5 * prob + delta[:, :25]) * power),
    ]:
        out[name] = base * np.exp(1.3 * (1 - confidence) * evidence)
    u = ROOT / "unseen2000"
    labels = json.loads((u / "labels.json").read_bytes())
    music = np.array([labels[k] == 117 for k in np.load(u / "query.npz")["keys"]])
    multi = np.array([len(set(y[g == j])) > 1 for j in g])
    summary = {}
    groups = {}
    for name, p in [("before", base), *out.items()]:
        pred = p.argmax(1)
        valid = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (pred != 17))
        rank = valid[np.argsort(-p[valid].max(1), kind="stable")]
        metric = {}
        for n in (1000, 1400, 1600, 1800):
            ix = rank[:n]
            hits = int((y[ix] == pred[ix]).sum())
            metric[str(n)] = dict(
                n=len(ix), hits=hits, music=int(music[ix].sum()), agreement=hits / len(ix)
            )
        if name != "before":
            summary[name] = metric
        parts = []
        for flag in (False, True):
            subset = ix[multi[ix] == flag]
            parts.append([len(subset), int((y[subset] != pred[subset]).sum())])
        groups[name] = parts
        print(name, metric["1800"], parts)
    np.savez(D / "cvwithin.npz", **out)
    (D / "cvwithin.json").write_text(json.dumps(summary, indent=2))
    (D / "within-diagnosis.json").write_text(json.dumps(groups, indent=2))
    print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
