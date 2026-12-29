"""Separate acquisition phase. Only public video and channel URLs, no cookies."""

import json
import gzip
import os
import re
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from research.paths import ROOT


def text(s):
    return " ".join((s or "").split())


def compact(body):
    return text(
        " ".join(
            line
            for line in body.splitlines()
            if not re.search(
                r"https?://|www\.|@|\b(?:sponsor|instagram|iscriviti|abbonati|promo|tiktok|telegram|discord|patreon|twitch)\b",
                line,
                re.I,
            )
        )
    )[:420]


def page(path, section):
    time.sleep(0.65)
    req = Request("https://www.youtube.com/" + path, headers={"Accept-Encoding": "gzip"})
    with urlopen(req, timeout=14) as response:
        raw = response.read(5000000)
        if response.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
    src = raw.decode().split("var " + section + " = ", 1)
    if len(src) != 2:
        raise ValueError("Missing data")
    return json.JSONDecoder().raw_decode(src[1])[0]


def walk(node):
    if isinstance(node, dict):
        if "lockupViewModel" in node:
            yield node["lockupViewModel"]
        for x in node.values():
            yield from walk(x)
    elif isinstance(node, list):
        for x in node:
            yield from walk(x)


def fetch(key):
    try:
        if re.fullmatch(r"[a-zA-Z0-9_-]{11}", key):
            res = page("watch?v=" + key + "&hl=it", "ytInitialPlayerResponse")
            video = res.get("videoDetails", {})
            if video.get("videoId") != key:
                return {"error": "unavailable"}
            micro = res.get("microformat", {}).get("playerMicroformatRenderer", {})
            desc = video.get("shortDescription", "")
            return dict(
                channel=video.get("channelId"),
                description=compact(desc),
                tags=[text(x)[:60] for x in video.get("keywords", [])[:15]],
                hashtags=re.findall(r"#(\w{3,40})", desc)[:8],
                category=micro.get("category", ""),
            )
        if not re.fullmatch(r"UC[\w-]{22}", key):
            return dict(error="invalid")
        res = page("channel/" + key + "/videos?hl=it", "ytInitialData")
        meta = res.get("metadata", {}).get("channelMetadataRenderer", {})
        if meta.get("externalId") != key:
            return dict(error="channel mismatch")
        titles = {}
        for v in walk(res.get("contents", {})):
            if v.get("contentType") != "LOCKUP_CONTENT_TYPE_VIDEO":
                continue
            vid = v.get("contentId", "")
            title = text(
                v.get("metadata", {})
                .get("lockupMetadataViewModel", {})
                .get("title", {})
                .get("content")
            )
            if (
                title
                and re.fullmatch(r"[\w-]{11}", vid)
                and not re.search(r"#shorts?\b", title, re.I)
            ):
                titles[vid] = title[:160]
        return dict(description=compact(meta.get("description", "")), titles=titles)
    except HTTPError as exc:
        return dict(error=str(exc.code))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return dict(error=type(exc).__name__)


def fill(filename, ids):
    path = ROOT / filename
    results = json.loads(path.read_bytes()) if path.exists() else {}
    pending = sorted(set(ids) - results.keys())
    with ThreadPoolExecutor(2) as pool:
        for i in range(0, len(pending), 6):
            batch = pending[i : i + 6]
            results.update(zip(batch, pool.map(fetch, batch)))
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(results, ensure_ascii=False))
            tmp.replace(path)
            print(
                filename,
                len(results),
                sum("error" in v for v in results.values()),
                flush=True,
            )
            if any(results[k].get("error") in ("429", "403", "503") for k in batch):
                raise SystemExit("Service unavailable, stopping collection")
    return results


if __name__ == "__main__":
    os.umask(0o077)
    ids = json.loads((ROOT / "meta-snapshot.json").read_bytes())
    data = fill("meta-videos.json", ids)
    fill("meta-channels.json", [x["channel"] for x in data.values() if x.get("channel")])
