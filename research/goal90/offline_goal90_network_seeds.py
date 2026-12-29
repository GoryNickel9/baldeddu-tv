"""Predefined five-seed comparison. Same folds and labels for each initialization."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_stable_ranks import selection
import numpy as np
import json


def main():
    s = dict(np.load(D / "signals.npz"))
    y, g = s["y"], s["groups"]
    truth = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([truth[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])

    def hits(p):
        a, b = selection(s, p)
        return b & (a == y)

    with np.load(D / "network-scores.npz") as data:
        methods = data.files
    seeds = {key: [] for key in methods}
    outputs = {}
    for seed in range(20261216, 20261221):
        with np.load(D / f"network-{seed}.npz") as data:
            assert set(data.files) == set(methods)
            for key in methods:
                p = data[key]
                seeds[key].append(int(hits(p).sum()))
                outputs.setdefault(key, np.zeros_like(p, dtype=float))
                outputs[key] += p / 5
    reports = {key: score(s, p, music) for key, p in outputs.items()}
    compare = {}
    for left, right in [
        ("single", "aggregate"),
        ("fine", "aggregate"),
        ("single_mix", "aggregate_mix"),
        ("fine_mix", "aggregate_mix"),
        ("best", "combined_mix"),
    ]:
        a = hits(outputs[left] if left != "best" else np.load(D / "cvcoverage.npz")["previous"])
        b = hits(outputs[right])
        diff = np.bincount(g, weights=b.astype(int) - a.astype(int))
        rng = np.random.default_rng(20261216)
        sample = np.array(
            [diff[rng.integers(len(diff), size=(100, len(diff)))].sum(1) for _ in range(100)]
        )
        compare[left + "_" + right] = [
            int(diff.sum()),
            *np.percentile(sample, [2.5, 97.5]).tolist(),
        ]
    for k, item in reports.items():
        assert item["1800"]["hits"] == int(hits(outputs[k]).sum())
        print(k, seeds[k], item["1800"]["hits"])
    print(compare)
    np.savez(D / "cvseeds.npz", **outputs)
    (D / "cvseeds.json").write_text(json.dumps(reports, indent=2))
    (D / "seeds-analysis.json").write_text(json.dumps(dict(seeds=seeds, compare=compare), indent=2))


if __name__ == "__main__":
    main()
