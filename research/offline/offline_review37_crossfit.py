"""Cross-fit only reviewed training examples. No calibration or test videos."""

import os
import hashlib
import warnings
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from research.offline.offline_balanced_sample import ids, parents, RESERVED
from research.offline.offline_joint_compare import ROOT, LAB, read, save, datasets, choice, metrics
from research.offline.offline_strategy_fit import leaf_model
from research.offline.offline_video_leaf_fit import features
from research.offline.offline_review37_fit import paired


def main():
    warnings.simplefilter("error", ConvergenceWarning)
    tax = read(ROOT / "approved113.json")
    mapping = {
        str(o["id"]): str(v["id"])
        for v in tax["voci"]
        if v["ruolo"] == "Interesse"
        for o in v["origine"]
    }
    train = datasets()["train"]
    updates = read(ROOT / "review37/labels.json")
    api = read(LAB / "api.json")
    assert set(updates) <= set(train)
    fold = {
        k: int(hashlib.sha256(("review37-v1:" + k).encode()).hexdigest(), 16) % 3 for k in updates
    }
    rows = []
    for i in range(3):
        test = [k for k in train if fold.get(k) == i and str(updates[k]) in mapping]
        truth = np.array([mapping[str(updates[k])] for k in test])
        data = [truth]
        for mode in ("before", "after"):
            labels = {
                k: mapping.get(str(updates[k]) if mode == "after" and k in updates else ids[k][2])
                for k in train
            }
            fit = [k for k in train if labels[k] and fold.get(k) != i]
            assert not set(fit).intersection(test)
            X, q = features(fit, {"train": test}, api, None)
            clf = leaf_model(X, np.array([labels[k] for k in fit]))
            p, g = choice(clf.predict_proba(q), clf.classes_)
            data.extend([p, g])
        rows.append(data)
        print(i, len(test), flush=True)
    truth, p, g, q, h = [np.concatenate(x) for x in zip(*rows, strict=True)]
    assert len(truth) == 5174

    def measure(a, gap):
        valid = np.array([bool(x) and parents[x] not in RESERVED for x in a])
        return dict(
            raw=metrics(truth, a),
            fixed=metrics(truth, np.where(valid & (gap >= 0.83), a, "")),
            parent=metrics(
                np.array([parents[x] for x in truth]),
                np.array([parents.get(x, "") for x in a]),
            ),
        )

    result = dict(
        before=measure(p, g),
        after=measure(q, h),
        paired=paired(truth, p, q, np.ones(len(p), bool)),
    )
    save(LAB / "review37-crossfit.json", result)
    print(result)


if __name__ == "__main__":
    os.umask(0o077)
    main()
