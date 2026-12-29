"""Cross-channel recovery when the leading two candidates are both unreliable."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds, signals
from research.goal90.offline_goal90_candidate_folds import views
from research.goal90.offline_goal90_candidate_rank import predictions
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
from sklearn.ensemble import ExtraTreesClassifier
import numpy as np
import json


def design(s, p, top, raw, style):
    ids = np.arange(len(p))[:, None]
    local = p[ids, top]
    cols = [
        style[:, :15],
        local,
        local[:, :2].sum(1, keepdims=True),
        np.bincount(s["groups"])[s["groups"], None],
    ]
    for v in raw:
        v = v[:, :25]
        match = v[ids, top]
        cols.extend(
            [
                match,
                match[:, 2:] - match[:, :2].max(1, keepdims=True),
                v.max(1, keepdims=True) - match[:, :2].max(1, keepdims=True),
            ]
        )
    return np.column_stack(cols).astype(np.float32)


def main():
    s = dict(np.load(D / "signals.npz"))
    baseline = np.load(D / "cvhard.npz")["neighbors"]
    stored = np.load(D / "candidate-post.npz")
    top = stored["top"]
    y = s["y"]
    first, second, third = top.T
    rows = json.loads((D / "public.json").read_bytes())
    style, _ = signals(s, rows)
    raw = views(s)
    result = np.zeros((len(y), 4))
    for i, (tr, te) in enumerate(folds(s["groups"])):
        nested = predictions(i)
        candidates = np.argsort(-nested, axis=1, kind="stable")[:, :3]
        candidates[te] = top[te]
        x = design(s, nested, candidates, raw, style)
        # 0..2 are candidate positions; 3 is outside the list, unknown or excluded.
        target = np.full(len(tr), 3)
        idx, pos = np.where((candidates[tr] == y[tr, None]) & (y[tr, None] != 17))
        target[idx] = pos
        clf = ExtraTreesClassifier(
            n_estimators=180, min_samples_leaf=6, max_features=0.3, random_state=20261215, n_jobs=1
        )
        clf.fit(x[tr], target)
        assert np.array_equal(clf.classes_, np.arange(4))
        result[te] = clf.predict_proba(x[te])
    assert np.allclose(result.sum(1), 1)
    np.savez(D / "rescue-post.npz", p=result)
    post = stored["p"]
    a, b, c, other = result.T
    safe = (third != 17) & (first != 17) & (c > other) & (c > np.maximum(a, b))
    agree = (third != 17) & (first != 17) & (c > other) & (post.argmax(1) == 2)
    models = {}
    for name, change in [("position", safe), ("joint", agree)]:
        r = baseline.copy()
        ix = np.flatnonzero(change)
        r[ix, first[ix]] = baseline[ix, third[ix]]
        r[ix, third[ix]] = baseline[ix, first[ix]]
        models[name] = r
    for name, prob in [
        ("available", 1 - other),
        ("pair", a + b),
        ("winner", a),
        ("combined", np.sqrt(a * post[:, 0])),
    ]:
        models[name] = baseline * np.maximum(0.001, prob[:, None])
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    o, keep = selection(s, baseline)
    report = {}
    effects = {}
    for name, p in models.items():
        pred, used = selection(s, p)
        assert np.array_equal(pred == 17, o == 17)
        if name in ("position", "joint"):
            assert np.array_equal(keep, used)
        else:
            assert np.array_equal(o, pred)
        report[name] = score(s, p, music)
        common = keep & used
        gain = int((common & (o != y) & (pred == y)).sum())
        loss = int((common & (o == y) & (pred != y)).sum())
        entered = int((used & ~keep & (pred == y)).sum())
        left = int((keep & ~used & (o == y)).sum())
        effects[name] = dict(
            corrected=gain,
            harmed=loss,
            added=entered,
            removed=left,
            replaced=int((used & ~keep).sum()),
            third=int((used & (o != pred)).sum()),
        )
        assert report[name]["1800"]["hits"] == 1444 + gain - loss + entered - left
        print(name, report[name]["1800"]["hits"], effects[name])
    np.savez(D / "cvrescue.npz", **models)
    (D / "cvrescue.json").write_text(json.dumps(report, indent=2))
    (D / "rescue-effects.json").write_text(json.dumps(effects, indent=2))


if __name__ == "__main__":
    main()
