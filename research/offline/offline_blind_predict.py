"""Generate and freeze both candidates before revealing any holdout reference."""

import os
import re
from collections import defaultdict
import numpy as np
from sklearn.preprocessing import normalize
from scipy.special import softmax
from research.offline.offline_balanced_sample import RESERVED
from research.offline.offline_joint_compare import ROOT, read, save, choice, filter_votes, identity
from research.offline.offline_neighbours113 import family
from research.offline.offline_blind_sample import D
from research.offline.offline_partial_encode import encode
from research.offline.offline_e5 import vectors


def main():
    if (D / "labels.json").exists():
        raise RuntimeError("Reference already revealed")
    pool = read(D / "pool.json")
    meta = read(D / "meta.json")
    keys = list(pool)
    with np.load(D / "query.npz", allow_pickle=False) as f:
        d = dict(f)
    assert keys == d["keys"].tolist()
    leaves = d["leaves"]
    branches = d["branches"]
    gate = d["gate"]
    path0, bgap = choice(d["prob"], branches)
    special = np.where(family(leaves)[None, :] == path0[:, None], d["special"], 0)
    others = [choice(x, leaves)[0] for x in (d["lexical"], d["knn"], special)]
    recent = []
    channels = []
    for folder in ("active113", "partial113"):
        up = read(ROOT / folder / "uploads.json")
        assert not set(keys) & set(up["rows"])
        for k, kind in up["use"].items():
            if kind == "profile":
                recent.append(up["rows"][k])
                channels.append(up["meta"][k]["channel"])
    assert not set(map(identity, recent)) & set(map(identity, pool.values()))
    with np.load(ROOT / "active113/active.npz", allow_pickle=False) as model:

        def score(z):
            return softmax(
                normalize(z - model["center"]).astype(np.float64) @ model["coef"].T + model["bias"],
                axis=1,
            )

        assert np.array_equal(model["leaves"], leaves)
        probs = score(d["emb"])
        by_channel = defaultdict(list)
        for c, r in zip(channels, score(vectors(recent)), strict=True):
            by_channel[c].append(r)
    profiles = {c: np.mean(v, axis=0) for c, v in by_channel.items() if len(v) >= 3}
    assert len(profiles) == 238
    for i, k in enumerate(keys):
        c = meta[k]["channel"]
        assert meta[k]["profile"] == (c in profiles)
        if c in profiles:
            probs[i] *= 1 + 2 * profiles[c]
    probs /= probs.sum(axis=1, keepdims=True)
    p, g = choice(probs, leaves)
    support = np.sum(np.array(others) == p, axis=0)
    safe = np.where(gate & ~np.isin(family(p), list(RESERVED)) & (support >= 2), p, "")
    previous = read(ROOT / "cascade113/stage4.json")["methods"]
    assert previous["band_explicit"]["cuts"] == [0.95, 0.88]
    assert previous["rescue_tags"]["cuts"] == [0.95, 0.87, 0.94]
    leaf = filter_votes(safe, g, 0.95)[0]
    waiting = gate & (leaf == "")
    plain = filter_votes(np.where(waiting, path0, ""), bgap, 0.87)[0]
    rows = list(pool.values())
    hashtag = np.array(
        [
            bool(
                re.search(
                    r"(?<!\w)#(?:music|musica|concert|concerto|musicvideo|livemusic)\b",
                    r[0],
                    re.I,
                )
            )
            for r in rows
        ]
    )
    cat = np.array([str(meta[k]["category"]) == "10" for k in keys])
    out = dict(leaf=leaf, previous=plain, tags=hashtag, explicit=cat | hashtag, keys=keys)
    from research.offline.offline_e5 import text

    bench = {}
    with np.load(ROOT / "cascade113/category.npz", allow_pickle=False) as model:
        assert np.array_equal(model["leaves"], branches)
        for mode, lo, hi in [("band", 0.60, 0.95), ("rescue", 0.75, 0.87)]:
            use = waiting & (bgap >= lo) & (bgap < hi) & ~np.isin(path0, list(RESERVED))
            emb, info = encode("base", [text(rows[i]) for i in np.flatnonzero(use)], True)
            bench[mode] = info
            prob = softmax(
                normalize(emb - model["center"]).astype(np.float64) @ model["coef"].T
                + model["bias"],
                axis=1,
            )
            pp, gg = choice(prob, branches)
            if mode == "band":
                easy = waiting & (bgap >= 0.95) & ~np.isin(path0, list(RESERVED))
                par = np.where(easy, path0, "")
                par[use] = filter_votes(
                    np.where(pp == path0[use], pp, ""), (gg + bgap[use]) / 2, 0.88
                )[0]
            else:
                par = plain.copy()
                assert not np.any(use & (plain != ""))
                par[use] = filter_votes(pp, gg, 0.94)[0]
            assert not np.any((par != "") & (leaf != ""))
            out[mode] = par
            out[mode + "_use"] = use
            print(mode, info["n"], flush=True)
    save(D / "timings.json", bench)
    np.savez_compressed(D / "predictions.npz", **out)


if __name__ == "__main__":
    os.umask(0o077)
    main()
