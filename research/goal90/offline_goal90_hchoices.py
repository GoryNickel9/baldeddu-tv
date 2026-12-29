"""Cross-channel features for a historical candidate ranker. No development outcomes."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_encode import texts
from research.goal90.offline_goal90_cues import features
from research.goal90.offline_goal90_ambiguity import folds
import re, html, unicodedata, json, hashlib, resource
import numpy as np


def norm(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", html.unescape(s)).casefold())


def unit(x):
    return x / np.linalg.norm(x, axis=1, keepdims=True).clip(min=1e-6)


def read(f):
    return json.loads(f.read_bytes())


def projections(x, bank, test, y):
    # Three feature views: regularized discriminant, channel-neutral prior and per-class density.
    Z = x[bank]
    h = np.eye(26, dtype=np.float32)[y[bank]]
    freq = h.sum(0)
    assert np.min(freq) > 0
    protos = (h.T @ Z) / freq[:, None]
    sim = x[test] @ unit(protos).T
    target = h / freq[None, :] ** 0.5
    sigma = Z.T @ Z
    W = Z.T @ target
    result = [sim]
    for penalty in (1.0, 18.0):
        a = sigma.copy()
        a.flat[:: len(a) + 1] += penalty
        val = x[test] @ np.linalg.solve(a, W)
        result.extend([val, val * freq[None, :] ** 0.5])
    del Z
    # Compute top three per family in blocks; no video of the query channel in the bank.
    peak = np.empty_like(sim)
    mean = np.empty_like(sim)
    contrast = np.empty_like(sim)
    for j in range(26):
        sub = x[bank[y[bank] == j]]
        for k in range(0, len(test), 256):
            sl = slice(k, k + 256)
            p = x[test[sl]] @ sub.T
            peak[sl, j] = p.max(1)
            p.partition(-3, axis=1)
            mean[sl, j] = p[:, -3:].mean(1)
            contrast[sl, j] = (peak[sl, j] - p.mean(1)) / np.maximum(p.std(1), 0.01)
    return np.stack(result + [peak, mean, contrast], axis=2)


def main():
    hist = read(D / "train.json")
    dev = read(D / "public.json")
    assert len(dev) == 2000
    for pool in (dev, list(read(D / "validation/pool.json").values())):
        for i in [0, 1]:
            assert not {norm(r[i]) for r in hist} & {norm(r[i]) for r in pool}
    selected = [i for i, r in enumerate(hist) if norm(r[1]) and norm(r[0])]
    rows = [hist[i] for i in selected] + dev
    n = len(selected)
    assert n == 16324
    g = np.unique([norm(r[1]) for r in rows[:n]], return_inverse=True)[1]
    y = np.array([r[2] for r in rows[:n]])
    names = np.load(D / "signals.npz")["names"]
    assert list(names) == [
        k[2:] for k in sorted(set(read(ROOT / "corpus/catalog.json")["parents"].values()))
    ]
    with np.load(D / "vectors.npz") as data:
        assert data["sig"] == hashlib.sha256(json.dumps(texts()).encode()).hexdigest()
        vec = data["x"]
        assert len(vec) == len(hist) + len(dev) + 26
        x = vec[selected + list(range(len(hist), len(hist) + len(dev)))].astype(
            np.float32, copy=False
        )
        proto = vec[-26:].copy()
        del vec
    origin = x[:n].mean(0)
    x -= origin
    x /= np.linalg.norm(x, axis=1, keepdims=True).clip(min=1e-6)
    probe = x @ unit(proto - origin).T
    s = np.empty((len(x), 26, 8), np.float32)
    count = np.zeros(len(x), int)
    for j, (bank, test) in enumerate([*folds(g), (np.arange(n), np.arange(n, len(x)))]):
        if j < 5:
            assert not set(g[bank]) & set(g[test])
        assert bank.max() < n
        s[test] = projections(x, bank, test, y)
        count[test] += 1
        print(
            j, len(bank), len(test), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True
        )
    del x
    assert (count == 1).all() and np.isfinite(s).all()
    title, author = features(rows, names)
    np.savez(
        D / "historical-choices.npz",
        scores=s,
        probe=probe,
        y=y,
        g=g,
        title=title.astype(np.float32),
        author=author.astype(np.float32),
    )
    print("examples", len(y), "groups", len(np.unique(g)), flush=True)


if __name__ == "__main__":
    main()
