"""Cross-channel distillation of topic descriptions. Author absent from semantic targets."""

from research.goal90.offline_goal90_host import D, ROOT
from research.goal90.offline_goal90_evidence_fit import read, unit
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_ambiguity import folds
from scipy.linalg import solve
from scipy.special import softmax
import json, hashlib, numpy as np


def mapped(train, topics, query, mode):
    a = train.mean(0)
    b = topics.mean(0)
    X, Y, Q = unit(train - a), unit(topics - b), unit(query - a)
    if mode == "raw":
        return Q
    if mode == "shuffle":
        Y = np.random.default_rng(20261216).permutation(Y)
    K = X @ X.T
    K.flat[:: len(K) + 1] += 0.8
    target = Y - X if mode in ("residual", "shuffle") else Y
    z = (Q @ X.T) @ solve(K, target, assume_a="pos")
    return unit(z + Q if mode in ("residual", "shuffle") else z)


def retrieval(train, topics, groups, labels):
    # The candidate pool is fixed to other annotations in the held-out fold.
    # No held-out target contributes to the fitted means or learned map.
    out = {}
    for mode in ("raw", "shuffle", "ridge", "residual"):
        ranks = []
        related = []
        unrelated = []
        for tr, te in folds(groups):
            assert not set(groups[tr]) & set(groups[te])
            z = mapped(train[tr], topics[tr], train[te], mode)
            candidates = unit(topics[te] - topics[tr].mean(0))
            sims = z @ candidates.T
            ahead = sims > np.diag(sims)[:, None] + 1e-6
            ranks.extend(ahead.sum(1) + 1)
            same = labels[te, None] == labels[te]
            eligible = (same.sum(1) > 1) & ~np.isin(labels[te], [17, 25])
            related.extend((ahead & same).any(1)[eligible])
            unrelated.extend((ahead & ~same).any(1)[eligible])
        ranks = np.array(ranks)
        assert len(ranks) == 290
        out[mode] = [
            int((ranks == 1).sum()),
            int((ranks <= 5).sum()),
            float(np.mean(1 / ranks)),
            len(related),
            int(np.sum(related)),
            int(np.sum(unrelated)),
        ]
    return out


def main():
    directory = D / "evidence"
    raw = (directory / "annotations.json").read_bytes()
    answers = json.loads(raw)
    features = np.load(directory / "pure.npz")
    assert features["digest"] == hashlib.sha256(raw).hexdigest() and list(features["keys"]) == list(
        answers
    )
    meta = {}
    original = {}
    for path in [D / "training-extra", D / "coverage-bank"]:
        meta.update(read(path / "meta.json"))
        data = np.load(path / "train.npz")
        original.update(zip(data["keys"], data["emb"], strict=True))
    channels = [meta[k]["channel"] for k in answers]
    assert len(channels) == len(set(channels)) == 290
    for path in [ROOT / "unseen2000", D / "validation"]:
        assert not set(channels) & {r["channel"] for r in read(path / "meta.json").values()}
    s = dict(np.load(D / "signals.npz"))
    topics = features["targets"]
    courses = features["catalog"]
    codes = features["codes"]
    parents = read(ROOT / "corpus/catalog.json")["parents"]
    names = list(s["names"])
    family = np.array([25 if c == 118 else names.index(parents[str(c)][2:]) for c in codes])
    valid = (family != 17) & (family != 25)
    assert valid.sum() == 111
    group = np.unique(channels, return_inverse=True)[1]
    lookup = dict(zip(codes, family))
    lookup[0] = 25
    annotated = np.array([lookup[v[0]] for v in answers.values()])
    diagnostic = {}
    for name, x in [
        ("title", features["titles"]),
        ("both", np.stack([original[k] for k in answers])),
    ]:
        diagnostic[name] = retrieval(x, topics, group, annotated)
    # Measure family retrieval even if an external teacher provides the topic verbatim.
    frozen = np.stack([original[k] for k in answers])
    usable = ~np.isin(annotated, [17, 25])
    boundary = {}
    for key, v in [("titles", features["titles"]), ("both", frozen), ("teacher", topics)]:
        sim = unit(v - v.mean(0)) @ unit(courses[valid] - courses[valid].mean(0)).T
        families = family[valid]
        strongest = np.stack([sim[:, families == j].max(1, initial=-2) for j in range(25)], axis=1)
        ranking = np.argsort(-strongest, axis=1, kind="stable")
        boundary[key] = [
            int(usable.sum()),
            *[int(((ranking[:, :k] == annotated[:, None]).any(1) & usable).sum()) for k in (1, 3)],
        ]
    print("boundary", boundary)
    print("retrieval", diagnostic, flush=True)
    # Downstream input is always the pre-existing title and author vector.
    x = np.stack([original[k] for k in answers])
    taxonomy = unit(courses - topics.mean(0))
    y, g = s["y"], s["groups"]
    p = np.load(D / "cvcoverage.npz")["previous"]
    orig, keep = selection(s, p)
    outputs = {}
    stats = {}
    for mode in ("raw", "shuffle", "ridge", "residual"):
        z = mapped(x, topics, s["emb"], mode)
        assert np.isfinite(z).all() and np.allclose(np.linalg.norm(z, axis=1), 1)
        similarities = z @ taxonomy.T
        alignment = np.stack([similarities[:, family == c].max(1) for c in range(25)], axis=1)
        outputs["catalog_" + mode] = softmax(alignment * 14, axis=1)
        estimate = np.zeros((len(y), 26))
        for tr, te in folds(g):
            target = np.eye(26, dtype="f")[y[tr]]
            mu = target.mean(0)
            a = z[tr]
            K = a.T @ a
            K.flat[:: len(K) + 1] += 1.0
            estimate[te] = mu + z[te] @ solve(K, a.T @ (target - mu), assume_a="pos")
        outputs["classifier_" + mode] = softmax(8 * estimate, axis=1)[:, :25]
    for method in ["classifier", "catalog"]:
        for name in ("shuffle", "ridge", "residual"):
            key = method + "_" + name
            relative = np.log(outputs[key].clip(min=1e-8)) - np.log(
                outputs[method + "_raw"].clip(min=1e-8)
            )
            adjusted = p * np.exp(0.2 * relative.clip(-2, 2))
            veto = (orig == 17) | (adjusted.argmax(1) == 17)
            adjusted[veto] = p[veto]
            outputs[key + "_delta"] = adjusted
    truth = read(ROOT / "unseen2000/labels.json")
    music = np.array([truth[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    reports = {k: score(s, v, music) for k, v in outputs.items()}
    for key, v in outputs.items():
        ref = p if key.endswith("_delta") else outputs[key.split("_")[0] + "_raw"]
        a, u = selection(s, ref)
        b, w = selection(s, v)
        old = u & (a == y)
        new = w & (b == y)
        assert reports[key]["1800"]["hits"] == int(new.sum())
        stats[key] = [int(new.sum()), int((new & ~old).sum()), int((old & ~new).sum())]
    print(stats)
    np.savez(D / "cvpure.npz", **outputs)
    (D / "cvpure.json").write_text(json.dumps(reports, indent=2))
    (D / "pure-analysis.json").write_text(
        json.dumps(dict(retrieval=diagnostic, stats=stats, boundary=boundary), indent=2)
    )


if __name__ == "__main__":
    main()
