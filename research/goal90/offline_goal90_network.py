"""Two-head neural classifier on frozen Qwen embeddings. Raspberry lab only."""

from research.goal90.offline_goal90_host import D, ROOT
from research.goal90.offline_goal90_hchoices import norm, read, texts
from research.goal90.offline_goal90_ambiguity import folds
import numpy as np
import hashlib, json, time, resource


def softmax(z):
    p = np.exp(z - z.max(1, keepdims=True))
    return p / p.sum(1, keepdims=True)


def objective(params, x, y, leaf, alpha, mask, parent_weight=1.0):
    W, b, V, c, U, d = params
    h = np.tanh(x @ W + b)
    z = h * mask

    def loss(a, target):
        p = softmax(a)
        ix = np.arange(len(p))
        l = -np.log(p[ix, target].clip(min=1e-30)).mean()
        p[ix, target] -= 1
        return l, p / len(p)

    l, da = loss(z @ V + c, y)
    m, db = loss(z @ U + d, leaf)
    da *= parent_weight
    db *= alpha
    dh = (da @ V.T + db @ U.T) * mask * (1 - h * h)
    return parent_weight * l + alpha * m, [
        x.T @ dh,
        dh.sum(0),
        z.T @ da,
        da.sum(0),
        z.T @ db,
        db.sum(0),
    ]


def check():
    rng = np.random.default_rng(16)
    params = [rng.normal(size=s) * 0.2 for s in [(4, 5), 5, (5, 3), 3, (5, 6), 6]]
    args = [
        rng.normal(size=(8, 4)),
        rng.integers(3, size=8),
        rng.integers(6, size=8),
        0.6,
        (rng.random((8, 5)) > 0.2) / 0.8,
    ]
    _, grad = objective(params, *args)
    error = 0.0
    for a, g in zip(params, grad):
        for i in np.ndindex(a.shape):
            x = a[i]
            a[i] = x + 1e-5
            plus = objective(params, *args)[0]
            a[i] = x - 1e-5
            minus = objective(params, *args)[0]
            a[i] = x
            error = max(error, abs(g[i] - (plus - minus) / 2e-5))
    assert error < 1e-7
    print("gradient", error, flush=True)


def data():
    hist = read(D / "train.json")
    lab = read(D / "train-leaf.json")
    assert lab["digest"] == hashlib.sha256((D / "train.json").read_bytes()).hexdigest()
    ids = [i for i, r in enumerate(hist) if norm(r[0]) and norm(r[1])]
    assert len(ids) == 16324
    for target in [read(D / "public.json"), list(read(D / "validation/pool.json").values())]:
        for j in (0, 1):
            assert not {norm(hist[i][j]) for i in ids} & {norm(r[j]) for r in target}
    with np.load(D / "vectors.npz") as v:
        assert v["sig"] == hashlib.sha256(json.dumps(texts()).encode()).hexdigest()
        x = v["x"][ids + list(range(len(hist), len(hist) + 2000))]
    x -= x[: len(ids)].mean(0)
    x *= np.sqrt(x.shape[1]) / np.sqrt(np.einsum("ij,ij->i", x, x))[:, None].clip(min=1e-6)
    s = dict(np.load(D / "signals.npz"))
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]
    truth = read(ROOT / "unseen2000/labels.json")
    raw = [lab["codes"][i] for i in ids] + [truth[k] for k in keys]
    codes, leaf = np.unique(raw, return_inverse=True)
    catalog = read(ROOT / "corpus/catalog.json")["parents"]
    names = list(s["names"])
    family = np.array([25 if c in (0, 118) else names.index(catalog[str(c)][2:]) for c in codes])
    y = family[leaf]
    assert np.array_equal(y[: len(ids)], [hist[i][2] for i in ids])
    assert np.array_equal(y[len(ids) :], s["y"])
    assert len(codes) == 116 and set(raw[: len(ids)]) == set(codes)
    return x, y, leaf, np.eye(26, dtype="f")[family], s


def init(dim, hidden, nleaf, seed):
    rng = np.random.default_rng(seed)

    def w(a, b):
        return rng.standard_normal((a, b), dtype="f") / np.float32(np.sqrt(a))

    return [
        w(dim, hidden),
        np.zeros(hidden, "f"),
        w(hidden, 26),
        np.zeros(26, "f"),
        w(hidden, nleaf),
        np.zeros(nleaf, "f"),
    ]


