"""Cross-channel specialist training. Labels of evaluated channels never route predictions."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_cues import features
from research.goal90.offline_goal90_cv import group_mean
from sklearn.ensemble import HistGradientBoostingClassifier
import numpy as np
import json
import resource


def main():
    s = dict(np.load(D / "signals.npz"))
    y, g = s["y"], s["groups"]
    rows = json.loads((D / "public.json").read_bytes())
    u = ROOT / "unseen2000"
    keys = np.load(u / "query.npz")["keys"]
    labels = json.loads((u / "labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in keys])
    raw = [features(rows, s["names"])[0], s["lex"], s["router"], s["knn"]]
    for name in ["semantic", "historical", "anchors", "details"]:
        with np.load(D / (name + ".npz")) as z:
            raw.extend(
                v[:, :25]
                for k, v in z.items()
                if not k.startswith("author") and v.shape in [(2000, 25), (2000, 26)]
            )
    X = []
    spread = []
    for v in raw:
        peer = group_mean(v, g)
        X.extend([v, v - v.max(1, keepdims=True), v - peer])
        spread.append((v.argmax(1) != peer.argmax(1)).astype(float))
    mat = np.stack(X, axis=2).astype(np.float32)
    divergence = np.mean(spread, axis=0)
    prior = np.load(D / "cvbank.npz")["control_log"]
    outputs = np.zeros_like(prior)
    for tr, te in folds(g):
        # Emphasize heterogeneous channels and the less common themes within them.
        same = g[tr, None] == g[tr]
        counts = (same & (y[tr, None] == y[tr])).sum(1)
        w = 1 + 3 * (1 - counts / same.sum(1))
        clf = HistGradientBoostingClassifier(
            max_iter=120,
            max_leaf_nodes=8,
            l2_regularization=4,
            learning_rate=0.075,
            early_stopping=False,
            random_state=0,
        )
        clf.fit(
            mat[tr].reshape(len(tr) * 25, -1),
            (y[tr, None] == np.arange(25)).ravel(),
            sample_weight=np.repeat(w / w.mean(), 25),
        )
        outputs[te] = clf.predict_proba(mat[te].reshape(len(te) * 25, -1))[:, 1].reshape(-1, 25)
    alt = outputs.clip(1e-8) ** 2
    gate = divergence[:, None] * 0.6
    active = alt.max(1, keepdims=True) > prior.max(1, keepdims=True)
    models = dict(
        expert=alt,
        diverse=prior ** (1 - gate) * alt**gate,
        confident=np.where(active, prior**0.7 * alt**0.3, prior),
    )
    report = {}
    for name, p in models.items():
        report[name] = score(s, p, music)
        print(name, report[name]["1800"])
    np.savez(D / "cvexpert.npz", **models)
    (D / "cvexpert.json").write_text(json.dumps(report, indent=2))
    print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
