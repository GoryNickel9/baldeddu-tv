"""History-only list ranker as an additional feature with group-exclusive folds."""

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
    with np.load(D / "cvlist.npz") as rank:
        raw.extend([rank["ordinary"], rank["channels"]])
    with np.load(D / "historical-choices.npz") as hx:
        assert len(hx["y"]) == 16324
        z = hx["scores"][16324:]
        raw.extend([z[:, :, j] for j in [1, 3, 5, 6, 7]])
    base = design(raw, g)
    extra = design(late, g)
    prior = np.load(D / "cvbank.npz")["control_log"]
    outputs = {k: np.zeros_like(prior) for k in ["aligned"]}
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
                if key == "aligned":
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
            clf.fit(matrix(tr), (y[tr, None] == np.arange(25)).ravel())
            output[te] = clf.predict_proba(matrix(te))[:, 1].reshape(-1, 25)
        print(i, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
    report = {}
    old = np.load(D / "cvlate.npz")["aligned"]
    outputs["mean"] = np.sqrt(0.5 * (outputs["aligned"] ** 2 + old**2))
    for name, p in list(outputs.items()):
        outputs[name + "_blend"] = prior**0.75 * p.clip(min=1e-8) ** 0.5
    for name, p in outputs.items():
        report[name] = score(s, p, music)
        print(name, report[name]["1800"])
    np.savez(D / "cvhmeta.npz", **outputs)
    (D / "cvhmeta.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
