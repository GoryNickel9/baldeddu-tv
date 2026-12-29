"""Audit disjoint confidence strata with a single frozen development score matrix."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_stable_ranks import load, selection
import numpy as np, json

s, stable = load()
p = np.load(D / "cvhard.npz")["neighbors"]
pred, keep = selection(s, p)
y = s["y"]
ix = np.flatnonzero(keep)
top = p.argsort(axis=1)[:, ::-1]
gap = np.log(
    np.take_along_axis(p, top[:, :1], axis=1).ravel().clip(min=1e-10)
    / np.take_along_axis(p, top[:, 1:2], axis=1).ravel().clip(min=1e-10)
)
order = ix[np.argsort(gap[ix], kind="stable")]
report = []
for group in np.split(order, 3):
    errors = group[y[group] != pred[group]]
    r = dict(
        n=len(group),
        errors=len(errors),
        runner_up=int(((y[errors] == top[errors, 1]) & (y[errors] != 17)).sum()),
        stable=int(stable[errors].sum()),
        unavailable=int(np.isin(y[errors], [17, 25]).sum()),
        channels=len(set(s["groups"][group])),
    )
    report.append(r)
    print(r)
assert sum(r["errors"] for r in report) == 356 and sum(r["stable"] for r in report) == 163
assert sum(r["runner_up"] for r in report) == 159
bounds = []
for k in range(1, 6):
    eligible = ~s["veto"] & (s["category"] != 10) & (y != 17)
    ok = (top[:, :k] == y[:, None]).any(1) & eligible
    bounds.append([k, int(sum(ok & keep)), int(sum(ok))])
assert bounds[:3] == [[1, 1444, 1474], [2, 1603, 1656], [3, 1649, 1713]]
(D / "margin-bounds.json").write_text(json.dumps(bounds))
(D / "margin-strata.json").write_text(json.dumps(report, indent=2))
