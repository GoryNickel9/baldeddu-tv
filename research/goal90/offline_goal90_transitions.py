"""Cross-channel confusion kernels fitted exclusively on training repeats."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_robust import refs
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
import numpy as np
import json


def transition(a, b):
    # Prior equivalent to 20 consistently labeled examples per category.
    freq = np.eye(26) * 20
    np.add.at(freq, (a, b), 1)
    return freq / freq.sum(axis=1, keepdims=True)


def fit(p, groups, t):
    outputs = {k: np.zeros_like(p) for k in ("symmetric", "directional", "sharpen", "avoid")}
    assigned = np.zeros(len(groups))
    for tr, te in folds(groups):
        assert not set(groups[tr]) & set(groups[te])
        a, b, c = t[tr].T
        sym = transition(np.r_[a, b, a, c, b, c], np.r_[b, a, c, a, c, b])
        toward = transition(np.r_[b, c], np.r_[a, a])
        away = transition(np.r_[a, a], np.r_[b, c])
        assert all(np.allclose(x.sum(1), 1) for x in (sym, toward, away))
        z = p[te]
        total = z.sum(1, keepdims=True)
        distribution = np.column_stack([z / total, np.zeros(len(te))])
        # Blend toward the estimated conditional distribution. Suppress reserved outcomes.
        for key, M in [("symmetric", sym), ("directional", toward)]:
            outputs[key][te] = 0.5 * (z + (distribution @ M)[:, :25] * total)
        contrast = distribution @ (0.5 * (toward - away))
        outputs["sharpen"][te] = np.maximum(z + contrast[:, :25] * total, 0)
        stable = np.diag(sym)[:25]
        outputs["avoid"][te] = z * stable[z.argmax(1), None]
        assigned[te] += 1
    assert (assigned == 1).all()
    return outputs


def main():
    s = dict(np.load(D / "signals.npz"))
    p = np.load(D / "cvcoverage.npz")["previous"]
    orig, keep = selection(s, p)
    t = refs()
    y = s["y"]
    assert np.array_equal(t[:, 0], y)
    before = keep & (orig == y)
    outputs = fit(p, s["groups"], t)
    # Negative control: permuting all held-out labels must leave that fold unchanged.
    for _, te in folds(s["groups"]):
        alter = t.copy()
        alter[te] = (alter[te] + 1) % 26
        check = fit(p, s["groups"], alter)
        for key in outputs:
            assert np.array_equal(outputs[key][te], check[key][te])
    truth = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([truth[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    reports = {}
    diag = {}
    same = (t == t[:, :1]).all(1)
    for name, q in outputs.items():
        veto = (orig == 17) | (q.argmax(1) == 17)
        q[veto] = p[veto]
        pred, used = selection(s, q)
        if name == "avoid":
            assert np.array_equal(orig, pred)
        after = used & (pred == y)
        reports[name] = score(s, q, music)
        assert reports[name]["1800"]["hits"] == int(after.sum())
        diag[name] = [
            int(mask.sum())
            for mask in (
                after,
                after & ~before,
                before & ~after,
                used & ~keep,
                after & ~before & same,
                before & ~after & same,
            )
        ]
        print(name, diag[name])
    np.savez(D / "cvtransitions.npz", **outputs)
    (D / "cvtransitions.json").write_text(json.dumps(reports, indent=2))
    (D / "transitions-analysis.json").write_text(json.dumps(diag, indent=2))


if __name__ == "__main__":
    main()
