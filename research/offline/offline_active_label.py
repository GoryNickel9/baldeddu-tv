"""Use the shared consent checks, cache, lock and accounting for selected titles only."""

import os
import sys
import fcntl
import research.offline.offline_rare113 as source
import research.offline.offline_validation113 as client
from research.offline.offline_active_fetch import D
from research.offline.offline_joint_compare import read

if __name__ == "__main__":
    os.umask(0o077)
    pool = read(D / "pool.json")
    assert set(pool) == set(read(D / "selection.json")["picked"]) and len(pool) <= 720
    assert all(
        read_use == "pool" for k, read_use in read(D / "uploads.json")["use"].items() if k in pool
    )
    client.OUT = source.D = D
    sys.argv.append("--rare")
    with (D / "lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        client.review()
