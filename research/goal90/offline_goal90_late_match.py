"""Token alignment to the approved catalog. No labels or channel metadata needed."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_late_encode import source
from collections import Counter
import hashlib, json, numpy as np, resource


def unit(x):
    return x / np.linalg.norm(x, axis=1, keepdims=True).clip(min=1e-6)


def read():
    data = json.loads((D / "late-input.json").read_bytes())
    assert data["digest"] == hashlib.sha256(json.dumps(source()).encode()).hexdigest()
    ids = [x[start:-1] for x, start in zip(data["ids"], data["starts"], strict=True)]
    vec = {}
    for path in (D / "late").glob("[0-9]*.npz"):
        with np.load(path) as a:
            assert a["digest"] == data["digest"]
            idx = a["index"]
            sizes = [len(ids[i]) for i in idx]
            raw = a["vec"]
            assert len(raw) == sum(sizes)
            assert not set(vec) & set(idx)
            vec.update(zip(idx, np.split(raw, np.cumsum(sizes)[:-1]), strict=True))
    assert set(vec) == set(range(len(ids)))
    return ids, vec


def main():
    ids, v = read()
    names = list(np.load(D / "signals.npz")["names"])
    defs = json.loads((ROOT / "approved113.json").read_bytes())["voci"]
    parents = np.array([25 if r["id"] == 118 else names.index(r["categoria"]) for r in defs])
    m = len(defs)
    doc = np.vstack([v[i] for i in range(m)]).astype(np.float32)
    mu = doc.mean(0)
    doc = unit(doc - mu)
    freq = Counter(t for row in ids[m:] for t in set(row))

    def weights(row):
        w = np.array([np.log(2002 / (1 + freq[t])) for t in row], np.float32)
        return w / w.sum()

    def agg(x, starts):
        return np.add.reduceat(x, starts, axis=0)

    ds = np.r_[0, np.cumsum(list(map(len, ids[:m])))[:-1]]
    dw = np.concatenate(list(map(weights, ids[:m])))
    dc = unit(agg(doc * dw[:, None], ds))
    scores = []
    for i in range(m, len(ids), 20):
        rows = ids[i : i + 20]
        ts = np.r_[0, np.cumsum(list(map(len, rows)))[:-1]]
        tw = np.concatenate(list(map(weights, rows)))
        h = unit(np.vstack([v[j] for j in range(i, i + len(rows))]).astype(np.float32) - mu)
        p = h @ doc.T
        title = np.maximum.reduceat(p, ds, axis=1)
        reverse = np.maximum.reduceat(p, ts, axis=0)
        a = agg(title * tw[:, None], ts)
        b = agg(reverse.T * dw[:, None], ds).T
        c = np.maximum.reduceat(title, ts, axis=0)
        d = unit(agg(h * tw[:, None], ts)) @ dc.T
        scores.append(np.stack([a, b, c, d, (a + b) * 0.5], axis=2))
    arr = np.vstack(scores)
    assert arr.shape == (2000, 115, 5) and np.isfinite(arr).all()
    top = np.stack([arr[:, parents == j].max(1) for j in range(26)], axis=1)
    np.savez(D / "late-sim.npz", top=top, arr=arr, parents=parents)
    print(top.shape, arr.shape, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
