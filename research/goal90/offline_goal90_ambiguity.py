"""Estimate ambiguity using historical models and out-of-channel regression on Raspberry."""

from research.goal90.offline_goal90_host import ROOT, D
import json
import re
import resource
import numpy as np


def folds(groups):
    # Same non-shuffled, size-balanced assignment as the development split.
    sizes = np.bincount(groups)
    load = np.zeros(5)
    split = np.zeros(len(sizes), int)
    for group in np.argsort(sizes)[::-1]:
        split[group] = np.argmin(load)
        load[split[group]] += sizes[group]
    for fold in range(5):
        tr = np.flatnonzero(split[groups] != fold)
        te = np.flatnonzero(split[groups] == fold)
        assert not set(groups[tr]).intersection(groups[te])
        yield tr, te


def ridge(x, y, groups, penalty):
    result = np.zeros_like(y, dtype=float)
    assigned = np.zeros(len(groups), int)
    for tr, te in folds(groups):
        mu = x[tr].mean(0)
        scale = np.maximum(0.02, x[tr].std(0))
        a = (x[tr] - mu) / scale
        target_mean = y[tr].mean(axis=0)
        weights = np.linalg.solve(
            a.T @ a + penalty * np.eye(x.shape[1]), a.T @ (y[tr] - target_mean)
        )
        result[te] = ((x[te] - mu) / scale) @ weights + target_mean
        assigned[te] += 1
    assert (assigned == 1).all() and np.isfinite(result).all()
    return result


def signals(d, rows):
    # No development predictions enter the regression, even for training rows.
    group = d["groups"]
    style = np.array(
        [
            [
                len(t),
                len(t.split()),
                len(set(t.lower().split())),
                len(author),
                sum(c.isalpha() for c in t),
                sum(c.isdigit() for c in t),
                int(bool(re.search(r"\b(intervista|podcast|talk|live|diretta)\b", t, re.I))),
                int(bool(re.search(r"\b(episodio|puntata|ep|parte|storie|trailer)\b", t, re.I))),
                int("?" in t),
                t.count("#"),
                int("|" in t),
                int(":" in t),
                len(re.findall(r"\b[a-zA-Z]{5,}\b", t)),
                int("!" in t),
            ]
            for t, author in rows
        ],
        float,
    )
    style = np.column_stack([style, d["topics"], np.eye(32)[d["category"]]])
    base = [d["router"], d["lex"], d["knn"]]
    rest = []
    for stem, names in [
        ("historical", ["balanced", "cues", "word", "char"]),
        ("semantic", ["balanced", "semantic", "near35"]),
        ("details", ["desc", "tags"]),
    ]:
        with np.load(D / (stem + ".npz"), allow_pickle=False) as data:
            for key in names:
                v = data[key]
                if v.shape[1] == 26:
                    rest.append(v[:, 25])
                base.append(v[:, :25])
    for p in base:
        a = np.sort(p, axis=1)
        rest.extend([a[:, -1], a[:, -1] - a[:, -2], (p * p).sum(1)])
    average = np.mean(base, axis=0)
    peer = np.zeros((group.max() + 1, 25))
    np.add.at(peer, group, average)
    peer = (peer[group] - average) / np.maximum(1, np.bincount(group)[group, None] - 1)
    votes = np.eye(25)[np.stack([v.argmax(1) for v in base])].mean(0)
    rest.extend([(peer * average).sum(1), peer.max(1), average.max(1), votes.max(1)])
    return np.column_stack([style, *rest, average, peer]), np.column_stack(
        [average, votes, peer, d["router"]]
    )


def main():
    s = dict(np.load(D / "signals.npz"))
    y, g = s["y"], s["groups"]
    rows = json.loads((D / "public.json").read_bytes())
    X, Z = signals(s, rows)
    raw = np.load(D / "cvcombined.npz")["mean"]
    gate = ridge(X, np.column_stack([y == 25, y == 17]).astype(float), g, 1200)
    penalty = np.clip(gate, 0, 1).sum(1).clip(0, 1)
    # A second independent estimate of broad topic, including unassignable outcomes.
    target = ridge(np.column_stack([X, Z]), np.eye(26)[y], g, 450)
    prob = np.clip(target[:, :25], 0, 1)
    trial = {
        "gate": raw * np.exp(-2 * penalty[:, None]),
        "calibrated": raw * np.exp(-4 * penalty[:, None]),
        "topic": raw * 0.85 + 0.15 * prob**2,
        "joint": (0.85 * raw + 0.15 * prob**2) * np.exp(-2 * penalty[:, None]),
    }
    root = ROOT / "unseen2000"
    labels = json.loads((root / "labels.json").read_bytes())
    keys = np.load(root / "query.npz")["keys"]
    music = np.array([str(labels[k]) == "117" for k in keys])
    report = {}
    for name, p in trial.items():
        out = p.argmax(axis=1)
        valid = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (out != 17))
        rank = valid[np.argsort(-p[valid].max(axis=1), kind="stable")]
        report[name] = {}
        for size in (800, 1000, 1200, 1400, 1600, 1800):
            ix = rank[:size]
            hits = int((out[ix] == y[ix]).sum())
            report[name][str(size)] = {
                "n": len(ix),
                "hits": hits,
                "agreement": round(hits / len(ix), 5),
                "unknown": int((y[ix] == 25).sum()),
                "music": int(music[ix].sum()),
            }
        print(name, report[name]["1800"])
    (D / "cvambiguity.json").write_text(json.dumps(report, indent=2))
    np.savez_compressed(D / "cvambiguity.npz", **trial)
    print("peak KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
