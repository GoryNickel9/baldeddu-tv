"""Audit scored predictions independently of experiment summaries."""

from research.goal90.offline_goal90_host import ROOT, D
import hashlib
import json
import numpy as np


def audit():
    root = ROOT / "unseen2000"
    with np.load(root / "predictions.npz") as p:
        keys = p["keys"]
        veto = p["explicit"]
    labels = json.loads((root / "labels.json").read_bytes())
    meta = json.loads((root / "meta.json").read_bytes())
    s = np.load(D / "signals.npz")
    groups = s["groups"]
    assert len(set(keys)) == len(keys) == 2000
    assert len(set(groups)) == 395
    assert np.array_equal(
        groups, np.unique([meta[k]["channel"] for k in keys], return_inverse=True)[1]
    )
    assert np.array_equal(s["veto"], veto)
    assert np.array_equal(s["category"], [int(meta[k]["category"]) for k in keys])
    ref = np.array([str(labels[k]) for k in keys])
    assert np.array_equal(np.isin(ref, ["0", "118"]), s["y"] == 25)
    music = ref == "117"
    valid = ~veto & (s["category"] != 10)
    result = {}
    for path in sorted(D.glob("cv*.json")):
        archive = path.with_suffix(".npz")
        if not archive.exists():
            continue
        info = json.loads(path.read_bytes())
        with np.load(archive, allow_pickle=False) as scores:
            for name, est in scores.items():
                assert est.shape == (2000, 25) and np.isfinite(est).all()
                pred = est.argmax(1)
                eligible = np.where(valid & (pred != 17))[0]
                rank = eligible[np.argsort(-est[eligible].max(1), kind="stable")]
                hit = pred == s["y"]
                for n, expected in info[name].items():
                    use = rank[: int(n)]
                    assert len(use) == expected["n"]
                    assert sum(hit[use]) == expected["hits"]
                    if "music" in expected:
                        assert int(music[use].sum()) == expected["music"]
                ix = rank[:1800]
                agree = int(hit[ix].sum())
                entry = dict(
                    decisions=len(ix),
                    hits=agree,
                    coverage=len(ix) / 2000,
                    precision=agree / len(ix),
                    remaining=max(0, 1620 - agree),
                    music=int(music[ix].sum()),
                    unknown=int((s["y"][ix] == 25).sum()),
                    channels=len(set(groups[ix])),
                    oracle_max_hits=int(hit[rank].sum()),
                    sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                )
                result[path.stem + "/" + name] = entry
    obj = dict(
        stage="development", host="raspberry-pi", ordinary=2000, channels=395, methods=result
    )
    # Keep pilots with a different denominator out of the 2,000-video ranking.
    pilot = D / "tiny-audit.json"
    if pilot.exists():
        metrics = json.loads(pilot.read_bytes())
        assert metrics["n"] == 96 and all(
            0 <= item["correct"] <= 96 for item in metrics["methods"].values()
        )
        obj["pilots"] = {
            "qwen3_06b": dict(
                selection="96 of 600 lowest-margin eligible pairs",
                included_in_ranking=False,
                metrics=metrics,
            )
        }
        if (D / "yesno-audit.json").exists():
            yesno = json.loads((D / "yesno-audit.json").read_bytes())
            assert (
                yesno["n"] == metrics["n"]
                and yesno["methods"]["baseline"] == metrics["methods"]["baseline"]
            )
            assert yesno["both_yes"] + yesno["neither"] + yesno["different"] == metrics["n"]
            obj["pilots"]["qwen3_06b"]["separate_questions"] = yesno
    tmp = D / "audit.tmp"
    tmp.write_text(json.dumps(obj, indent=2))
    tmp.replace(D / "audit.json")
    for k, v in sorted(result.items(), key=lambda r: -r[1]["hits"])[:5]:
        print(
            k,
            v["hits"],
            round(v["precision"] * 100, 2),
            v["music"],
            v["unknown"],
            v["oracle_max_hits"],
        )


if __name__ == "__main__":
    audit()
