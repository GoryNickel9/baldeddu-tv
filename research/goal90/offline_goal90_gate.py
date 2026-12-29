"""Protocol for the sealed ordinary-video trial on the Raspberry only."""

from research.paths import manifest_path
from research.goal90.offline_goal90_host import D, ROOT
from pathlib import Path
import hashlib
import json
import math
import subprocess
import numpy as np

TEST = D / "validation"
MIN_N = 2000


def passes(n, decisions, hits):
    if not (n == MIN_N and 0 <= hits <= decisions <= n):
        raise ValueError("Invalid trial counts")
    return 10 * decisions >= 9 * n and 10 * hits >= 9 * decisions


def validate(data, ids, selected, allowed):
    if len(ids) != MIN_N or set(data) != set(ids) or len(set(ids)) != len(ids):
        raise ValueError("Incomplete trial")
    count = 0
    for i, k in enumerate(ids):
        value = data[k]
        if value is None:
            continue
        if not selected[i] or value not in allowed:
            raise ValueError("Music veto or unknown class")
        count += 1
    if 10 * count < 9 * MIN_N:
        raise ValueError("Coverage below 90%")
    return count


def metadata():
    from research.offline.offline_balanced_sample import parents

    subprocess.run(["sha256sum", "--quiet", "-c", TEST / "inputs.sha256"], check=True)
    subprocess.run(["sha256sum", "--quiet", "-c", TEST / "baseline.sha256"], check=True)
    with np.load(TEST / "predictions.npz", allow_pickle=False) as p:
        ids = list(p["keys"])
        selected = ~p["explicit"]
    assert ids == list(json.loads((TEST / "pool.json").read_bytes()))
    allowed = set(parents.values()) - {parents["117"]}
    assert len(allowed) == 24
    return ids, selected, allowed


def freeze(data, *, method, dependency_files):
    if (TEST / "labels.json").exists() or (TEST / "final.sha256").exists():
        raise ValueError("Trial already frozen or opened")
    if not dependency_files:
        raise ValueError("Source files and weights required")
    evidence = json.loads((D / "audit.json").read_bytes())["methods"][method]
    if not passes(2000, evidence["decisions"], evidence["hits"]):
        raise ValueError("Insufficient independent-channel development performance")
    ids, selected, allowed = metadata()
    n = validate(data, ids, selected, allowed)
    out = TEST / "final.json"
    with out.open("x") as f:
        json.dump({"method": method, "decisions": n, "level": "category", "predictions": data}, f)
    paths = [
        TEST / "inputs.sha256",
        TEST / "baseline.sha256",
        out,
        Path(__file__),
        D / "audit.json",
        *dependency_files,
    ]
    text = "".join(
        hashlib.sha256(p.read_bytes()).hexdigest() + "  " + str(manifest_path(p)) + "\n"
        for p in paths
    )
    with (TEST / "final.sha256").open("x") as f:
        f.write(text)


def evaluate():
    from research.offline.offline_balanced_sample import parents

    subprocess.run(["sha256sum", "--quiet", "-c", TEST / "final.sha256"], check=True)
    ids, selected, allowed = metadata()
    ref = json.loads((TEST / "labels.json").read_bytes())
    meta = json.loads((TEST / "meta.json").read_bytes())
    if set(ref) != set(ids) or any(str(v) not in parents and str(v) != "0" for v in ref.values()):
        raise ValueError("Invalid reference")
    obj = json.loads((TEST / "final.json").read_bytes())
    answers = obj["predictions"]
    count = validate(answers, ids, selected, allowed)
    assert count == obj["decisions"]
    chosen = np.array([answers[k] is not None for k in ids])
    hit = np.array(
        [str(ref[k]) not in {"0", "117", "118"} and parents[str(ref[k])] == answers[k] for k in ids]
    )
    hits = int(hit.sum())
    music = sum(str(ref[k]) == "117" and answers[k] is not None for k in ids)
    channels, ix = np.unique([meta[k]["channel"] for k in ids], return_inverse=True)
    size = len(channels)
    rng = np.random.default_rng(20261215)
    weights = rng.multinomial(size, np.full(size, 1 / size), size=5000)

    def weighted(x):
        return weights @ np.bincount(ix, weights=x, minlength=size)

    selected_count = weighted(chosen)

    def interval(x):
        return np.quantile(x, [0.025, 0.975]).tolist()

    report = {
        "method": obj["method"],
        "n": len(ids),
        "channels": size,
        "decisions": count,
        "hits": hits,
        "required": math.ceil(count * 9 / 10),
        "coverage": count / len(ids),
        "agreement": hits / count,
        "music": music,
        "coverage_ci": interval(selected_count / weighted(np.ones(len(ids)))),
        "agreement_ci": interval(weighted(hit) / selected_count),
        "passes": passes(len(ids), count, hits),
    }
    (TEST / "report.json").write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    evaluate()
