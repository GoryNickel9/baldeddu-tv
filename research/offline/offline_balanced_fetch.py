"""Acquisition only. Send public IDs without titles, labels or account data."""

import json
import os
import re
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from research.offline.offline_youtube_topics_fetch import names, ROOT, KEY, get_topics


def fetch():
    ids = sorted(json.loads((ROOT / "balanced-sample.json").read_bytes()))
    assert len(ids) == 1000 and all(re.fullmatch(r"[a-zA-Z0-9_-]{11}", v) for v in ids)
    key = KEY.read_text().strip()
    output = ROOT / "balanced-api.json"
    if output.exists():
        raise SystemExit("Snapshot already collected")
    cache = ROOT / "balanced-batches.json"
    batches = json.loads(cache.read_bytes()) if cache.exists() else {}
    for i in range(0, len(ids), 50):
        batch = ids[i : i + 50]
        token = ",".join(batch)
        if token in batches:
            continue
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
        write(cache, batches)
    videos = {
        k: v for i in range(0, len(ids), 50) for k, v in batches[",".join(ids[i : i + 50])].items()
    }
    channels = sorted(
        set(x["channel"] for x in videos.values() if re.fullmatch(r"UC[\w-]{22}", x["channel"]))
    )
    topics = get_topics("channels", channels, key)
    write(output, dict(videos=videos, channels=topics))
    print(len(videos), len(channels), len(topics))


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


if __name__ == "__main__":
    os.umask(0o077)
    fetch()
