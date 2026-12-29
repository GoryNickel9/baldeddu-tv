"""Private supervised contrastive projection learned on historical channels only."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_hchoices import norm, read, texts
import numpy as np
import hashlib, resource, time, json


def prepare():
    hist = read(D / "train.json")
    dev = read(D / "public.json")
    idx = [i for i, r in enumerate(hist) if norm(r[0]) and norm(r[1])]
    assert len(idx) == 16324 and len(dev) == 2000
    for target in [dev, list(read(D / "validation/pool.json").values())]:
        for j in (0, 1):
            assert not {norm(r[j]) for r in target} & {norm(hist[i][j]) for i in idx}
    with np.load(D / "vectors.npz") as data:
        assert data["sig"] == hashlib.sha256(json.dumps(texts()).encode()).hexdigest()
        x = data["x"][idx + list(range(len(hist), len(hist) + len(dev)))].astype(
            np.float32, copy=False
        )
    y = np.array([hist[i][2] for i in idx])
    g = np.unique([norm(hist[i][1]) for i in idx], return_inverse=True)[1]
    bank = np.load(D / "historical-choices.npz")
    assert np.array_equal(y, bank["y"]) and np.array_equal(g, bank["g"])
    mu = x[: len(y)].mean(0)
    x -= mu
    x /= np.linalg.norm(x, axis=1, keepdims=True).clip(min=1e-6)
    return x, y, g, mu


def unit(x):
    norm = np.linalg.norm(x, axis=1, keepdims=True).clip(min=1e-9)
    return x / norm, norm


def objective(x, y, g, W, V, alpha):
    # Shared normalized embedding, unit class prototypes. Channels cannot be their own positives.
    h, hn = unit(x @ W)
    v, vn = unit(V)
    scale = 12.0

    def ce(logits, target, weight):
        z = logits - logits.max(1, keepdims=True)
        e = np.exp(z)
        p = e / e.sum(1, keepdims=True)
        return -(target * (z - np.log(e.sum(1, keepdims=True))) * weight).sum(), (
            p - target
        ) * weight

    known = y != 25
    valid = (g[:, None] != g[None, :]) & known[None, :]
    positive = (y[:, None] == y[None, :]) & valid
    counts = positive.sum(1, keepdims=True)
    truth = (positive / np.maximum(counts, 1)).astype(x.dtype)
    weight = (counts > 0).astype(x.dtype) * alpha / max(1, (counts > 0).sum())
    a, d = ce(np.where(valid, scale * (h @ h.T), -1e4), truth, weight)
    b, r = ce(scale * (h @ v.T), np.eye(26, dtype=x.dtype)[y], (1 - alpha) / len(y))
    dh = scale * ((d + d.T) @ h + r @ v)
    dv = scale * r.T @ h

    def backward(grad, z, n):
        return (grad - z * (grad * z).sum(1, keepdims=True)) / n

    return a + b, x.T @ backward(dh, h, hn), backward(dv, v, vn)


def check():
    rng = np.random.default_rng(42)
    X = rng.normal(size=(12, 13))
    y = np.array([0, 1, 1, 2, 2, 2, 3, 4, 0, 0, 25, 25])
    g = np.arange(12) // 2
    W = rng.normal(size=(13, 9))
    V = rng.normal(size=(26, 9))
    val, dw, dv = objective(X, y, g, W, V, 0.45)
    eps = 1e-6
    for param, deriv in [(W, dw), (V, dv)]:
        direction = rng.normal(size=param.shape)
        param += eps * direction
        hi = objective(X, y, g, W, V, 0.45)[0]
        param -= 2 * eps * direction
        lo = objective(X, y, g, W, V, 0.45)[0]
        param += eps * direction
        assert np.isclose((hi - lo) / (2 * eps), np.sum(deriv * direction), rtol=1e-5, atol=1e-7)
    print("gradient verified", val, flush=True)


def main():
    check()
    x, y, g, mu = prepare()
    start = time.monotonic()
    out = {}
    for name, alpha in [("plain", 0.0), ("cross", 0.45)]:
        rng = np.random.default_rng(20261215)
        W = rng.normal(0, 0.035, (x.shape[1], 128)).astype(np.float32)
        V = rng.normal(0, 0.08, (26, 128)).astype(np.float32)
        m = [np.zeros_like(p) for p in (W, V)]
        v = [np.zeros_like(p) for p in (W, V)]
        step = 0
        for epoch in range(8):
            order = rng.permutation(len(y))
            losses = []
            for pos in range(0, len(order), 256):
                t = order[pos : pos + 256]
                assert t.max() < len(y)
                loss, dw, dv = objective(x[t], y[t], g[t], W, V, alpha)
                losses.append(loss)
                step += 1
                for j, (p, grad) in enumerate([(W, dw), (V, dv)]):
                    m[j] = 0.9 * m[j] + 0.1 * grad
                    v[j] = 0.999 * v[j] + 0.001 * grad**2
                    p -= (
                        0.0015
                        * (m[j] / (1 - 0.9**step))
                        / (np.sqrt(v[j] / (1 - 0.999**step)) + 1e-7)
                    )
            print(
                name,
                epoch,
                float(np.mean(losses)),
                round(time.monotonic() - start, 1),
                resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                flush=True,
            )
        h, _ = unit(x[len(y) :] @ W)
        z, _ = unit(V)
        q = np.exp(12 * h @ z.T)
        out[name] = h
        out[name + "_p"] = q / q.sum(1, keepdims=True)
        assert np.isfinite(q).all() and len(h) == 2000
        np.savez(D / ("projection-" + name + ".npz"), W=W, V=V, mu=mu)
    np.savez(D / "projection.npz", **out)


if __name__ == "__main__":
    main()
