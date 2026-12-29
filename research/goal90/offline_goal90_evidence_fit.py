"""Paired privileged-information study: only external training rows receive extra text."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_ambiguity import folds
from scipy.linalg import solve
from scipy.special import softmax
import json, numpy as np, hashlib


def read(p):
    return json.loads(p.read_bytes())


def unit(x):
    return x / np.linalg.norm(x, axis=1, keepdims=True).clip(min=1e-6)


def fit(x, y, w, q):
    mu = w @ y / w.sum()
    K = (x.T * w) @ x
    K.flat[:: len(K) + 1] += 1
    return mu + q @ solve(K, (x.T * w) @ (y - mu), assume_a="pos")


def main():
    folder = D / "evidence"
    raw = (folder / "annotations.json").read_bytes()
    answers = json.loads(raw)
    z = np.load(folder / "vectors.npz")
    assert z["digest"] == hashlib.sha256(raw).hexdigest() and list(z["keys"]) == list(answers)
    s = dict(np.load(D / "signals.npz"))
    g = s["groups"]
    truth = read(ROOT / "unseen2000/labels.json")
    music = np.array([truth[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    blocked = set()
    for path in (ROOT / "unseen2000", D / "validation"):
        blocked.update(m["channel"] for m in read(path / "meta.json").values())
    old = {}
    meta = {}
    vectors = {}
    for path in (D / "training-extra", D / "coverage-bank"):
        old.update(read(path / "labels.json"))
        meta.update(read(path / "meta.json"))
        f = np.load(path / "train.npz")
        vectors.update(zip(f["keys"], f["emb"], strict=True))
    channels = {meta[k]["channel"] for k in answers}
    assert len(channels) == len(answers) == 290 and not blocked & channels
    parent = read(ROOT / "corpus/catalog.json")["parents"]
    names = list(s["names"])

    def code(c):
        return 25 if c in (0, 118) else names.index(parent[str(c)][2:])

    first = np.array([code(old[k]) for k in answers])
    second = np.array([code(v[0]) for v in answers.values()])
    alternative = np.array([code(v[1]) for v in answers.values()])
    literal = np.array([bool(v[2].strip()) for v in answers.values()])
    valid = (alternative != second) & ~np.isin(alternative, [17, 25])
    one = np.eye(26, dtype="f")
    target = one[first]
    agreed = first == second
    soft = 0.5 * target + 0.5 * one[second]
    multi = soft.copy()
    multi[valid] = 0.8 * soft[valid] + 0.2 * one[alternative[valid]]
    x = np.stack([vectors[k] for k in answers])
    feature = z["emb"]
    base = np.load(D / "cvcoverage.npz")["previous"]
    orig, keep = selection(s, base)
    models = {}
    for tr, te in folds(g):
        center = s["emb"][tr].mean(0)
        train = unit(s["emb"][tr] - center)
        query = unit(s["emb"][te] - center)
        bank = unit(x - center)
        hint = unit(feature[:, 0] - center)
        concept = unit(feature[:, 1] - center)
        # Match total per-example weight when adding a second view.
        for key, extra, labels, weight in [
            ("control", bank, target, 1.0),
            ("literal", hint, target, 1.0),
            ("concept", concept, target, 1.0),
            ("repeat", bank, soft, 1.0),
            ("alternative", bank, multi, 1.0),
            ("consensus", concept, target, np.where(agreed, 1.0, 0.25)),
            ("all", concept, multi, 1.0),
        ]:
            xx = np.vstack([train, bank, extra])
            yy = np.vstack([one[s["y"][tr]], labels, labels])
            w = np.ones(len(xx), dtype="f")
            w[len(tr) :] = np.tile(np.broadcast_to(weight, len(x)), 2) * 0.5
            out = fit(xx, yy, w, query)
            models.setdefault(key, np.zeros((2000, 26), dtype="f"))[te] = out
    outputs = {}
    for name, p in models.items():
        outputs[name] = softmax(8 * p, axis=1)[:, :25]
        if name == "control":
            continue
        tilt = base * np.exp(1.6 * (p[:, :25] - models["control"][:, :25]))
        veto = (orig == 17) | (tilt.argmax(1) == 17)
        tilt[veto] = base[veto]
        outputs[name + "_shift"] = tilt
    reports = {k: score(s, p, music) for k, p in outputs.items()}
    effects = {}

    def hits(q):
        a, b = selection(s, q)
        return b & (a == s["y"])

    for k, p in outputs.items():
        before = hits(base if k.endswith("_shift") else outputs["control"])
        after = hits(p)
        diff = np.bincount(g, weights=after.astype(int) - before.astype(int))
        rng = np.random.default_rng(20261216)
        sample = np.array(
            [diff[rng.integers(len(diff), size=(100, len(diff)))].sum(1) for _ in range(100)]
        )
        assert reports[k]["1800"]["hits"] == int(after.sum())
        effects[k] = [
            int(after.sum()),
            int((after & ~before).sum()),
            int((before & ~after).sum()),
            *np.percentile(sample, [2.5, 97.5]).tolist(),
        ]
    diag = dict(
        n=len(first),
        same=int(agreed.sum()),
        alternative=int(valid.sum()),
        literal=int(literal.sum()),
        cost=sum(read(folder / "charges.json").values()),
        effects=effects,
    )
    print(diag)
    np.savez(D / "cvevidence.npz", **outputs)
    (D / "cvevidence.json").write_text(json.dumps(reports, indent=2))
    (D / "evidence-analysis.json").write_text(json.dumps(diag, indent=2))


if __name__ == "__main__":
    main()
