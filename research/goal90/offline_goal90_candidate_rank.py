"""Evaluate three-way reranking and abstention separately at exactly 90 percent coverage."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_candidate_folds import views
from research.goal90.offline_goal90_ambiguity import folds, signals
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_cv import group_mean
from sklearn.ensemble import HistGradientBoostingClassifier
import numpy as np
import json, resource


def predictions(i):
    d = D / "candidate-folds"
    meta = np.load(d / "design.npz")
    fold = meta["fold"]
    p = np.zeros((len(fold), 25))
    used = np.zeros(len(fold))
    for j in range(5):
        if i == j:
            continue
        lo, hi = sorted([i, j])
        with np.load(d / f"{lo}-{hi}.npz") as f:
            assert f["digest"] == meta["digest"]
            ix = f["te"]
            assert np.array_equal(ix, np.flatnonzero((fold == i) | (fold == j)))
            p[ix] += f["p"]
            used[ix] += 1
    assert np.array_equal(used, np.where(fold == i, 4, 1))
    return p / used[:, None]


def design(s, p, top, raw, style):
    g = s["groups"]
    ids = np.arange(len(g))[:, None]
    rival = np.sort(p, axis=1)[:, -3:]
    local = p[ids, top]
    peer = group_mean(p, g)
    feat = [
        local,
        local - peer[ids, top],
        peer[ids, top],
        local / local.max(1, keepdims=True).clip(min=0.001),
    ]
    for v in raw:
        v = v[:, :25]
        feat.extend(
            [v[ids, top], v[ids, top] - v.max(1, keepdims=True), group_mean(v, g)[ids, top]]
        )
    feat.append(top)
    X = np.stack(feat, axis=2)
    extra = np.column_stack(
        [
            rival,
            rival[:, 2] - rival[:, 1],
            rival[:, 1] - rival[:, 0],
            p.sum(1),
            peer.max(1),
            np.bincount(g)[g],
            style,
        ]
    )
    return np.concatenate(
        [X, np.broadcast_to(extra[:, None, :], (len(g), 3, extra.shape[1]))], axis=2
    ).astype(np.float32)


def main():
    s = dict(np.load(D / "signals.npz"))
    prior = np.load(D / "cvhard.npz")["neighbors"]
    top = np.argsort(-prior, axis=1, kind="stable")[:, :3]
    first, second, third = top.T
    valid = (first != 17) & (third != 17)
    y = s["y"]
    raw = views(s)
    style, _ = signals(s, json.loads((D / "public.json").read_bytes()))
    post = np.zeros_like(top, dtype=float)
    for i, (tr, te) in enumerate(folds(s["groups"])):
        nested = predictions(i)
        assert np.array_equal(
            te, np.flatnonzero(np.load(D / "candidate-folds/design.npz")["fold"] == i)
        )
        candidates = np.argsort(-nested, axis=1, kind="stable")[:, :3]
        candidates[te] = top[te]
        X = design(s, nested, candidates, raw, style)
        train = X[tr].reshape(len(tr) * 3, -1)
        clf = HistGradientBoostingClassifier(
            max_iter=80,
            max_leaf_nodes=6,
            learning_rate=0.07,
            l2_regularization=4,
            early_stopping=False,
            random_state=0,
        )
        clf.fit(train, (y[tr, None] == candidates[tr]).ravel())
        post[te] = clf.predict_proba(X[te].reshape(len(te) * 3, -1))[:, 1].reshape(-1, 3)
        print(i, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
    assert np.isfinite(post).all() and (post > 0).all()
    np.savez(D / "candidate-post.npz", p=post, top=top)
    ix = np.arange(len(y))
    choose = valid & (post[:, 2] > post[:, :2].max(1))
    fixed = prior.copy()
    f = ix[choose]
    fixed[f, first[f]], fixed[f, third[f]] = prior[f, third[f]], prior[f, first[f]]

    def rescale(scores, confidence):
        return scores * (confidence / scores.max(1).clip(min=1e-12))[:, None]

    models = {
        "third": fixed,
        "selection": rescale(prior, post[:, 0]),
        "blend": rescale(prior, np.sqrt(prior.max(1) * post[:, 0] ** 2)),
        "joint": rescale(fixed, np.where(choose, post[:, 2], post[:, 0])),
    }
    base, keep = selection(s, prior)
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    report = {}
    effects = {}
    for name, p in models.items():
        pred, used = selection(s, p)
        assert np.array_equal(pred == 17, base == 17)
        if name in ("selection", "blend"):
            assert np.array_equal(pred, base)
        if name == "third":
            assert np.array_equal(keep, used)
        assert (pred[base != pred] == third[base != pred]).all()
        report[name] = score(s, p, music)
        common = keep & used
        gain = int((common & (base != y) & (pred == y)).sum())
        loss = int((common & (base == y) & (pred != y)).sum())
        entered = int((used & ~keep & (pred == y)).sum())
        left = int((keep & ~used & (base == y)).sum())
        effects[name] = dict(
            corrected=gain,
            harmed=loss,
            added=entered,
            removed=left,
            replaced=int((used & ~keep).sum()),
            third=int((used & (base != pred)).sum()),
        )
        assert report[name]["1800"]["hits"] == 1444 + gain - loss + entered - left
        print(name, report[name]["1800"]["hits"], effects[name])
    np.savez(D / "cvcandidate.npz", **models)
    (D / "cvcandidate.json").write_text(json.dumps(report, indent=2))
    (D / "candidate-effects.json").write_text(json.dumps(effects, indent=2))


if __name__ == "__main__":
    main()
