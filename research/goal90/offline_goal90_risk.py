"""Cross-fit risk of unavailable or ambiguous teacher topics with development channels disjoint."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds, signals
from sklearn.ensemble import ExtraTreesRegressor
from research.goal90.offline_goal90_topics import score
import numpy as np
import json


def main():
    s = dict(np.load(D / "signals.npz"))
    g = s["groups"]
    rows = json.loads((D / "public.json").read_bytes())
    X, _ = signals(s, rows)
    # Use only features fit without development labels.
    for file, name in [
        ("cvlist", "ordinary"),
        ("cvlist", "channels"),
        ("semantic", "semantic"),
        ("historical", "balanced"),
    ]:
        p = np.load(D / (file + ".npz"))[name]
        top = np.sort(p, axis=1)[:, -3:]
        X = np.column_stack([X, top, top[:, -1] - top[:, -2], p.argmax(1) == s["router"].argmax(1)])
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]
    parents = json.loads((ROOT / "corpus/catalog.json").read_bytes())["parents"]

    def targets(folder):
        lab = json.loads((folder / "labels.json").read_bytes())
        return np.array(
            [
                25 if lab[k] in (0, 118) else list(s["names"]).index(parents[str(lab[k])][2:])
                for k in keys
            ]
        )

    ref = np.stack(
        [targets(ROOT / "unseen2000"), targets(D / "repeat"), targets(D / "third")], axis=1
    )
    assert np.array_equal(ref[:, 0], s["y"])
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in keys])
    risks = np.zeros((len(g), 2))
    for tr, te in folds(g):
        # Unanimity is computed only for the training subset.
        invalid = np.isin(ref[tr], [17, 25]).mean(1)
        unstable = (ref[tr] != ref[tr, :1]).any(1)
        clf = ExtraTreesRegressor(
            n_estimators=120, min_samples_leaf=8, max_features=0.4, n_jobs=1, random_state=20261215
        )
        clf.fit(X[tr], np.column_stack([invalid, unstable]))
        risks[te] = clf.predict(X[te])
    assert np.isfinite(risks).all() and (risks >= 0).all() and (risks <= 1).all()
    prior = np.load(D / "cvbias.npz")["inclusive"]
    models = {
        "invalid": prior * (1 - risks[:, 0:1]) ** 2,
        "uncertain": prior * (1 - 0.5 * risks[:, 1:2]) ** 2,
        "joint": prior * (1 - risks[:, 0:1]) ** 2 * (1 - 0.5 * risks[:, 1:2]) ** 2,
    }
    report = {}
    for name, p in models.items():
        assert np.array_equal(prior.argmax(1), p.argmax(1))
        report[name] = score(s, p, music)
        print(name, report[name]["1800"])
    np.savez(D / "cvrisk.npz", **models)
    (D / "cvrisk.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
