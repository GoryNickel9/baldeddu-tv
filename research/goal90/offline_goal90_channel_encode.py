"""E5 embeddings of channel text in separate tokenizer and inference processes."""

from research.goal90.offline_goal90_host import ROOT, D
import hashlib, json, os, resource, sys, time
import numpy as np


def source():
    rows = json.loads((D / "channel-cues/text.json").read_bytes())
    assert len(rows) == 395
    return ["query: " + v[:160].strip() + " | " for row in rows for v in row]


def prepare():
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(ROOT / "model/tokenizer.json"))
    tok.enable_truncation(max_length=64)
    tok.no_padding()
    rows = source()
    seq = [tok.encode(x) for x in rows]
    ids = [x.ids for x in seq]
    for i, x in enumerate(seq):
        assert ":" in x.tokens[:6] and x.tokens.index(":") + 2 < len(x.tokens)
    payload = dict(
        digest=hashlib.sha256(json.dumps(rows).encode()).hexdigest(),
        ids=ids,
        starts=[x.tokens.index(":") + 1 for x in seq],
    )
    (D / "channel-cues/input.json").write_text(json.dumps(payload))
    print(len(ids), sum(map(len, ids)), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def run():
    data = json.loads((D / "channel-cues/input.json").read_bytes())
    assert data["digest"] == hashlib.sha256(json.dumps(source()).encode()).hexdigest()
    import onnxruntime as rt

    opt = rt.SessionOptions()
    opt.intra_op_num_threads = 1
    opt.inter_op_num_threads = 1
    opt.enable_cpu_mem_arena = False
    opt.enable_mem_pattern = False
    opt.add_session_config_entry("session.disable_prepacking", "1")
    opt.add_session_config_entry("session.intra_op.allow_spinning", "0")
    model = rt.InferenceSession(
        str(ROOT / "model/model_quantized.onnx"), opt, providers=["CPUExecutionProvider"]
    )
    seq = data["ids"]
    order = sorted(range(len(seq)), key=lambda i: len(seq[i]))
    folder = D / "channel-cues/vectors"
    folder.mkdir(exist_ok=True)
    start = time.monotonic()
    for pos in range(0, len(order), 80):
        path = folder / f"{pos}.npz"
        if path.exists():
            with np.load(path) as old:
                assert old["digest"] == data["digest"]
            continue
        mem = {
            line.split(":")[0]: int(line.split()[1])
            for line in open("/proc/meminfo")
            if line.startswith(("MemAvailable:", "SwapFree:"))
        }
        if mem["MemAvailable"] < 3000000 or mem["SwapFree"] < 100000:
            raise SystemExit("headroom")
        block = order[pos : pos + 80]
        arr = []
        for i in range(0, len(block), 8):
            k = block[i : i + 8]
            inp = np.ones((len(k), len(seq[k[-1]])), np.int64)
            mask = np.zeros_like(inp)
            for j, r in enumerate(k):
                inp[j, : len(seq[r])] = seq[r]
                mask[j, : len(seq[r])] = 1
            (h,) = model.run(
                None, dict(input_ids=inp, attention_mask=mask, token_type_ids=np.zeros_like(inp))
            )
            assert np.isfinite(h).all()
            for j, r in enumerate(k):
                a = h[j, : len(seq[r])].sum(0)
                arr.append(a / np.linalg.norm(a))
        np.savez(folder / "partial.npz", digest=data["digest"], index=block, vec=np.vstack(arr))
        (folder / "partial.npz").replace(path)
        print(
            pos + len(block),
            round(time.monotonic() - start, 1),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            flush=True,
        )


if __name__ == "__main__":
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] == "encode":
        run()
    else:
        raise SystemExit("prepare or encode")
