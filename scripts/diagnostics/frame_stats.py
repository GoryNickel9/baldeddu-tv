"""Compare Android playback windows in seconds since the first device sample."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re


def compare(rows, windows=(), threshold=0.5):
    if len(rows) < 2 or not math.isfinite(threshold) or threshold <= 0:
        raise ValueError("Need two samples and a positive threshold")
    clock = [r["uptime"] for r in rows]
    if not all(math.isfinite(x) for x in clock) or any(
        b <= a for a, b in zip(clock, clock[1:])
    ):
        raise ValueError("Device clock must increase")
    origin = clock[0]
    duration = round(clock[-1] - origin, 6)
    # SurfaceFlinger returns overlapping buffers. Deduplicate before measuring gaps.
    frames = sorted({n for r in rows for n in r["frames_ns"] if 0 < n < 2**63 - 1})
    if not frames:
        raise ValueError("No frame timestamps")
    offsets = [round(t - origin, 6) for t in clock]
    result = {}
    for name, start, end in windows or [("all", 0, duration)]:
        start, end = float(start), float(end)
        if (
            not (0 <= start < end <= duration)
            or name in result
            or not re.fullmatch(r"[\w-]{1,60}", name)
        ):
            raise ValueError("Invalid or duplicate window")

        def inside(t):
            return start <= t < end or t == end == duration

        group = [(t, r) for t, r in zip(offsets, rows) if inside(t)]
        if not group:
            raise ValueError("Window has no samples")
        times = [
            (n - round(origin * 1e9)) / 1e9
            for n in frames
            if inside((n - round(origin * 1e9)) / 1e9)
        ]
        gaps = [(round(b - a, 9), b) for a, b in zip(times, times[1:])]
        states = Counter()
        changes = []
        positions = []
        for t, r in group:
            state = r.get("state") or "unknown"
            if not re.fullmatch(r"[A-Za-z0-9_]+", state):
                raise ValueError("Invalid playback state")
            states[state] += 1
            if not changes or changes[-1][1] != state:
                changes.append([t, state])
            if r.get("position") is not None:
                lag = float(r["position"]["lag"])
                if not math.isfinite(lag):
                    raise ValueError("Invalid delay")
                positions.append([t, lag])
        result[name] = dict(
            window_s=[start, end],
            samples=len(group),
            frames=len(times),
            max_sample_gap_s=max(
                (b[0] - a[0] for a, b in zip(group, group[1:])), default=None
            ),
            threshold_s=threshold,
            gaps_above_threshold=sum(dt > threshold for dt, _ in gaps),
            max_frame_gap_s=max((dt for dt, _ in gaps), default=None),
            longest_gaps=[
                dict(seconds=dt, end_s=t) for dt, t in sorted(gaps, reverse=True)[:6]
            ],
            states=dict(states),
            transitions=changes,
            lag_samples=positions,
        )
    if not any(r["frames"] for r in result.values()):
        raise ValueError("No frames in time range. Check surface and device clock")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument(
        "--window", nargs=3, action="append", metavar=("NAME", "START", "END")
    )
    parser.add_argument("--threshold", type=float, default=0.5)
    args = parser.parse_args()
    try:
        with args.log.open(encoding="utf-8") as f:
            report = compare(
                [json.loads(s) for s in f if s.strip()], args.window, args.threshold
            )
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(
            f"Cannot analyze telemetry ({type(exc).__name__}). Check samples, clocks and windows."
        )


if __name__ == "__main__":
    main()
