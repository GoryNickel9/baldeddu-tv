"""Read-only E5 neighbours, consensus and category calibration for ordinary videos."""

import argparse
import hashlib
import os
import sqlite3
import numpy as np
from sklearn.preprocessing import normalize
from research.offline.offline_balanced_sample import ids, parents, RESERVED
from research.offline.offline_joint_compare import (
    ROOT,
    LAB,
    read,
    save,
    identity,
    datasets,
    choice,
    filter_votes,
    calibrate,
    metrics,
)
from research.offline.offline_e5 import text

FOLDER = LAB / "neighbours113"
KS = (5, 15, 31)


def train_data(blocks):
    tax = read(ROOT / "approved113.json")["voci"]
    mapping = {
        str(o["id"]): str(v["id"]) for v in tax if v["ruolo"] == "Interesse" for o in v["origine"]
    }
    rare = {str(v["id"]) for v in tax if v["azione"] == "Più esempi"} | {"109"}
    update = read(ROOT / "review37/labels.json")
    rows = dict(ids)
    train = {
        k: mapping[str(update.get(k, ids[k][2]))]
        for k in blocks["train"]
        if str(update.get(k, ids[k][2])) in mapping
    }
    seen = set(map(identity, rows.values()))
    for folder in ("rare113", "digital113", "art113", "artmore113"):
        labels = read(ROOT / folder / "labels.json")
        for k, r in read(ROOT / folder / "pool.json").items():
            if str(labels[k]) in rare and k not in rows and identity(r) not in seen:
                seen.add(identity(r))
                rows[k] = r
                train[k] = str(labels[k])
    assert len(train) == 9520 and len(set(train.values())) == 113
    return rows, train


def neighbours(rows, train, keys, leaves):
    ordered = list(train) + keys
    assert len(set(ordered)) == len(set(identity(rows[k]) for k in ordered)) == len(ordered)
    db = sqlite3.connect((ROOT / "e5.sqlite").as_uri() + "?mode=ro", uri=True)
    try:
        # Fetch only vectors of the named video rows. No encoder or API calls.
        def vec(k):
            digest = hashlib.sha256(text(rows[k]).encode()).digest()
            item = db.execute("SELECT vec FROM v WHERE k=?", (digest,)).fetchone()
            if item is None:
                raise ValueError("Missing frozen vector")
            return np.frombuffer(item[0], dtype=np.float32)

        z = np.stack([vec(k) for k in ordered])
    finally:
        db.close()
    assert np.isfinite(z).all()
    n = len(train)
    z = normalize(z - z[:n].mean(axis=0)).astype(np.float64)
    labels = np.searchsorted(leaves, list(train.values()))
    assert np.array_equal(leaves[labels], list(train.values()))
    result = {k: np.zeros((len(keys), len(leaves))) for k in KS}
    for lo in range(0, len(keys), 128):
        scores = z[n + lo : n + lo + 128] @ z[:n].T
        order = np.argsort(-scores, axis=1, kind="stable")[:, : max(KS)]
        sims = np.take_along_axis(scores, order, axis=1)
        weight = np.exp((sims - sims[:, :1]) / 0.10)
        for k, matrix in result.items():
            w = weight[:, :k]
            np.add.at(
                matrix,
                (lo + np.arange(len(w))[:, None], labels[order[:, :k]]),
                w / w.sum(axis=1, keepdims=True),
            )
    assert all(np.allclose(x.sum(axis=1), 1) for x in result.values())
    return result


def family(p):
    return np.array([parents.get(x, "") for x in p])


