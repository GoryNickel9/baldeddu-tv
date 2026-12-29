"""Train a shared listwise scoring function on historical examples only."""

from research.goal90.offline_goal90_host import ROOT, D
import numpy as np
import json, resource


def softmax(z):
    p = np.exp(z - z.max(1, keepdims=True))
    return p / p.sum(1, keepdims=True)


def build():
    h = np.load(D / "historical-choices.npz")
    s = h["scores"]
    n = len(h["y"])
    assert len(s) == n + 2000 and s.shape[1:] == (26, 8)
    x = np.empty((len(s), 26, 40), np.float32)
    for k in range(10):
        if k < 8:
            v = s[:, :, k]
        elif k == 8:
            v = h["probe"]
        else:
            v = np.pad(np.log1p(h["title"]) + 0.6 * np.log1p(h["author"]), ((0, 0), (0, 1)))
        mu = v[:n].mean(0)
        sd = v[:n].std(0).clip(min=1e-5)
        z = (v - mu) / sd
        x[:, :, 4 * k] = v
        x[:, :, 4 * k + 1] = z
        x[:, :, 4 * k + 2] = v - v.max(1, keepdims=True)
        x[:, :, 4 * k + 3] = z - z.max(1, keepdims=True)
    stats = x[:n].reshape(-1, x.shape[2])
    center = stats.mean(0, dtype=np.float64).astype(np.float32)
    scale = (
        np.sqrt(
            sum(np.square(b - center).sum(0, dtype=np.float64) for b in np.array_split(stats, 32))
            / len(stats)
        )
        .clip(min=1e-6)
        .astype(np.float32)
    )
    x -= center
    x /= scale
    np.clip(x, -6, 6, out=x)
    return x, h["y"], h["g"]


def train(x, y, weights, seed):
    # Shared 16-unit hidden layer over all candidates. Minimize weighted list cross-entropy.
    gen = np.random.default_rng(seed)
    n = len(y)
    d = x.shape[2]
    params = [
        gen.normal(0, 0.1, (d, 16)).astype(np.float32),
        np.zeros(16, np.float32),
        gen.normal(0, 0.15, 16).astype(np.float32),
    ]
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    t = 0
    for epoch in range(10):
        order = gen.permutation(n)
        loss = 0.0
        for start in range(0, n, 256):
            ii = order[start : start + 256]
            rows = np.arange(len(ii))
            a = x[ii].reshape(-1, d)
            W, b, w = params
            hidden = np.tanh(a @ W + b)
            p = softmax((hidden @ w).reshape(len(ii), 26))
            loss -= np.log(p[rows, y[ii]].clip(min=1e-8)).sum()
            p[rows, y[ii]] -= 1
            delta = (p * (weights[ii, None] / len(ii))).ravel()
            dh = (delta[:, None] * w) * (1 - hidden**2)
            grads = [a.T @ dh, dh.sum(0), hidden.T @ delta]
            t += 1
            for j, grad in enumerate(grads):
                m[j] = 0.9 * m[j] + 0.1 * grad
                v[j] = 0.999 * v[j] + 0.001 * grad**2
                params[j] -= 0.006 * (m[j] / (1 - 0.9**t)) / (np.sqrt(v[j] / (1 - 0.999**t)) + 1e-7)
        if epoch in (0, 9):
            print("optimization", epoch, float(loss / n), flush=True)
    h = np.tanh(x[n:] @ params[0] + params[1])
    return softmax(h @ params[2])


def main():
    x, y, g = build()
    counts = np.bincount(g)[g]
    prior = np.load(D / "cvbias.npz")["inclusive"]
    model = {}
    for name, power in [("ordinary", 0), ("channels", 0.5)]:
        w = counts.astype(np.float32) ** (-power)
        prob = train(x, y, w / w.mean(), 20261215)
        assert np.isfinite(prob).all() and np.allclose(prob.sum(1), 1)
        model[name] = prob[:, :25]
        model[name + "_blend"] = prior**0.8 * prob[:, :25] ** 0.4
        print(name, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
    np.savez(D / "cvlist.npz", **model)
    evaluate(model)


def evaluate(model):
    s = np.load(D / "signals.npz")
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    report = {}
    for k, p in model.items():
        pred = p.argmax(1)
        ok = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (pred != 17))
        rank = ok[np.argsort(-p[ok].max(1), kind="stable")]
        metric = {}
        for n in (1000, 1400, 1600, 1800):
            ix = rank[:n]
            hits = int((s["y"][ix] == pred[ix]).sum())
            metric[str(n)] = dict(
                n=len(ix), hits=hits, music=int(music[ix].sum()), agreement=hits / len(ix)
            )
        report[k] = metric
        print(k, metric["1800"])
    (D / "cvlist.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
