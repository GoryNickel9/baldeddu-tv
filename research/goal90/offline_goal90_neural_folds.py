"""Paired leave-two-fold-out scores for the neural expert; development videos only."""

from research.paths import GOAL_CODE
from research.goal90.offline_goal90_network import D, data, train, predict, init, folds, check
import numpy as np
from itertools import combinations
import hashlib, time, resource


def main():
    check()
    start = time.monotonic()
    x, y, leaf, family, s = data()
    n = len(x) - 2000
    g = s["groups"]
    fold = np.load(D / "candidate-folds/design.npz")["fold"]
    for i, (tr, te) in enumerate(folds(g)):
        assert np.array_equal(te, np.flatnonzero(fold == i))
    output = D / "neural-folds"
    output.mkdir(exist_ok=True)
    sig = hashlib.sha256(
        open(__file__, "rb").read() + (GOAL_CODE / "offline_goal90_network.py").read_bytes()
    )
    for item in (x, y, leaf, g, fold, family):
        sig.update(np.ascontiguousarray(item))
    digest = sig.hexdigest()
    for seed in range(20261216, 20261221):
        dest = output / f"{seed}.npz"
        if dest.exists():
            with np.load(dest) as d:
                assert d["digest"] == digest
            continue
        initial = init(x.shape[1], 128, len(family), seed)
        pre = train(initial, x, y, leaf, np.arange(n), 9, 0.002, 0.6, 1.0, seed)
        full = np.empty((2000, 2, 26), dtype="f")
        for tr, te in folds(g):
            tuned = train(pre, x, y, leaf, tr + n, 5, 0.00075, 0.6, 1.0, seed)
            full[te] = np.stack(predict(tuned, x[n + te], family), axis=1)
        with np.load(D / f"network-{seed}.npz") as prev:
            assert np.array_equal(prev["joint"], full[:, 0, :25])
            assert np.array_equal(prev["aggregate"], full[:, 1, :25])
        results = {}
        for i, j in combinations(range(5), 2):
            mask = (fold == i) | (fold == j)
            tr, te = np.flatnonzero(~mask), np.flatnonzero(mask)
            assert not set(g[tr]) & set(g[te])
            tuned = train(pre, x, y, leaf, tr + n, 5, 0.00075, 0.6, 1.0, seed)
            pred = np.stack(predict(tuned, x[n + te], family), axis=1)
            assert np.isfinite(pred).all() and np.allclose(pred.sum(2), 1)
            results[f"{i}-{j}"] = pred
        np.savez(output / "tmp.npz", digest=digest, fold=fold, full=full, **results)
        (output / "tmp.npz").replace(dest)
        print(
            seed,
            round(time.monotonic() - start, 1),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            flush=True,
        )


if __name__ == "__main__":
    main()
