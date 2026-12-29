"""Paired counterfactuals, preserving music vetoes, confidence and accepted video set."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_robust import refs
from research.goal90.offline_goal90_topics import score
from scipy.linalg import solve
import json, numpy as np, hashlib


def unit(x):
    return x / np.linalg.norm(x, axis=1, keepdims=True).clip(min=1e-6)


def classify(x, tr, te, y, alternate=None):
    target = np.eye(26, dtype="f")[y[tr]]
    mu = target.mean(0)
    K = x[tr] @ x[tr].T
    K *= 0.6 + 0.4 * K
    K.flat[:: len(tr) + 1] += 0.5
    q = x[te] if alternate is None else alternate[te]
    sim = q @ x[tr].T
    return mu + (sim * (0.6 + 0.4 * sim)) @ solve(K, target - mu, assume_a="pos")


def main():
    s = dict(np.load(D / "signals.npz"))
    p = np.load(D / "cvcoverage.npz")["previous"]
    orig, keep = selection(s, p)
    y, g = s["y"], s["groups"]
    data = np.load(D / "masked-terms.npz")
    assert data["digest"] == hashlib.sha256((D / "public.json").read_bytes()).hexdigest()
    outputs = {}
    details = {}
    t = refs()
    same = (t == t[:, :1]).all(1)
    groups = {}
    possible = keep & (orig == y)
    direct = {}
    for name in ["format", "audience", "both", "series", "all"]:
        ids = data[name]
        changed = ids >= 0
        clean = s["emb"].copy()
        clean[changed] = data["emb"][ids[changed]]
        baseline = np.zeros((len(y), 26))
        perturbed = np.zeros_like(baseline)
        separated = np.zeros_like(baseline)
        for tr, te in folds(g):
            center = s["emb"][tr].mean(0)
            x = unit(s["emb"] - center)
            short = unit(clean - center)
            baseline[te] = classify(x, tr, te, y)
            perturbed[te] = classify(x, tr, te, y, short)
            split = np.column_stack([short, 0.5 * (x - short)])
            separated[te] = classify(unit(split), tr, te, y)
        assert np.allclose(baseline[~changed], perturbed[~changed])
        active = keep & changed
        groups[name] = [
            int(mask.sum())
            for mask in (
                changed,
                active,
                active & (orig != y),
                active & ~same,
                active & (baseline.argmax(1) != perturbed.argmax(1)),
            )
        ]
        for kind, other in [("remove", perturbed), ("split", separated)]:
            direct_pred = other[:, :25].argmax(1)
            possible |= active & (direct_pred == y) & (direct_pred != 17)
            new_hits = active & (direct_pred == y) & (direct_pred != 17)
            old_hits = active & (orig == y)
            direct[kind + "_" + name] = [
                int((new_hits & ~old_hits).sum()),
                int((old_hits & ~new_hits).sum()),
            ]
            # Perturb only candidate order. No selection change, and no effect on untouched titles.
            delta = other[:, :25] - baseline[:, :25]
            scores = np.log(p.clip(min=1e-12)) + 2 * delta
            scores[:, 17] = -np.inf
            choice = scores.argmax(1)
            use = changed & (choice != orig) & (orig != 17)
            i = np.flatnonzero(use)
            new = p.copy()
            new[i, orig[i]], new[i, choice[i]] = p[i, choice[i]], p[i, orig[i]]
            pred, kept = selection(s, new)
            assert np.array_equal(kept, keep)
            assert np.array_equal(pred[~changed], orig[~changed])
            assert np.array_equal(new.max(1), p.max(1))
            fixed = keep & (pred == y) & (orig != y)
            lost = keep & (pred != y) & (orig == y)
            key = kind + "_" + name
            outputs[key] = new
            details[key] = [
                int(mask.sum()) for mask in (keep & use, fixed, lost, fixed & same, lost & same)
            ]
    truth = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([truth[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    reports = {key: score(s, a, music) for key, a in outputs.items()}
    for key, v in details.items():
        assert reports[key]["1800"]["hits"] == int((keep & (orig == y)).sum()) + v[1] - v[2]
    unaffected = keep & ~(data["all"] >= 0)
    unchanged = int((unaffected & (orig != y)).sum())
    assert unchanged + groups["all"][2] == 353
    ceiling = int(possible.sum())
    print("direct", direct, "ceiling", ceiling, "unchanged", unchanged)
    print(groups)
    print(details)
    np.savez(D / "cvmasked.npz", **outputs)
    (D / "cvmasked.json").write_text(json.dumps(reports, indent=2))
    (D / "masked-analysis.json").write_text(
        json.dumps(
            dict(
                groups=groups, details=details, direct=direct, ceiling=ceiling, unchanged=unchanged
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
