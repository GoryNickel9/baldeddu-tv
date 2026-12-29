"""Separate acquisition. Read only the fixed public IDs and request topic fields."""

import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode, urlsplit, unquote
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from research.paths import ROOT

KEY = Path.home() / ".config/baldeddu-tv/youtube-data.key"


def names(urls):
    result = set()
    for url in urls:
        u = urlsplit(url)
        if (
            u.scheme in ("http", "https")
            and (u.hostname or "").endswith(".wikipedia.org")
            and u.path.startswith("/wiki/")
        ):
            name = unquote(u.path[6:]).replace("_", " ").strip()
            if name:
                result.add(name)
    return sorted(result)


def get_topics(kind, ids, key):
    result = {}
    for i in range(0, len(ids), 50):
        batch = ids[i : i + 50]
        query = urlencode(
            dict(
                part="topicDetails",
                id=",".join(batch),
                fields="items(id,topicDetails/topicCategories)",
            )
        )
        request = Request(
            "https://www.googleapis.com/youtube/v3/" + kind + "?" + query,
            headers={"X-Goog-Api-Key": key},
        )
        try:
            with urlopen(request, timeout=20) as response:
                doc = json.load(response)
        except HTTPError as exc:
            raise SystemExit(f"{kind}: HTTP {exc.code}") from None
        except (URLError, TimeoutError, ValueError):
            raise SystemExit("Data API request failed") from None
        for item in doc.get("items", []):
            if item["id"] not in batch:
                raise ValueError("Unexpected ID")
            result[item["id"]] = names(item.get("topicDetails", {}).get("topicCategories", []))
    return result


if __name__ == "__main__":
    os.umask(0o077)
    ids = json.loads((ROOT / "meta-snapshot.json").read_bytes())
    meta = json.loads((ROOT / "meta-videos.json").read_bytes())
    channels = sorted({meta[k]["channel"] for k in ids})
    if (
        len(ids) != 100
        or len(channels) != 82
        or not all(re.fullmatch(r"[a-zA-Z0-9_-]{11}", k) for k in ids)
        or not all(re.fullmatch(r"UC[a-zA-Z0-9_-]{22}", k) for k in channels)
    ):
        raise SystemExit("Wrong sample")
    if not KEY.exists():
        raise SystemExit("Missing dedicated YouTube Data API credential")
    key = KEY.read_text().strip()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{25,200}", key):
        raise SystemExit("Invalid credential format")
    data = {
        "videos": get_topics("videos", sorted(ids), key),
        "channels": get_topics("channels", channels, key),
    }
    output = ROOT / "yt-topics.json"
    tmp = output.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(output)
    print({k: (len(v), sum(map(bool, v.values()))) for k, v in data.items()})
