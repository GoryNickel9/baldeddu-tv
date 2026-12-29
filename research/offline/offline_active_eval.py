"""Report ordinary-video trials. Threshold selection and reliability training use calibration only."""

import os
import argparse
from collections import Counter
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
)
from research.offline.offline_neighbours113 import train_data, family, FOLDER
from research.offline.offline_active_fetch import D
from research.offline.offline_review37_fit import paired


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
        return safe, g, cut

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
    assess("e5", *e5)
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

    with np.load(FOLDER / "votes.npz", allow_pickle=False) as f:
        knn = f["31"]
    path0, bgap = choice(d["prob"], d["branches"])
    special = np.where(family(leaves)[None, :] == path0[:, None], d["special"], 0)
    others = [choice(x, leaves)[0] for x in (d["lexical"], knn, special)]

    def confirm(tag, score):
        p, g = choice(score, leaves)
        support = np.sum(np.array(others) == p, axis=0)
        assess(tag, np.where(support >= 2, p, ""), g)

    confirm("confirm3", d["semantic"])
    assert report["methods"]["confirm3"] == read(FOLDER / "stage3.json")["methods"]["confirm3"]
    sel = read(D / "selection.json")
    up = read(D / "uploads.json")
    summary = read(D / "summary.json")
    report.update(
        cost=summary["charged"],
        monthly=summary["monthly"],
        selection=read(D / "used.json"),
    )
    channels = []
    for arm in ("random", "active"):
        picked = [k for k, t in sel["picked"].items() if t == arm]
        channels.append(Counter(up["meta"][k]["channel"] for k in picked))
        report["selection"][arm]["disagree"] = sum(sel["distinct"][k] > 1 for k in picked)
        with np.load(D / (arm + ".npz"), allow_pickle=False) as f:
            assert np.array_equal(f["leaves"], leaves)
            score = f["prob"]
        assess(arm, *choice(score, leaves))
        confirm(arm + "_confirm", score)
        if arm == "random":
            control = score
    assert channels[0] == channels[1]
    report["channel_count"] = len(channels[0])
    active = score
    report["active_vs_random"] = paired(
        truth, choice(control, leaves)[0], choice(active, leaves)[0], ~cal & eligible
    )
    if stage >= 2:
        from research.offline.offline_e5 import vectors
        from sklearn.preprocessing import normalize
        from scipy.special import softmax
        from collections import defaultdict
        from research.offline.offline_joint_compare import identity

        profile_keys = [k for k, u in up["use"].items() if u == "profile"]
        assert not set(profile_keys) & (set(keys) | set(train) | set(sel["picked"]))
        assert not set(identity(up["rows"][k]) for k in profile_keys) & set(
            identity(rows[k]) for k in keys + list(train)
        )
        with np.load(D / "active.npz", allow_pickle=False) as clf:
            z = normalize(vectors([up["rows"][k] for k in profile_keys]) - clf["center"]).astype(
                np.float64
            )
            recent = softmax(z @ clf["coef"].T + clf["bias"], axis=1)
        by_channel = defaultdict(list)
        for k, r in zip(profile_keys, recent, strict=True):
            by_channel[up["meta"][k]["channel"]].append(r)
        api = read(LAB / "api.json")["videos"]
        prior = read(ROOT / "priority-test" / "balanced-api.json")["videos"]
        channels = [
            (prior if n == "prior" else api).get(k, {}).get("channel", "")
            for k, n in zip(keys, block, strict=True)
        ]
        profiles = {c: np.mean(x, axis=0) for c, x in by_channel.items() if len(x) >= 3}
        support = np.array([len(by_channel.get(c, ())) for c in channels])
        profile = np.stack([profiles.get(c, np.zeros(len(leaves))) for c in channels])
        assert all(3 <= len(by_channel[c]) <= 6 for c in profiles)
        # Diffuse profiles contribute little. Unseen channels retain the original scores.
        conditioned = active * (1 + 2 * profile)
        conditioned /= conditioned.sum(axis=1, keepdims=True)
        has = support >= 3
        assert np.allclose(conditioned[~has], active[~has])
        assess("profile", *choice(conditioned, leaves))
        confirm("profile_confirm", conditioned)
        report["profile"] = dict(
            uploads=len(profile_keys),
            channels=len(profiles),
            matched={k: int(((block == k) & has).sum()) for k in blocks},
            change=paired(
                truth,
                choice(active, leaves)[0],
                choice(conditioned, leaves)[0],
                eligible & ~cal & has,
            ),
        )
    if stage >= 3:
        from sklearn.model_selection import GroupKFold
        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler
        from sklearn.pipeline import make_pipeline
        from sklearn.metrics import brier_score_loss

        sources = [conditioned, d["lexical"], knn, special]
        proposals = np.stack([x.argmax(axis=1) for x in sources], axis=1)
        gaps = np.stack([choice(x, leaves)[1] for x in sources], axis=1)
        gaps[:, 3] = np.minimum(gaps[:, 3], bgap)
        indices = np.arange(len(keys))[:, None]
        # One row per proposed label per video. Equal candidates have equal features.
        own = (proposals[:, :, None] == proposals[:, None, :]).astype(float)
        scores = np.stack([x[indices, proposals] for x in sources], axis=-1)
        features = np.concatenate(
            [
                scores,
                own,
                own * gaps[:, None, :],
                np.broadcast_to(gaps[:, None, :], scores.shape),
                profile[indices, proposals, None],
                np.broadcast_to(profile.max(axis=1)[:, None, None], (*proposals.shape, 1)),
                np.broadcast_to(bgap[:, None, None], (*proposals.shape, 1)),
            ],
            axis=2,
        )
        assert np.isfinite(features).all()
        groups = np.array([c or k for c, k in zip(channels, keys, strict=True)])

        def learn(train_idx, test_idx):
            assert cal[train_idx].all() and not np.intersect1d(train_idx, test_idx).size
            X = features[train_idx]
            y = leaves[proposals[train_idx]] == truth[train_idx, None]
            model = make_pipeline(
                StandardScaler(),
                LogisticRegression(C=0.25, max_iter=1000, random_state=0),
            )
            model.fit(X.reshape(-1, X.shape[-1]), y.ravel())
            assert model[-1].n_iter_.max() < 1000
            return model.predict_proba(features[test_idx].reshape(-1, X.shape[-1]))[:, 1].reshape(
                -1, 4
            )

        rel = np.full(proposals.shape, np.nan)
        ix = np.flatnonzero(cal)
        for a, b in GroupKFold(n_splits=5).split(ix, groups=groups[ix]):
            assert not set(groups[ix[a]]) & set(groups[ix[b]])
            rel[ix[b]] = learn(ix[a], ix[b])
        rel[~cal] = learn(ix, np.flatnonzero(~cal))
        assert np.isfinite(rel).all()
        best = rel.argmax(axis=1)
        pick = leaves[proposals[indices[:, 0], best]]
        reliability = rel.max(axis=1)
        assess("reliable_e5", leaves[proposals[:, 0]], rel[:, 0])
        assess("reliable_pick", pick, reliability)
        assess(
            "reliable_confirm",
            np.where((leaves[proposals] == pick[:, None]).sum(axis=1) >= 3, pick, ""),
            reliability,
        )
        report["reliability"] = {}
        report["diagnostic"] = {}
        for name, labels, conf in [
            (
                "confirm3",
                np.where((np.array(others) == e5[0]).sum(axis=0) >= 2, e5[0], ""),
                e5[1],
            ),
            ("profile", choice(conditioned, leaves)[0], choice(conditioned, leaves)[1]),
            ("reliable_pick", pick, reliability),
        ]:
            safe = gate & (labels != "") & ~np.isin(family(labels), list(RESERVED))
            report["diagnostic"][name] = {
                "proposed": int((~cal & (labels != "")).sum()),
                "safe": int((~cal & safe).sum()),
            }
            for cut in (0.8, 0.9, 0.94, 0.95):
                out = np.where(safe & (conf >= cut), labels, "")
                report["diagnostic"][name][str(cut)] = {
                    k: metrics(truth[m], out[m]) for k, m in (("cal", cal), ("both", ~cal))
                }
        for name in blocks:
            mask = block == name
            report["reliability"][name] = dict(
                brier=float(brier_score_loss(truth[mask] == pick[mask], reliability[mask])),
                bins=[],
            )
            for lo, hi in [(0, 0.5), (0.5, 0.8), (0.8, 0.9), (0.9, 0.95), (0.95, 1.01)]:
                subset = mask & (reliability >= lo) & (reliability < hi)
                report["reliability"][name]["bins"].append(
                    dict(
                        low=lo,
                        n=int(subset.sum()),
                        correct=int(((truth == pick) & subset).sum()),
                    )
                )
        np.savez_compressed(D / "reliability.npz", scores=rel, proposals=proposals)
    if stage > 1:
        previous = read(D / f"stage{stage - 1}.json")
        assert all(report["methods"][k] == v for k, v in previous["methods"].items())
    save(D / f"stage{stage}.json", report)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", type=int, choices=(1, 2, 3))
    main(parser.parse_args().stage)
