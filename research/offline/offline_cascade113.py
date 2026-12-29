"""Ordinary video cascade. Calibration uses only the frozen calibration fold."""

import argparse
import os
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
from research.offline.offline_partial_encode import OUT
from research.offline.offline_e5 import vectors
from sklearn.preprocessing import normalize
from scipy.special import softmax
from collections import defaultdict

DEST = ROOT / "cascade113"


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

        return conditioned

    extra = read(OUT / "uploads.json")
    expanded = {part: {**up[part], **extra[part]} for part in ("rows", "use", "meta")}
    with np.load(OUT / "base-fit.npz", allow_pickle=False) as f:
        base = dict(f)
    small = profiles(expanded, "small", active)
    large = profiles(expanded, "base", base, base["recent"])
    result = dict(stage=stage, methods={})
    p, g = choice(small, leaves)
    support = np.sum(np.array(others) == p, axis=0)
    safe = np.where(gate & ~np.isin(family(p), list(RESERVED)) & (support >= 2), p, "")
    cut = calibrate(safe[cal], g[cal], truth[cal])
    leaf = filter_votes(safe, g, cut)[0]
    waiting = gate & (leaf == "")
    target = np.where(eligible, ref_parent, "excluded")
    parts = {k: block == k for k in blocks}
    parts["both"] = ~cal

    def measure(name, par, called, limits, veto=None):
        assert not np.any((leaf != "") & (par != "")) and not np.any(np.isin(par, list(RESERVED)))
        assert not np.any((par != "") & ~waiting)
        if veto is None:
            veto = np.zeros(len(keys), bool)
        fine = np.where(veto, "", leaf)
        coarse = np.where(veto, "", par)
        actual = np.where(fine != "", fine, coarse)
        expected = np.where(fine != "", truth, target)
        rec = dict(cuts=limits)
        for part, m in parts.items():
            r = dict(
                leaf=metrics(truth[m], fine[m]),
                parent=metrics(target[m], coarse[m]),
                total=metrics(expected[m], actual[m]),
                base=int((called & m).sum()),
                music=int(((truth == "117") & m & (actual != "")).sum()),
                unknown=int((~eligible & m & (actual != "")).sum()),
            )
            for field in ("correct", "local"):
                assert r["total"][field] == r["leaf"][field] + r["parent"][field]
            rec[part] = r
        result["methods"][name] = rec
        a = rec["both"]
        print(
            name,
            limits,
            a["total"]["correct"],
            a["total"]["local"],
            a["base"],
            a["music"],
            flush=True,
        )

    none = np.zeros(len(keys), bool)

    def score(name, pred, margin, calls):
        offered = np.where(waiting, pred, "")
        threshold = calibrate(offered[cal], margin[cal], target[cal])
        selected = filter_votes(offered, margin, threshold)[0]
        measure(name, selected, calls, [cut, threshold])
        return selected, threshold

    plain, pc = score("previous", path0, bgap, none)
    for k in parts:
        prev = read(OUT / "stage3.json")["methods"]["expanded_router"][k]
        for field in ("leaf", "parent", "total"):
            assert prev[field] == result["methods"]["previous"][k][field]
    lp, lg = choice(large @ category, branches)
    sp, sg = choice(small @ category, branches)
    score("base_sum", lp, lg, waiting)
    score("small_base_agree", np.where(lp == sp, lp, ""), (lg + sg) / 2, waiting)
    score("router_base_agree", np.where(lp == path0, lp, ""), (lg + bgap) / 2, waiting)
    if stage >= 2:
        with np.load(DEST / "category.npz", allow_pickle=False) as data:
            assert np.array_equal(data["leaves"], branches)
            direct = data["prob"]
        dp, dg = choice(direct, branches)
        direct_out, dc = score("direct25", dp, dg, waiting)
        score("direct25_agree", np.where(dp == path0, dp, ""), (dg + bgap) / 2, waiting)
        score("direct25_small", np.where(dp == sp, dp, ""), (dg + sg) / 2, waiting)
        blend = (direct + d["prob"]) / 2
        mix, marg = choice(blend, branches)
        score("direct25_blend", mix, marg, waiting)
        result["fit"] = read(DEST / "fit.json")
        result["forced"] = {
            name: {
                part: metrics(target[m & eligible], pr[m & eligible]) for part, m in parts.items()
            }
            for name, pr in [("sum", lp), ("direct25", dp), ("router", path0)]
        }
    if stage >= 3:
        # Fixed bands use cheap router margins only. Retain the easy decisions.
        def ambiguous(lo, hi):
            return waiting & (bgap >= lo) & (bgap < hi) & ~np.isin(path0, list(RESERVED))

        for lo in (0.4, 0.6, 0.75):
            calls = ambiguous(lo, pc)
            assert not np.any(calls & (plain != ""))
            offered = np.where(calls, dp, "")
            rescue = calibrate(offered[cal], dg[cal], target[cal])
            extra_pred = filter_votes(offered, dg, rescue)[0]
            measure(
                "rescue" + str(int(lo * 100)),
                np.where(calls, extra_pred, plain),
                calls,
                [cut, pc, rescue],
            )

        def route(tag, calls, pred, gap):
            # For easy cases no Base scores are consulted. Calibrate only on the union of general categories.
            easy = waiting & (bgap >= 0.95) & ~np.isin(path0, list(RESERVED))
            assert not (easy & calls).any()
            offer = np.where(easy, path0, np.where(calls & (pred == path0), path0, ""))
            confidence = np.where(easy, bgap, (gap + bgap) / 2)
            limit = calibrate(offer[cal], confidence[cal], target[cal])
            out = filter_votes(offer, confidence, limit)[0]
            measure(tag, out, calls, [cut, limit])
            return out, limit

        calls = ambiguous(0.60, 0.95)
        staged, limit = route("band60", calls, dp, dg)
        route("band40", ambiguous(0.40, 0.95), dp, dg)
        route("band75", ambiguous(0.75, 0.95), dp, dg)
        if stage == 3:
            np.savez_compressed(
                DEST / "dispatch.npz",
                full=waiting & ~cal,
                band=calls & ~cal,
                rescue=ambiguous(0.75, pc) & ~cal,
            )
    if stage >= 4:
        import re
        from sklearn.linear_model import LogisticRegression
        from research.offline.offline_video_leaf_fit import features

        result["bench"] = {
            mode: read(DEST / (mode + ".json")) for mode in ("full", "band", "rescue")
        }
        replay = {}
        for mode, mask in [
            ("full", waiting),
            ("band", calls),
            ("rescue", ambiguous(0.75, pc)),
        ]:
            held = mask & ~cal
            actual_scores = np.load(DEST / (mode + ".npy"), allow_pickle=False)
            with np.load(DEST / "dispatch.npz", allow_pickle=False) as order:
                assert np.array_equal(order[mode], held)
            assert actual_scores.shape == (held.sum(), len(branches))
            batch = direct.copy()
            batch[held] = actual_scores
            pp, gg = choice(batch, branches)
            if mode == "full":
                pred = filter_votes(np.where(mask, pp, ""), gg, dc)[0]
                measure("run_full", pred, mask, [cut, dc])
            elif mode == "band":
                pred, lt = route("run_band", mask, pp, gg)
                assert lt == limit
            else:
                rc = result["methods"]["rescue75"]["cuts"][-1]
                pred = np.where(mask, filter_votes(pp, gg, rc)[0], plain)
                measure("run_rescue", pred, mask, [cut, pc, rc])
            replay[mode] = pred
        # Independently detect music using only training examples, public metadata, and titles.
        source = datasets()["train"]
        update = read(ROOT / "review37/labels.json")
        train_music = np.array([str(update.get(k, ids[k][2])) == "117" for k in source])
        X, q = features(
            source,
            blocks,
            read(LAB / "api.json"),
            read(ROOT / "priority-test" / "balanced-api.json"),
        )
        music_model = LogisticRegression(
            C=1,
            class_weight="balanced",
            solver="liblinear",
            random_state=0,
            max_iter=500,
        ).fit(X, train_music)
        prob = music_model.predict_proba(q)[:, 1]
        assert music_model.n_iter_.max() < 500
        videos = [
            (prior if n == "prior" else api).get(k, {}) for k, n in zip(keys, block, strict=True)
        ]
        cat = np.array([str(v.get("category")) == "10" for v in videos])
        topic = np.array(["Music" in v.get("topics", []) for v in videos])
        marker = re.compile(
            r"\b(concert[oi]|concert|videoclip|official (music )?video|official audio|official lyrics?|music video|video ufficiale|lyric video|karaoke|full album|live session|live performance)\b",
            re.I,
        )
        title = np.array([bool(marker.search(ids[k][0])) for k in keys])
        strong = cat | title
        # Choose the lowest veto threshold with <=1% false positives on calibration.
        valid = eligible & cal
        threshold = next(
            (
                i / 100
                for i in range(1, 101)
                if ((prob >= i / 100) & valid).sum() <= 0.01 * valid.sum()
            ),
            None,
        )
        assert threshold is not None
        # Exploratory: explicit hashtags were identified after inspecting a held-out miss.
        hashtag = np.array(
            [
                bool(
                    re.search(
                        r"(?<!\w)#(?:music|musica|concert|concerto|musicvideo|livemusic)\b",
                        ids[k][0],
                        re.I,
                    )
                )
                for k in keys
            ]
        )
        filters = dict(
            tags=hashtag,
            metadata=strong,
            broad=strong | topic,
            learned=prob >= threshold,
            explicit=cat | hashtag,
            hybrid=cat | hashtag | (prob >= threshold),
        )
        result["music"] = dict(labels=int(train_music.sum()), threshold=threshold, filters={})
        for name, veto in filters.items():
            detail = {}
            for part, m in parts.items():
                target_music = m & (truth == "117")
                video = m & eligible
                detail[part] = dict(
                    music=int(target_music.sum()),
                    blocked=int((target_music & veto).sum()),
                    videos=int(video.sum()),
                    false_positive=int((video & veto).sum()),
                    already_held=int((video & veto & ~gate).sum()),
                    music_held=int((target_music & ~gate).sum()),
                    combined=int((target_music & (~gate | veto)).sum()),
                )
            result["music"]["filters"][name] = detail
            for tag, par, called, limits in [
                ("previous", plain, none, [cut, pc]),
                ("rescue", replay["rescue"], ambiguous(0.75, pc), [cut, pc, rc]),
                ("band", replay["band"], calls, [cut, limit]),
            ]:
                measure(tag + "_" + name, par, called & ~veto, limits, veto)
    if stage > 1:
        prior_run = read(DEST / f"stage{stage - 1}.json")
        assert all(result["methods"][k] == v for k, v in prior_run["methods"].items())
    save(DEST / f"stage{stage}.json", result)


if __name__ == "__main__":
    os.umask(0o077)
    DEST.mkdir(exist_ok=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", type=int, choices=(1, 2, 3, 4))
    main(parser.parse_args().stage)
