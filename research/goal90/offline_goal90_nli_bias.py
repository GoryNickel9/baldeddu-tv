"""Cross-fitted category-wise calibration of title entailment; no outcome used for calibration."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
import numpy as np
import json


def main():
    s = np.load(D / "signals.npz")
    y = s["y"]
    u = ROOT / "unseen2000"
    labels = json.loads((u / "labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(u / "query.npz")["keys"]])
    z = np.load(D / "nli/predictions.npz")
    q = z["choices"]
    a = z["logits"]
    score = np.stack(
        [a[:, :, 0] - a[:, :, 2], a[:, :, 0] - np.logaddexp(a[:, :, 1], a[:, :, 2])], axis=2
    )
    dev = score - score.mean(1, keepdims=True)
    relative = np.zeros_like(score)
    for tr, te in folds(s["groups"]):
        for j in range(25):
            values = dev[tr][q[tr] == j]
            assert len(values) > 0
            idx, col = np.where(q[te] == j)
            relative[te[idx], col] = (dev[te[idx], col] - values.mean(0)) / values.std(0).clip(
                min=0.15
            )
    prior = np.load(D / "cvlate.npz")["aligned_blend"]
    rows = np.arange(len(y))
    permitted = ~s["veto"] & (s["category"] != 10)
    eligible = permitted & (y != 17) & (y != 25)
    report = {}
    outputs = {}
    stats = {}
    for name, p in [
        ("raw", score[:, :, 0]),
        ("neutral", score[:, :, 1]),
        ("centered", relative[:, :, 0]),
        ("inclusive", relative[:, :, 1]),
    ]:
        winner = q[rows, p.argmax(1)]
        stats[name] = dict(
            correct=int(((winner == y) & eligible).sum()),
            dominant=int(np.bincount(winner[eligible]).max()),
        )
        print(name, stats[name])
        if name in ("raw", "neutral"):
            continue
        support = np.zeros_like(prior)
        support[rows[:, None], q] = np.clip(p, -2, 2)
        out = prior * np.exp(0.25 * support)
        pred = out.argmax(1)
        ix = np.flatnonzero(permitted & (pred != 17))
        rank = ix[np.argsort(-out[ix].max(1), kind="stable")]
        metric = {}
        for n in (1000, 1400, 1600, 1800):
            use = rank[:n]
            hits = int((y[use] == pred[use]).sum())
            metric[str(n)] = dict(
                n=len(use), hits=hits, music=int(music[use].sum()), agreement=hits / len(use)
            )
        report[name] = metric
        outputs[name] = out
        print(name, metric["1800"])
    np.savez(D / "cvbias.npz", **outputs)
    (D / "cvbias.json").write_text(json.dumps(report, indent=2))
    (D / "nli/bias.json").write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
