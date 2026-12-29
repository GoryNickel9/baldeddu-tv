"""Hierarchical fallback on ordinary videos only. Frozen validation labels."""

import os
import argparse
import numpy as np
from research.offline.offline_balanced_sample import ids, RESERVED
from research.offline.offline_joint_compare import (
    ROOT,
    LAB,
    read,
    save,
    datasets,
    choice,
    filter_votes,
    calibrate,
    metrics,
    identity,
)
from research.offline.offline_neighbours113 import train_data, family, FOLDER
from research.offline.offline_active_fetch import D
from research.offline.offline_review37_fit import paired
from research.offline.offline_e5 import vectors
from sklearn.preprocessing import normalize
from scipy.special import softmax
from collections import defaultdict

OUT = ROOT / "partial113"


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
    with np.load(FOLDER / "votes.npz", allow_pickle=False) as f:
        knn = f["31"]
    path0, bgap = choice(d["prob"], d["branches"])
    special = np.where(family(leaves)[None, :] == path0[:, None], d["special"], 0)
    others = [choice(x, leaves)[0] for x in (d["lexical"], knn, special)]

    up = read(D / "uploads.json")
    sel = read(D / "selection.json")
    api = read(LAB / "api.json")["videos"]
    prior = read(ROOT / "priority-test" / "balanced-api.json")["videos"]
    channels = [
        (prior if n == "prior" else api).get(k, {}).get("channel", "")
        for k, n in zip(keys, block, strict=True)
    ]
    with np.load(D / "active.npz", allow_pickle=False) as f:
        active = dict(f)
    branches = d["branches"]
    category = (family(leaves)[:, None] == branches).astype(float)
    ref_parent = family(truth)
    report = dict(methods={}, profile={}, train=len(train) + 83)
    report["diagnostics"] = {}
    report["exceptions"] = {}

    def assess(name, score, confirm=True):
        p, g = choice(score, leaves)
        support = np.sum(np.array(others) == p, axis=0)
        safe = np.where(
            gate & ~np.isin(family(p), list(RESERVED)) & ((support >= 2) if confirm else True),
            p,
            "",
        )
        cut = calibrate(safe[cal], g[cal], truth[cal])
        leaf = filter_votes(safe, g, cut)[0]
        waiting = gate & (leaf == "")
        agg = score @ category
        for arm, values in [
            ("sum", agg),
            ("router", d["prob"]),
            ("blend", (agg + d["prob"]) / 2),
        ]:
            pred, margin = choice(values, branches)
            offer = np.where(waiting, pred, "")
            pc = calibrate(offer[cal], margin[cal], np.where(eligible, ref_parent, "excluded")[cal])
            parent = filter_votes(offer, margin, pc)[0]
            assert not np.any((leaf != "") & (parent != ""))
            assert not np.any(np.isin(parent, list(RESERVED)))
            rec = dict(leaf_cut=cut, parent_cut=pc)
            for part in [*blocks, "both"]:
                mask = block == part if part != "both" else ~cal
                m = mask & eligible
                combined = np.where(leaf != "", leaf, parent)
                expected = np.where(leaf != "", truth, ref_parent)
                rec[part] = dict(
                    raw=metrics(truth[m], p[m]),
                    raw_parent=metrics(ref_parent[m], pred[m]),
                    leaf=metrics(truth[mask], leaf[mask]),
                    parent=metrics(np.where(eligible, ref_parent, "excluded")[mask], parent[mask]),
                    total=metrics(np.where(eligible, expected, "excluded")[mask], combined[mask]),
                    excluded=int((mask & ~eligible & (combined != "")).sum()),
                )
                r = rec[part]
                for field in ("correct", "local"):
                    assert r["total"][field] == r["leaf"][field] + r["parent"][field]
            report["exceptions"][name + "_" + arm] = {
                k: int(((truth == k) & ~cal & ((leaf != "") | (parent != ""))).sum())
                for k in ("0", "117", "118")
            }
            if arm == "router":
                # Hold the reference margins fixed for an apples-to-apples check.
                fixed_leaf = filter_votes(safe, g, 0.95)[0]
                fixed_parent = filter_votes(
                    np.where((fixed_leaf == "") & gate, pred, ""), margin, 0.87
                )[0]
                decided = (leaf != "") | (parent != "")
                excluded = {
                    k: int(((truth == k) & ~cal & decided).sum()) for k in ("0", "117", "118")
                }
                assert sum(excluded.values()) == rec["both"]["excluded"]
                fixed_pred = np.where(fixed_leaf != "", fixed_leaf, fixed_parent)
                fixed_expected = np.where(
                    eligible, np.where(fixed_leaf != "", truth, ref_parent), "excluded"
                )
                report["diagnostics"][name] = dict(
                    excluded=excluded,
                    fixed_total=metrics(fixed_expected[~cal], fixed_pred[~cal]),
                )
            report["methods"][name + "_" + arm] = rec
            print(
                name,
                arm,
                cut,
                pc,
                [(rec[n]["parent"]["correct"], rec[n]["parent"]["local"]) for n in blocks],
                flush=True,
            )

    def profiles(up, tag, model, precomputed=None):
        profile_keys = [k for k, u in up["use"].items() if u == "profile"]
        assert not set(profile_keys) & (set(keys) | set(train) | set(sel["picked"]))
        assert not set(identity(up["rows"][k]) for k in profile_keys) & set(
            identity(rows[k]) for k in keys + list(train)
        )
        if precomputed is None:
            clf = model
            z = normalize(vectors([up["rows"][k] for k in profile_keys]) - clf["center"]).astype(
                np.float64
            )
            recent = softmax(z @ clf["coef"].T + clf["bias"], axis=1)
        else:
            recent = precomputed
            assert len(recent) == len(profile_keys)
        by_channel = defaultdict(list)
        for k, r in zip(profile_keys, recent, strict=True):
            by_channel[up["meta"][k]["channel"]].append(r)
        profiles = {c: np.mean(x, axis=0) for c, x in by_channel.items() if len(x) >= 3}
        support = np.array([len(by_channel.get(c, ())) for c in channels])
        profile = np.stack([profiles.get(c, np.zeros(len(leaves))) for c in channels])
        assert all(3 <= len(by_channel[c]) <= 6 for c in profiles)
        # Diffuse profiles contribute little. Unseen channels retain the original scores.
        conditioned = model["prob"] * (1 + 2 * profile)
        conditioned /= conditioned.sum(axis=1, keepdims=True)
        has = support >= 3
        assert np.allclose(conditioned[~has], model["prob"][~has])

        report["profile"][tag] = dict(
            uploads=len(profile_keys),
            channels=len(profiles),
            matched={k: int(((block == k) & has).sum()) for k in blocks},
            change=paired(
                truth,
                choice(model["prob"], leaves)[0],
                choice(conditioned, leaves)[0],
                eligible & ~cal & has,
            ),
        )
        assess(tag, conditioned)
        return conditioned

    previous_scores = profiles(up, "previous", active)
    prev = read(D / "stage3.json")["methods"]["profile_confirm"]
    for k in (*blocks, "both"):
        assert report["methods"]["previous_sum"][k]["leaf"] == prev[k]["accepted"]
    if stage >= 2:
        extra = read(OUT / "uploads.json")
        assert not set(up["rows"]) & set(extra["rows"])
        expanded = {part: {**up[part], **extra[part]} for part in ("rows", "use", "meta")}
        small_scores = profiles(expanded, "expanded", active)
        report["expanded_vs_previous"] = paired(
            truth,
            choice(previous_scores, leaves)[0],
            choice(small_scores, leaves)[0],
            eligible & ~cal,
        )
    if stage >= 3:
        with np.load(OUT / "base-fit.npz", allow_pickle=False) as f:
            base = dict(f)
        assert np.array_equal(base["leaves"], leaves)
        base_scores = profiles(expanded, "base", base, base["recent"])
        assess("small_plain", active["prob"], False)
        assess("base_plain", base["prob"], False)
        report["benchmarks"] = {
            k: read(OUT / (k + ".json")) for k in ("small-bench", "base-bench", "base-full", "fit")
        }
        report["base_vs_small"] = paired(
            truth,
            choice(small_scores, leaves)[0],
            choice(base_scores, leaves)[0],
            eligible & ~cal,
        )
    if stage > 1:
        prev = read(OUT / f"stage{stage - 1}.json")
        assert all(report["methods"][k] == v for k, v in prev["methods"].items())
    save(OUT / f"stage{stage}.json", report)


if __name__ == "__main__":
    os.umask(0o077)
    OUT.mkdir(exist_ok=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", type=int, choices=(1, 2, 3))
    main(parser.parse_args().stage)
