"""Private E5 inputs without appended channel names. No network access."""

from research.goal90.offline_goal90_host import ROOT, D
from research.offline.offline_e5 import vectors
import os, json, numpy as np, hashlib


def main():
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    mem = {
        r.split(":")[0]: int(r.split()[1])
        for r in open("/proc/meminfo")
        if r.startswith(("MemAvailable:", "SwapFree:"))
    }
    assert mem["MemAvailable"] >= 3200000 and mem["SwapFree"] > 300000
    folder = D / "evidence"
    raw = (folder / "annotations.json").read_bytes()
    answers = json.loads(raw)
    pool = {}
    for path in [D / "training-extra", D / "coverage-bank"]:
        pool.update(json.loads((path / "pool.json").read_bytes()))
    tax = json.loads((ROOT / "approved113.json").read_bytes())["voci"]
    for path in [ROOT / "unseen2000", D / "validation"]:
        assert not set(answers) & set(json.loads((path / "pool.json").read_bytes()))

    def encode(texts):
        v = vectors([[text, ""] for text in texts])
        assert np.isfinite(v).all() and np.allclose(np.linalg.norm(v, axis=1), 1)
        return v

    topics = [a[3].strip() for a in answers.values()]
    assert all(topics)
    texts = topics + [pool[k][0] for k in answers] + [r["nome"] for r in tax]
    n = len(answers)
    x = encode(texts)
    np.savez(
        folder / "pure.npz",
        digest=hashlib.sha256(raw).hexdigest(),
        keys=list(answers),
        targets=x[:n],
        titles=x[n : 2 * n],
        catalog=x[2 * n :],
        codes=[r["id"] for r in tax],
    )
    print(n, len(tax), len(set(topics)))


if __name__ == "__main__":
    main()
