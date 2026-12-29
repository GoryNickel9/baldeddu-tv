"""Reserve ordinary videos by channel before evaluating. No reference labels."""

from research.paths import GOAL_CODE, manifest_path
from research.goal90.offline_goal90_host import ROOT, D
import hashlib
import json
import shutil
import sys
import re
from collections import Counter
import research.offline.offline_unseen_fetch as base

SOURCE = ROOT / "unseen2000"
TEST = D / "validation"
original = base.exclude


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extra():
    channels, authors, seen, titles = original()
    channels.update(p.stem for p in SOURCE.glob("UC??????????????????????.json"))
    for name in ["meta.json"]:
        channels.update(v["channel"] for v in base.read(SOURCE / name).values())
    pool = base.read(SOURCE / "pool.json")
    seen.update(pool)
    for r in list(pool.values()) + base.read(D / "train.json"):
        authors.add(base.norm(r[1]))
        titles.add(base.normalized(r))
    for file in SOURCE.glob("?" * 64 + ".json"):
        for item in base.read(file):
            if not isinstance(item, dict) or "snippet" not in item:
                continue
            s = item["snippet"]
            channels.add(s["channelId"])
            authors.add(base.norm(s["channelTitle"]))
            seen.add(item["id"])
            titles.add(base.normalized([s["title"], s["channelTitle"]]))
    return channels, authors, seen, titles


def check():
    pool = base.read(TEST / "pool.json")
    meta = base.read(TEST / "meta.json")
    channels, authors, seen, titles = extra()
    assert len(pool) == 2000 and pool.keys() == meta.keys()
    assert not seen.intersection(pool)
    assert not authors.intersection(base.norm(r[1]) for r in pool.values())
    assert not titles.intersection(base.normalized(r) for r in pool.values())
    counts = Counter(r["channel"] for r in meta.values())
    assert not channels.intersection(counts)
    assert max(counts.values()) <= 6
    assert not any(m["profile"] for m in meta.values())
    originals = {}
    for path in TEST.glob("?" * 64 + ".json"):
        for item in base.read(path):
            if item["id"] in pool:
                originals[item["id"]] = item
    assert originals.keys() == pool.keys()
    for k, item in originals.items():
        dur = item["contentDetails"]["duration"]
        parts = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", dur)
        assert (
            parts
            and sum(int(i or 0) * s for i, s in zip(parts.groups(), (3600, 60, 1), strict=True))
            > 180
        )
        assert item["snippet"]["channelId"] == meta[k]["channel"]
        assert item["snippet"]["liveBroadcastContent"] == "none"
        assert not re.search(r"#shorts?\b", pool[k][0], re.I)
    print(
        "Validated",
        len(pool),
        len(counts),
        max(counts.values()),
        len(channels),
        len(authors),
        flush=True,
    )
    return dict(
        videos=len(pool),
        channels=len(counts),
        cap=max(counts.values()),
        known_ids=len(channels),
        known_names=len(authors),
        overlap=0,
    )


def main():
    TEST.mkdir(exist_ok=True)
    assert not (TEST / "labels.json").exists()
    if "--build" in sys.argv and not (TEST / "pool.json").exists():
        for i in range(len(base.QUERIES)):
            p = SOURCE / f"search-{i}.json"
            target = TEST / p.name
            if not target.exists():
                shutil.copyfile(p, target)
            assert digest(p) == digest(target)
        base.D = TEST
        base.exclude = extra
        base.main()
    info = check()
    seal = TEST / "inputs.sha256"
    if not seal.exists():
        (TEST / "stats.json").write_text(json.dumps(info))
        paths = [TEST / name for name in ("pool.json", "meta.json", "stats.json")] + [
            D / "train.json",
            D / "public.json",
            GOAL_CODE / "offline_goal90_reserve.py",
        ]
        seal.write_text("".join(f"{digest(p)}  {manifest_path(p)}\n" for p in paths))
    for line in seal.read_text().splitlines():
        sha, path = line.split("  ")
        assert digest(ROOT / path) == sha


if __name__ == "__main__":
    main()
