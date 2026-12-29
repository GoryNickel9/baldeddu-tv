"""Acquisition only. Send public IDs without titles, labels or account data."""

import json
import os
import re
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from research.offline.offline_youtube_topics_fetch import names, KEY, get_topics
from research.offline.offline_balanced_sample import (
    ROOT,
    read,
    ids as corpus,
    split,
    identity,
    rank,
    pool,
    ref,
    old,
)
import time

folder = ROOT / "joint-lab"


def select_ids():
    prior = read(ROOT / "balanced-sample.json")
    test = read(ROOT / "priority-test" / "balanced-sample.json")
    selected = {"train": [], "cal": [], "fresh": []}
    seen = set(map(identity, [*prior.values(), *test.values(), *old.values()]))
    for k in sorted(corpus, key=rank):
        r = corpus[k]
        if (
            identity(r) in seen
            or k in old
            or k in prior
            or k in test
            or re.search(r"#shorts?\b", r[0], re.I)
        ):
            continue
        if split(r) == 0 and (k not in pool or ref(r)):
            continue
        part = "train" if split(r) >= 2 else "cal" if split(r) == 1 else "fresh"
        selected[part].append(k)
        seen.add(identity(r))
    return selected


def fetch():
    folder.mkdir(exist_ok=True)
    selected = select_ids()
    path = folder / "split.json"
    if path.exists():
        assert read(path) == selected
    else:
        write(path, selected)
    print({k: len(v) for k, v in selected.items()}, flush=True)
    ids = sorted(sum(selected.values(), []))
    assert 10000 < len(ids) <= 14000 and all(re.fullmatch(r"[a-zA-Z0-9_-]{11}", v) for v in ids)
    key = KEY.read_text().strip()
    output = folder / "api.json"
    if output.exists():
        raise SystemExit("Snapshot already collected")
    cache = folder / "batches.json"
    batches = json.loads(cache.read_bytes()) if cache.exists() else {}
    for i in range(0, len(ids), 50):
        batch = ids[i : i + 50]
        token = ",".join(batch)
        if token in batches:
            continue
        time.sleep(0.13)
        query = urlencode(
            dict(
                part="snippet,topicDetails",
                id=token,
                fields="items(id,snippet(channelId,categoryId),topicDetails/topicCategories)",
            )
        )
        req = Request(
            "https://www.googleapis.com/youtube/v3/videos?" + query,
            headers={"X-Goog-Api-Key": key},
        )
        try:
            with urlopen(req, timeout=20) as response:
                doc = json.load(response)
        except HTTPError as exc:
            raise SystemExit(f"HTTP {exc.code}") from None
        except (URLError, TimeoutError, ValueError):
            raise SystemExit("Retrieval failed") from None
        values = {}
        for item in doc.get("items", []):
            v = item["id"]
            assert v in batch
            info = item.get("snippet", {})
            values[v] = dict(
                channel=info.get("channelId", ""),
                category=info.get("categoryId", ""),
                topics=names(item.get("topicDetails", {}).get("topicCategories", [])),
            )
        batches[token] = values
        if i % 500 == 0 or i + 50 >= len(ids):
            write(cache, batches)
            print("videos", len(batches), flush=True)
    videos = {
        k: v for i in range(0, len(ids), 50) for k, v in batches[",".join(ids[i : i + 50])].items()
    }
    channels = sorted(
        set(x["channel"] for x in videos.values() if re.fullmatch(r"UC[\w-]{22}", x["channel"]))
    )
    previous = [
        read(ROOT / "balanced-api.json"),
        read(ROOT / "priority-test" / "balanced-api.json"),
    ]
    tc = folder / "channels.json"
    topics = {k: v for a in previous for k, v in a["channels"].items() if k in channels}
    if tc.exists():
        topics.update(read(tc))
    todo = sorted(set(channels) - set(topics))
    print("new channels", len(todo), flush=True)
    for i in range(0, len(todo), 50):
        time.sleep(0.13)
        topics.update(get_topics("channels", todo[i : i + 50], key))
        write(tc, topics)
    write(output, dict(videos=videos, channels=topics))
    print(len(videos), len(channels), len(topics))


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


if __name__ == "__main__":
    os.umask(0o077)
    fetch()
