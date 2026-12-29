"""Query-specific multiclass ridge on distinct historical channels only."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_hchoices import norm, read
from research.goal90.offline_goal90_encode import texts
from research.goal90.offline_goal90_robust import refs
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
from scipy.linalg import solve
from collections import Counter
import hashlib
import json
import numpy as np


def historical():
    hist = read(D / "train.json")
    public = read(D / "public.json")
    ids = [i for i, r in enumerate(hist) if norm(r[0]) and norm(r[1])]
    for col in (0, 1):
        assert not {norm(hist[i][col]) for i in ids} & {norm(r[col]) for r in public}
    with np.load(D / "vectors.npz") as data:
        assert data["sig"] == hashlib.sha256(json.dumps(texts()).encode()).hexdigest()
        vec = data["x"]
        x = vec[ids + list(range(len(hist), len(hist) + len(public)))].astype("f", copy=False)
    y = np.array([hist[i][2] for i in ids])
    g = np.unique([norm(hist[i][1]) for i in ids], return_inverse=True)[1]
    assert len(y) == 16324 and len(set(g)) == 5350
    del vec
    x -= x[: len(y)].mean(0)
    x /= np.sqrt(np.einsum("ij,ij->i", x, x))[:, None].clip(min=1e-6)
    return x, y, g


def specialist(top):
    x, y, g = historical()
    n = len(y)
    index = [np.flatnonzero(y == j) for j in range(25)]
    ridge = np.zeros(top.shape)
    density = np.zeros(top.shape)
    for start in range(0, len(top), 64):
        block = x[n + start : n + start + 64] @ x[:n].T
        for i, similarity in enumerate(block, start):
            bank = []
            seen = set()
            # Take best supporting example first, globally excluding repeated channels.
            candidates = np.concatenate([index[j] for j in top[i]])
            buckets = {j: [] for j in top[i]}
            for h in candidates[np.argsort(-similarity[candidates], kind="stable")]:
                if g[h] not in seen and len(buckets[y[h]]) < 24:
                    seen.add(g[h])
                    buckets[y[h]].append(h)
                    if len(seen) == 72:
                        break
            for j, label in enumerate(top[i]):
                items = buckets[label]
                if items:
                    density[i, j] = similarity[items[:5]].mean()
                    bank.extend(items)
            assert len(bank) == len(set(g[bank]))
            z = x[bank]
            K = z @ z.T
            K *= 0.65 + 0.35 * K
            K.flat[:: len(K) + 1] += 0.55
            query = similarity[bank]
            weight = solve(K, query * (0.65 + 0.35 * query), assume_a="pos")
            ridge[i] = weight @ (y[bank, None] == top[i])
    return ridge, density


def main():
    s = dict(np.load(D / "signals.npz"))
    prior = np.load(D / "cvcandidate.npz")["blend"]
    first, keep = selection(s, prior)
    top = np.argsort(-prior, axis=1, kind="stable")[:, :3]
    assert np.array_equal(first, top[:, 0])
    ridge, density = specialist(top)
    positions = np.arange(len(top))
    base = np.log(prior[positions[:, None], top].clip(min=1e-10))
    outputs = {}
    for key, extra in [
        ("ridge", ridge * 2),
        ("density", density * 6),
        ("joint", ridge + 3 * density),
    ]:
        choice = np.argmax(base + extra, axis=1)
        chosen = top[positions, choice]
        changed = (first != 17) & (chosen != 17) & (first != chosen)
        a, b = positions[changed], chosen[changed]
        c = first[changed]
        p = prior.copy()
        p[a, c], p[a, b] = prior[a, b], prior[a, c]
        assert np.array_equal(p.max(1), prior.max(1))
        assert np.array_equal(selection(s, p)[1], keep)
        outputs[key] = p

    t = refs()
    y = s["y"]
    assert np.array_equal(t[:, 0], y)
    stable = (t == y[:, None]).all(1) & ~np.isin(y, [17, 25])
    miss = keep & stable & (first != y)
    pairs = Counter(zip(first[miss].tolist(), y[miss].tolist()))
    ranks = np.argsort(-prior[miss], axis=1, kind="stable")
    rank = (ranks == y[miss, None]).argmax(1) + 1
    assert np.all(ranks[np.arange(len(rank)), rank - 1] == y[miss])
    diagnosis = dict(
        errors=len(rank),
        channels=len(set(s["groups"][miss])),
        ranks=[int((rank == 2).sum()), int((rank == 3).sum()), int((rank > 3).sum())],
        pairs=[[s["names"][a], s["names"][b], count] for (a, b), count in pairs.most_common(10)],
        effects={},
    )
    # Retrospective ceilings. No labels were used to produce rankings or selections.
    ranking = np.argsort(-prior, axis=1, kind="stable")
    diagnosis["ceilings"] = [
        int((keep & (y != 17) & (ranking[:, :j] == y[:, None]).any(1)).sum())
        for j in (1, 2, 3, 5, 25)
    ]
    assert sum(diagnosis["ranks"]) == len(rank)
    assert diagnosis["ceilings"][0] == int((keep & (first == y)).sum())
    labels = read(ROOT / "unseen2000/labels.json")
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    report = {}
    for key, p in outputs.items():
        report[key] = score(s, p, music)
        pred = p.argmax(1)
        fixed = keep & (first != y) & (pred == y)
        harmed = keep & (first == y) & (pred != y)
        assert report[key]["1800"]["hits"] == int(
            (keep & (first == y)).sum() + fixed.sum() - harmed.sum()
        )
        diagnosis["effects"][key] = [
            int(x.sum()) for x in (fixed, harmed, stable & fixed, stable & harmed)
        ]
        print(key, report[key]["1800"], diagnosis["effects"][key])
    print(diagnosis["ranks"])
    np.savez(D / "cvlocal3.npz", **outputs)
    (D / "cvlocal3.json").write_text(json.dumps(report, indent=2))
    (D / "local3-analysis.json").write_text(json.dumps(diagnosis, indent=2))


if __name__ == "__main__":
    main()
