"""Generate the frozen baseline inputs without loading any holdout reference."""

from research.paths import GOAL_CODE, manifest_path
from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_reserve import TEST, check, digest
import research.offline.offline_unseen_fit as baseline
import research.offline.offline_blind_fit as fit
import research.offline.offline_blind_predict as predict
from research.goal90.offline_goal90_reserve import extra
import json
import subprocess
import numpy as np
import fcntl


def main():
    assert not (TEST / "labels.json").exists()
    seal = TEST / "baseline.sha256"
    subprocess.run(["sha256sum", "--quiet", "-c", TEST / "inputs.sha256"], check=True)
    if seal.exists():
        subprocess.run(["sha256sum", "--quiet", "-c", seal], check=True)
        return
    check()
    baseline.D = fit.D = predict.D = TEST
    baseline.exclusions = extra()
    fit.features = baseline.checked_features
    if not (TEST / "query.npz").exists():
        fit.main()
    predict.main()
    keys = list(json.loads((TEST / "pool.json").read_bytes()))
    with (
        np.load(TEST / "query.npz", allow_pickle=False) as q,
        np.load(TEST / "predictions.npz", allow_pickle=False) as p,
    ):
        assert keys == list(q["keys"]) == list(p["keys"])
        assert len(keys) == len(set(keys)) == 2000 and all(
            np.isfinite(q[k]).all() for k in ["emb", "lexical", "prob", "knn"]
        )
    paths = [
        TEST / name
        for name in ("inputs.sha256", "query.npz", "predictions.npz", "channel_topics.json")
    ] + [GOAL_CODE / "offline_goal90_prepare.py"]
    seal.write_text("".join(f"{digest(p)}  {manifest_path(p)}\n" for p in paths))
    print("sealed baseline inputs", flush=True)


if __name__ == "__main__":
    with (D / "validation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main()
