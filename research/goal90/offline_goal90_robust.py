"""Cross-channel semantic duels with reliability-aware targets and matched fixed selection."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_duel import kernel
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
from scipy.linalg import solve
from itertools import combinations
import numpy as np
import json


def refs():
    names = list(np.load(D / "signals.npz")["names"])
    parent = json.loads((ROOT / "corpus/catalog.json").read_bytes())["parents"]
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]

    def targets(path):
        labels = json.loads((path / "labels.json").read_bytes())
        return [
            25 if labels[i] in (0, 118) else names.index(parent[str(labels[i])][2:]) for i in keys
        ]

    return np.array([targets(f) for f in [ROOT / "unseen2000", D / "repeat", D / "third"]]).T


def fit(s, p, references):
    top = np.argsort(-p, axis=1, kind="stable")[:, :2]
    first, second = top.T
    ix = np.arange(len(first))
    gap = np.log(p[ix, first].clip(min=1e-10) / p[ix, second].clip(min=1e-10))
    K = kernel(s)
    out = {}
    for mode in ["primary", "unanimous", "soft", "discount"]:
        margins = np.zeros(len(first))
        for tr, te in folds(s["groups"]):
            t = references[tr]
            for a, b in combinations(range(25), 2):
                if a == 17 or b == 17:
                    continue
                ask = te[(top[te].min(1) == a) & (top[te].max(1) == b)]
                if not len(ask):
                    continue
                if mode == "soft":
                    l = (t == a).mean(1)
                    r = (t == b).mean(1)
                else:
                    stable = (t == t[:, :1]).all(1)
                    weight = np.where(
                        stable, 1.0, {"primary": 1.0, "discount": 0.35, "unanimous": 0.0}[mode]
                    )
                    l = weight * (t[:, 0] == a)
                    r = weight * (t[:, 0] == b)
                if min(l.sum(), r.sum()) < 8:
                    continue
                idx = (l + r) > 0
                bank = tr[idx]
                # Normalize by total weight of each category before fitting.
                left = l[idx] / l.sum()
                right = r[idx] / r.sum()
                z = ((left - right) / (left + right)).astype(np.float32)
                w = 2 / ((left + right) * (l.sum() + r.sum()))
                A = K[np.ix_(bank, bank)]
                A.flat[:: len(bank) + 1] += 0.45 * w
                margins[ask] = (K[np.ix_(ask, bank)] @ solve(A, z, assume_a="pos")) * np.where(
                    first[ask] == a, -1, 1
                )
        use = ix[(margins > 0.30) & (gap < 2.5 * margins)]
        q = p.copy()
        q[use, first[use]] = p[use, second[use]]
        q[use, second[use]] = p[use, first[use]]
        if mode == "primary":
            assert np.array_equal(q, np.load(D / "cvduel.npz")["semantic_swap"])
        else:
            out[mode] = q
    return out


def main():
    s = np.load(D / "signals.npz")
    prior = np.load(D / "cvbias.npz")["inclusive"]
    y = refs()
    assert np.array_equal(y[:, 0], s["y"])
    out = fit(s, prior, y)
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    report = {k: score(s, p, music) for k, p in out.items()}
    for k, v in report.items():
        print(k, v["1800"])
    np.savez(D / "cvrobust.npz", **out)
    (D / "cvrobust.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
