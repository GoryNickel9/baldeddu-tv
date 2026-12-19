"""Offline DASH comparison. Run from the Git checkout with python -B scripts/benchmark_dash_startup.py."""
import io
from pathlib import Path
import re
import statistics
import struct
import subprocess
import threading
import time
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
PART = "server/parts/hls.py"
REVISIONS = {"1.0.26": "app-v1.0.26", "1.0.27": None}
DELAY = 0.150
ROUNDS = 5


def load(revision):
    source = (subprocess.check_output(["git", "show", f"{revision}:{PART}"], cwd=ROOT)
              if revision else (ROOT / PART).read_bytes())
    # The server normally loads its parts into one shared namespace.
    ns = dict(re=re, time=time, threading=threading, urllib=urllib, struct=struct)
    exec(compile(source, PART, "exec"), ns)
    return ns


def measure(ns, ready, indexed):
    calls = []

    def fetch(url, byte_range, timeout):
        calls.append(url)
        time.sleep(DELAY)
        return io.BytesIO(b"\0\0\0\10moov\0\0\0\10sidx")

    def metadata(_):
        ranges = dict(init="0-7", index="8-15")
        return dict(lengthSeconds=30, adaptiveFormats=[
            dict(type='audio/mp4; codecs="mp4a.40.2"', itag="140", url="/audio", **ranges),
            dict(type='video/webm; codecs="vp9"', itag="248", url="/vp9", **ranges),
            dict(type='video/mp4; codecs="avc1.640028"', itag="137", url="/avc",
                 **(ranges if indexed else {})),
        ])

    ns.update(gv_open=fetch, _video_json=metadata)
    samples = []
    for _ in range(ROUNDS):
        begin = time.perf_counter()
        mpd = ns["dash_mpd"]("synthetic", **({"ready_itag": "248"} if ready else {}))
        samples.append(1000 * (time.perf_counter() - begin))
        assert 'id="248"' in mpd and 'id="140"' in mpd
        if indexed or not ready:
            assert 'id="137"' in mpd
    assert calls == ([] if indexed or ready else ["/avc"] * ROUNDS)
    return round(statistics.median(samples), 3), len(calls)


if __name__ == "__main__":
    print("version / scenario / median ms / AVC probes in", ROUNDS, "runs")
    for name, revision in REVISIONS.items():
        module = load(revision)
        for indexed in (True, False):
            print(name, "indexed" if indexed else "optional", *measure(module, not revision, indexed))
        if not revision:
            print(name, "compatibility", *measure(module, False, False))
