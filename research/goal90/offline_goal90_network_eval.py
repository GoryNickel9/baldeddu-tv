"""Paired effects on development channels for the neural taxonomy classifier."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_stable_ranks import selection
import numpy as np
import json


def main():
    s = dict(np.load(D / "signals.npz"))
    prior = np.load(D / "cvcoverage.npz")["previous"]
    original, keep = selection(s, prior)
    y, g = s["y"], s["groups"]
    truth = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([truth[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    raw = dict(np.load(D / "network-scores.npz"))
    audit = {}
    reports = {}
    hit = {}
    for name, p in raw.items():
        pred, used = selection(s, p)
        hit[name] = used & (pred == y)
        reports[name] = score(s, p, music)
        assert hit[name].sum() == reports[name]["1800"]["hits"]
    for name, p in raw.items():
        ref = "single_mix" if name.endswith("_mix") else "single"
        diff = np.bincount(g, weights=hit[name].astype(int) - hit[ref].astype(int))
        rng = np.random.default_rng(20261216)
        sample = np.array(
            [diff[rng.integers(len(diff), size=(100, len(diff)))].sum(1) for _ in range(100)]
        )
        gained = int((hit[name] & ~hit[ref]).sum())
        lost = int((hit[ref] & ~hit[name]).sum())
        audit[name] = [
            int(hit[name].sum()),
            gained,
            lost,
            *np.percentile(sample, [2.5, 97.5]).tolist(),
        ]
        print(name, audit[name])
    np.savez(D / "cvnetwork.npz", **raw)
    (D / "cvnetwork.json").write_text(json.dumps(reports, indent=2))
    (D / "network-analysis.json").write_text(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
