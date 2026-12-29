"""Paired ordinary-video replay. Historical labels in evaluation remain frozen."""

from collections import Counter
import os
import warnings
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from scipy.stats import binomtest
from research.offline.offline_balanced_sample import ids, parents, RESERVED
from research.offline.offline_joint_compare import (
    ROOT,
    LAB,
    read,
    save,
    datasets,
    choice,
    filter_votes,
    calibrate,
    metrics,
    MINIMUM,
)
from research.offline.offline_strategy_compare import category_scores, conditional
from research.offline.offline_video_leaf_fit import fit


def best(p, g, y):
    # Diagnostic only. Never select thresholds on either evaluation set.
    options = []
    for i in range(1, 101):
        cut = i / 100
        out = filter_votes(p, g, cut)[0]
        if (out != "").sum() < MINIMUM:
            break
        options.append(dict(cut=cut, **metrics(y, out)))
    return max(options, key=lambda x: x["agreement"], default=None)


def paired(y, a, b, mask):
    gain = int(np.sum(mask & (a != y) & (b == y)))
    lost = int(np.sum(mask & (a == y) & (b != y)))
    return dict(
        n=int(mask.sum()),
        before=int(((a == y) & mask).sum()),
        after=int(((b == y) & mask).sum()),
        gain=gain,
        lost=lost,
        p=binomtest(gain, gain + lost).pvalue if gain + lost else 1.0,
    )


def main():
    warnings.simplefilter("error", ConvergenceWarning)
    tax = read(ROOT / "approved113.json")
    assert tax["profilo"] == "video"
    mapping = {
        str(o["id"]): str(v["id"])
        for v in tax["voci"]
        if v["ruolo"] == "Interesse"
        for o in v["origine"]
    }
    revised = {str(v["id"]) for v in tax["voci"] if v["azione"] == "Chiarisci"}
    updates = read(ROOT / "review37/labels.json")
    train = datasets()["train"]
    assert set(updates) == {k for k in train if ids[k][2] in revised}
    skip = Counter(x for x in updates.values() if str(x) not in mapping)
    assert skip == {0: 333, 117: 14, 118: 23}
    with np.load(LAB / "strategy-input.npz", allow_pickle=False) as data:
        mask = data["block"] != "weight"
        old = {k: data[k] if k in ("classes", "leaves") else data[k][mask] for k in data.files}
    with np.load(LAB / "approved113-input.npz", allow_pickle=False) as data:
        previous = dict(data)
    updated = fit(old, mapping, updates, "review37-input.npz")
    assert np.array_equal(previous["leaves"], updated["leaves"])
    baseline = read(LAB / "approved113-report.json")
    pol = read(LAB / "strategy-cuts.json")
    classes = old["classes"]
    route = category_scores(
        old["joint"],
        old["thematic"],
        np.array([pol["weights"][c] for c in classes]),
        classes,
    )
    orig = old["actual"]
    truth = np.array([mapping.get(x, x) for x in orig])
    eligible = np.isin(orig, list(mapping))
    affected = np.isin(orig, list(revised))
    blocks = old["block"]
    cal = blocks == "cal"

    def allowed(p):
        return np.array([bool(x) and parents[x] not in RESERVED for x in p])

    result = dict(train=8604, excluded=dict(skip), arms={})
    for arm in ["direct", *route]:
        if arm == "direct":
            gate = allowed(choice(old["direct"], old["leaves"])[0])
        else:
            parent = filter_votes(*choice(route[arm], classes), pol["category"][arm])[0]
            gate = parent != ""
        scores = {}
        for tag, data in [("before", previous), ("after", updated)]:
            leaves = data["leaves"]
            if arm == "direct":
                p, g = choice(data["direct"], leaves)
            else:
                p, g = conditional(
                    data["siblings"],
                    leaves,
                    parent,
                    np.array([parents[x] for x in leaves]),
                )
            safe = np.where(gate & allowed(p), p, "")
            cut = calibrate(safe[cal], g[cal], truth[cal])
            rec = dict(cut=cut, best_cal=best(safe[cal], g[cal], truth[cal]))
            if tag == "before":
                base = p
            for name in ("cal", "prior", "fresh"):
                m = blocks == name
                e = m & eligible

                def score(threshold):
                    out = filter_votes(safe, g, threshold)[0]
                    return {
                        **metrics(truth[m], out[m]),
                        "music": int(((out != "") & m & (orig == "117")).sum()),
                        "format": int(((out != "") & m & (orig == "118")).sum()),
                    }

                rec[name] = dict(
                    raw=metrics(truth[e], p[e]),
                    calibrated=score(cut),
                    fixed=score(0.83),
                )
                if tag == "before":
                    ref = baseline["arms"][arm]["trained"][name]
                    assert all(ref[k] == v for k, v in rec[name].items())
                else:
                    for part, subset in [
                        ("paired", e),
                        ("revised", e & affected),
                        ("other", e & ~affected),
                        ("unseen", e & old["unseen"]),
                    ]:
                        rec[name][part] = paired(truth, base, p, subset)
            scores[tag] = rec
        result["arms"][arm] = scores
        b = rec["best_cal"]
        print(
            arm,
            cut,
            (b["correct"], b["local"]) if b else None,
            [
                (
                    rec[n]["raw"]["correct"],
                    rec[n]["fixed"]["correct"],
                    rec[n]["fixed"]["local"],
                )
                for n in ("cal", "prior", "fresh")
            ],
        )
    save(LAB / "review37-report.json", result)


if __name__ == "__main__":
    os.umask(0o077)
    main()
