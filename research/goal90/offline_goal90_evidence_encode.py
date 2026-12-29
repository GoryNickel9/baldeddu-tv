"""Only cached, schema-checked training annotations are encoded. No external calls."""

from research.goal90.offline_goal90_host import ROOT, D
from research.offline.offline_e5 import vectors
import json, numpy as np, os, hashlib


def main():
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    mem = {
        r.split(":")[0]: int(r.split()[1])
        for r in open("/proc/meminfo")
        if r.startswith(("MemAvailable:", "SwapFree:"))
    }
    assert mem["MemAvailable"] > 3200000 and mem["SwapFree"] > 300000
    raw = (D / "evidence/annotations.json").read_bytes()
    answers = json.loads(raw)
    rows = {}
    for folder in ("training-extra", "coverage-bank"):
        rows.update(json.loads((D / folder / "pool.json").read_bytes()))
    assert not set(answers) & set(json.loads((D / "validation/pool.json").read_bytes()))
    assert not set(answers) & set(json.loads((ROOT / "unseen2000/pool.json").read_bytes()))
    batch = []
    for k, (_, _, phrase, topic) in answers.items():
        assert phrase.casefold() in rows[k][0].casefold()
        for x in (phrase, topic):
            batch.append([x.strip() or rows[k][0], rows[k][1]])
    x = vectors(batch)
    assert np.isfinite(x).all() and np.allclose(np.linalg.norm(x, axis=1), 1)
    np.savez(
        D / "evidence/vectors.npz",
        digest=hashlib.sha256(raw).hexdigest(),
        keys=list(answers),
        emb=x.reshape(len(answers), 2, -1),
    )


if __name__ == "__main__":
    main()
