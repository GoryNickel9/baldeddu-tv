"""Offline release comparison. Run with Python 3, Node 22+ or Deno 2, and two source roots."""
import argparse
import importlib.util
import inspect
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import tempfile
import time

parser = argparse.ArgumentParser()
parser.add_argument("base", type=Path)
parser.add_argument("candidate", type=Path)
parser.add_argument("--js", default="node")
args = parser.parse_args()


def shorts(root):
    spec = importlib.util.spec_from_file_location("tubehaus_server", root / "server/tubehaus_server.py")
    ts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ts)
    rank = ts.shorts_rank
    supports_history = "before" in inspect.signature(rank).parameters
    durations, unique, repeated = [], [], []
    rng = random.Random(146)
    for trial in range(21):
        data = {"seen": {}, "kw": {"ignored": -5}, "ch": {}}
        history = []
        previous = set()
        elapsed = 0
        for batch in range(20):
            rows = [{"id": f"{batch:03}{i:08}", "title": "#topic" + str(i % 12 if i > 24 else 0),
                     "src": "sub", "authorId": f"ch{i % 40}", "views": 100} for i in range(100)]
            rows[0]["title"] = "#ignored"
            for i in range(20):
                data["ch"][f"ch{i}"] = 5 - i / 5
            start = time.perf_counter_ns()
            out = rank(data, rows, 10, skip=[rows[1]["id"]], blocked=["ch2"], rnd=rng, now=1700000000,
                       **({"before": history[-5:]} if supports_history else {}))
            elapsed += time.perf_counter_ns() - start
            assert len(out) == 10 and all(v["authorId"] != "ch2" and v["id"] != rows[1]["id"]
                                           and v["title"] != "#ignored" for v in out)
            unique.append(len({v["title"] for v in out}))
            if previous:
                repeated.append(sum(v["authorId"] in previous for v in out))
            previous = {v["authorId"] for v in out[-5:]}
            history = [(v["authorId"], [v["title"][1:]]) for v in out]
        durations.append(elapsed / 20e6)
    return dict(ms=statistics.median(durations), topics=statistics.mean(unique),
                repeated=statistics.mean(repeated))


def streaming(root):
    # Reuse the regression fixture's byte-for-byte assertions and the actual vendored parser.
    fixture = (args.candidate / "tests/test_sabr_resume.mjs").read_text().split("// what YouTube does:")[0]
    code = (root / "server/sabr/sabr.mjs").read_text()
    vendor = "vendor-sabr.mjs" if "resumable(stream," in code else "vendor.mjs"
    fixture = fixture.replace('import { SabrStream, VideoPlaybackAbrRequest } from "../server/sabr/vendor-sabr.mjs";',
                              f'import {{ SabrStream }} from "{(root / "server/sabr" / vendor).resolve().as_uri()}";\n'
                              f'import {{ VideoPlaybackAbrRequest }} from "{(args.candidate / "server/sabr/vendor-sabr.mjs").resolve().as_uri()}";')
    if "resumable(stream," in code:
        fixture = fixture.replace("../server/sabr/resume.mjs", (root / "server/sabr/resume.mjs").resolve().as_uri())
    else:
        fixture = fixture.replace('import { resumable } from "../server/sabr/resume.mjs";', 'const resumable = () => {};')
    # The candidate still loads the original bundle through BotGuard.
    fixture = f'import "{(root / "server/sabr/vendor.mjs").resolve().as_uri()}";\n' + fixture
    fixture = fixture.replace("const b = Uint8Array.from(a.b);", "const b = Uint8Array.from(a.b); wire += b.length;")
    gap = code.split("const gap = 1000 - (Date.now() - L.last);")[1].split("L.last = Date.now();")[0]
    reset = next((line.split("//")[0] for line in code.splitlines() if "p?.segmentNumber > 0) L.last = 0" in line), "")
    live = "const L={last:0}; async function pull(p) {const gap=1000-(Date.now()-L.last);" + gap + "L.last=Date.now();" + reset + "}"
    bench = """
import process from "node:process";
let wire = 0;
const samples = [];
for (let i=0; i<6; i++) {
  wire = 0;
  const start = performance.now(), cpu = process.cpuUsage();
  const result = await play((n,p) => n===1 ? {b:cutAt2,cut:true} :
    {b:[...I,...(p ? [...head(2,p.offsetFromStartOfSegment),...media(piece(2).slice(p.offsetFromStartOfSegment)),...end] : whole(2)),...whole(3)]});
  const used=process.cpuUsage(cpu);
  if(i) samples.push({wire, ms:performance.now()-start, cpuMs:(used.user+used.system)/1000, rss:process.memoryUsage().rss, partial:result.said.length});
}
const times=[];
for(let i=0;i<3;i++){
  L.last=0;const start=performance.now();
  for(let n=1;n<=3;n++) await pull({segmentNumber:n});
  times.push(performance.now()-start);
}
L.last=Date.now();
const t=performance.now();await pull(null);
console.log(JSON.stringify({samples, threeReadyMs:times, noProgressMs:performance.now()-t}));
process.exit(0);
"""
    cmd = [args.js, "--input-type=module"] if args.js == "node" else [args.js, "run", "--allow-read", "--allow-env", "-"]
    result = json.loads(subprocess.check_output(cmd, input=(fixture + live + bench).encode(), timeout=90))
    samples = result.pop("samples")
    return {**result, **{k: statistics.median(x[k] for x in samples) for k in samples[0]}}


with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(HT_STATE=tmp, HT_WARP_ROTATE="0", HT_YT_PROXY="")
    for root in [args.base, args.candidate]:
        print(root, shorts(root), flush=True)
        print(root, streaming(root), flush=True)
