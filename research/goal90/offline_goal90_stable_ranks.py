"""Evaluate ranks and channel concentration after scoring only, never for fitting."""

from research.goal90.offline_goal90_host import ROOT, D
from collections import Counter
import json, numpy as np


def load():
    s = np.load(D / "signals.npz")
    labels = json.loads((ROOT / "corpus/catalog.json").read_bytes())["parents"]
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]

    def targets(f):
        l = json.loads((f / "labels.json").read_bytes())
        return np.array(
            [
                25 if l[i] in (0, 118) else list(s["names"]).index(labels[str(l[i])][2:])
                for i in keys
            ]
        )

    a, b, c = (targets(f) for f in [ROOT / "unseen2000", D / "repeat", D / "third"])
    assert np.array_equal(a, s["y"])
    return s, (a == b) & (a == c) & ~np.isin(a, [17, 25])


def selection(s, p):
    pred = p.argmax(1)
    pool = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (pred != 17))
    rank = pool[np.argsort(-p[pool].max(1), kind="stable")[:1800]]
    keep = np.zeros(len(pred), bool)
    keep[rank] = True
    assert keep.sum() == 1800
    return pred, keep


def main():
    s, stable = load()
    p = np.load(D / "cvbias.npz")["inclusive"]
    o, keep = selection(s, p)
    y = s["y"]
    misses = keep & stable & (y != o)
    assert misses.sum() == 167
    ix = np.flatnonzero(misses)
    r = 1 + (p[ix] > p[ix, y[ix], None]).sum(1)
    bins = [
        int((r == 2).sum()),
        int((r == 3).sum()),
        int(((r >= 4) & (r <= 6)).sum()),
        int((r > 6).sum()),
    ]
    assert sum(bins) == 167
    choices = np.load(D / "nli/predictions.npz")["choices"]
    shortlist = int((choices[ix] == y[ix, None]).any(1).sum())
    g = s["groups"]
    channels = Counter(g[ix])
    names = s["names"]
    pairs = Counter((y[i], o[i]) for i in ix)
    results = dict(
        bins=bins,
        shortlist=shortlist,
        channels=len(channels),
        largest=sum(v for _, v in channels.most_common(10)),
    )
    print(results)
    results["pairs"] = []
    for (a, b), total in pairs.most_common(12):
        row = (
            str(names[a]),
            str(names[b]),
            total,
            len(set(g[ix[(y[ix] == a) & (o[ix] == b)]])),
            int(sum((r == 2) & (y[ix] == a) & (o[ix] == b))),
        )
        results["pairs"].append(row)
        print(row)
    (D / "stable-ranks.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
