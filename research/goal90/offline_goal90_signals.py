"""Extract only ordinary-video scores and pseudonymous groups for local CV."""

from research.goal90.offline_goal90_host import D

import numpy as np
from research.offline.offline_balanced_sample import parents
from research.offline.offline_joint_compare import ROOT, read
from research.offline.offline_neighbours113 import family

import json
import subprocess


def main():
    d = ROOT / "unseen2000"
    for name in ["unseen2000.sha256", "unseen2000/predictions.sha256"]:
        subprocess.run(["sha256sum", "--quiet", "-c", name], check=True)
    q = np.load(d / "query.npz", allow_pickle=False)
    p = np.load(d / "predictions.npz", allow_pickle=False)
    assert np.array_equal(q["keys"], p["keys"])
    y = read(d / "labels.json")
    m = read(d / "meta.json")
    keys = q["keys"]
    b = q["branches"]
    groups = np.unique([m[k]["channel"] for k in keys], return_inverse=True)[1]
    topics = [m[k]["topics"] for k in keys]
    vocab = sorted(set(sum(topics, [])))
    mapping = (family(q["leaves"])[:, None] == b).astype(float)
    ids = {name: i for i, name in enumerate(b)}
    target = [ids[parents[str(y[k])]] if str(y[k]) not in ("0", "118") else 25 for k in keys]
    np.savez_compressed(
        D / "signals.npz",
        groups=groups,
        topics=np.array([[v in r for v in vocab] for r in topics]),
        category=[int(m[k]["category"]) for k in keys],
        y=target,
        router=q["prob"],
        lex=q["lexical"] @ mapping,
        knn=q["knn"] @ mapping,
        emb=q["emb"],
        veto=p["explicit"],
        names=[v[2:] for v in b],
    )
    pool = read(d / "pool.json")
    (D / "public.json").write_text(json.dumps([pool[k][:2] for k in keys]))


if __name__ == "__main__":
    main()
