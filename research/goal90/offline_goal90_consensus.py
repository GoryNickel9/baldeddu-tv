"""Lightweight comparison of fixed aggregation rules on Raspberry development folds."""

from research.goal90.offline_goal90_host import ROOT, D
import numpy as np
import json
import resource


def candidates():
    # Weight a family once, regardless of how many ablations were measured.
    methods = [
        ("cvtopics", "words"),
        ("cvhistory", "history"),
        ("cvpair", "linear"),
        ("cvrepeat", "stable_weight"),
        ("cvcontext", "item_and_channel"),
        ("cvdetails", "details"),
        ("cvcombined", "combined"),
        ("cvcombined", "rich"),
        ("cvhybrid", "all"),
        ("cvrepeatsem", "both_votes"),
        ("cvcontextsem", "extended"),
    ]
    mats = []
    for stem, key in methods:
        with np.load(D / (stem + ".npz"), allow_pickle=False) as f:
            x = f[key]
        assert x.shape == (2000, 25) and np.isfinite(x).all()
        mats.append(x)
    raw = np.stack(mats)
    prob = raw / np.maximum(raw.sum(axis=2, keepdims=True), 1e-10)
    consensus = np.eye(25)[raw.argmax(2)].mean(0)
    sem = prob[-5:].mean(0)
    general = prob.mean(0)
    root = np.sqrt(np.load(D / "cvcombined.npz")["mean"])
    second = np.sort(root, axis=1)[:, -2, None]
    return {
        "vote": 0.25 * consensus + 0.75 * general,
        "semantic": 0.65 * sem + 0.35 * general,
        "margin": root / (1 + second),
        "support": root * (0.7 + 0.3 * consensus),
        "average": root * 0.5 + sem * 0.25 + general * 0.25,
    }


def main():
    predictions = candidates()
    d = np.load(D / "signals.npz")
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]
    music = np.array([str(labels[k]) == "117" for k in keys])
    y = d["y"]
    report = {}
    for name, p in predictions.items():
        out = p.argmax(1)
        valid = np.flatnonzero(~d["veto"] & (d["category"] != 10) & (out != 17))
        rank = valid[np.argsort(-p[valid].max(axis=1), kind="stable")]
        report[name] = {}
        for size in (800, 1000, 1200, 1400, 1600, 1800):
            ix = rank[:size]
            hit = out[ix] == y[ix]
            report[name][str(size)] = {
                "n": len(ix),
                "hits": int(hit.sum()),
                "agreement": round(float(hit.mean()), 5),
                "music": int(music[ix].sum()),
            }
        print(name, report[name]["1800"])
    (D / "cvconsensus.json").write_text(json.dumps(report, indent=2))
    np.savez_compressed(D / "cvconsensus.npz", **predictions)
    print("peak KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
