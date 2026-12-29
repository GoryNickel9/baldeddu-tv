"""Freeze coverage policies without looking at the unknown-channel reference labels."""

import os
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from research.offline.offline_balanced_sample import RESERVED
from research.offline.offline_joint_compare import ROOT, LAB, read, save, datasets, choice
from research.offline.offline_neighbours113 import family, FOLDER
from research.offline.offline_unseen_fetch import D


def signals(router, lexical, knn, leaves, branches, meta, keys, gate):
    membership = (family(leaves)[:, None] == branches).astype(float)
    inputs = [router, lexical @ membership, knn @ membership]
    mix = 0.6 * inputs[0] + 0.2 * inputs[1] + 0.2 * inputs[2]
    p, _ = choice(mix, branches)
    rows = np.arange(len(p))
    j = mix.argmax(axis=1)
    cols = []
    for scores in [mix, *inputs]:
        win, g = choice(scores, branches)
        cols.extend([scores[rows, j], g, win == p, (scores**2).sum(axis=1)])
    videos = [meta.get(k, {}) for k in keys]
    cat = np.array([str(m.get("category", "")) for m in videos])
    cols.extend(
        [
            cat == v
            for v in (
                "1",
                "2",
                "10",
                "15",
                "17",
                "19",
                "20",
                "22",
                "23",
                "24",
                "25",
                "26",
                "27",
                "28",
                "29",
            )
        ]
    )
    cols.extend([p == v for v in branches])
    cols.append(np.array([len(m.get("topics", [])) for m in videos]))
    allowed = gate & (cat != "10") & ~np.isin(p, ["", *RESERVED])
    return np.stack(cols, axis=1), p, allowed


def query(folder):
    with np.load(folder / "query.npz", allow_pickle=False) as d:
        return signals(
            d["prob"],
            d["lexical"],
            d["knn"],
            d["leaves"],
            d["branches"],
            read(folder / "meta.json"),
            d["keys"],
            d["gate"],
        )


def main():
    assert not (D / "labels.json").exists()
    data = datasets()
    data.pop("train")
    keys = sum(data.values(), [])
    ref = read(ROOT / "validation113/labels.json")
    with np.load(LAB / "strategy-input.npz", allow_pickle=False) as z:
        gate = ~np.isin(
            family(choice(z["direct"][z["block"] != "weight"], z["leaves"])[0]),
            ["", *RESERVED],
        )
    meta = {
        **read(LAB / "api.json")["videos"],
        **read(ROOT / "priority-test/balanced-api.json")["videos"],
    }
    with (
        np.load(LAB / "four113.npz", allow_pickle=False) as d,
        np.load(FOLDER / "votes.npz", allow_pickle=False) as k,
    ):
        x, p, m = signals(
            d["prob"],
            d["lexical"],
            k["31"],
            d["leaves"],
            d["branches"],
            meta,
            keys,
            gate,
        )
    y = p == family(np.array([str(ref[k]) for k in keys]))
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(C=0.25, solver="liblinear", random_state=0, max_iter=500),
    ).fit(x[m], y[m])
    # Choose the widest parent fallback at >=90% agreement on the prior holdout.
    old = ROOT / "blind2000"
    x, p, m = query(old)
    labels = read(old / "labels.json")
    with np.load(old / "predictions.npz", allow_pickle=False) as d:
        mask = m & ~d["explicit"] & (d["leaf"] == "") & (d["rescue"] == "")
        hit = p == family(np.array([str(labels[k]) for k in d["keys"]]))
    score = model.predict_proba(x)[:, 1]
    threshold = None
    for i in range(101):
        r = mask & (score >= i / 100)
        if r.sum() >= 50 and hit[r].mean() >= 0.9:
            threshold = i / 100
            break
    x, p, m = query(D)
    confidence = model.predict_proba(x)[:, 1]
    with np.load(D / "predictions.npz", allow_pickle=False) as d:
        # Keep the protected decisions. Fill only abstentions, never override music vetoes.
        mask = m & ~d["explicit"] & (d["leaf"] == "") & (d["rescue"] == "")
        existing = ((d["leaf"] != "") | (d["rescue"] != "")) & ~d["explicit"]
        base = d["rescue"]
        output = {
            "adaptive": np.where(
                mask & (confidence >= (threshold if threshold is not None else 2)),
                p,
                base,
            )
        }
        order = np.flatnonzero(mask)
        order = order[np.argsort(-confidence[order], kind="stable")]
        for rate in [25, 40, 50, 60, 70, 80, 90]:
            chosen = order[: max(0, int(rate * 20 - existing.sum()))]
            extra = base.copy()
            extra[chosen] = p[chosen]
            output["quota" + str(rate)] = extra
        save(
            D / "policy.json",
            dict(
                train=len(keys),
                calibration=len(labels),
                threshold=threshold,
                available=int(existing.sum() + mask.sum()),
            ),
        )
        np.savez_compressed(D / "coverage.npz", **output)


if __name__ == "__main__":
    os.umask(0o077)
    main()
