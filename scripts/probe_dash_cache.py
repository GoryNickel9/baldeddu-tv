"""Compare two DASH snapshots of a public video in an isolated server process."""
import argparse
from http.client import HTTPException
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import xml.etree.ElementTree as ET


def snapshot(server, video):
    key = "/api/v1/videos/" + video + "?hl=it"
    code, _ = server.vid_fetch(key)
    if code != 200 or key not in server.vid_cache:
        raise ValueError(f"Uncacheable response (HTTP {code})")
    return server.vid_cache[key][0]


def tracks(server, video):
    manifest = ET.fromstring(server.dash_mpd(video))
    result = {}
    for group in manifest.findall(".//{*}AdaptationSet"):
        kind = group.get("contentType")
        for rep in group.findall("{*}Representation"):
            url = server.gv_url(rep.findtext("{*}BaseURL"))
            if not url:
                continue
            tag = rep.get("id")
            index = rep.find("{*}SegmentBase").get("indexRange")
            if tag.isdecimal() and re.fullmatch(r"[0-9]+-[0-9]+", index):
                result.setdefault((kind, tag), (url, index))
    return result


def probe(server, label, track):
    # Match H.stream's headers. Read the index only, never save media or signed URLs.
    url, index = track
    headers = {"User-Agent": server.VIS_UA, "Origin": "https://www.youtube.com",
               "Referer": "https://www.youtube.com/", "Range": "bytes=" + index}
    lo, hi = map(int, index.split("-"))
    if not 0 < hi - lo + 1 <= 262144:
        raise ValueError("Invalid index length")
    expiry = server._qarg(url, "expire") or ""
    remaining = int(expiry) - int(time.time()) if expiry.isdecimal() else None
    started = time.monotonic()
    try:
        with server.gv_fetch(url, headers, timeout=10) as response:
            data = response.read(hi - lo + 1)
            valid = (response.status == 206 and len(data) == hi - lo + 1
                     and response.headers.get("Content-Range", "").startswith("bytes " + index + "/"))
            status = response.status
    except (OSError, HTTPException) as exc:
        status, valid = getattr(exc, "code", type(exc).__name__), False
    print(label, "http", status, "valid_range", valid, "expires_in_s", remaining,
          "elapsed_ms", round((time.monotonic() - started) * 1000), flush=True)
    return data if valid else None


def compare(server, video, age):
    created = snapshot(server, video)
    print("Isolated snapshot ready, waiting", age, "seconds", flush=True)
    time.sleep(age)
    elapsed = time.time() - created
    if not server.VID_FRESH < elapsed < server.VID_STALE:
        raise ValueError("Snapshot outside refresh window")
    old = tracks(server, video)
    print("Cached DASH age (s)", round(elapsed), flush=True)
    snapshot(server, video)
    new = tracks(server, video)
    common = old.keys() & new.keys()
    ok = True
    for kind, preferred in [("video", ["399", "248", "137"]), ("audio", ["251", "140"])]:
        tags = sorted(tag for k, tag in common if k == kind)
        if not tags:
            raise ValueError("No matching direct " + kind + " track")
        selected = [tag for tag in preferred if tag in tags] or tags[:1]
        for tag in selected:
            pair = old[kind, tag], new[kind, tag]
            print(kind, tag, "different_urls", pair[0][0] != pair[1][0], flush=True)
            first = probe(server, "cached", pair[0])
            second = probe(server, "fresh", pair[1])
            same = first is not None and first == second
            print("same_index", same, flush=True)
            ok &= same
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video")
    parser.add_argument("--age", type=int, default=905)
    args = parser.parse_args()
    if not re.fullmatch(r"[\w-]{11}", args.video, re.ASCII) or not 900 < args.age < 7200:
        parser.error("Provide an 11-character video ID and an age of 901 to 7199 seconds")
    with tempfile.TemporaryDirectory() as state:
        os.environ.update(HT_STATE=state, HT_DOWNLOAD_DIR=state, HT_WARP_ROTATE="0",
                          HT_YT_PROXY=os.environ.get("HT_PROXY", ""), HT_SABR="0")
        root = Path("/app") if __file__ == "<stdin>" else Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root / "server"))
        import tubehaus_server as server
        server.log = lambda *a, **kw: None
        try:
            return 0 if compare(server, args.video, args.age) else 1
        except (OSError, HTTPException, ValueError, ET.ParseError, server.EngError) as exc:
            print("Probe inconclusive:", type(exc).__name__, getattr(exc, "code", ""))
            return 2


if __name__ == "__main__":
    sys.exit(main())
