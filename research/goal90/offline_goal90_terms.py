"""Cross-channel kernel on contextual title tokens, compared against pooled tokens."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_late_match import read
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_ambiguity import folds
from scipy.linalg import solve
from scipy.special import softmax
import json
import numpy as np
from collections import Counter


def norm(x):
    return x / np.sqrt(np.einsum("ij,ij->i", x, x))[:, None].clip(min=1e-8)


def prepare():
    ids, v = read()
    catalog = 115
    titles = ids[catalog:]
    assert len(titles) == 2000
    size = np.array(list(map(len, titles)))
    assert np.all(size > 0)
    words = np.vstack([v[i] for i in range(catalog, len(ids))]).astype("f")
    assert len(words) == size.sum()
    return titles, size, words


def build(titles, size, words, tr, owner):
    # Both the background and landmark dictionary exclude the evaluated channels.
    train = np.flatnonzero(np.isin(owner, tr))
    center = np.zeros(words.shape[1], dtype="f")
    for block in np.array_split(train, 16):
        center += words[block].sum(0)
    center /= len(train)
    df = Counter(token for i in tr for token in set(titles[i]))
    idf = np.array(
        [np.log((len(tr) + 2) / (1 + df[token])) for title in titles for token in title], dtype="f"
    )
    starts = np.r_[0, np.cumsum(size)[:-1]]
    pooled = np.empty((len(size), words.shape[1]), dtype="f")
    rng = np.random.default_rng(20261216)
    landmarks = rng.choice(train, 1536, replace=False, p=idf[train] / idf[train].sum())
    basis = norm(words[landmarks] - center).T.copy()
    activation = np.zeros((len(size), basis.shape[1]), dtype="f")
    peak = np.zeros_like(activation)
    for begin in range(0, len(size), 32):
        sl = slice(begin, begin + 32)
        offset = starts[sl] - starts[begin]
        part = slice(starts[begin], starts[begin] + size[sl].sum())
        x = norm(words[part] - center)
        pooled[sl] = norm(np.add.reduceat(x * idf[part, None], offset, axis=0))
        sim = x @ basis
        np.maximum(sim, 0, out=sim)
        sim **= 3
        peak[sl] = np.maximum.reduceat(sim, offset, axis=0)
        sim *= idf[part, None]
        activation[sl] = np.add.reduceat(sim, offset, axis=0)
    del x, basis

    def gram(a):
        u = norm(a)
        u = norm(u - u[tr].mean(0))
        K = u @ u.T
        return K * (0.7 + 0.3 * K)

    for key, mat in [("pooled", pooled), ("terms", activation), ("peak", peak)]:
        yield key, gram(mat)


def main():
    s = dict(np.load(D / "signals.npz"))
    g = s["groups"]
    titles, size, words = prepare()
    owner = np.repeat(np.arange(len(size)), size)
    names = list(s["names"])
    parents = json.loads((ROOT / "corpus/catalog.json").read_bytes())["parents"]
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]

    def targets(folder):
        labels = json.loads((folder / "labels.json").read_bytes())
        return [
            25 if labels[i] in (0, 118) else names.index(parents[str(labels[i])][2:]) for i in keys
        ]

    t = np.array([targets(f) for f in [ROOT / "unseen2000", D / "repeat", D / "third"]]).T
    assert np.array_equal(t[:, 0], s["y"])
    base = np.load(D / "cvcandidate.npz")["blend"]
    pred, keep = selection(s, base)
    models = {}
    seen = np.zeros(len(size), int)
    for i, (tr, te) in enumerate(folds(g)):
        assert not set(g[tr]) & set(g[te])
        seen[te] += 1
        Y = np.eye(26, dtype="f")[t[tr]].mean(1)
        mu = Y.mean(0)
        for key, K in build(titles, size, words, tr, owner):
            A = K[np.ix_(tr, tr)]
            A.flat[:: len(tr) + 1] += 0.45
            coef = solve(A, Y - mu, assume_a="pos", overwrite_a=True)
            out = mu + K[np.ix_(te, tr)] @ coef
            models.setdefault(key, np.zeros_like(base))[te] = softmax(8 * out, axis=1)[:, :25]
            del A, K
        print(i, flush=True)
    assert (seen == 1).all()
    for key, p in list(models.items()):
        blend = np.maximum(base, 1e-10) ** 0.8 * np.maximum(p, 1e-10) ** 0.2
        veto = (pred == 17) | (blend.argmax(1) == 17)
        blend[veto] = base[veto]
        models[key + "_blend"] = blend
    del words, coef
    from research.goal90.offline_goal90_topics import score

    truth = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([truth[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    reports = {}
    diag = {}
    ix = np.flatnonzero(keep)
    tail = ix[np.argsort(-base[ix].max(1), kind="stable")[-400:]]
    for key, p in dict(models, baseline=base).items():
        new, sel = selection(s, p)
        y = s["y"]
        reports[key] = score(s, p, music)
        diag[key] = [
            int(mask.sum())
            for mask in (
                keep & (new == y) & (new != 17),
                sel & ~keep,
                keep & (pred != y) & (new == y) & (new != 17),
                keep & (pred == y) & (new != y),
            )
        ] + [int(((new[tail] == y[tail]) & (new[tail] != 17)).sum())]
        print(key, reports[key]["1800"]["hits"], diag[key], flush=True)
    del reports["baseline"]
    np.savez(D / "cvterms.npz", **models)
    (D / "cvterms.json").write_text(json.dumps(reports, indent=2))
    (D / "terms-analysis.json").write_text(json.dumps(diag, indent=2))


if __name__ == "__main__":
    main()
