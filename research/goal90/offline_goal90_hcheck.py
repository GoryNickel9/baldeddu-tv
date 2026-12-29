"""Audit historical reranking, channel split and discrepancies on Raspberry."""

from research.goal90.offline_goal90_host import ROOT, D
import json, numpy as np
from research.goal90.offline_goal90_ambiguity import folds


def main():
    with np.load(D / "historical-choices.npz") as data:
        g = data["g"]
        n = len(g)
        assert n == len(data["y"]) == 16324 and len(np.unique(g)) == 5350
        count = np.zeros(n, int)
        for tr, te in folds(g):
            assert not set(g[tr]) & set(g[te])
            count[te] += 1
        assert (count == 1).all()
    s = np.load(D / "signals.npz")
    y = s["y"]
    audit = json.loads((D / "audit.json").read_bytes())["methods"]
    ref = "cvbias/inclusive"
    data = {}

    def classify(name):
        arch, key = name.split("/")
        p = np.load(D / (arch + ".npz"))[key]
        pred = p.argmax(1)
        ix = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (pred != 17))
        rank = ix[np.argsort(-p[ix].max(1), kind="stable")[:1800]]
        use = np.zeros(len(y), bool)
        use[rank] = True
        assert len(rank) == 1800 and int((use & (pred == y)).sum()) == audit[name]["hits"]
        return use, pred

    u0, P = classify(ref)
    for k in sorted(audit):
        if not k.startswith(("cvlist/", "cvtransfer/", "cvhmeta/")):
            continue
        use, a = classify(k)
        fixes = int((u0 & use & (P != y) & (a == y)).sum())
        losses = int((u0 & use & (P == y) & (a != y)).sum())
        turnover = int((use & ~u0 & (a == y)).sum()) - int((u0 & ~use & (P == y)).sum())
        diff = audit[k]["hits"] - audit[ref]["hits"]
        assert diff == fixes - losses + turnover
        data[k] = [fixes, losses, turnover, diff]
    best = max(data, key=lambda k: (audit[k]["hits"], -audit[k]["music"]))
    print(n, len(np.unique(g)), best, data[best])
    result = dict(n=n, groups=len(np.unique(g)), baseline=ref, best=best, change=data)
    (D / "history-changes.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
