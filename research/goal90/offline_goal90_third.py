"""Blinded reproducibility audit. The original development reference stays unchanged."""

from research.goal90.offline_goal90_host import ROOT, D
import hashlib, json, fcntl, sys, subprocess
import research.offline.offline_rare113 as source
import research.offline.offline_validation113 as client

DEV = ROOT / "unseen2000"
F = D / "third"


def read(p):
    return json.loads(p.read_bytes())


def main():
    for path in (
        "unseen2000.sha256",
        "goal90/repeat.sha256",
        "goal90/validation/inputs.sha256",
        "goal90/validation/baseline.sha256",
    ):
        subprocess.run(["sha256sum", "--quiet", "-c", path], check=True)
    pool = read(DEV / "pool.json")
    assert pool == read(D / "repeat/pool.json") and len(pool) == 2000
    assert not set(pool) & set(read(D / "validation/pool.json"))
    assert not (D / "validation/labels.json").exists()
    assert read(D / "analysis.json")["best"] == "cvbias/inclusive"
    order = sorted(
        pool, key=lambda k: hashlib.sha256(("audit-third-20261215/" + k).encode()).digest()
    )
    path = F / "pool.json"
    if not path.exists():
        path.write_text(json.dumps({k: pool[k] for k in order}))
    assert list(read(path)) == order and read(path) == pool
    if not (F / "labels.json").exists():
        client.OUT = source.D = F
        sys.argv.append("--rare")
        client.review()
    if (F / "labels.json").exists():
        assert set(read(F / "labels.json")) == set(pool)
        print(
            "verified",
            len(pool),
            read(F / "summary.json")["charged"],
            read(F / "summary.json")["monthly"],
        )


if __name__ == "__main__":
    F.mkdir(exist_ok=True)
    with (F / "lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main()
