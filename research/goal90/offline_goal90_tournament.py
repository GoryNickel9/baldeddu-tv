"""Cross-channel semantic pair tournament over three and five alternatives."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_duel import kernel
from research.goal90.offline_goal90_stable_ranks import load, selection
from research.goal90.offline_goal90_topics import score
from scipy.linalg import solve
from itertools import combinations
import numpy as np
import json, resource


def pairwise(s, p, top):
    n, k = top.shape
    y = s["y"]
    K = kernel(s)
    lookup = np.zeros((n, 25), bool)
    lookup[np.arange(n)[:, None], top] = True
    result = np.zeros((n, 25, 25), np.float32)
    for tr, te in folds(s["groups"]):
        for a, b in combinations(range(25), 2):
            if a == 17 or b == 17:
                continue
            ask = te[lookup[te, a] & lookup[te, b]]
            if not len(ask):
                continue
            left = tr[y[tr] == a]
            right = tr[y[tr] == b]
            if min(len(left), len(right)) < 8:
                continue
            bank = np.r_[left, right]
            w = np.where(y[bank] == a, len(left), len(right)) * 2 / len(bank)
            z = np.where(y[bank] == a, 1.0, -1.0).astype(np.float32)
            A = K[np.ix_(bank, bank)]
            A.flat[:: len(bank) + 1] += 0.45 * w
            val = K[np.ix_(ask, bank)] @ solve(A, z, assume_a="pos")
            result[ask, a, b] = val
            result[ask, b, a] = -val
    assert np.isfinite(result).all() and np.allclose(result, -result.transpose(0, 2, 1))
    return result


def models(s, p):
    ix = np.arange(len(p))
    top = np.argsort(-p, axis=1, kind="stable")[:, :5]
    raw = pairwise(s, p, top)
    results = {}
    for k in (2, 3, 5):
        cand = top[:, :k]
        values = raw[ix[:, None, None], cand[:, :, None], cand[:, None, :]]
        base = np.log(p[ix[:, None], cand].clip(min=1e-10))
        gap = base[:, :1] - base
        against = values[:, :, 0]
        for rule, margin in [("direct", against), ("round", values.sum(2) / (k - 1))]:
            if k == 2 and rule == "round":
                continue
            delta = 2.5 * margin - gap
            delta[(against <= 0.30) | (cand == 17)] = -np.inf
            delta[:, 0] = 0
            winner = cand[ix, delta.argmax(1)]
            winner[cand[:, 0] == 17] = 17
            r = p.copy()
            r[ix, cand[:, 0]] = p[ix, winner]
            r[ix, winner] = p[ix, cand[:, 0]]
            assert np.array_equal(r.max(1), p.max(1))
            if k == 2:
                assert np.array_equal(r, np.load(D / "cvduel.npz")["semantic_swap"])
            else:
                results[rule + str(k)] = r
    return results


def main():
    s = np.load(D / "signals.npz")
    prior = np.load(D / "cvbias.npz")["inclusive"]
    out = models(s, prior)
    _, stable = load()
    first, keep = selection(s, prior)
    y = s["y"]
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    report = {}
    changes = {}
    for name, p in out.items():
        pred, after = selection(s, p)
        assert np.array_equal(pred == 17, first == 17) and np.array_equal(keep, after)
        report[name] = score(s, p, music)
        fixed = keep & (first != y) & (pred == y)
        harm = keep & (first == y) & (pred != y)
        changes[name] = dict(
            fixed=int(fixed.sum()),
            lost=int(harm.sum()),
            stable_fixed=int((stable & fixed).sum()),
            stable_lost=int((stable & harm).sum()),
            moved=0,
        )
        print(name, report[name]["1800"]["hits"], changes[name])
    np.savez(D / "cvtournament.npz", **out)
    (D / "cvtournament.json").write_text(json.dumps(report, indent=2))
    (D / "tournament-effects.json").write_text(json.dumps(changes, indent=2))
    print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
