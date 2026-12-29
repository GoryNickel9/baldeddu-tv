"""Collect an independent ordinary-video sample before scoring or requesting labels."""

import re
import html
import os
import hashlib
from collections import Counter, defaultdict
from research.offline.offline_balanced_sample import ids, old
from research.offline.offline_joint_compare import ROOT, LAB, read, save, identity, datasets
from research.offline.offline_rare113 import names, guard, folders
from research.offline.offline_e5 import text

CACHE = ROOT / "validation2000"
D = ROOT / "blind2000"


def rank(k):
    return hashlib.sha256(("blind-20261215:" + k).encode()).digest()


def normalized(r):
    return re.sub(r"[^\w]+", " ", identity(r)).strip()


def main():
    guard()
    D.mkdir(exist_ok=True)
    if (D / "pool.json").exists():
        raise SystemExit("Frozen")
    live = read(ROOT.parent / "deepseek-full-v1/catalog.json")
    videos = read(LAB / "api.json")["videos"]
    counts = Counter(videos[k]["channel"] for k in datasets()["train"] if k in videos)
    channels = [k for k, n in counts.most_common(1120) if re.fullmatch("UC[\\w-]{22}", k)]
    seen = (
        set(ids)
        | set(old)
        | set(live["short"]["ids"])
        | set(live["long"]["ids"])
        | set(live["musicOnly"])
    )
    archive = [*ids.values(), *old.values()]
    profiles = Counter()
    for folder in folders + ["active113", "partial113"]:
        d = ROOT / folder
        if folder in folders:
            prev = read(d / "pool.json")
        else:
            up = read(d / "uploads.json")
            prev = up["rows"]
            profiles.update(
                up["meta"][k]["channel"] for k, v in up["use"].items() if v == "profile"
            )
            for path in d.glob("batch-*.json"):
                for item in read(path):
                    seen.add(item["id"])
                    archive.append([html.unescape(item["snippet"]["title"])])
        seen.update(prev)
        archive.extend(prev.values())
    prev = read(ROOT.parent / "deepseek-full-v1/topics.examples.json")["long"]
    seen.update(prev)
    archive.extend(prev.values())
    for entry in read(ROOT / "meta-channels.json").values():
        seen.update(entry["titles"])
        archive.extend([title] for title in entry["titles"].values())
    titles = {normalized(v) for v in archive}
    vec = {text(r) for r in archive if len(r) > 1}
    pool = defaultdict(list)
    for path in sorted(CACHE.glob("?" * 64 + ".json")):
        for v in read(path):
            k = v["id"]
            s = v["snippet"]
            c = s["channelId"]
            row = [html.unescape(s["title"]), s["channelTitle"], "blind"]
            t = normalized(row)
            match = re.fullmatch(
                r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?",
                v.get("contentDetails", {}).get("duration", ""),
            )
            if (
                not match
                or sum(int(x or 0) * y for x, y in zip(match.groups(), (3600, 60, 1))) <= 180
            ):
                continue
            if (
                s["liveBroadcastContent"] != "none"
                or re.search(r"#shorts?\b", row[0], re.I)
                or not t
                or t in titles
                or k in seen
                or text(row) in vec
                or c not in channels
            ):
                continue
            seen.add(k)
            titles.add(t)
            vec.add(text(row))
            pool[c].append(
                (
                    k,
                    row,
                    dict(
                        channel=c,
                        category=s["categoryId"],
                        topics=names(v.get("topicDetails", {}).get("topicCategories", [])),
                        profile=profiles[c] >= 3,
                    ),
                )
            )
    print("available", sum(min(8, len(v)) for v in pool.values()), flush=True)
    for v in pool.values():
        v.sort(key=lambda x: rank(x[0]))
    selected = [v[j] for j in range(8) for c in sorted(pool, key=rank) if len(v := pool[c]) > j][
        :2000
    ]
    assert len(selected) == 2000 and len({normalized(v) for k, v, m in selected}) == 2000
    selected.sort(key=lambda x: rank(x[0]))
    save(D / "meta.json", {k: m for k, r, m in selected})
    save(D / "pool.json", {k: r for k, r, m in selected})
    print("profile", sum(m["profile"] for k, r, m in selected))


if __name__ == "__main__":
    os.umask(0o077)
    main()
