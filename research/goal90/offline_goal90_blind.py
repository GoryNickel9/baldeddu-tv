"""Freeze a reproducible owner review, without consulting teacher labels."""

import hashlib
import json
import re
import sys
import numpy as np
from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_stable_ranks import selection


def main():
    source = ROOT / "unseen2000"
    keys = np.load(source / "query.npz")["keys"].tolist()
    videos = json.loads((source / "pool.json").read_bytes())
    signals = np.load(D / "signals.npz")
    names = signals["names"].tolist()
    assert len(set(keys)) == len(keys) == 2000 and len(set(names)) == 25
    models = {}
    for version, file, field in [
        ("Copertura", "cvcoverage", "previous"),
        ("Calibrazione", "cvbias", "inclusive"),
    ]:
        pred, keep = selection(signals, np.load(D / (file + ".npz"))[field])
        models[version] = {k: names[p] for k, p, ok in zip(keys, pred, keep) if ok}
    accepted = models["Copertura"]
    sample = sorted(accepted, key=lambda k: hashlib.sha256(("blind-v1:" + k).encode()).digest())[
        :500
    ]
    duration = {}
    for file in source.glob("?" * 64 + ".json"):
        for record in json.loads(file.read_bytes()):
            if isinstance(record, dict) and record.get("id") in accepted:
                m = re.fullmatch(
                    r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", record["contentDetails"]["duration"]
                )
                if m:
                    duration[record["id"]] = sum(
                        int(x or 0) * w for x, w in zip(m.groups(), (3600, 60, 1))
                    )
    assert all(
        duration[k] > 180 and not re.search(r"#shorts?\b", videos[k][0], re.I) for k in sample
    )
    descriptions = {}
    for file in (D / "details").glob("*.json"):
        descriptions.update({k: v[0] for k, v in json.loads(file.read_bytes()).items()})
    if "--descriptions" in sys.argv:
        from research.offline.offline_unseen_fetch import fetch

        for pos in range(0, 500, 50):
            for entry in fetch(
                "videos",
                part="snippet",
                id=",".join(sample[pos : pos + 50]),
                fields="items(id,snippet(description))",
            ):
                descriptions[entry["id"]] = entry["snippet"].get("description", "")[:5000]
    rows = [
        dict(
            id=k,
            title=videos[k][0],
            channel=videos[k][1],
            seconds=duration[k],
            description=descriptions.get(k, ""),
            predictions={v: p.get(k) for v, p in models.items()},
        )
        for k in sample
    ]
    data = dict(categories=sorted(names), rows=rows, population=len(keys), accepted=len(accepted))
    with (D / "blind-v1.json").open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False)
    print(len(rows), "videos,", sum(bool(r["description"]) for r in rows), "descriptions")


if __name__ == "__main__":
    main()
