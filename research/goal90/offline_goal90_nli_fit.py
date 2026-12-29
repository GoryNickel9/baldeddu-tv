"""Natural language inference with group-exclusive folds."""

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
    import hashlib

    folder = D / "nli"
    with np.load(folder / "predictions.npz") as z:
        assert z["digest"] == hashlib.sha256((folder / "pairs.json").read_bytes()).hexdigest()
        logits = z["logits"]
        choices = z["choices"]
    assert np.isfinite(logits).all() and (np.diff(np.sort(choices, axis=1), axis=1) > 0).all()

    def scatter(v):
        a = np.zeros((len(y), 25))
        a[np.arange(len(y))[:, None], choices] = v
        return a

    from scipy.special import softmax

    prob = softmax(logits, axis=2)
    entail = scatter(prob[:, :, 0])
    against = scatter(prob[:, :, 2])
    rank = scatter(softmax(logits[:, :, 0] - logits[:, :, 2], axis=1))
    print(
        "shortlist",
        int((choices == y[:, None]).any(1).sum()),
        "top",
        int((rank.argmax(1) == y).sum()),
    )
    raw.extend([entail, against, rank, scatter(np.ones_like(prob[:, :, 0]))])
    base = design(raw, g)
    extra = design(late, g)
    prior = np.load(D / "cvbank.npz")["control_log"]
    outputs = {k: np.zeros_like(prior) for k in ["control", "aligned"]}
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
    for name, p in list(outputs.items()):
        outputs[name + "_blend"] = prior**0.75 * p.clip(min=1e-8) ** 0.5
    for name, p in outputs.items():
        report[name] = score(s, p, music)
        print(name, report[name]["1800"])
    direct = prior * np.exp(0.55 * (entail - against))
    outputs["direct"] = direct
    report["direct"] = score(s, direct, music)
    print("direct", report["direct"]["1800"])
    np.savez(D / "cvnli.npz", **outputs)
    (D / "cvnli.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
