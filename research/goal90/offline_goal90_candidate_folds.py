"""Cross-channel nested probabilities, without evaluating any label in its own training fold."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_late_fit import design
from research.goal90.offline_goal90_cues import features
from sklearn.ensemble import HistGradientBoostingClassifier
from itertools import combinations
import numpy as np
import json, time, resource, hashlib


def views(s):
    rows = json.loads((D / "public.json").read_bytes())
    raw = [*features(rows, s["names"]), s["lex"], s["router"], s["knn"]]
    for name in ["semantic", "historical", "anchors", "details"]:
        with np.load(D / (name + ".npz")) as z:
            raw.extend(v for k, v in z.items() if v.shape in [(2000, 25), (2000, 26)])
    top = np.load(D / "late-sim.npz")["top"]
    return raw + [top[:, :, j] for j in range(5)]


def main():
    s = dict(np.load(D / "signals.npz"))
    y, g = s["y"], s["groups"]
    fold = np.full(len(g), -1)
    for i, (_, te) in enumerate(folds(g)):
        fold[te] = i
    assert (fold >= 0).all()
    raw = views(s)
    x = design(raw, g)
    digest = hashlib.sha256(
        x.tobytes() + y.tobytes() + fold.tobytes() + open(__file__, "rb").read()
    ).hexdigest()
    d = D / "candidate-folds"
    d.mkdir(exist_ok=True)
    start = time.monotonic()
    for i, j in combinations(range(5), 2):
        te = np.flatnonzero((fold == i) | (fold == j))
        tr = np.flatnonzero((fold != i) & (fold != j))
        assert not set(g[tr]) & set(g[te])
        f = d / f"{i}-{j}.npz"
        if f.exists():
            with np.load(f) as old:
                assert old["digest"] == digest and np.array_equal(old["te"], te)
            continue
        model = HistGradientBoostingClassifier(
            max_iter=100,
            max_leaf_nodes=8,
            l2_regularization=3,
            learning_rate=0.08,
            early_stopping=False,
            random_state=0,
        )
        model.fit(x[tr].reshape(len(tr) * 25, -1), (y[tr, None] == np.arange(25)).ravel())
        p = model.predict_proba(x[te].reshape(len(te) * 25, -1))[:, 1].reshape(-1, 25)
        assert np.isfinite(p).all()
        np.savez(d / "tmp.npz", p=p, te=te, digest=digest)
        (d / "tmp.npz").replace(f)
        print(
            i,
            j,
            len(te),
            round(time.monotonic() - start, 1),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            flush=True,
        )
    np.savez(d / "design.npz", fold=fold, digest=digest)


if __name__ == "__main__":
    main()
