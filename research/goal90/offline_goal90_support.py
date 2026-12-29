"""Retrospective sample-support audit, grouped bootstrap conditional on fixed folds."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_stable_ranks import load, selection
from research.goal90.offline_goal90_ambiguity import folds
import numpy as np
import json


def main():
    s, stable = load()
    first, keep = selection(s, np.load(D / "cvcandidate.npz")["blend"])
    y, g = s["y"], s["groups"]
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]
    truth = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    leaf = np.array([truth[k] for k in keys])
    support = np.full(len(g), -1)
    for tr, te in folds(g):
        for code in np.unique(leaf[te]):
            support[te[leaf[te] == code]] = len(set(g[tr][leaf[tr] == code]))
    assert (support >= 0).all()
    rows = []
    arrays = []
    for lo, hi in [(0, 5), (5, 11), (11, np.inf)]:
        m = stable & keep & (support >= lo) & (support < hi)
        errors = m & (first != y)
        rows.append([len(set(g[m])), int(m.sum()), int(errors.sum())])
        arrays.extend(np.bincount(g[a], minlength=len(set(g))) for a in (m, errors))
    assert sum(row[2] for row in rows) == int((stable & keep & (first != y)).sum())
    counts = np.stack(arrays, axis=1)
    rng = np.random.default_rng(20261216)
    draws = []
    for _ in range(100):
        sample = counts[rng.integers(len(counts), size=(100, len(counts)))].sum(1)
        assert np.all(sample[:, [0, 4]] > 0)
        draws.extend(100 * (sample[:, 1] / sample[:, 0] - sample[:, 5] / sample[:, 4]))
    band = np.percentile(draws, [2.5, 97.5]).round(2).tolist()
    with np.load(D / "cvterms.npz") as data:
        votes = np.stack([data[k].argmax(1) for k in ["pooled", "peak", "terms"]], axis=1)
    change = keep & (votes == votes[:, :1]).all(1) & (votes[:, 0] != 17) & (votes[:, 0] != first)
    summary = dict(
        rows=rows,
        ci=band,
        changes=int(change.sum()),
        fixed=int((change & (votes[:, 0] == y)).sum()),
        lost=int((change & (first == y)).sum()),
    )
    print(summary)
    (D / "support-analysis.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
