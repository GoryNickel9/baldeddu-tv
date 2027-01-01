"""Compare archived stream recovery offline. Run with two directories containing server/."""
import importlib.util
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time
import tracemalloc

CHANNELS = 40
ROUNDS = 100
TRIALS = 9


def load(root):
    spec = importlib.util.spec_from_file_location("tubehaus_server", Path(root) / "server/tubehaus_server.py")
    ts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ts)
    return ts


def run(ts, repeats):
    channels = ["UC%022d" % i for i in range(CHANNELS)]
    videos = [{"videoId": "%011d" % i, "lengthSeconds": 900 + i, "published": 1}
              for i in range(30)]
    videos[1]["liveNow"] = True
    videos[2]["isUpcoming"] = True
    rss = [{"id": v["videoId"], "len": 0 if i < 4 else 60, "short": i == 3, "lenAsked": True}
           for i, v in enumerate(videos[:15])]
    calls = 0

    def streams(path, *args):
        nonlocal calls
        assert path.endswith("/streams"), path
        calls += 1
        return 200, {"videos": videos}

    def unexpected(*args):
        raise AssertionError(args)

    ts.eng_api_now = streams
    ts._inv = unexpected
    ts.yt_feed["items"] = {cid: [dict(e) for e in rss] for cid in channels}
    start = time.perf_counter_ns()
    for _ in range(repeats):
        for cid in channels:
            ts.yt_feed["items"][cid][0]["len"] = 0
            ts.yt_feed_live(cid)
    ms = (time.perf_counter_ns() - start) / repeats / 1e6
    assert calls == CHANNELS * repeats
    rows = list(ts.yt_feed["items"].values())
    assert all([v["len"] for v in row[1:]] == [0, 0, 0] + [60] * 11 for row in rows)
    return ms, sum(row[0]["len"] == 900 for row in rows), calls // repeats


def main():
    with tempfile.TemporaryDirectory() as state:
        os.environ.update(HT_STATE=state, HT_WARP_ROTATE="0", HT_YT_PROXY="")
        versions = [load(p) for p in sys.argv[1:]]
        assert len(versions) == 2
        samples = [[], []]
        for ts in versions:
            run(ts, 10)
        for i in range(TRIALS):
            for j in (i % 2, 1 - i % 2):
                ms, recovered, calls = run(versions[j], ROUNDS)
                samples[j].append(ms)
        for ts, values in zip(versions, samples):
            tracemalloc.start()
            _, recovered, calls = run(ts, 5)
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            print(json.dumps(dict(median_ms=statistics.median(values), samples_ms=values,
                                  recovered=recovered, calls=calls, peak_python_bytes=peak)))


if __name__ == "__main__":
    main()