def main(stage):
    blocks = datasets()
    rows, train = train_data(blocks)
    blocks.pop("train")
    keys = sum(blocks.values(), [])
    ref = read(ROOT / "validation113/labels.json")
    assert set(keys) == set(ref) and len(keys) == 4599
    truth = np.array([str(ref[k]) for k in keys])
    block = np.repeat(list(blocks), list(map(len, blocks.values())))
    cal = block == "cal"
    with np.load(LAB / "four113.npz", allow_pickle=False) as f:
        d = dict(f)
    leaves = d["leaves"]
    eligible = np.isin(truth, leaves)
    with np.load(LAB / "strategy-input.npz", allow_pickle=False) as f:
        m = f["block"] != "weight"
        assert np.array_equal(block, f["block"][m]) and np.array_equal(
            f["actual"][m], [ids[k][2] for k in keys]
        )
        gate = ~np.isin(family(choice(f["direct"][m], f["leaves"])[0]), ["", *RESERVED])
    report = {"stage": stage, "train": len(train), "methods": {}}

    def assess(name, p, g):
        safe = np.where(gate & ~np.isin(family(p), list(RESERVED)), p, "")
        cut = calibrate(safe[cal], g[cal], truth[cal])
        out = filter_votes(safe, g, cut)[0]
        record(name, p, out, cut)
        return safe, g, cut, p

    def record(name, p, out, cut, details=None):
        assert np.all((out == "") | ((out == p) & gate & ~np.isin(family(p), list(RESERVED))))
        r = dict(cut=cut, details=details)
        for key in [*blocks, "both"]:
            m = block == key if key != "both" else ~cal
            e = m & eligible
            r[key] = dict(
                raw=metrics(truth[e], p[e]),
                accepted=metrics(truth[m], out[m]),
                excluded=int((m & ~eligible & (out != "")).sum()),
            )
        report["methods"][name] = r
        print(
            name,
            cut,
            [(r[k]["accepted"]["correct"], r[k]["accepted"]["local"]) for k in blocks],
            r["both"]["raw"]["correct"],
            flush=True,
        )

    e5 = choice(d["semantic"], leaves)
    ebase = assess("e5", *e5)
    mixed = choice((d["semantic"] + d["lexical"]) / 2, leaves)
    assess("mixed", *mixed)
    for name in ("e5", "mixed"):
        prev = read(LAB / "four113.json")["methods"][name]
        for k in blocks:
            cur = report["methods"][name][k]
            assert (
                cur["raw"] == prev[k]["raw"]
                and {**cur["accepted"], "excluded": cur["excluded"]} == prev[k]["calibrated"]
            )
    path = FOLDER / "votes.npz"
    if stage == 1:
        votes = neighbours(rows, train, keys, leaves)
        np.savez_compressed(path, **{str(k): a for k, a in votes.items()})
    else:
        with np.load(path, allow_pickle=False) as f:
            votes = {k: f[str(k)] for k in KS}
    kn = {k: choice(v, leaves) for k, v in votes.items()}
    for k in KS:
        assess("knn" + str(k), *kn[k])
    # Choose K only by raw agreement on eligible calibration rows.
    selected = max(KS, key=lambda k: np.sum(cal & eligible & (kn[k][0] == truth)))
    report["k"] = selected
    if stage >= 2:
        path0, branch_margin = choice(d["prob"], d["branches"])
        routed = np.where(family(leaves)[None, :] == path0[:, None], d["special"], 0)
        specialist, margin = choice(routed, leaves)
        lex = choice(d["lexical"], leaves)
        models = [
            lex,
            e5,
            kn[selected],
            (specialist, np.minimum(margin, branch_margin)),
        ]
        predictions = np.stack([m[0] for m in models])
        gaps = np.stack([m[1] for m in models])
        counts = np.stack([(predictions == label).sum(axis=0) for label in leaves], axis=1)
        winner = leaves[counts.argmax(axis=1)]
        agree = predictions == winner
        support = agree.sum(axis=0)
        confidence = (gaps * agree).sum(axis=0) / np.maximum(1, support)
        bases = {"e5": ebase}
        for minimum in (3, 4):
            p = np.where(support >= minimum, winner, "")
            bases[f"vote{minimum}"] = assess(f"vote{minimum}", p, confidence)
            # E5 proposes, others can only veto. Keep original margin.
            confirmed = np.where((p == e5[0]) & (p != ""), p, "")
            bases[f"confirm{minimum}"] = assess(f"confirm{minimum}", confirmed, e5[1])
        prev = read(FOLDER / "stage1.json")
        assert selected == prev["k"] and all(
            report["methods"][k] == v for k, v in prev["methods"].items()
        )
        if stage == 3:
            for name, (p, g, global_cut, raw) in bases.items():
                categories = family(p)
                for minimum in (50, 20):
                    cuts = {}
                    out = filter_votes(p, g, global_cut)[0]
                    for c in d["branches"]:
                        mask = categories == c
                        m = mask & cal
                        # Thresholds depend on the predicted category, never reference routing.
                        for j in range(1, 101):
                            cut = j / 100
                            kept = m & (g >= cut)
                            n = int(kept.sum())
                            if n < minimum:
                                break
                            hit = int((p[kept] == truth[kept]).sum())
                            if hit * 100 >= 95 * n:
                                out[mask] = filter_votes(p[mask], g[mask], cut)[0]
                                cuts[str(c)] = dict(cut=cut, n=n, correct=hit)
                                break
                    n = int((cal & (out != "")).sum())
                    correct = int((cal & (out == truth)).sum())
                    passed = n >= 50 and 100 * correct >= 95 * n
                    details = dict(
                        cuts=cuts,
                        minimum=minimum,
                        fallback=global_cut,
                        cal_n=n,
                        cal_correct=correct,
                        passed=passed,
                    )
                    if not passed:
                        out = np.full(len(p), "")
                    record(f"{name}_category{minimum}", raw, out, "category", details)
            prev = read(FOLDER / "stage2.json")
            assert all(report["methods"][k] == v for k, v in prev["methods"].items())
    save(FOLDER / f"stage{stage}.json", report)


if __name__ == "__main__":
    os.umask(0o077)
    FOLDER.mkdir(exist_ok=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", type=int, choices=(1, 2, 3))
    main(parser.parse_args().stage)
