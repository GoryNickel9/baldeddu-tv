"""Public watch page acquisition for the fixed ordinary-video sample only."""

import gzip
import json
import os
import re
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import research.offline.offline_video_metadata_fetch as collector
from research.offline.offline_video_metadata_fetch import ROOT, text

STAMP = re.compile(r"(?<!\d)(?:\d{1,2}:)?\d{1,3}:[0-5]\d(?!\d)")
NOISE = re.compile(
    r"https?://|www\.|@|\b(?:sponsor|instagram|iscriviti|abbonati|promo|tiktok|telegram|discord|patreon|twitch)\b",
    re.I,
)


def chapters(node):
    if isinstance(node, dict):
        item = node.get("chapterRenderer") or {}
        title = item.get("title", {})
        label = text(
            title.get("simpleText") or "".join(x.get("text", "") for x in title.get("runs", []))
        )
        ms = item.get("timeRangeStartMillis")
        if label and str(ms).isdigit():
            yield int(ms) // 1000, label
        for v in node.values():
            yield from chapters(v)
    elif isinstance(node, list):
        for v in node:
            yield from chapters(v)


def valid(rows):
    return (
        len(rows) >= 3
        and rows[0][0] == 0
        and all(b[0] - a[0] >= 10 for a, b in zip(rows, rows[1:]))
    )


def parse(body, data):
    tentative = []
    for line in body.splitlines():
        m = STAMP.search(line)
        if m and not NOISE.search(line):
            stamp = sum(int(v) * 60**i for i, v in enumerate(reversed(m[0].split(":"))))
            label = text(line[: m.start()] + " " + line[m.end() :]).strip("-: |–—()[]")
            if label:
                tentative.append((stamp, label))
    structured = sorted(dict(chapters(data)).items())
    if valid(structured):
        rows, origin = structured, "structured"
    elif valid(tentative):
        rows, origin = tentative, "description"
    else:
        rows, origin = [], "missing"
    desc = text(
        " ".join(
            line for line in body.splitlines() if not NOISE.search(line) and not STAMP.search(line)
        )
    )
    return dict(
        description=desc,
        chapters=[s for _, s in rows if not NOISE.search(s)],
        origin=origin,
    )


def section(src, name):
    part = src.split("var " + name + " = ", 1)
    if len(part) < 2:
        return {}
    return json.JSONDecoder().raw_decode(part[1])[0]


def fetch(key):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", key):
        return dict(error="invalid")
    try:
        time.sleep(0.65)
        req = Request(
            "https://www.youtube.com/watch?v=" + key + "&hl=it",
            headers={"Accept-Encoding": "gzip"},
        )
        with urlopen(req, timeout=14) as response:
            raw = response.read(5000000)
            if response.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
        src = raw.decode()
        res = section(src, "ytInitialPlayerResponse")
        v = res.get("videoDetails", {})
        if v.get("videoId") != key:
            return dict(error="missing")
        body = v.get("shortDescription", "")
        info = parse(body, section(src, "ytInitialData"))
        info.update(
            category=res.get("microformat", {})
            .get("playerMicroformatRenderer", {})
            .get("category", ""),
            tags=[text(x) for x in v.get("keywords", [])],
            hashtags=re.findall(r"#(\w{3,})", body),
        )
        return info
    except HTTPError as exc:
        return dict(error=str(exc.code))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return dict(error=type(exc).__name__)


if __name__ == "__main__":
    os.umask(0o077)
    ids = json.loads((ROOT / "meta-snapshot.json").read_bytes())
    collector.fetch = fetch
    collector.fill("extended-input.json", ids)
