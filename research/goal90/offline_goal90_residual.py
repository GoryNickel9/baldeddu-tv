"""Learn multiclass corrections to held-out logits with a regularized kernel."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_candidate_rank import predictions
from research.goal90.offline_goal90_duel import kernel
from research.goal90.offline_goal90_robust import refs
import numpy as np
from scipy.special import softmax
import json


def fit(K, tr, te, offset, target):
    # Regularized kernel logistic gradient descent in the dual.
    train = K[np.ix_(tr, tr)]
    test = K[np.ix_(te, tr)]
    step = 1 / (1 + 0.5 * np.abs(train).sum(1).max())
    beta = np.zeros_like(target, dtype="f")
    for _ in range(90):
        prob = softmax(offset + train @ beta, axis=1)
        beta += step * (target - prob - beta)
    return test @ beta


def main():
    s = dict(np.load(D / "signals.npz"))
    prior = np.load(D / "cvcandidate.npz")["blend"]
    y, g = s["y"], s["groups"]
    t = refs()
    assert np.array_equal(t[:, 0], y)
    old, keep = selection(s, prior)
    base = kernel(s)
    identity = np.eye(26, dtype="f")
    fold = np.load(D / "candidate-folds/design.npz")["fold"]
    corrected = {k: np.zeros_like(prior) for k in ["context", "joint", "soft"]}
    for i, (tr, te) in enumerate(folds(g)):
        assert np.array_equal(te, np.flatnonzero(fold == i))
        assert not set(g[tr]) & set(g[te])
        p = predictions(i).astype("f")
        p = np.column_stack([p, np.maximum(0.01, 1 - p.sum(1))])
        logits = np.log(p.clip(min=1e-6))
        v = np.sqrt(p / p.sum(1, keepdims=True))
        overlap = v @ v.T
        mixed = base * (0.4 + 1.6 * overlap) + 0.18 * overlap**2
        for key in corrected:
            target = identity[t[tr]].mean(1) if key == "soft" else identity[y[tr]]
            delta = fit(base if key == "context" else mixed, tr, te, logits[tr], target)
            corrected[key][te] = prior[te] * np.exp(delta[:, :25])
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    reports = {}
    effects = {}
    outputs = {}
    for key, p in corrected.items():
        # Keep the music veto and the accepted videos unchanged in the paired test.
        illegal = (old == 17) | (p.argmax(1) == 17)
        p[illegal] = prior[illegal]
        outputs[key] = p
        fixed = p * (prior.max(1) / p.max(1).clip(min=1e-12))[:, None]
        assert np.array_equal(selection(s, fixed)[1], keep)
        outputs[key + "_fixed"] = fixed
    for key, p in outputs.items():
        new, sel = selection(s, p)
        reports[key] = score(s, p, music)
        common = sel & keep
        effects[key] = [
            int(m.sum())
            for m in (
                common & (old != y) & (new == y),
                common & (old == y) & (new != y),
                sel & ~keep & (new == y),
                keep & ~sel & (old == y),
            )
        ]
        a, b, c, d = effects[key]
        hits = reports[key]["1800"]["hits"]
        assert hits == int((keep & (old == y)).sum()) + a - b + c - d
        print(key, hits, effects[key])
    np.savez(D / "cvresidual.npz", **outputs)
    (D / "cvresidual.json").write_text(json.dumps(reports, indent=2))
    (D / "residual-analysis.json").write_text(json.dumps(effects, indent=2))


if __name__ == "__main__":
    main()
