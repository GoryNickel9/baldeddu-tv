"""Matched channel/leaf sampling in the public external bank. Raspberry only."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
from research.goal90.offline_goal90_fitbank import F, U, read, unit
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
from scipy.linalg import solve
from scipy.special import softmax
import json
import numpy as np
import subprocess


def fit(x, y, tr, query):
    z = x[tr]
    target = np.eye(26, dtype="f")[y[tr]]
    reg = z.T @ z
    reg.flat[:: len(reg) + 1] += 1
    mu = target.mean(0)
    return mu + query @ solve(reg, z.T @ (target - mu), assume_a="pos")


def main():
    subprocess.run(["sha256sum", "--quiet", "-c", F / "training.sha256"], check=True)
    s = dict(np.load(D / "signals.npz"))
    ext = np.load(F / "train.npz")
    labels = read(U / "labels.json") | read(F / "labels.json")
    meta = read(U / "meta.json") | read(F / "meta.json")
    keys = [*np.load(U / "query.npz")["keys"], *ext["keys"]]
    assert len(set(keys)) == len(keys) == 4045 and set(keys) == set(labels) == set(meta)
    channels = np.array([meta[k]["channel"] for k in keys])
    assert not set(channels[:2000]) & set(channels[2000:])
    leaf = np.array([labels[k] for k in keys])
    names = list(s["names"])
    parent = read(ROOT / "corpus/catalog.json")["parents"]
    y = np.array([25 if j in (0, 118) else names.index(parent[str(j)][2:]) for j in leaf])
    assert np.array_equal(y[:2000], s["y"])
    x = np.vstack([s["emb"], ext["emb"]]).astype("f")
    x = unit(x - x[2000:].mean(0))
    prior = np.load(D / "cvcandidate.npz")["blend"]
    pred, keep = selection(s, prior)
    rng = np.random.default_rng(20261216)
    pool = {}
    for i in rng.permutation(np.arange(2000, len(keys))):
        if y[i] not in (17, 25):
            pool.setdefault((leaf[i], channels[i]), i)
    candidates = np.array(list(pool.values()))
    source = set(np.load(U / "query.npz")["leaves"].astype(int))
    assert set(leaf[candidates]) <= source
    control = np.zeros((2000, 26))
    targeted = np.zeros_like(control)
    random = np.zeros((20, 2000, 26))
    support = np.full(2000, -1)
    q = np.load(U / "query.npz")
    codes = q["leaves"].astype(int)
    families = np.array([names.index(parent[str(code)][2:]) for code in codes])
    gate = np.zeros((2000, 25), dtype="f")
    logs = []
    for f, (tr, te) in enumerate(folds(s["groups"])):
        assert not set(channels[te]) & set(channels[tr])
        counts = {code: len(set(channels[tr][leaf[tr] == code])) for code in source}
        add = []
        for code in sorted(source):
            choices = candidates[leaf[candidates] == code]
            add.extend(choices[: max(0, 11 - counts[code])])
        add = np.array(add, dtype=int)
        assert 0 < len(add) < len(candidates)
        assert all(counts[j] < 11 for j in leaf[add])
        support[te] = [counts.get(j, 0) for j in leaf[te]]
        # Select a leaf within each candidate family with the historical model.
        for j in np.unique(families):
            mask = families == j
            candidate = q["special"][te][:, mask]
            rare = np.array([counts[code] < 11 for code in codes[mask]], dtype="f")
            gate[te, j] = (candidate @ rare) / candidate.sum(1).clip(min=1e-8)

        def estimate(extra):
            return fit(x, y, np.concatenate([tr, extra]), x[te])

        control[te] = fit(x, y, tr, x[te])
        targeted[te] = estimate(add)
        for out in random:
            out[te] = estimate(rng.choice(candidates, len(add), replace=False))
        logs.append(
            [
                len(add),
                len(set(leaf[add])),
                len(set(channels[add])),
                sum(c < 11 for c in counts.values()),
                int(sum(counts[j] + (leaf[add] == j).sum() < 11 for j in counts)),
            ]
        )
        print(f, logs[-1], flush=True)
    assert (support >= 0).all()

    # Transfer only the change in logits, so the control is exactly the current baseline.
    def transfer(z):
        p = prior * np.exp(1.6 * (z[:, :25] - control[:, :25]))
        veto = (pred == 17) | (p.argmax(1) == 17)
        p[veto] = prior[veto]
        return p

    def standalone(z):
        return softmax(8 * z, axis=1)[:, :25]

    models = {
        "alone": standalone(control),
        "extra": standalone(targeted),
        "matched": standalone(random.mean(0)),
        "targeted": transfer(targeted),
        "random_mean": transfer(random.mean(0)),
    }

    def restricted(z):
        weight = gate[np.arange(len(y[:2000])), pred, None]
        p = prior * np.exp(1.6 * weight * (z[:, :25] - control[:, :25]))
        veto = (pred == 17) | (p.argmax(1) == 17)
        p[veto] = prior[veto]
        return p

    models["restricted"] = restricted(targeted)
    models["restricted_mean"] = restricted(random.mean(0))
    music = leaf[:2000] == 117

    def hits(p):
        a, b = selection(s, p)
        return b & (a == s["y"])

    reference = hits(prior)
    transfer_hits = hits(models["targeted"])
    draws = [int(hits(transfer(z)).sum()) for z in random]
    alone = [int(hits(standalone(z)).sum()) for z in random]
    groups = []
    for lo, hi in [(0, 5), (5, 11), (11, 1000)]:
        valid = (support >= lo) & (support < hi) & ~np.isin(s["y"], [17, 25])
        groups.append(
            [
                int((valid & z).sum())
                for z in [
                    reference,
                    transfer_hits,
                    transfer_hits & ~reference,
                    reference & ~transfer_hits,
                ]
            ]
        )
    restricted_draws = [int(hits(restricted(z)).sum()) for z in random]
    bootstrap = {}
    for name in ["targeted", "random_mean", "restricted", "restricted_mean"]:
        h = hits(models[name])
        diff = np.bincount(s["groups"], weights=h.astype(int) - reference.astype(int))
        boot = np.random.default_rng(20261216)
        sample = np.array(
            [diff[boot.integers(len(diff), size=(100, len(diff)))].sum(1) for _ in range(100)]
        )
        bootstrap[name] = [
            int((h & ~reference).sum()),
            int((reference & ~h).sum()),
            *np.percentile(sample, [2.5, 97.5]).tolist(),
        ]
    results = {key: score(s, p, music) for key, p in models.items()}
    for key, v in results.items():
        assert v["1800"]["hits"] == int(hits(models[key]).sum())
        print(key, v["1800"])
    print("random", min(draws), np.median(draws), max(draws))
    stats = dict(
        paired=bootstrap,
        restricted=restricted_draws,
        folds=logs,
        groups=groups,
        draws=draws,
        alone=alone,
        available=len(candidates),
        used=len(set(leaf[candidates])),
        baseline=int(reference.sum()),
    )
    assert sum(row[0] for row in groups) == stats["baseline"]
    assert sum(row[1] for row in groups) == int(transfer_hits.sum())
    np.savez(D / "cvtargeted.npz", **models)
    (D / "cvtargeted.json").write_text(json.dumps(results, indent=2))
    (D / "targeted-analysis.json").write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
