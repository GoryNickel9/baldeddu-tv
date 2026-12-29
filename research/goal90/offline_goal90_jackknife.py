"""Jackknife over channel partitions. Frozen baseline predictions and eligibility."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_robust import refs
import numpy as np
import json


def excluded_predictions(groups):
    folder = D / "candidate-folds"
    meta = np.load(folder / "design.npz")
    out = np.full((len(groups), 4, 25), np.nan)
    for i, (_, te) in enumerate(folds(groups)):
        assert np.array_equal(te, np.flatnonzero(meta["fold"] == i))
        for pos, j in enumerate(k for k in range(5) if k != i):
            a, b = sorted([i, j])
            with np.load(folder / f"{a}-{b}.npz") as data:
                assert data["digest"] == meta["digest"]
                ix = data["te"]
                assert np.array_equal(ix, np.flatnonzero(np.isin(meta["fold"], [i, j])))
                assert not set(groups[ix]) & set(groups[~np.isin(meta["fold"], [i, j])])
                out[te, pos] = data["p"][meta["fold"][ix] == i]
    assert np.isfinite(out).all() and (out >= 0).all()
    return out


def main():
    s = dict(np.load(D / "signals.npz"))
    original = np.load(D / "cvcandidate.npz")["blend"]
    pred, keep = selection(s, original)
    valid = ~s["veto"] & (s["category"] != 10) & (pred != 17)
    votes = excluded_predictions(s["groups"])
    freq = (votes.argmax(2) == pred[:, None]).sum(1)
    support = votes[np.arange(len(pred)), :, pred]
    assert support.shape == (len(pred), 4)
    prob = votes / votes.sum(2, keepdims=True).clip(min=1e-10)
    mean = prob.mean(1)
    js = (prob * np.log(prob.clip(min=1e-10) / mean[:, None].clip(min=1e-10))).sum(2).mean(1)
    assert js.min() > -1e-10
    models = {
        "votes": original * (1 + freq[:, None]) / 5,
        "lower": original * np.sqrt(support.min(1, keepdims=True).clip(min=1e-10)),
        "divergence": original * np.exp(-4 * js[:, None]),
    }
    # Only use teacher labels after scoring.
    t = refs()
    y = s["y"]
    assert np.array_equal(y, t[:, 0])
    truth = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([truth[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    correct = pred == y
    report = {}
    stats = {
        "eligible": int(valid.sum()),
        "ceiling": int((valid & correct).sum()),
        "hits": int((keep & correct).sum()),
        "buckets": [],
        "changes": {},
    }
    for count in range(5):
        bucket = (freq == count) & keep
        stats["buckets"].append(
            [
                int(b.sum())
                for b in (
                    bucket,
                    bucket & correct,
                    bucket & ~correct,
                    bucket & (t == y[:, None]).all(1) & ~correct,
                )
            ]
        )
    assert sum(row[0] for row in stats["buckets"]) == 1800
    for name, p in models.items():
        new, sel = selection(s, p)
        assert np.array_equal(new, pred)
        report[name] = score(s, p, music)
        entered = int((sel & ~keep & correct).sum())
        left = int((keep & ~sel & correct).sum())
        assert report[name]["1800"]["hits"] == stats["hits"] + entered - left
        stats["changes"][name] = [
            int((sel & ~keep).sum()),
            entered,
            left,
            report[name]["1800"]["hits"],
        ]
    print(stats)
    np.savez(D / "cvjackknife.npz", **models)
    (D / "cvjackknife.json").write_text(json.dumps(report, indent=2))
    (D / "jackknife-analysis.json").write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
