"""Calibrate on repeated references of training channels only. Primary reference unchanged."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_cues import features
from research.goal90.offline_goal90_cv import group_mean
from sklearn.ensemble import HistGradientBoostingClassifier
import numpy as np
import json
import resource


def design(inputs, g):
    cols = []
    for src in inputs:
        p = src[:, :25]
        top = p.max(1, keepdims=True)
        cols.extend([p, p - top, np.broadcast_to(top, p.shape), group_mean(p, g)])
        if src.shape[1] == 26:
            cols.append(np.broadcast_to(src[:, 25:], p.shape))
    return np.stack(cols, axis=2).astype(np.float32)


def main():
    s = dict(np.load(D / "signals.npz"))
    y, g = s["y"], s["groups"]
    rows = json.loads((D / "public.json").read_bytes())
    u = ROOT / "unseen2000"
    keys = np.load(u / "query.npz")["keys"]
    labels = json.loads((u / "labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in keys])
    raw = [*features(rows, s["names"]), s["lex"], s["router"], s["knn"]]
    for name in ["semantic", "historical", "anchors", "details"]:
        with np.load(D / (name + ".npz")) as z:
            raw.extend(v for k, v in z.items() if v.shape in [(2000, 25), (2000, 26)])
    with np.load(D / "late-sim.npz") as data:
        top = data["top"]
        all_scores = data["arr"]
        parents = data["parents"]
    late = [top[:, :, j] for j in range(5)]
    # Normalize each entry against its fold-specific background before pooling.
    base = design(raw, g)
    extra = design(late, g)
    prior = np.load(D / "cvbank.npz")["control_log"]
    family = json.loads((ROOT / "corpus/catalog.json").read_bytes())["parents"]

    def targets(path):
        lab = json.loads(path.read_bytes())
        return np.array(
            [
                25 if lab[k] in (0, 118) else list(s["names"]).index(family[str(lab[k])][2:])
                for k in keys
            ]
        )

    assert np.array_equal(targets(u / "labels.json"), y)
    refs = np.stack(
        [y, targets(D / "repeat/labels.json"), targets(D / "third/labels.json")], axis=1
    )
    outputs = {k: np.zeros_like(prior) for k in ["stable", "votes"]}
    for i, (tr, te) in enumerate(folds(g)):
        mu = all_scores[tr].mean(0)
        sd = all_scores[tr].std(0).clip(min=0.01)
        contrast = ((all_scores - mu) / sd).mean(2)
        scaled = design(
            [np.stack([contrast[:, parents == j].max(1) for j in range(26)], axis=1)], g
        )
        for key, output in outputs.items():

            def matrix(ix):
                parts = [base[ix]]
                if key in ("stable", "votes"):
                    parts.extend([extra[ix], scaled[ix]])
                return np.concatenate(parts, axis=2).reshape(len(ix) * 25, -1)

            clf = HistGradientBoostingClassifier(
                max_iter=115,
                max_leaf_nodes=8,
                l2_regularization=3,
                learning_rate=0.08,
                early_stopping=False,
                random_state=0,
            )
            assert not set(g[tr]) & set(g[te])
            train = matrix(tr)
            if key == "stable":
                reliable = (refs[tr] == refs[tr, :1]).all(1)
                w = np.repeat(np.where(reliable, 1.0, 0.4), 25)
                clf.fit(train, (y[tr, None] == np.arange(25)).ravel(), sample_weight=w)
            else:
                support = (refs[tr, :, None] == np.arange(25)).mean(1).ravel()
                split = (support > 0) & (support < 1)
                truth = np.r_[support > 0, np.zeros(split.sum(), bool)]
                w = np.r_[np.where(split, support, 1.0), 1 - support[split]]
                clf.fit(np.vstack([train, train[split]]), truth, sample_weight=w)
            del train
            output[te] = clf.predict_proba(matrix(te))[:, 1].reshape(-1, 25)
        print(i, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
    report = {}
    for name, p in list(outputs.items()):
        outputs[name + "_blend"] = prior**0.75 * p.clip(min=1e-8) ** 0.5
    for name, p in outputs.items():
        report[name] = score(s, p, music)
        print(name, report[name]["1800"])
    np.savez(D / "cvteacher.npz", **outputs)
    (D / "cvteacher.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
