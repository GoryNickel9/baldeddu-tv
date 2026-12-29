"""Descriptive analysis only. Never provide these reference-based strata to a classifier."""

from research.goal90.offline_goal90_host import ROOT, D
import json
import numpy as np


def main():
    s = np.load(D / "signals.npz")
    y = s["y"]
    g = s["groups"]
    k = np.load(ROOT / "unseen2000/query.npz")["keys"]
    repeated = json.loads((D / "repeat/labels.json").read_bytes())
    parent = json.loads((ROOT / "corpus/catalog.json").read_bytes())["parents"]
    y2 = np.array(
        [
            25 if repeated[i] in (0, 118) else list(s["names"]).index(parent[str(repeated[i])][2:])
            for i in k
        ]
    )
    p = np.load(D / "cvbank.npz")["control_log"]
    a = p.argmax(1)
    valid = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (a != 17))
    ix = valid[np.argsort(-p[valid].max(1), kind="stable")[:1800]]

    def stratum(group):
        vals = set(y[group == g])
        substantive = vals - {17, 25}
        if len(vals) == 1:
            return "single"
        if len(substantive) <= 1:
            return "uncertain"
        stable = set(y[(group == g) & (y == y2)]) - {17, 25}
        if len(stable) >= 2:
            return "confirmed_multi"
        return "unstable_multi"

    groups = np.array([stratum(i) for i in range(g.max() + 1)])
    report = {}
    for key in sorted(set(groups)):
        selection = ix[groups[g[ix]] == key]
        misses = selection[a[selection] != y[selection]]
        report[key] = dict(
            channels=len(set(g[selection])),
            decisions=len(selection),
            errors=len(misses),
            ambiguous=int(np.isin(y[misses], [17, 25]).sum()),
            changed=int((y[misses] != y2[misses]).sum()),
            stable_errors=int((y[misses] == y2[misses]).sum()),
        )
        print(key, report[key])
    assert sum(r["decisions"] for r in report.values()) == 1800
    assert sum(r["errors"] for r in report.values()) == 366
    assert sum(r["changed"] for r in report.values()) == 138
    assert sum(r["channels"] for r in report.values()) == 376
    (D / "channel-strata.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
