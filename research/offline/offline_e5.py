"""Private CPU-only E5 encoder. No network or production writes."""

from pathlib import Path
import hashlib
import json
import os
import sqlite3
import time

import numpy as np

from research.paths import ROOT

CORPUS = ROOT / "corpus"


def dataset():
    from scripts.topics_linear import samples

    c = json.loads((CORPUS / "catalog.json").read_bytes())
    e = json.loads((CORPUS / "topics.examples.json").read_bytes())
    assert c["owner"] == e["owner"]
    return {k: samples(CORPUS, c, e, k) for k in ("short", "long")}


def text(row):
    return "query: " + row[0][:160].strip() + " | " + row[1][:70].strip()


def vectors(rows):
    import resource

    db = sqlite3.connect(ROOT / "e5.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS v(k BLOB PRIMARY KEY, vec BLOB) WITHOUT ROWID")
    data = dict(db.execute("SELECT k,vec FROM v"))
    keys = [hashlib.sha256(text(r).encode()).digest() for r in rows]
    todo = {k: text(r) for k, r in zip(keys, rows) if k not in data}
    if todo:
        import onnxruntime as rt
        from tokenizers import Tokenizer

        opt = rt.SessionOptions()
        opt.intra_op_num_threads = 2
        opt.inter_op_num_threads = 1
        opt.enable_cpu_mem_arena = False
        opt.add_session_config_entry("session.intra_op.allow_spinning", "0")
        tok = Tokenizer.from_file(str(ROOT / "model/tokenizer.json"))
        tok.enable_truncation(max_length=64)
        tok.no_padding()
        model = rt.InferenceSession(
            str(ROOT / "model/model_quantized.onnx"), opt, providers=["CPUExecutionProvider"]
        )
        start = time.perf_counter()
        seq = sorted(
            ((tok.encode(value).ids, k) for k, value in todo.items()), key=lambda x: len(x[0])
        )
        for pos in range(0, len(seq), 16):
            batch = seq[pos : pos + 16]
            ids = np.ones((len(batch), len(batch[-1][0])), dtype=np.int64)
            mask = np.zeros_like(ids)
            for i, (tokens, _) in enumerate(batch):
                ids[i, : len(tokens)] = tokens
                mask[i, : len(tokens)] = 1
            (hidden,) = model.run(
                None, dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids))
            )
            pooled = (hidden * mask[:, :, None].astype(np.float32)).sum(1)
            pooled /= np.linalg.norm(pooled, axis=1, keepdims=True)
            assert np.isfinite(pooled).all()
            for (_, key), v in zip(batch, pooled):
                data[key] = v.tobytes()
                db.execute("INSERT OR IGNORE INTO v VALUES (?,?)", (key, data[key]))
            if pos % 256 == 0:
                db.commit()
                print(
                    pos + len(batch),
                    len(seq),
                    round(time.perf_counter() - start, 2),
                    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    flush=True,
                )
        db.commit()
        print(
            "encoded",
            len(seq),
            round(time.perf_counter() - start, 2),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            flush=True,
        )
    db.close()
    return np.stack([np.frombuffer(data[k], dtype=np.float32) for k in keys])


if __name__ == "__main__":
    os.umask(0o077)
    for k, rows in dataset().items():
        print(k, len(rows), flush=True)
        vectors(rows)
