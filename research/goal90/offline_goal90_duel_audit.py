"""Audit fixed-selection candidate comparisons, including channel-resampled uncertainty."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_stable_ranks import load, selection
from research.goal90.offline_goal90_robust import refs
import numpy as np
import json


def main():
    s, stable = load()
    reference = refs()
    y = reference[:, 0]
    g = s["groups"]
    p = np.load(D / "cvbias.npz")["inclusive"]
    o, keep = selection(s, p)
    assert sum(keep & (o == y)) == 1435
    audit = json.loads((D / "audit.json").read_bytes())["methods"]
    results = {}
    counts = np.bincount(g[keep], minlength=395)
    for k in [
        "cvbias/inclusive",
        "cvduel/semantic_swap",
        "cvtournament/direct3",
        "cvtournament/round3",
        "cvtournament/round5",
        "cvrobust/unanimous",
        "cvrobust/soft",
        "cvrobust/discount",
    ]:
        file, name = k.split("/")
        q = np.load(D / (file + ".npz"))[name]
        pred, used = selection(s, q)
        assert np.array_equal(keep, used)
        assert np.array_equal(q.max(1), p.max(1))
        correct = (pred[:, None] == reference) & keep[:, None]
        assert int(correct[:, 0].sum()) == audit[k]["hits"]
        fix = keep & (o != y) & (pred == y)
        lost = keep & (o == y) & (pred != y)
        assert int(fix.sum() - lost.sum()) == audit[k]["hits"] - 1435
        diff = np.bincount(g[fix], minlength=395) - np.bincount(g[lost], minlength=395)
        rng = np.random.default_rng(20261215)
        sampled = []
        for _ in range(100):
            idx = rng.integers(0, 395, (100, 395))
            sampled.extend(100 * diff[idx].sum(1) / counts[idx].sum(1))
        interval = np.percentile(sampled, [2.5, 97.5]).round(2).tolist()
        row = dict(
            correct=correct.sum(0).tolist(),
            fixed=int(fix.sum()),
            lost=int(lost.sum()),
            stable_corrected=int((fix & stable).sum()),
            stable_lost=int((lost & stable).sum()),
            changed=int((keep & (pred != o)).sum()),
            stable_remaining=int((keep & stable & (pred != y)).sum()),
            gain_channels=int((diff > 0).sum()),
            loss_channels=int((diff < 0).sum()),
            interval=interval,
        )
        print(
            k, row["correct"], row["fixed"], row["lost"], row["stable_remaining"], row["interval"]
        )
        results[k] = row
    (D / "duel-audit.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
