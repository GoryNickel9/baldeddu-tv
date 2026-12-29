"""Cross-channel stacking of neural and tree predictions on the full taxonomy."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_candidate_rank import predictions
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_cv import group_mean
from research.goal90.offline_goal90_topics import score
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
import numpy as np
import json


def neural(i):
    folder = D / "neural-folds"
    result = []
    fold = np.load(D / "candidate-folds/design.npz")["fold"]
    digests = set()
    for seed in range(20261216, 20261221):
        with np.load(folder / f"{seed}.npz") as data:
            assert np.array_equal(data["fold"], fold)
            digests.add(str(data["digest"]))
            out = np.full((len(fold), 2, 26), np.nan, dtype="f")
            out[fold == i] = data["full"][fold == i]
            for j in range(5):
                if i == j:
                    continue
                a, b = sorted([i, j])
                ix = (fold == a) | (fold == b)
                out[fold == j] = data[f"{a}-{b}"][fold[ix] == j]
            assert np.isfinite(out).all()
            result.append(out)
    assert len(digests) == 1
    return np.stack(result)


def features(p, g):
    v = p[:, :25]
    high = v.max(1, keepdims=True)
    total = group_mean(v, g)
    cols = [
        v,
        np.log(v.clip(min=1e-6)),
        v - high,
        total,
        v - total,
        np.broadcast_to(high, v.shape),
        v / high.clip(min=1e-6),
    ]
    if p.shape[1] > 25:
        cols.append(np.broadcast_to(p[:, 25:], v.shape))
    return np.stack(cols, axis=2).astype("f")


def main():
    s = dict(np.load(D / "signals.npz"))
    g, y = s["groups"], s["y"]
    prior = np.load(D / "cvcoverage.npz")["previous"]
    orig, keep = selection(s, prior)
    historical = np.load(D / "cvlist.npz")["ordinary"]
    views = [historical, s["router"], s["lex"], s["knn"], np.load(D / "semantic.npz")["semantic"]]
    fixed = np.concatenate([features(v, g) for v in views], axis=2)
    result = {k: np.zeros_like(prior) for k in ("control", "neural", "linear", "linear_control")}
    counts = np.zeros(len(y))
    for i, (tr, te) in enumerate(folds(g)):
        assert np.array_equal(
            te, np.flatnonzero(np.load(D / "candidate-folds/design.npz")["fold"] == i)
        )
        tree = predictions(i)
        nets = neural(i)
        parent, leaf = nets.mean(0).transpose(1, 0, 2)
        ordinary = np.concatenate([features(tree, g), fixed], axis=2)
        more = [features(p, g) for p in (parent, leaf)]
        more.extend(
            [
                nets.std(0)[:, :, :25].transpose(0, 2, 1),
                (parent[:, :25] - leaf[:, :25])[:, :, None],
                (tree - leaf[:, :25])[:, :, None],
            ]
        )
        enriched = np.concatenate([ordinary, *more], axis=2).astype("f")
        target = (y[tr, None] == np.arange(25)).ravel()
        for name, val in result.items():
            design = ordinary if name in ("control", "linear_control") else enriched
            X = design[tr].reshape(len(target), -1)
            Q = design[te].reshape(len(te) * 25, -1)
            if name.startswith("linear"):
                scaler = StandardScaler().fit(X)
                X, Q = scaler.transform(X), scaler.transform(Q)
                model = LogisticRegression(C=0.025, max_iter=400, solver="newton-cg")
            else:
                model = HistGradientBoostingClassifier(
                    max_iter=85,
                    max_leaf_nodes=6,
                    learning_rate=0.08,
                    l2_regularization=4,
                    early_stopping=False,
                    random_state=0,
                )
            model.fit(X, target)
            if name.startswith("linear"):
                assert model.n_iter_.max() < model.max_iter
            val[te] = model.predict_proba(Q)[:, 1].reshape(-1, 25)
        counts[te] += 1
        print(i, flush=True)
    assert (counts == 1).all()
    for key, p in list(result.items()):
        assert (p > 0).all() and np.isfinite(p).all()
        mix = prior.clip(min=1e-9) ** 0.75 * p**0.25
        veto = (orig == 17) | (mix.argmax(1) == 17)
        mix[veto] = prior[veto]
        result[key + "_mix"] = mix
        change = mix.argmax(1)
        ix = np.flatnonzero(change != orig)
        q = prior.copy()
        q[ix, orig[ix]], q[ix, change[ix]] = prior[ix, change[ix]], prior[ix, orig[ix]]
        assert np.array_equal(selection(s, q)[1], keep)
        result[key + "_fixed"] = q
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    reports = {}
    diag = {}
    for key, p in result.items():
        new, sel = selection(s, p)
        reports[key] = score(s, p, music)
        before = (orig == y) & keep
        after = (new == y) & sel
        diff = np.bincount(g, weights=after.astype(int) - before.astype(int))
        rng = np.random.default_rng(20261216)
        sample = np.array(
            [diff[rng.integers(len(diff), size=(100, len(diff)))].sum(1) for _ in range(100)]
        )
        assert reports[key]["1800"]["hits"] == int(before.sum() + diff.sum())
        diag[key] = [
            int(after.sum()),
            int((after & ~before).sum()),
            int((before & ~after).sum()),
            int((sel & ~keep).sum()),
            *np.percentile(sample, [2.5, 97.5]).tolist(),
        ]
        print(key, diag[key])
    pairs = {}
    for suffix in ("", "_mix", "_fixed"):
        for base, name in [("control", "neural"), ("linear_control", "linear")]:
            left, a = selection(s, result[base + suffix])
            right, b = selection(s, result[name + suffix])
            diff = np.bincount(
                g, weights=(b & (right == y)).astype(int) - (a & (left == y)).astype(int)
            )
            rng = np.random.default_rng(20261216)
            sample = np.array(
                [diff[rng.integers(len(diff), size=(100, len(diff)))].sum(1) for _ in range(100)]
            )
            pairs[name + suffix] = [int(diff.sum()), *np.percentile(sample, [2.5, 97.5]).tolist()]
    best = keep & (orig == y)
    ceiling = best.copy()
    union = best.copy()
    for name in ["neural", "linear", "control", "linear_control"]:
        new, sel = selection(s, result[name])
        match = (new == y) & (new != 17)
        union |= sel & match
        ceiling |= keep & match
    upper = [int(ceiling.sum()), int(union.sum())]
    print("paired", pairs, upper)
    (D / "stacknet-pairs.json").write_text(json.dumps(dict(pairs=pairs, upper=upper), indent=2))
    np.savez(D / "cvstacknet.npz", **result)
    (D / "cvstacknet.json").write_text(json.dumps(reports, indent=2))
    (D / "stacknet-analysis.json").write_text(json.dumps(diag, indent=2))


if __name__ == "__main__":
    main()
