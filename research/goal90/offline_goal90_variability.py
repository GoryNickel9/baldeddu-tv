"""Audit only. Never expose batch placement, repeated targets or labels to a predictor."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_robust import refs
from collections import Counter
import json, numpy as np, subprocess
from itertools import combinations


def read(file):
    return json.loads(file.read_bytes())


def main():
    subprocess.run(["sha256sum", "--quiet", "-c", D / "third/frozen.sha256"], check=True)
    s = dict(np.load(D / "signals.npz"))
    pred, keep = selection(s, np.load(D / "cvcoverage.npz")["previous"])
    keys = list(np.load(ROOT / "unseen2000/query.npz")["keys"])
    order = {k: i for i, k in enumerate(keys)}
    outcomes = refs()
    leaf = []
    slots = []
    for path in [ROOT / "unseen2000", D / "repeat", D / "third"]:
        pool = read(path / "pool.json")
        labels = read(path / "labels.json")
        assert pool == read(ROOT / "unseen2000/pool.json") and list(pool) == list(labels)
        replies = []
        for f in path.glob("?" * 64 + ".json"):
            batch = read(f)
            if isinstance(batch, dict) and "outputs" in batch:
                replies.append(tuple(batch["outputs"]))
        values = list(labels.values())
        assert Counter(replies) == Counter(
            tuple(values[i : i + 60]) for i in range(0, len(keys), 60)
        )
        slots.append(np.argsort([order[k] for k in labels]))
        leaf.append([labels[k] for k in keys])
    slots = np.array(slots).T
    leaf = np.array(leaf).T
    assert len({tuple(v) for v in slots.T}) == 3
    y = outcomes[:, 0]
    assert np.array_equal(y, s["y"])
    wrong = keep & (pred != y)
    assert wrong.sum() == 353 and keep.sum() == 1800
    same = (outcomes == y[:, None]).all(1)
    exact = (leaf == leaf[:, :1]).all(1)
    invalid = np.isin(outcomes, [17, 25])
    repeat = (outcomes[:, 1:] == pred[:, None]).sum(1)
    groups = [
        same & ~invalid[:, 0] & exact,
        same & ~invalid[:, 0] & ~exact,
        same & invalid[:, 0],
        ~same & invalid.any(1),
        ~same & ~invalid.any(1),
    ]
    assert np.all(np.sum(groups, axis=0) == 1)
    table = [
        [int((a & b).sum()) for b in (keep, wrong, wrong & (repeat == 1), wrong & (repeat == 2))]
        for a in groups
    ]
    # The best fixed assignment averaged over these three calls is retrospective only.
    counts = np.eye(26, dtype="i")[outcomes].sum(1)
    counts[:, [17, 25]] = 0
    available = counts.max(1)
    fixed_max = int(available[keep].sum())
    scores = [int((keep & (pred == a)).sum()) for a in outcomes.T]
    # Position is evaluated only within the randomized repeat and third runs.
    # A matched comparison uses the original call as an anchor, never as ground truth.
    a, b = slots[:, 1] % 60, slots[:, 2] % 60
    full = (slots[:, 1] < 1980) & (slots[:, 2] < 1980)
    early_late = full & (((a < 20) & (b >= 40)) | ((b < 20) & (a >= 40)))
    early = np.where(a < b, outcomes[:, 1], outcomes[:, 2])
    late = np.where(a < b, outcomes[:, 2], outcomes[:, 1])
    delta = (early == y).astype(int) - (late == y).astype(int)
    g = s["groups"]
    num = np.bincount(g, weights=early_late * delta)
    den = np.bincount(g, weights=early_late)
    rng = np.random.default_rng(20261216)
    draws = []
    for _ in range(100):
        sample = rng.integers(len(num), size=(100, len(num)))
        draws.extend(100 * num[sample].sum(1) / den[sample].sum(1))
    position = [
        int(early_late.sum()),
        int((early_late & (early == y)).sum()),
        int((early_late & (late == y)).sum()),
        *np.percentile(draws, [2.5, 97.5]).round(2).tolist(),
    ]
    names = list(s["names"]) + ["Tema incerto o solo formato"]
    # Unordered pairs are counted once per video, regardless of which run changed.
    crosses = Counter()
    for row in outcomes[keep & ~same]:
        crosses.update(combinations(sorted(set(row)), 2))
    changes = [[str(names[i]), str(names[j]), n] for (i, j), n in crosses.most_common(10)]
    classes = []
    for code in range(25):
        if code == 17:
            continue
        mask = keep & (pred == code)
        if mask.sum() < 20:
            continue
        classes.append(
            [
                str(names[code]),
                int(mask.sum()),
                int((mask & wrong & same).sum()),
                int((mask & wrong & ~same).sum()),
                int((mask & wrong & (repeat > 0)).sum()),
            ]
        )
    classes.sort(key=lambda r: -(r[2] + r[3]))
    out = dict(
        table=table,
        position=position,
        changes=changes,
        classes=classes,
        scores=scores,
        fixed_max=fixed_max,
        histogram=np.bincount(available[keep], minlength=4).tolist(),
        agreement=[
            int((keep & (outcomes[:, i] == outcomes[:, j])).sum())
            for i, j in combinations(range(3), 2)
        ],
        stable_usable=int((wrong & same & ~invalid[:, 0]).sum()),
        unstable_usable=int((wrong & ~same & ~invalid[:, 0]).sum()),
    )
    assert sum(row[1] for row in table) == 353 and sum(out["histogram"]) == 1800
    print(
        table,
        position,
        scores,
        out["agreement"],
        fixed_max,
        out["histogram"],
        out["unstable_usable"],
    )
    print(changes[:6], classes[:4])
    (D / "variability-analysis.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
