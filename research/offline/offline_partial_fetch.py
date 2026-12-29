"""Frozen uploads for active selection and disjoint channel profiles."""

import os
import re
import html
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from research.offline.offline_balanced_sample import ids, old
from research.offline.offline_joint_compare import ROOT, LAB, read, save, identity, datasets
from research.offline.offline_rare113 import fetch, names, guard, folders

D = ROOT / "partial113"


def main():
    guard()
    D.mkdir(exist_ok=True)
    if (D / "uploads.json").exists():
        raise SystemExit("Already collected")
    live = read(ROOT.parent / "deepseek-full-v1/catalog.json")
    videos = read(LAB / "api.json")["videos"]
    counts = Counter(videos[k]["channel"] for k in datasets()["train"] if k in videos)
    channels = [k for k, n in counts.most_common(620)[120:] if re.fullmatch("UC[\\w-]{22}", k)]
    seen = set(ids) | set(old) | set(live["short"]["ids"]) | set(live["musicOnly"])
    titles = {identity(v) for v in [*ids.values(), *old.values()]}
    for folder in folders:
        prev = read(ROOT / folder / "pool.json")
        seen.update(prev)
        titles.update(identity(v) for v in prev.values())
    prev = read(ROOT / "active113/uploads.json")["rows"]
    seen.update(prev)
    titles.update(identity(v) for v in prev.values())

    def uploads(c):
        path = D / (c + ".json")
        if not path.exists():
            try:
                items = fetch(
                    "playlistItems",
                    part="contentDetails",
                    playlistId="UU" + c[2:],
                    maxResults=25,
                    fields="items(contentDetails/videoId)",
                )
            except SystemExit as exc:
                if "404" not in str(exc):
                    raise
                items = []
            save(path, [x["contentDetails"]["videoId"] for x in items])
        return read(path)

    with ThreadPoolExecutor(max_workers=5) as executor:
        ordered = dict(zip(channels, executor.map(uploads, channels), strict=True))
    query = list(dict.fromkeys(k for batch in ordered.values() for k in batch if k not in seen))

    def get(offset):
        path = D / f"batch-{offset}.json"
        if not path.exists():
            batch = fetch(
                "videos",
                part="snippet,topicDetails,contentDetails",
                id=",".join(query[offset : offset + 50]),
                fields="items(id,snippet(title,channelTitle,channelId,categoryId,liveBroadcastContent),contentDetails/duration,topicDetails/topicCategories)",
            )
            save(path, batch)
        return read(path)

    with ThreadPoolExecutor(max_workers=5) as executor:
        results = {
            v["id"]: v for batch in executor.map(get, range(0, len(query), 50)) for v in batch
        }
    rows = {}
    meta = {}
    use = {}
    for c, ks in ordered.items():
        valid = []
        for k in ks:
            if k not in results or k in seen:
                continue
            v = results[k]
            s = v["snippet"]
            row = [html.unescape(s["title"]), s["channelTitle"], "new"]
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
                s["categoryId"] == "10"
                or s["channelId"] != c
                or s["liveBroadcastContent"] != "none"
                or re.search(r"#shorts?\b", row[0], re.I)
                or identity(row) in titles
            ):
                continue
            titles.add(identity(row))
            seen.add(k)
            valid.append(k)
            rows[k] = row
            meta[k] = dict(
                channel=c,
                topics=names(v.get("topicDetails", {}).get("topicCategories", [])),
            )
            if len(valid) == 6:
                break
        for j, k in enumerate(valid):
            use[k] = "profile" if j < 6 else "pool"
    save(D / "uploads.json", dict(rows=rows, meta=meta, use=use))
    print(len(channels), Counter(use.values()))


if __name__ == "__main__":
    os.umask(0o077)
    main()
