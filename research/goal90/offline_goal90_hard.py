"""Cross-channel hard-example mining using only the training split to select problem pairs."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_robust import refs
from research.goal90.offline_goal90_duel import kernel
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
from scipy.linalg import solve
from itertools import combinations
import numpy as np
import json


def fit(s, p, references, additional=None):
    top = np.argsort(-p, axis=1, kind="stable")[:, :2]
    first, second = top.T
    ix = np.arange(len(first))
    gap = np.log(p[ix, first].clip(min=1e-10) / p[ix, second].clip(min=1e-10))
    K = kernel(s)
    if additional is not None:
        K = 0.75 * K + 0.25 * additional
    # This score was trained on the disjoint historical bank only.
    aux = np.load(D / "cvlist.npz")["ordinary"]
    margins = {k: np.zeros(len(ix)) for k in ("control", "hard", "neighbors", "diverse")}
    logs = []
    for tr, te in folds(s["groups"]):
        t = references[tr]
        g = s["groups"][tr]
        stable = (t == t[:, :1]).all(1)
        weight = np.where(stable, 1.0, 0.35)
        preds = aux[tr].argmax(1)
        counts = np.zeros((26, 26), int)
        np.add.at(counts, (t[:, 0], preds), 1)
        selected = []
        for a, b in combinations(range(25), 2):
            if a == 17 or b == 17:
                continue
            ask = te[(top[te].min(1) == a) & (top[te].max(1) == b)]
            if not len(ask):
                continue
            l = weight * (t[:, 0] == a)
            r = weight * (t[:, 0] == b)
            if min(l.sum(), r.sum()) < 8:
                continue
            idx = (l + r) > 0
            bank = tr[idx]
            labels = t[idx, 0]
            z = np.where(labels == a, 1, -1).astype(np.float32)
            A = K[np.ix_(bank, bank)]
            Q = K[np.ix_(ask, bank)]

            def train(mult):
                left = l[idx] * mult
                right = r[idx] * mult
                w = 2 / ((left / left.sum() + right / right.sum()) * (l.sum() + r.sum()))
                R = A.copy()
                R.flat[:: len(bank) + 1] += 0.45 * w
                return (Q @ solve(R, z, assume_a="pos")) * np.where(first[ask] == a, -1, 1)

            base = train(np.ones(len(bank)))
            for m in margins.values():
                m[ask] = base
            if additional is not None or counts[a, b] + counts[b, a] < 4:
                continue
            selected.append([a, b, len(ask)])
            opposite = np.where(labels == a, b, a)
            # Known errors and near-confusions from other channels, independent of evaluated items.
            hard = aux[bank, opposite] / (aux[bank, labels] + aux[bank, opposite] + 1e-8)
            margins["hard"][ask] = train(1 + 2 * hard)
            valid = (g[idx, None] != g[idx][None, :]) & (labels[:, None] != labels[None, :])
            near = np.where(valid, A, -1).max(1)
            near = (near - near.mean()) / max(0.01, near.std())
            margins["neighbors"][ask] = train(np.clip(1 + 0.5 * near, 0.5, 2))
            freq = np.bincount(g[idx])[g[idx]]
            margins["diverse"][ask] = train((1 + 2 * hard) / np.sqrt(freq))
        logs.append(selected)
        print("targeted", len(selected), sum(n for _, _, n in selected))
    out = {}
    for mode, m in margins.items():
        use = ix[(m > 0.30) & (gap < 2.5 * m)]
        q = p.copy()
        q[use, first[use]] = p[use, second[use]]
        q[use, second[use]] = p[use, first[use]]
        if additional is not None:
            return q
        if mode == "control":
            assert np.array_equal(q, np.load(D / "cvrobust.npz")["discount"])
        else:
            out[mode] = q
    (D / "hard-splits.json").write_text(json.dumps(logs))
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
    np.savez(D / "cvhard.npz", **out)
    (D / "cvhard.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
