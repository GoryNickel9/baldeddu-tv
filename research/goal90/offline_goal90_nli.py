"""Private CPU inference on title–category pairs, with no development references."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_fetch_nli import folder, verify
from research.goal90.offline_goal90_qwen import CATEGORIES
import os, json, sys, resource, hashlib, time
import numpy as np


def prepare():
    from tokenizers import Tokenizer

    verify("tokenizer.json", folder / "tokenizer.json")
    tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tok.enable_truncation(max_length=80)
    tok.no_padding()
    rows = json.loads((D / "public.json").read_bytes())
    s = np.load(D / "signals.npz")
    sem = np.load(D / "semantic.npz")
    scores = 0.45 * s["router"] + 0.35 * sem["semantic"][:, :25] + 0.20 * sem["balanced"][:, :25]
    assert list(s["names"]) == [x.split("|")[0] for x in CATEGORIES[:-1]]
    late = np.load(D / "late-sim.npz")["top"][:, :25, 4]
    choices = []
    for p, q in zip(scores, late, strict=True):
        top = list(np.argsort(-p, kind="stable")[:5])
        top.append(next(j for j in np.argsort(-q, kind="stable") if j not in top))
        choices.append(top)
    choices = np.array(choices)
    assert choices.shape == (2000, 6)
    pairs = []
    for (title, channel), group in zip(rows, choices, strict=True):
        for j in group:
            name, desc = CATEGORIES[j].split("|")
            hyp = "Il video tratta di " + name.lower() + "."
            pairs.append(tok.encode(title[:160], hyp).ids)
    p = folder / "pairs.json"
    p.write_text(json.dumps(dict(candidates=choices.tolist(), pairs=pairs)))
    print(len(pairs), sum(map(len, pairs)), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def run(output=folder, shape=(2000, 6)):
    import onnxruntime as rt

    verify("onnx/model_quantized.onnx", folder / "model_quantized.onnx")
    verify("config.json", folder / "config.json")
    assert json.loads((folder / "config.json").read_bytes())["id2label"] == {
        "0": "entailment",
        "1": "neutral",
        "2": "contradiction",
    }
    opt = rt.SessionOptions()
    opt.intra_op_num_threads = 1
    opt.inter_op_num_threads = 1
    opt.enable_cpu_mem_arena = False
    opt.enable_mem_pattern = False
    opt.add_session_config_entry("session.disable_prepacking", "1")
    opt.add_session_config_entry("session.intra_op.allow_spinning", "0")
    model = rt.InferenceSession(
        str(folder / "model_quantized.onnx"), opt, providers=["CPUExecutionProvider"]
    )
    inputs = [x.name for x in model.get_inputs()]
    raw = (output / "pairs.json").read_bytes()
    sig = hashlib.sha256(raw).hexdigest()
    data = json.loads(raw)
    seq = data["pairs"]
    order = sorted(range(len(seq)), key=lambda i: len(seq[i]))
    logits = np.full((len(order), 3), np.nan, np.float32)
    start = time.monotonic()
    for pos in range(0, len(order), 400):
        path = output / f"chunk-{pos}.npz"
        block = order[pos : pos + 400]
        if path.exists():
            with np.load(path) as old:
                assert old["digest"] == sig
                logits[block] = old["logits"]
            continue
        mem = {
            line.split(":")[0]: int(line.split()[1])
            for line in open("/proc/meminfo")
            if line.startswith(("MemAvailable:", "SwapFree:"))
        }
        if mem["MemAvailable"] < 3000000 or mem["SwapFree"] < 90000:
            raise SystemExit("headroom")
        for i in range(0, len(block), 8):
            k = block[i : i + 8]
            inp = np.ones((len(k), len(seq[k[-1]])), np.int64)
            mask = np.zeros_like(inp)
            for j, r in enumerate(k):
                inp[j, : len(seq[r])] = seq[r]
                mask[j, : len(seq[r])] = 1
            feeds = dict(input_ids=inp, attention_mask=mask, token_type_ids=np.zeros_like(inp))
            logits[k] = model.run(None, {k: feeds[k] for k in inputs})[0]
        np.savez(output / "partial.npz", digest=sig, logits=logits[block])
        (output / "partial.npz").replace(path)
        print(
            pos + len(block),
            round(time.monotonic() - start, 1),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            flush=True,
        )
    assert np.isfinite(logits).all()
    np.savez(
        output / "predictions.npz",
        digest=sig,
        logits=logits.reshape(*shape, 3),
        choices=data["candidates"],
    )


if __name__ == "__main__":
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] == "run":
        run()
    else:
        raise SystemExit("prepare or run")
