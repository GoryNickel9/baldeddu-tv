"""Collect an independent ordinary-video sample before scoring or requesting labels."""

import re
import html
import os
import hashlib
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from research.offline.offline_balanced_sample import ids, old
from research.offline.offline_joint_compare import ROOT, LAB, read, save, identity, datasets
from research.offline.offline_rare113 import fetch, names, guard, folders
from research.offline.offline_e5 import text

D = ROOT / "validation2000"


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
    titles = {normalized(v) for v in archive}
    vec = {text(r) for r in archive if len(r) > 1}

    def cached(path, kind, params):
        if not path.exists():
            for i in range(3):
                try:
                    val = fetch(kind, **params)
                    break
                except SystemExit as exc:
                    if "404" in str(exc):
                        val = []
                        break
                    if i == 2 or "403" in str(exc):
                        raise
                    time.sleep(i + 1)
                except OSError:
                    if i == 2:
                        raise
                    time.sleep(i + 1)
            save(path, val)
        return read(path)

    def uploads(c):
        return [
            x["contentDetails"]["videoId"]
            for x in cached(
                D / (c + ".json"),
                "playlistItems",
                dict(
                    part="contentDetails",
                    playlistId="UU" + c[2:],
                    maxResults=50,
                    fields="items(contentDetails/videoId)",
                ),
            )
        ]

    def get(batch):
        token = ",".join(batch)
        return cached(
            D / (rank(token).hex() + ".json"),
            "videos",
            dict(
                part="snippet,topicDetails,contentDetails",
                id=token,
                fields="items(id,snippet(title,channelTitle,channelId,categoryId,liveBroadcastContent),contentDetails/duration,topicDetails/topicCategories)",
            ),
        )

    pool = defaultdict(list)
    with ThreadPoolExecutor(max_workers=6) as executor:
        for i in range(0, len(channels), 100):
            batch = channels[i : i + 100]
            q = list(
                dict.fromkeys(
                    k for group in executor.map(uploads, batch) for k in group if k not in seen
                )
            )
            for group in executor.map(get, [q[j : j + 50] for j in range(0, len(q), 50)]):
                for v in group:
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
                        or sum(int(x or 0) * y for x, y in zip(match.groups(), (3600, 60, 1)))
                        <= 180
                    ):
                        continue
                    if (
                        s["liveBroadcastContent"] != "none"
                        or re.search(r"#shorts?\b", row[0], re.I)
                        or not t
                        or t in titles
                        or k in seen
                        or text(row) in vec
                        or c not in batch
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
            cap = sum(min(8, len(v)) for v in pool.values())
            print(i + len(batch), len(pool), cap, flush=True)
            if cap >= 2200:
                break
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
