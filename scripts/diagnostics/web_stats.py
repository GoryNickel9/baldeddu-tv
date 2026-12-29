"""Aggregate web telemetry without replaying URLs or page errors."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path


def summarize(rows):
    samples = []
    statuses, events = Counter(), Counter()
    waiting = None
    waits = []
    errors = 0
    complete = False
    for row in rows:
        kind, data = row["type"], row["payload"]
        if kind == "sample":
            for key in ("wall", "t", "buf", "lag", "speed", "frames", "dropped", "h"):
                if not math.isfinite(data[key]):
                    raise ValueError("Non-finite measurement")
            if samples and data["wall"] <= samples[-1]["wall"]:
                raise ValueError("Sample times must increase")
            samples.append(data)
        elif kind == "event":
            event = data["event"]
            if event not in {
                "waiting",
                "stalled",
                "pause",
                "playing",
                "seeking",
                "seeked",
                "ratechange",
                "error",
                "ended",
            }:
                raise ValueError("Unknown event")
            events[event] += 1
            if (
                event == "waiting"
                and not data.get("paused")
                and not data.get("seeking")
            ):
                if waiting is None:
                    waiting = data["wall"]
            if waiting is not None and event in {
                "playing",
                "pause",
                "seeking",
                "ended",
                "error",
            }:
                waits.append(data["wall"] - waiting)
                waiting = None
        elif kind == "segment":
            statuses[int(data["status"])] += 1
        elif kind == "error":
            errors += 1
        elif kind == "complete":
            complete = data is True
    if len(samples) < 2:
        raise ValueError("Need at least two samples")
    if waiting is not None:
        waits.append(samples[-1]["wall"] - waiting)
    if any(not math.isfinite(dt) or dt < 0 for dt in waits):
        raise ValueError("Invalid wait interval")
    a, b = samples[0], samples[-1]
    seconds = b["wall"] - a["wall"]
    pairs = list(zip(samples, samples[1:]))
    if any(y[k] < x[k] for x, y in pairs for k in ("frames", "dropped")):
        raise ValueError("Frame counters reset, split the recording")
    total = b["frames"] - a["frames"]
    dropped = b["dropped"] - a["dropped"]
    if dropped > total:
        raise ValueError("Invalid dropped-frame count")
    return dict(
        complete=complete,
        samples=len(samples),
        elapsed_s=seconds,
        effective_speed=(b["t"] - a["t"]) / seconds,
        speed_samples=dict(Counter(r["speed"] for r in samples)),
        height_samples=dict(Counter(r["h"] for r in samples)),
        min_lag_s=min(r["lag"] for r in samples),
        min_buffer_s=min(r["buf"] for r in samples),
        min_buffer_after_5s=min(
            (r["buf"] for r in samples if r["wall"] - a["wall"] >= 5), default=None
        ),
        presented=total - dropped,
        dropped=dropped,
        dropped_percent=100 * dropped / total if total else None,
        max_sample_gap_s=max(y["wall"] - x["wall"] for x, y in pairs),
        stationary_intervals=sum(y["t"] == x["t"] for x, y in pairs),
        no_frame_intervals=sum(y["frames"] == x["frames"] for x, y in pairs),
        waits=len(waits),
        waiting_s=sum(waits),
        open_wait=waiting is not None,
        events=dict(events),
        errors=errors,
        http=dict(statuses),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    try:
        with args.log.open(encoding="utf-8") as f:
            report = summarize(json.loads(line) for line in f if line.strip())
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(
            f"Cannot analyze telemetry ({type(exc).__name__}). Check samples and counters."
        )


if __name__ == "__main__":
    main()