def train(initial, x, y, leaf, bank, epochs, lr, alpha, parent_weight, seed):
    params = [v.copy() for v in initial]
    rng = np.random.default_rng(seed)
    first = [np.zeros_like(v) for v in params]
    second = [np.zeros_like(v) for v in params]
    t = 0
    for epoch in range(epochs):
        order = rng.permutation(bank)
        for start in range(0, len(order), 256):
            ix = order[start : start + 256]
            mask = (rng.random((len(ix), len(params[1]))) > 0.2).astype("f") / 0.8
            loss, grads = objective(params, x[ix], y[ix], leaf[ix], alpha, mask, parent_weight)
            assert np.isfinite(loss)
            t += 1
            step = lr * np.sqrt(1 - 0.999**t) / (1 - 0.9**t)
            for a, m, v, g in zip(params, first, second, grads):
                m *= 0.9
                m += 0.1 * g
                v *= 0.999
                v += 0.001 * g * g
                a -= step * m / (np.sqrt(v) + 1e-8)
    return params


def predict(params, x, family):
    W, b, V, c, U, d = params
    h = np.tanh(x @ W + b)
    return softmax(h @ V + c), softmax(h @ U + d) @ family


def main(seed):
    check()
    start = time.monotonic()
    x, y, leaf, family, s = data()
    n = len(x) - 2000
    initial = init(x.shape[1], 128, len(family), seed)
    outputs = {}
    for name, alpha, parent_weight in [
        ("single", 0.0, 1.0),
        ("joint", 0.6, 1.0),
        ("fine", 1.0, 0.0),
    ]:
        pre = train(initial, x, y, leaf, np.arange(n), 9, 0.002, alpha, parent_weight, seed)
        out = np.zeros((2000, 26), dtype="f")
        aux = np.zeros_like(out)
        seen = np.zeros(len(out), int)
        for tr, te in folds(s["groups"]):
            assert not set(s["groups"][tr]) & set(s["groups"][te])
            tuned = train(pre, x, y, leaf, tr + n, 5, 0.00075, alpha, parent_weight, seed)
            out[te], aux[te] = predict(tuned, x[n + te], family)
            seen[te] += 1
        assert (seen == 1).all() and np.allclose(out.sum(1), 1) and np.allclose(aux.sum(1), 1)
        outputs[name] = (out if parent_weight else aux)[:, :25]
        if alpha and parent_weight:
            outputs["aggregate"] = aux[:, :25]
            outputs["combined"] = ((out + aux) * 0.5)[:, :25]
        print(
            name,
            round(time.monotonic() - start, 1),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            flush=True,
        )
    del x
    prior = np.load(D / "cvcoverage.npz")["previous"]
    for name, p in list(outputs.items()):
        mix = np.maximum(prior, 1e-10) ** 0.8 * np.maximum(p, 1e-10) ** 0.2
        veto = (prior.argmax(1) == 17) | (mix.argmax(1) == 17)
        mix[veto] = prior[veto]
        outputs[name + "_mix"] = mix
    # Matched changes in distribution relative to the coarse classifier only.
    for name in ["aggregate", "fine"]:
        offset = np.log(outputs[name].clip(min=1e-8)) - np.log(outputs["single"].clip(min=1e-8))
        mix = prior * np.exp(0.2 * offset.clip(-2, 2))
        veto = (prior.argmax(1) == 17) | (mix.argmax(1) == 17)
        mix[veto] = prior[veto]
        outputs[name + "_shift_mix"] = mix
    if seed == 20261216 and (D / "cvnetwork.npz").exists():
        with np.load(D / "cvnetwork.npz") as prev:
            for key in prev.files:
                assert np.array_equal(prev[key], outputs[key])
    np.savez(D / f"network-{seed}.npz", **outputs)
    if seed == 20261216:
        np.savez(D / "network-scores.npz", **outputs)


if __name__ == "__main__":
    import sys

    for seed in range(20261216, 20261216 + (5 if "--seeds" in sys.argv else 1)):
        print(seed, flush=True)
        main(seed)
