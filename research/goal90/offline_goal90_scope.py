"""Retrospective ceilings at the fixed 1800 current decisions. No model selection."""

from research.goal90.offline_goal90_host import D
from research.goal90.offline_goal90_stable_ranks import selection
import numpy as np
import json


def main():
    s = dict(np.load(D / "signals.npz"))
    p = np.load(D / "cvcoverage.npz")["previous"]
    original, keep = selection(s, p)
    candidates = np.argsort(-p, axis=1, kind="stable")
    rank = np.flatnonzero(keep)
    rank = rank[np.argsort(-p[rank].max(1), kind="stable")]
    y = s["y"]
    correct = original == y
    ceiling = {}
    for n in (400, 600, 800, 1000, 1200, 1500, 1800):
        ix = rank[-n:]
        fixed = correct[rank[:-n]].sum()
        maxes = []
        for k in (1, 2, 3, 5, 10, 25):
            recoverable = (candidates[ix, :k] == y[ix, None]).any(1) & (y[ix] != 17)
            maxes.append(int(fixed + recoverable.sum()))
        assert maxes[0] == 1447 and np.all(np.diff(maxes) >= 0)
        ceiling[n] = maxes
    assert ceiling[600][2] == 1585
    assert np.all(np.diff(np.array(list(ceiling.values())), axis=0) >= 0)
    print(ceiling)
    (D / "scope-ceilings.json").write_text(json.dumps(ceiling, indent=2))


if __name__ == "__main__":
    main()
