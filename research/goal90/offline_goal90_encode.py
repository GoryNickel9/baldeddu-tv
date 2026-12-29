"""Cache private vectors locally, addressing the loopback encoder only."""

from research.goal90.offline_goal90_host import D, PRIVATE


import json
import hashlib
import http.client
import time

import numpy as np
from research.goal90.offline_goal90_qwen import CATEGORIES


def texts():
    train = json.loads((PRIVATE / "train.json").read_bytes())
    public = json.loads((D / "public.json").read_bytes())
    return [f"{r[0][:160]} | {r[1][:70]}" for r in train + public] + CATEGORIES


def main():
    rows = texts()
    sig = hashlib.sha256(json.dumps(rows).encode()).hexdigest()
    tmp = PRIVATE / ("emb-" + sig[:12])
    tmp.mkdir(exist_ok=True)
    conn = http.client.HTTPConnection("127.0.0.1", 18458, timeout=120)
    t = time.monotonic()
    order = sorted(range(len(rows)), key=lambda i: len(rows[i]))

    def encode(indices):
        req = {
            "input": [rows[j] for j in indices],
            "model": "local",
            "encoding_format": "float",
        }
        conn.request(
            "POST",
            "/v1/embeddings",
            json.dumps(req),
            {"Content-Type": "application/json"},
        )
        res = conn.getresponse()
        a = json.loads(res.read())
        if res.status != 200:
            if len(indices) == 1:
                raise RuntimeError(str(a)[:180])
            mid = len(indices) // 2
            return np.vstack([encode(indices[:mid]), encode(indices[mid:])])
        data = sorted(a["data"], key=lambda x: x["index"])
        v = np.array([r["embedding"] for r in data], dtype=np.float32)
        assert (
            v.shape == (len(indices), 1024)
            and np.isfinite(v).all()
            and (np.linalg.norm(v, axis=1) > 0).all()
        )
        return v

    output = np.empty((len(rows), 1024), dtype=np.float32)
    for i in range(0, len(order), 32):
        idx = order[i : i + 32]
        path = tmp / f"{i}.npy"
        if not path.exists():
            a = encode(idx)
            temp = tmp / "temp.npy"
            np.save(temp, a)
            temp.replace(path)
        output[idx] = np.load(path, allow_pickle=False)
        if i % 1024 == 0:
            print(i, round(time.monotonic() - t, 1), flush=True)
    np.savez_compressed(PRIVATE / "vectors.npz", sig=sig, x=output)
    print("done", len(rows), time.monotonic() - t)


if __name__ == "__main__":
    main()
