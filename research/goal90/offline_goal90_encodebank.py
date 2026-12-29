"""Private Raspberry run, just regular training videos, retaining the existing E5 representation."""

from research.goal90.offline_goal90_host import ROOT, D
import json
import numpy as np
from research.offline.offline_e5 import vectors
import subprocess
import os

import sys

F = D / ("coverage-bank" if "--coverage" in sys.argv else "training-extra")
if __name__ == "__main__":
    subprocess.run(["sha256sum", "--quiet", "-c", F / "training.sha256"], check=True)
    mem = int(
        next(line.split()[1] for line in open("/proc/meminfo") if line.startswith("MemAvailable:"))
    )
    if mem < 3000000:
        raise SystemExit("Waiting for headroom")
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    pool = json.loads((F / "pool.json").read_bytes())
    X = vectors(list(pool.values()))
    assert X.shape == (len(pool), 384) and np.allclose(np.linalg.norm(X, axis=1), 1)
    np.savez(F / "train.tmp.npz", keys=list(pool), emb=X)
    (F / "train.tmp.npz").replace(F / "train.npz")
