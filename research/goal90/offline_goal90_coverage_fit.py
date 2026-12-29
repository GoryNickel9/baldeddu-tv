"""Evaluate channel-diverse expansion on unchanged development folds."""

from research.goal90.offline_goal90_targeted import (
    ROOT,
    D,
    F,
    U,
    read,
    unit,
    fit,
    selection,
    folds,
    score,
)
import json
import subprocess
import numpy as np


def main():
    new = D / "coverage-bank"
    s = dict(np.load(D / "signals.npz"))
    prior = np.load(D / "cvcandidate.npz")["blend"]
    pred, keep = selection(s, prior)
    names = list(s["names"])
    parents = read(ROOT / "corpus/catalog.json")["parents"]
    y = list(s["y"])
    x = [s["emb"]]
    meta = read(U / "meta.json")
    seen = {m["channel"] for m in meta.values()}
    sets = []
    codes = {
        v["id"]
        for v in read(ROOT / "approved113.json")["voci"]
        if v["id"] != 118 and parents[str(v["id"])][2:] != names[17]
    }
    counts = {c: set() for c in codes}
    stats = []
    rng = np.random.default_rng(20261216)
    for folder in (F, new):
        subprocess.run(["sha256sum", "--quiet", "-c", folder / "training.sha256"], check=True)
        data = np.load(folder / "train.npz")
        meta = read(folder / "meta.json")
        labels = read(folder / "labels.json")
        assert set(labels) == set(meta) == set(data["keys"])
        channels = {m["channel"] for m in meta.values()}
        assert not channels & seen
        seen.update(channels)
        if folder == new:
            assert len(channels) == len(meta) == 469
        x.append(data["emb"])
        start = len(y)
        sample = {}
        for i, k in enumerate(data["keys"]):
            code = labels[k]
            y.append(25 if code in (0, 118) else names.index(parents[str(code)][2:]))
        for i in rng.permutation(len(labels)):
            k = data["keys"][i]
            code = labels[k]
            if code not in counts:
                continue
            ch = meta[k]["channel"]
            counts[code].add(ch)
            sample.setdefault((ch, code), start + i)
        sets.append(np.array(list(sample.values())))
        stats.append(
            [
                len(sample),
                sum(not v for v in counts.values()),
                sum(len(v) < 5 for v in counts.values()),
                sum(len(v) >= 11 for v in counts.values()),
            ]
        )
    A, B = sets
    assert len(A) == 504 and len(B) == 458 and len(codes) == 111
    y = np.array(y)
    x = unit(np.vstack(x) - x[1].mean(0))
    assert len(y) == len(x)
    variants = {"previous": A, "fresh": B, "both": np.r_[A, B]}
    matched = [rng.choice(A, len(B), replace=False) for _ in range(20)]
    outputs = {k: np.zeros_like(prior) for k in variants}
    raw = {k: np.zeros_like(prior) for k in variants}
    outputs.update({k + "_centered": np.zeros_like(prior) for k in variants})
    shifts = []
    random = np.zeros((len(matched), *prior.shape))
    for tr, te in folds(s["groups"]):
        baseline = fit(x, y, tr, x[te])

        def update(idx):
            z = fit(x, y, np.r_[tr, idx], x[te])
            p = prior[te] * np.exp(1.6 * (z[:, :25] - baseline[:, :25]))
            veto = (pred[te] == 17) | (p.argmax(1) == 17)
            p[veto] = prior[te][veto]
            return p, z

        for key, bank in variants.items():
            p, z = update(bank)
            outputs[key][te] = p
            raw[key][te] = z[:, :25]
            # Removing the mean logit shift uses only the training inputs.
            ztr = fit(x, y, np.r_[tr, bank], x[tr])
            offset = ztr.mean(0) - np.eye(26, dtype="f")[y[tr]].mean(0)
            adjust = prior[te] * np.exp(1.6 * (z[:, :25] - baseline[:, :25] - offset[:25]))
            veto = (pred[te] == 17) | (adjust.argmax(1) == 17)
            adjust[veto] = prior[te][veto]
            outputs[key + "_centered"][te] = adjust
            if key == "both":
                shifts.append(offset)
        for j, bank in enumerate(matched):
            random[j, te] = update(bank)[0]
    truth = read(U / "labels.json")
    music = np.array([truth[k] == 117 for k in np.load(U / "query.npz")["keys"]])

    def hits(p):
        a, b = selection(s, p)
        return b & (a == s["y"])

    prev = hits(np.load(D / "cvtargeted.npz")["targeted"])
    draws = [int(hits(p).sum()) for p in random]
    diag = dict(
        support=stats, draws=draws, changes={}, cost=sum(read(new / "charged.json").values())
    )
    diag["shifts"] = np.mean(shifts, axis=0).tolist()
    for key, p in outputs.items():
        h = hits(p)
        diff = np.bincount(s["groups"], weights=h.astype(int) - prev.astype(int))
        rng = np.random.default_rng(20261216)
        sample = np.array(
            [diff[rng.integers(len(diff), size=(100, len(diff)))].sum(1) for _ in range(100)]
        )
        diag["changes"][key] = [
            int((h & ~prev).sum()),
            int((prev & ~h).sum()),
            *np.percentile(sample, [2.5, 97.5]).tolist(),
        ]
    from scipy.special import softmax

    outputs.update({k + "_alone": softmax(8 * p, axis=1) for k, p in raw.items()})
    results = {k: score(s, p, music) for k, p in outputs.items()}
    for k, item in results.items():
        print(k, item["1800"]["hits"], item["1800"]["music"])
    print(diag)
    np.savez(D / "cvcoverage.npz", **outputs)
    (D / "cvcoverage.json").write_text(json.dumps(results, indent=2))
    (D / "coverage-analysis.json").write_text(json.dumps(diag, indent=2))


if __name__ == "__main__":
    main()
