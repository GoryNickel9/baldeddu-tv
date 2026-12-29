"""Audit a fixed development pilot without extrapolation to other videos."""

from research.paths import GOAL_CODE
from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_yesno import F, make, pick, SHA
from research.goal90.offline_goal90_stable_ranks import selection
import numpy as np
from pathlib import Path
import math, json, hashlib


def main():
    directory = F / (F / "current-yn").read_text().strip()
    plan = json.loads((directory / "plan.json").read_bytes())
    signature = hashlib.sha256(
        (SHA + json.dumps(make()) + (GOAL_CODE / "offline_goal90_yesno.py").read_text()).encode()
    ).hexdigest()
    assert plan["digest"] == signature
    all_idx, top, names = pick()
    assert all_idx == plan["ids"]
    n = plan["sample"]
    assert n == 96 and len(all_idx) == 600
    rows = [json.loads((directory / f"{j}.json").read_bytes()) for j in range(n)]
    ix = np.array([r["index"] for r in rows])
    assert np.array_equal(ix, all_idx[:n])
    s = np.load(D / "signals.npz")
    q = np.load(D / "cvhard.npz")["neighbors"]
    before, keep = selection(s, q)
    assert keep[ix].all() and np.array_equal(before[ix], top[ix, 0])
    y = s["y"][ix]
    old = before[ix] == y
    other = top[ix, 1] == y
    prob = np.array([r["probs"] for r in rows])
    assert prob.shape == (n, 2, 2) and np.isfinite(prob).all() and (prob >= 0).all()
    assert (prob.sum(2) > 0).all()
    cond = prob / prob.sum(2, keepdims=True)
    yes = cond[:, :, 0]
    accepted = yes > 0.5
    same = accepted[:, 0] == accepted[:, 1]
    summary = {}
    for name, change in [
        ("baseline", np.zeros(n, bool)),
        ("relative", yes[:, 1] > yes[:, 0]),
        ("unique", ~accepted[:, 0] & accepted[:, 1]),
        ("strict", (yes[:, 1] > 0.8) & (yes[:, 0] < 0.2)),
    ]:
        good = int((change & other).sum())
        bad = int((change & old).sum())
        correct = int(np.where(change, other, old).sum())
        assert correct == int(old.sum()) + good - bad
        summary[name] = dict(correct=correct, changes=int(change.sum()), fixed=good, lost=bad)
    mem = np.vstack([np.array(json.loads(p.read_bytes())) for p in directory.glob("memory-*.json")])
    elapsed = [r["elapsed"] for r in rows]
    metrics = dict(
        n=n,
        channels=len(np.unique(s["groups"][ix])),
        out_of_pair=int((~old & ~other).sum()),
        both_yes=int(accepted.all(1).sum()),
        neither=int((~accepted).all(1).sum()),
        different=int((~same).sum()),
        seconds=round(sum(elapsed), 2),
        median=round(float(np.median(elapsed)), 3),
        p95=round(float(np.percentile(elapsed, 95)), 3),
        peak_mib=round(float(mem[:, 0].max() / 1024), 1),
        max_c=round(float(mem[:, 1].max() / 1000), 1),
        low_mass=int((prob.sum(2) < 0.5).sum()),
        methods=summary,
    )
    print(metrics)
    (D / "yesno-audit.json").write_text(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
