"""Independent, aggregate-only replay with percentile bootstrap over channels."""

import os
import subprocess
import numpy as np
from research.offline.offline_unseen_fetch import D
from research.offline.offline_balanced_sample import parents, RESERVED
from research.offline.offline_joint_compare import ROOT, read, save, metrics
from research.offline.offline_neighbours113 import family


def main():
    for file in ("unseen2000/frozen.sha256", "unseen2000/predictions.sha256"):
        subprocess.run(["sha256sum", "--quiet", "-c", file], check=True)
    labels = read(D / "labels.json")
    meta = read(D / "meta.json")
    with np.load(D / "predictions.npz", allow_pickle=False) as data:
        d = dict(data)
    keys = d["keys"]
    assert set(keys) == set(labels) == set(meta) and len(keys) == 2000
    truth = np.array([str(labels[k]) for k in keys])
    eligible = ~np.isin(truth, ["117", "118", "0"])
    assert all(x in parents for x in truth[eligible])
    parent = np.where(eligible, family(truth), "excluded")
    profile = np.array([meta[k]["profile"] for k in keys])
    channels, ix = np.unique([meta[k]["channel"] for k in keys], return_inverse=True)
    groups = len(channels)
    assert groups == 395 and not profile.any()
    assert np.bincount(ix).max() <= 8
    rng = np.random.default_rng(20261215)
    weights = rng.multinomial(groups, np.full(groups, 1 / groups), size=5000).astype(float)

    def counts(mask):
        return weights @ np.bincount(ix, weights=mask, minlength=groups)

    def interval(x):
        return np.nanquantile(x, [0.025, 0.975]).tolist()

    cost = read(D / "summary.json")
    result = dict(
        n=len(keys),
        channels=groups,
        max_channel=int(np.bincount(ix).max()),
        profile=int(profile.sum()),
        cost=cost["charged"],
        monthly=cost["monthly"],
        timings=read(D / "timings.json"),
        methods={},
        reference={x: int((truth == x).sum()) for x in ("0", "117", "118")},
    )
    methods = [
        ("previous", "previous", None),
        ("band_explicit", "band", "explicit"),
        ("rescue_tags", "rescue", "tags"),
    ]
    result["policy"] = read(D / "policy.json")
    with np.load(D / "coverage.npz", allow_pickle=False) as extra:
        for name in extra.files:
            d[name] = extra[name]
            d[name + "_use"] = d["rescue_use"]
            methods.append((name, name, "explicit"))
    for name, pred, rule in methods:
        veto = d[rule] if rule else np.zeros(len(keys), bool)
        fine = np.where(veto, "", d["leaf"])
        coarse = np.where(veto, "", d[pred])
        assert not np.any((fine != "") & (coarse != ""))
        assert not np.isin(coarse, list(RESERVED)).any()
        out = np.where(fine != "", fine, coarse)
        chosen = out != ""
        target = np.where(fine != "", truth, parent)
        correct = out == target
        assert np.all(~correct | chosen)
        rec = {}
        for tag, mask in [("all", np.ones(len(keys), bool))]:
            r = dict(
                total=metrics(target[mask], out[mask]),
                leaf=metrics(truth[mask], fine[mask]),
                parent=metrics(parent[mask], coarse[mask]),
                music_accepted=int((mask & chosen & (truth == "117")).sum()),
                unknown_accepted=int((mask & chosen & ~eligible).sum()),
                base=int((mask & d[pred + "_use"]).sum()) if rule else 0,
            )
            for k in ("local", "correct"):
                assert r["total"][k] == r["leaf"][k] + r["parent"][k]
            rec[tag] = r
        raw = (d["leaf"] != "") | (d[pred] != "")
        rec["filter"] = dict(
            blocked_music=int((veto & (truth == "117")).sum()),
            blocked_valid=int((veto & eligible).sum()),
            removed_music=int((veto & raw & (truth == "117")).sum()),
            removed_valid=int((veto & raw & eligible).sum()),
            removed_correct=int((veto & ((d["leaf"] == truth) | (d[pred] == parent))).sum()),
        )
        accepted = counts(chosen)
        right = counts(correct)
        rec["precision_ci"] = interval(right / accepted)
        rec["coverage_ci"] = interval(accepted / counts(np.ones(len(keys), bool)))
        if not rule:
            old = right / accepted
            baseline = correct
        rec["precision_delta_ci"] = interval(right / accepted - old)
        rec["gained"] = int((correct & ~baseline).sum())
        rec["lost"] = int((~correct & baseline).sum())
        if name in ("previous", "rescue_tags", "band_explicit"):
            rec["historical"] = read(ROOT / "blind2000/report.json")["methods"][name]["all"][
                "total"
            ]
        rec["meets_target"] = bool(chosen.sum() >= 1800 and correct.sum() * 10 >= chosen.sum() * 9)
        rec["shortfall"] = max(0, int(np.ceil(chosen.sum() * 0.9)) - int(correct.sum()))
        rec["channels_covered"] = int(len(set(ix[chosen])))
        if name.startswith("quota"):
            assert chosen.sum() == 20 * int(name[5:])
        result["methods"][name] = rec
        print(
            name,
            rec["all"]["total"]["local"],
            rec["all"]["total"]["correct"],
            rec["all"]["music_accepted"],
            rec["all"]["unknown_accepted"],
            rec["precision_ci"],
            flush=True,
        )
    save(D / "report.json", result)


if __name__ == "__main__":
    os.umask(0o077)
    main()
