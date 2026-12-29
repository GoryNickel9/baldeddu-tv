"""Read the app's public video details for unresolved IDs only."""

from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError
from urllib.request import urlopen

from scripts.deepseek_full import api, sanitized
from research.paths import private_output


def compact(vid, record):
    title, channel = sanitized(vid, [record.get("title"), record.get("author")])
    lines = []
    for line in (record.get("description") or "").splitlines():
        if re.search(
            r"https?://|www\.|@|\b(?:sponsor|instagram|iscriviti|abbonati|promo|tiktok|telegram)\b",
            line,
            re.I,
        ):
            continue
        text = sanitized(vid, [line, ""])[0]
        if len(text) > 10:
            lines.append(text)
    return [title, channel, " ".join(lines)[:300]]


def fetch(vid):
    time.sleep(0.35)
    if not re.fullmatch(r"[\w-]{11}", vid):
        return "invalid", []
    try:
        with urlopen(
            f"http://{HOST}:3010/api/v1/videos/{vid}?hl=it&region=IT", timeout=15
        ) as response:
            data = json.load(response)
        if data.get("videoId") != vid or not data.get("title"):
            return "incomplete", []
        return "ok", compact(vid, data)
    except HTTPError as exc:
        return str(exc.code), []
    except (OSError, ValueError):
        return "timeout", []


if __name__ == "__main__":
    HOST = sys.argv[1]
    cache = private_output(Path("metadata.json"))
    log = private_output(Path("fetch.json"))
    info = json.loads(cache.read_bytes()) if cache.exists() else {}
    status = json.loads(log.read_bytes()) if log.exists() else {}
    history = json.loads(Path("history.json").read_bytes())
    while True:
        first = json.loads(Path("initial.json").read_bytes())
        pending = [
            v
            for v in history
            if not first.get(v)
            and v not in status
            and (v in first or not sanitized(v, history[v])[0])
        ]
        pending.sort(key=lambda v: v not in first)
        if not pending:
            break
        ids = pending[:30]
        with ThreadPoolExecutor(3) as pool:
            for vid, (code, item) in zip(ids, pool.map(fetch, ids)):
                status[vid] = code
                if item:
                    info[vid] = item
        api.save(cache, api.encode(info))
        api.save(log, api.encode(status))
        print(len(status), Counter(status.values()), flush=True)
        if any(status[v] in ("429", "503") for v in ids) or all(
            status[v] in ("timeout", "502") for v in ids
        ):
            break
