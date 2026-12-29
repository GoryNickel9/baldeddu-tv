"""Label only the audited disjoint public training sample."""

from research.goal90.offline_goal90_host import D
import fcntl
import sys
from research.goal90.offline_goal90_bank import F, validate
import research.offline.offline_rare113 as source
import research.offline.offline_validation113 as client

if __name__ == "__main__":
    with (F / "lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        validate()
        client.OUT = source.D = F
        sys.argv.append("--rare")
        client.review()
