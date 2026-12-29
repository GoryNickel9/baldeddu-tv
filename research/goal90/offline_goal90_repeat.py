"""Audit the repeatability of development references in an independent batch order."""

from research.goal90.offline_goal90_host import ROOT, D
from collections import Counter
import fcntl
import sys
import subprocess
import hashlib
import json
import numpy as np
import research.offline.offline_rare113 as source
import research.offline.offline_validation113 as client
from research.offline.offline_balanced_sample import parents
from research.offline.offline_joint_compare import read

DEV = ROOT / "unseen2000"
REPEAT = D / "repeat"


def report(pool):
    labels = read(DEV / "labels.json")
    second = read(REPEAT / "labels.json")
    assert set(labels) == set(second) == set(pool)

    def coarse(code):
        return str(code) if str(code) in ("117", "118", "0") else parents[str(code)]

    def accepted(code):
        return str(code) not in ("117", "118", "0") and parents[str(code)] != parents["117"]

    keys = list(pool)
    stable = np.array([coarse(labels[k]) == coarse(second[k]) for k in keys])
    same = np.array([labels[k] == second[k] for k in keys])
    both = np.array([accepted(labels[k]) and accepted(second[k]) for k in keys])
    with np.load(D / "cvtopics.npz") as f, np.load(D / "signals.npz") as d:
        score = f["words"]
        out = score.argmax(1)
        valid = np.flatnonzero(~d["veto"] & (d["category"] != 10) & (out != 17))
        ix = valid[np.argsort(-score[valid].max(axis=1), kind="stable")][:1800]
        names = ["c:" + x for x in d["names"]]
        hit = np.array([names[out[i]] == coarse(labels[k]) for i, k in enumerate(keys)])
        alt = np.array([names[out[i]] == coarse(second[k]) for i, k in enumerate(keys)])
    assert len(ix) == 1800 and int(hit[ix].sum()) == 1384
    stats = dict(
        n=len(keys),
        exact=int(same.sum()),
        family=int(stable.sum()),
        both=int(both.sum()),
        family_on_both=int(stable[both].sum()),
        selected=len(ix),
        stable_selected=int(stable[ix].sum()),
        correct_first=int(hit[ix].sum()),
        correct_repeat=int(alt[ix].sum()),
        wrong_both=int((~alt[ix] & ~hit[ix]).sum()),
        only_first=int((hit[ix] & ~alt[ix]).sum()),
        only_repeat=int((~hit[ix] & alt[ix]).sum()),
        changed_reference_errors=int((~hit[ix] & ~stable[ix]).sum()),
        cost=read(REPEAT / "summary.json")["charged"],
        monthly=read(REPEAT / "summary.json")["monthly"],
    )
    assert int(stats["wrong_both"]) + int(stats["only_repeat"]) == 416
    print(stats)
    stats["confusions"] = Counter(
        coarse(labels[k]) + " -> " + coarse(second[k])
        for k in keys
        if coarse(labels[k]) != coarse(second[k])
    ).most_common(10)
    (D / "repeatability.json").write_text(json.dumps(stats, indent=2))


def main():
    subprocess.run(["sha256sum", "--quiet", "-c", "unseen2000.sha256"], check=True)
    pool = read(DEV / "pool.json")
    assert len(pool) == 2000
    REPEAT.mkdir(exist_ok=True)
    order = sorted(
        pool, key=lambda k: hashlib.sha256(("repeatability-20261215/" + k).encode()).digest()
    )
    path = REPEAT / "pool.json"
    if not path.exists():
        path.write_text(json.dumps({k: pool[k] for k in order}))
    assert list(read(path)) == order and read(path) == pool
    if not (REPEAT / "labels.json").exists():
        client.OUT = source.D = REPEAT
        sys.argv.append("--rare")
        client.review()
    if (REPEAT / "labels.json").exists():
        report(pool)


if __name__ == "__main__":
    with (D / "repeat.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main()
