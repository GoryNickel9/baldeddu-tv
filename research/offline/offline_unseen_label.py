"""Reuse identical labeling prompt, consent guard, monthly ledger, and retry cache."""

import os
import sys
import fcntl
import subprocess
import research.offline.offline_rare113 as source
import research.offline.offline_validation113 as client
from research.offline.offline_unseen_fetch import D
from research.offline.offline_joint_compare import read

if __name__ == "__main__":
    os.umask(0o077)
    assert len(read(D / "pool.json")) == 2000
    subprocess.run(["sha256sum", "--quiet", "-c", "unseen2000/predictions.sha256"], check=True)
    client.OUT = source.D = D
    sys.argv.append("--rare")
    with (D / "lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        client.review()
