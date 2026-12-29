"""On-device CPU benchmark and quantized E5 comparison. No network."""

import os
import time
import resource
import sys
import hashlib
import numpy as np
from research.offline.offline_joint_compare import ROOT, read, save, datasets, LAB
from research.offline.offline_neighbours113 import train_data
from research.offline.offline_e5 import text
from research.offline.offline_active_fetch import D

OUT = ROOT / "partial113"


def corpus():
    blocks = datasets()
    rows, train = train_data(blocks)
    blocks.pop("train")
    keys = sum(blocks.values(), [])
    up = read(D / "uploads.json")
    ext = read(OUT / "uploads.json")
    rows.update(up["rows"])
    rows.update(ext["rows"])
    labels = read(D / "labels.json")
    with np.load(LAB / "four113.npz", allow_pickle=False) as data:
        leaves = data["leaves"]
    for k, t in read(D / "selection.json")["picked"].items():
        if t == "active" and str(labels[k]) in leaves:
            train[k] = str(labels[k])
    assert len(train) == 9603
    profile = [k for u in (up, ext) for k, v in u["use"].items() if v == "profile"]
    order = list(train) + keys + profile
    assert len(order) == len(set(order))
    return order, [text(rows[k]) for k in order], list(train.values()), keys, profile


def encode(name, values, bench):
    import onnxruntime as rt
    from tokenizers import Tokenizer

    folder = ROOT / "model" if name == "small" else OUT / "base"
    model = folder / "model_quantized.onnx"
    t = time.perf_counter()
    opts = rt.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tok.enable_truncation(max_length=64)
    tok.no_padding()
    session = rt.InferenceSession(str(model), opts, providers=["CPUExecutionProvider"])
    loading = time.perf_counter() - t

    def batch(seq):
        ids = np.ones((len(seq), max(map(len, seq))), dtype=np.int64)
        mask = np.zeros_like(ids)
        for i, v in enumerate(seq):
            ids[i, : len(v)] = v
            mask[i, : len(v)] = 1
        feed = dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids))
        hidden = session.run(None, {i.name: feed[i.name] for i in session.get_inputs()})[0]
        pooled = (hidden * mask[:, :, None].astype(np.float32)).sum(1)
        return pooled / np.linalg.norm(pooled, axis=1, keepdims=True)

    batch([tok.encode(values[0]).ids])
    start = time.perf_counter()
    seq = sorted([(i, tok.encode(x).ids) for i, x in enumerate(values)], key=lambda x: len(x[1]))
    out = np.empty((len(values), 384 if name == "small" else 768), dtype=np.float32)
    for pos in range(0, len(seq), 16):
        group = seq[pos : pos + 16]
        out[[i for i, _ in group]] = batch([v for _, v in group])
        if not bench and pos % 1024 == 0:
            print(pos, len(seq), round(time.perf_counter() - start, 1), flush=True)
    elapsed = time.perf_counter() - start
    assert np.isfinite(out).all() and np.allclose(np.linalg.norm(out, axis=1), 1)
    info = dict(
        model=name,
        n=len(values),
        size=model.stat().st_size,
        seconds=elapsed,
        load=loading,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    return out, info


if __name__ == "__main__":
    os.umask(0o077)
    order, values, y, keys, profile = corpus()
    name = sys.argv[1]
    bench = len(sys.argv) > 2
    if bench:
        values = values[len(y) : len(y) + 256]
    out, info = encode(name, values, bench)
    if not bench:
        np.save(OUT / "base.npy", out, allow_pickle=False)
        info["hash"] = hashlib.sha256(" ".join(order).encode()).hexdigest()
    save(OUT / (name + ("-bench" if bench else "-full") + ".json"), info)
    print(info, flush=True)
