"""Cross-channel leaf relevance, aggregated before top-one parent selection."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_duel import kernel
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_stable_ranks import selection
from sklearn.ensemble import HistGradientBoostingClassifier
from scipy.special import softmax
import json
import numpy as np


def train_leaf(x, target, tr, te):
    # Fractional votes are equivalent to two binary examples with split weights.
    y = target.ravel()
    pos = y > 0
    xx = x[tr].reshape(len(y), -1)
    # Uniformly sample negatives only in training, inverse probability weighting.
    subset = pos | (np.random.default_rng(42).random(len(y)) < 0.2)
    xx, y, pos = xx[subset], y[subset], pos[subset]
    model = HistGradientBoostingClassifier(
        max_iter=75,
        max_leaf_nodes=8,
        learning_rate=0.10,
        l2_regularization=3,
        early_stopping=False,
        random_state=0,
    )
    model.fit(
        np.vstack([xx, xx[pos]]),
        np.r_[np.zeros(len(y)), np.ones(pos.sum())],
        sample_weight=np.r_[np.where(pos, 1 - y, 5.0), y[pos]],
    )
    return model.predict_proba(x[te].reshape(-1, x.shape[-1]))[:, 1].reshape(len(te), -1)


def main():
    s = dict(np.load(D / "signals.npz"))
    g = s["groups"]
    u = ROOT / "unseen2000"
    q = dict(np.load(u / "query.npz"))
    codes = q["leaves"].astype(int)
    ids = [row["id"] for row in json.loads((ROOT / "approved113.json").read_bytes())["voci"]]
    order = [ids.index(c) for c in codes]
    late = np.load(D / "late-sim.npz")
    sim = late["arr"][:, order].astype("f")
    parents = late["parents"][order]
    catalog = json.loads((ROOT / "corpus/catalog.json").read_bytes())["parents"]
    assert all(
        catalog[str(c)] == q["branches"][p] == "c:" + s["names"][p] for c, p in zip(codes, parents)
    )
    family = np.eye(25, dtype="f")[parents]
    labels = []
    for path in [u, D / "repeat", D / "third"]:
        lookup = json.loads((path / "labels.json").read_bytes())
        labels.append([lookup[k] for k in q["keys"]])
    labels = np.array(labels).T
    music = labels[:, 0] == 117
    for key in ["lexical", "knn", "prob", "special"]:
        q[key] = q[key].astype("f")
    gram = kernel(s)
    topics = s["topics"].astype("f")
    shared = topics @ topics.T
    size = topics.sum(1)
    overlap = shared / np.maximum(1, size[:, None] + size[None, :] - shared)
    del shared, topics, late
    result = {k: np.zeros_like(s["router"], dtype="f") for k in ["sum", "max", "votes"]}
    for i, (tr, te) in enumerate(folds(g)):
        assert not set(g[tr]).intersection(g[te])
        votes = (labels[tr, :, None] == codes).mean(1).astype("f")
        primary = (labels[tr, 0, None] == codes).astype("f")
        allowed = g[:, None] != g[tr]
        weights = softmax(np.where(allowed, gram[:, tr] * 24, -np.inf), axis=1)
        topic_mass = overlap[:, tr] ** 3 * allowed
        topic_mass /= topic_mass.sum(1, keepdims=True).clip(min=1)
        contrast = (sim - sim[tr].mean(0)) / sim[tr].std(0).clip(min=0.01)
        cols = [
            q["special"],
            q["prob"][:, parents],
            q["special"] * q["prob"][:, parents],
            *np.moveaxis(sim, 2, 0),
            contrast.mean(2),
        ]
        for a in [q["lexical"], q["knn"], weights @ votes, topic_mass @ votes, contrast.mean(2)]:
            cols.extend([a, a - a.max(1, keepdims=True), (a @ family)[:, parents]])
        x = np.stack(cols, axis=2, dtype="f")
        del weights, topic_mass, cols, contrast
        p = train_leaf(x, primary, tr, te)
        result["sum"][te] = p @ family
        result["max"][te] = np.stack([p[:, parents == j].max(1, initial=0) for j in range(25)], 1)
        result["votes"][te] = train_leaf(x, votes, tr, te) @ family
        del x
        print("fold", i, flush=True)
    ref = np.load(D / "cvcandidate.npz")["blend"]
    for name, p in list(result.items()):
        result[name + "_blend"] = np.maximum(ref, 1e-9) ** 0.75 * np.maximum(p, 1e-9) ** 0.25
    report = {name: score(s, p, music) for name, p in result.items()}
    for name, v in report.items():
        print(name, v["1800"])
    np.savez(D / "cvhierarchy.npz", **result)
    (D / "cvhierarchy.json").write_text(json.dumps(report, indent=2))
    strata = {}
    for name, p in dict(result, baseline=ref).items():
        pred, keep = selection(s, p)
        strata[name] = [
            [int(mask.sum()), int((keep & mask).sum()), int((keep & mask & (pred == s["y"])).sum())]
            for mask in [size == 0, size == 1, size > 1]
        ]
    (D / "hierarchy-topics.json").write_text(json.dumps(strata, indent=2))


if __name__ == "__main__":
    main()
