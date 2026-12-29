"""Public ordinary-video training pool disjoint from both channel splits."""

from research.paths import GOAL_CODE, manifest_path
from research.goal90.offline_goal90_host import D, ROOT
from research.goal90.offline_goal90_reserve import TEST, SOURCE, extra, digest
from research.offline.offline_unseen_fetch import cached, guard, read, norm, normalized, names
import re, html, json, hashlib, subprocess, sys, resource, fcntl
from collections import Counter

F = D / "training-extra"


def key(v):
    return hashlib.sha256(("bank-v1:" + v).encode()).hexdigest()


def validate():
    subprocess.run(["sha256sum", "--quiet", "-c", TEST / "inputs.sha256"], check=True)
    subprocess.run(["sha256sum", "--quiet", "-c", F / "training.sha256"], check=True)
    pool = read(F / "pool.json")
    meta = read(F / "meta.json")
    assert set(meta) == set(pool)
    assert len(set(map(normalized, pool.values()))) == len(pool)
    for folder in (SOURCE, TEST):
        blocked = read(folder / "pool.json")
        assert not set(blocked) & set(pool)
        assert not {norm(r[1]) for r in blocked.values()} & {norm(r[1]) for r in pool.values()}
        assert not set(map(normalized, blocked.values())) & set(map(normalized, pool.values()))
        assert not {r["channel"] for r in read(folder / "meta.json").values()} & {
            r["channel"] for r in meta.values()
        }
    assert all(r["seconds"] > 180 for r in meta.values())
    assert all(not re.search(r"#shorts?\b", r[0], re.I) for r in pool.values())
    counts = Counter(r["channel"] for r in meta.values())
    print(
        "verified",
        len(pool),
        len(counts),
        max(counts.values()),
        "peak KiB",
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        flush=True,
    )


def build():
    if (F / "training.sha256").exists():
        validate()
        return
    guard()
    blocked, authors, seen, titles = extra()
    blocked.update(p.stem for p in TEST.glob("UC??????????????????????.json"))
    for v, row in read(TEST / "pool.json").items():
        seen.add(v)
        titles.add(normalized(row))
        authors.add(norm(row[1]))
    channels = set()
    for path in SOURCE.glob("search-*.json"):
        for item in read(path):
            channel = item["id"]["channelId"]
            if channel not in blocked and norm(item["snippet"]["title"]) not in authors:
                channels.add(channel)
    print("available", len(channels), flush=True)
    if "--build" not in sys.argv:
        return
    uploads = {}
    for i, c in enumerate(sorted(channels, key=key)):
        records = cached(
            F / (c + ".json"),
            "playlistItems",
            dict(
                part="contentDetails",
                playlistId="UU" + c[2:],
                maxResults=36,
                fields="items(contentDetails/videoId)",
            ),
        )
        for r in records:
            v = r["contentDetails"]["videoId"]
            if v not in seen:
                uploads[v] = c
        if i % 50 == 0:
            print("channels", i + 1, flush=True)
    ids = sorted(uploads, key=key)
    counts = Counter()
    pool = {}
    meta = {}
    for i in range(0, len(ids), 50):
        token = ",".join(ids[i : i + 50])
        videos = cached(
            F / (key(token) + ".json"),
            "videos",
            dict(
                part="snippet,topicDetails,contentDetails",
                id=token,
                fields="items(id,snippet(title,channelTitle,channelId,categoryId,liveBroadcastContent),contentDetails/duration,topicDetails/topicCategories)",
            ),
        )
        for item in videos:
            v = item["id"]
            s = item["snippet"]
            c = s["channelId"]
            r = [html.unescape(s["title"]), s["channelTitle"], "training-extra"]
            title = normalized(r)
            m = re.fullmatch(
                r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", item["contentDetails"].get("duration", "")
            )
            if not m:
                continue
            secs = sum(int(x or 0) * y for x, y in zip(m.groups(), (3600, 60, 1), strict=True))
            if (
                secs <= 180
                or counts[c] >= 16
                or c not in channels
                or c != uploads[v]
                or v in seen
                or s["liveBroadcastContent"] != "none"
                or not title
                or title in titles
                or not norm(r[1])
                or norm(r[1]) in authors
                or re.search(r"#shorts?\b", r[0], re.I)
            ):
                continue
            counts[c] += 1
            titles.add(title)
            seen.add(v)
            pool[v] = r
            meta[v] = dict(
                channel=c,
                category=s["categoryId"],
                seconds=secs,
                topics=names(item.get("topicDetails", {}).get("topicCategories", [])),
            )
    for name, obj in [("pool", pool), ("meta", meta)]:
        (F / (name + ".json")).write_text(json.dumps({k: obj[k] for k in sorted(pool, key=key)}))
    paths = [
        F / "pool.json",
        F / "meta.json",
        TEST / "inputs.sha256",
        GOAL_CODE / "offline_goal90_bank.py",
    ]
    (F / "training.sha256").write_text("".join(f"{digest(p)}  {manifest_path(p)}\n" for p in paths))
    validate()


if __name__ == "__main__":
    F.mkdir(exist_ok=True)
    with (F / "bank.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        build()
