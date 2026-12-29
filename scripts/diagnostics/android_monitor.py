"""Read presentation timestamps and session state from a selected Android test device."""

import argparse
import json
import math
from pathlib import Path
import re
import shlex
import subprocess
import time
from http.client import HTTPConnection

PACKAGE = "cc.baldeddu.tv"


def shell(adb, serial, *args):
    return subprocess.run(
        [adb, "-s", serial, "shell", *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    ).stdout


def layer_name(text):
    for line in text.splitlines():
        # Never pass a device-provided layer name through a shell as executable syntax.
        name = line.removeprefix("RequestedLayerState{").split(" parentId=")[0].strip()
        if (
            "SurfaceView" in name
            and re.search(r"(?<![\w.])" + re.escape(PACKAGE) + r"(?=/|\s|\])", name)
            and "BLAST" in name
        ):
            return name
    raise ValueError("No matching playback surface")


def parse_snapshot(text):
    before, latency, sessions = text.split("---", 2)
    uptime = float(before.split()[0])
    frames = sorted(
        {int(t) for t in re.findall(r"^\s*\d+\s+(\d{10,16})\s+\d+\s*$", latency, re.M)}
    )
    state = None
    for part in re.split(r"(?m)^\s*package=", sessions)[1:]:
        if part.splitlines()[0].strip() != PACKAGE:
            continue
        match = re.search(r"PlaybackState\s*\{state=(\w+)", part)
        if match:
            state = match[1]
            break
    return dict(uptime=uptime, frames_ns=frames, state=state)


def position(port, video):
    # Only request the selected playback position. Do not fetch account exports.
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", "/api/p/yt/pos?ids=" + video)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Position unavailable")
        data = json.loads(response.read(16384))
        if not isinstance(data, dict):
            raise ValueError("Invalid position response")
        row = data.get(video)
        if not row:
            return None
        if not isinstance(row, list) or len(row) < 2:
            raise ValueError("Invalid position record")
        pos, duration = map(float, row[:2])
        if not all(math.isfinite(x) and x >= 0 for x in (pos, duration)):
            raise ValueError("Invalid position")
        return {"pos": pos, "duration": duration, "lag": duration - pos}
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("serial")
    parser.add_argument("label")
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--port", type=int)
    parser.add_argument("--video")
    args = parser.parse_args()
    if not re.fullmatch(r"[\w-]{1,60}", args.label) or not 1 <= args.seconds <= 3600:
        parser.error("Use a simple label and 1-3600 seconds")
    if (args.video is not None or args.port is not None) and not (
        re.fullmatch(r"[\w-]{11}", args.video or "") and 1 <= (args.port or 0) <= 65535
    ):
        parser.error("Specify both --video ID and --port PORT, or neither")
    folder = Path("build/qa/live")
    folder.mkdir(parents=True, exist_ok=True)
    try:
        layer = layer_name(
            shell(args.adb, args.serial, "dumpsys SurfaceFlinger --list")
        )
        script = (
            "cat /proc/uptime; echo ---; dumpsys SurfaceFlinger --latency "
            + shlex.quote(layer)
            + "; echo ---; dumpsys media_session"
        )
        with (folder / (args.label + ".android.jsonl")).open(
            "x", encoding="utf-8"
        ) as f:
            end = time.monotonic() + args.seconds
            while True:
                tick = time.monotonic()
                sample = parse_snapshot(shell(args.adb, args.serial, script))
                if args.video:
                    sample["position"] = position(args.port, args.video)
                print(json.dumps(sample, allow_nan=False), file=f, flush=True)
                if tick >= end:
                    break
                time.sleep(max(0, min(end, tick + 1) - time.monotonic()))
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        IndexError,
        TypeError,
    ) as exc:
        parser.error(
            f"Capture failed ({type(exc).__name__}). Check device, surface, label and test port."
        )


if __name__ == "__main__":
    main()
