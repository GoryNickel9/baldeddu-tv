"""Descriptive paired channel bootstrap at fixed development decisions. No retraining."""

from research.goal90.offline_goal90_host import ROOT, D
import numpy as np
import json


def main():
    s = np.load(D / "signals.npz")
    g = s["groups"]
    y = s["y"]
    keys = np.load(ROOT / "unseen2000/predictions.npz")["keys"]
    labels = json.loads((D / "repeat/labels.json").read_bytes())
    parent = json.loads((ROOT / "corpus/catalog.json").read_bytes())["parents"]
    y2 = np.array(
        [
            25 if labels[k] in (0, 118) else list(s["names"]).index(parent[str(labels[k])][2:])
            for k in keys
        ]
    )
    a = json.loads((D / "audit.json").read_bytes())["methods"]
    results = []
    for name in ["cvcombined/mean", "cvbank/control_log", "cvbank/extended_log"]:
        f, m = name.split("/")
        p = np.load(D / (f + ".npz"))[m]
        pred = p.argmax(1)
        ix = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (pred != 17))
        use = ix[np.argsort(-p[ix].max(1), kind="stable")[:1800]]
        hits = np.bincount(g[use], weights=pred[use] == y[use], minlength=395)
        counts = np.bincount(g[use], minlength=395)
        assert int(hits.sum()) == a[name]["hits"] and counts.sum() == 1800
        results.extend([hits, counts])
        if m == "control_log":
            miss = use[y[use] != pred[use]]
            errors = counts - hits
            report = dict(
                misses=len(miss),
                changed_reference=int((y[miss] != y2[miss]).sum()),
                alternate_support=int((y2[miss] == pred[miss]).sum()),
                channels_with_errors=int((errors > 0).sum()),
                channels_used=int((counts > 0).sum()),
                top40=int(np.sort(errors)[-40:].sum()),
                all_wrong_3=int(((counts >= 3) & (hits == 0)).sum()),
            )
    rng = np.random.default_rng(20261215)
    A = np.array(results).T
    draws = []
    for _ in range(100):
        b = A[rng.integers(0, 395, (100, 395))].sum(1)
        draws.append(b[:, ::2] / b[:, 1::2])
    old, control, new = np.concatenate(draws).T
    for name, x in [
        ("control", control),
        ("effect_blend", control - old),
        ("effect_labels", new - control),
    ]:
        report[name] = np.percentile(x * 100, [2.5, 97.5]).round(2).tolist()
    report.update(seed=20261215, replicates=10000)
    print(report)
    (D / "channel-bootstrap.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
