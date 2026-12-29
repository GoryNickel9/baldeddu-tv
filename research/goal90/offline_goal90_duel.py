"""Cross-channel pair specialists for the two highest-ranked ordinary video topics."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_cues import features
from research.goal90.offline_goal90_stable_ranks import load, selection
from scipy.linalg import solve
import numpy as np
import json, resource


def unit(x):
    return x / np.linalg.norm(x, axis=1, keepdims=True).clip(min=1e-6)


def kernel(s):
    gram = np.zeros((2000, 2000), np.float32)
    for f, k, w in [
        ("semantic", "emb", 0.48),
        ("anchors", "title_emb", 0.23),
        ("signals", "emb", 0.12),
        ("details", "tags_emb", 0.05),
        ("details", "desc_emb", 0.05),
        ("signals", "topics", 0.07),
    ]:
        x = np.load(D / (f + ".npz"))[k].astype(np.float32)
        z = unit(x - x.mean(0))
        gram += w * (z @ z.T)
    return gram * (0.8 + 0.2 * gram)


def signals(s):
    rows = json.loads((D / "public.json").read_bytes())
    views = [*features(rows, s["names"]), s["router"], s["lex"], s["knn"]]
    for key in ["anchors", "details", "semantic", "historical", "cvlist"]:
        with np.load(D / ("cvlist.npz" if key == "cvlist" else key + ".npz")) as z:
            views.extend(
                a[:, :25]
                for k, a in z.items()
                if not k.endswith("_blend") and a.shape in [(2000, 25), (2000, 26)]
            )
    late = np.load(D / "late-sim.npz")["top"]
    views.extend(late[:, :25, i] for i in range(5))
    return np.stack(views, axis=2).astype(np.float32)


def fit(s, prior):
    pairs = np.argsort(-prior, axis=1, kind="stable")[:, :2]
    distinct = np.unique(np.sort(pairs, axis=1), axis=0)
    K = kernel(s)
    X = signals(s)
    y = s["y"]
    margins = np.zeros((len(y), 2))
    applied = np.zeros(len(y), int)
    for tr, te in folds(s["groups"]):
        for a, b in distinct:
            if 17 in (a, b):
                continue
            ask = te[(pairs[te].min(1) == a) & (pairs[te].max(1) == b)]
            if not len(ask):
                continue
            left = tr[y[tr] == a]
            right = tr[y[tr] == b]
            if min(len(left), len(right)) < 8:
                continue
            bank = np.r_[left, right]
            # Both classes receive equal total weight; shrink rare classes.
            w = np.where(y[bank] == a, len(left), len(right)) * 2 / len(bank)
            z = np.where(y[bank] == a, 1.0, -1.0).astype(np.float32)
            diff = X[:, a] - X[:, b]
            d = diff[bank]
            mid = (d[: len(left)].mean(0) + d[len(left) :].mean(0)) * 0.5
            scale = d.std(0).clip(min=0.001)
            A = np.clip((d - mid) / scale, -4, 4)
            B = np.clip((diff[ask] - mid) / scale, -4, 4)
            reg = A.T @ (A / w[:, None]) + np.eye(A.shape[1]) * len(bank)
            margins[ask, 0] = B @ solve(reg, A.T @ (z / w), assume_a="pos")
            base = K[np.ix_(bank, bank)]
            base.flat[:: len(bank) + 1] += 0.45 * w
            margins[ask, 1] = K[np.ix_(ask, bank)] @ solve(base, z, assume_a="pos")
            applied[ask] += 1
    assert applied.max() == 1 and np.isfinite(margins).all()
    print("pairs", len(distinct), "evaluated", int(applied.sum()))
    ix = np.arange(len(y))
    first, second = pairs.T
    gap = np.log((prior[ix, first] + 1e-10) / (prior[ix, second] + 1e-10))
    # Positive margins favor the current runner-up.
    margins *= np.where(first < second, -1.0, 1.0)[:, None]
    outputs = {}
    for name, value in [
        ("signals", margins[:, 0]),
        ("semantic", margins[:, 1]),
        ("consensus", margins.mean(1)),
    ]:
        for soft in (False, True):
            score = prior.copy()
            favor = (value > 0.30) & (gap < 2.5 * value)
            if name == "consensus":
                favor &= margins.min(1) > 0
            if soft:
                # Reserve the original top two positions and rescale their confidence.
                strength = np.clip(0.7 * gap - 1.6 * value, -12, 12)
                if name == "consensus":
                    strength = np.where(margins.prod(1) > 0, strength, gap)
                strength = np.where(applied, strength, gap)
                mass = prior[ix, first] + prior[ix, second]
                major = mass / (1 + np.exp(-np.abs(strength)))
                score[ix, first] = np.where(strength >= 0, major, mass - major)
                score[ix, second] = np.where(strength >= 0, mass - major, major)
            else:
                r = ix[favor]
                score[r, first[r]] = prior[r, second[r]]
                score[r, second[r]] = prior[r, first[r]]
            outputs[name + ("_soft" if soft else "_swap")] = score
    return outputs


def main():
    s = np.load(D / "signals.npz")
    prior = np.load(D / "cvbias.npz")["inclusive"]
    out = fit(s, prior)
    np.savez(D / "cvduel.npz", **out)
    # Evaluation only; stability outcomes were unavailable to the specialists.
    _, stable = load()
    first, keep = selection(s, prior)
    y = s["y"]
    from research.goal90.offline_goal90_topics import score

    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    report = {}
    changes = {}
    for name, p in out.items():
        pred, after = selection(s, p)
        assert np.array_equal(pred == 17, first == 17)
        if name.endswith("_swap"):
            assert np.array_equal(keep, after)
        report[name] = score(s, p, music)
        fixed = keep & after & (first != y) & (pred == y)
        harm = keep & after & (first == y) & (pred != y)
        changes[name] = dict(
            fixed=int(fixed.sum()),
            lost=int(harm.sum()),
            stable_fixed=int((stable & fixed).sum()),
            stable_lost=int((stable & harm).sum()),
            moved=int((after & ~keep).sum()),
        )
        print(name, report[name]["1800"]["hits"], changes[name])
    (D / "cvduel.json").write_text(json.dumps(report, indent=2))
    (D / "duel-effects.json").write_text(json.dumps(changes, indent=2))
    print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
