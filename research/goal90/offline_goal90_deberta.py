"""Bounded NLI test. No network, no development labels, separate tokenizer process."""

from research.goal90.offline_goal90_deberta_fetch import D, folder, verify
from research.goal90.offline_goal90_hypotheses import inputs
import os, json, hashlib, time, resource, sys
import numpy as np


def prepare():
    from tokenizers import Tokenizer

    verify("tokenizer.json", folder / "tokenizer.json")
    tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tok.enable_truncation(max_length=80)
    tok.no_padding()
    rows = json.loads((D / "public.json").read_bytes())
    names = np.load(D / "signals.npz")["names"]
    ix, choices = inputs()
    seq = []
    for i, group in zip(ix, choices):
        title, author = rows[i]
        premise = title[:160] + " — " + author[:70]
        for c in group:
            seq.append(tok.encode(premise, "Il video tratta di " + names[c].lower() + ".").ids)
    pairs = [
        ("Il gatto dorme sul divano.", "Il gatto non dorme sul divano."),
        ("Marco ha comprato una bicicletta.", "Marco non ha comprato una bicicletta."),
        ("La Terra gira intorno al Sole.", "La Terra non gira intorno al Sole."),
    ]
    controls = [tok.encode(a, b).ids for a, other in pairs for b in (a, other)]
    assert all(x[0] == 1 and x.count(2) == 2 and x[-1] == 2 for x in controls + seq)
    data = json.dumps(
        dict(indices=ix.tolist(), choices=choices.tolist(), controls=controls, seq=seq)
    )
    path = folder / "input.json"
    if path.exists():
        assert path.read_text() == data
    else:
        path.write_text(data)
    print(len(seq), sum(map(len, seq)), flush=True)


def guard():
    status = {
        r.split(":")[0]: int(r.split()[1])
        for r in open("/proc/meminfo")
        if r.startswith(("MemAvailable:", "SwapFree:"))
    }
    if status["MemAvailable"] < 3000000 or status["SwapFree"] < 280000:
        raise SystemExit("headroom")
    if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 950000:
        raise SystemExit("peak memory")


def evaluate(
    probe,
    *,
    folder=folder,
    verify=verify,
    model_name="model_quantized.onnx",
    outputs=3,
    shape=(600, 3, 3),
):
    import onnxruntime as rt

    guard()
    verify("config.json", folder / "config.json")
    config = json.loads((folder / "config.json").read_bytes())
    if outputs == 3:
        assert config["id2label"] == {"0": "entailment", "1": "neutral", "2": "contradiction"}
    else:
        assert outputs == 1 and len(config["id2label"]) == 1
    assert config["type_vocab_size"] in (0, 1)
    verify("onnx/" + model_name, folder / model_name)
    opt = rt.SessionOptions()
    opt.intra_op_num_threads = opt.inter_op_num_threads = 1
    opt.enable_cpu_mem_arena = False
    opt.enable_mem_pattern = False
    opt.add_session_config_entry("session.disable_prepacking", "1")
    opt.add_session_config_entry("session.intra_op.allow_spinning", "0")
    opt.graph_optimization_level = rt.GraphOptimizationLevel.ORT_ENABLE_BASIC
    model = rt.InferenceSession(str(folder / model_name), opt, providers=["CPUExecutionProvider"])
    fields = [a.name for a in model.get_inputs()]
    raw = (folder / "input.json").read_bytes()
    sig = hashlib.sha256(raw).hexdigest()
    data = json.loads(raw)

    def batch(rows):
        guard()
        ids = np.full((len(rows), max(map(len, rows))), config["pad_token_id"], np.int64)
        mask = np.zeros_like(ids)
        for i, row in enumerate(rows):
            ids[i, : len(row)] = row
            mask[i, : len(row)] = 1
        feeds = dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids))
        out = model.run(None, {k: feeds[k] for k in fields})[0]
        assert out.shape == (len(rows), outputs) and np.isfinite(out).all()
        return out

    z = batch(data["controls"])
    print(
        fields,
        z.argmax(1).tolist() if outputs == 3 else z[:, 0].tolist(),
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        flush=True,
    )
    assert (z[::2, 0] > z[1::2, 0]).all()
    if outputs == 3:
        assert (z[::2, 2] < z[1::2, 2]).all()
    seq = data["seq"]
    order = sorted(range(len(seq)), key=lambda i: len(seq[i]))
    if probe:
        start = time.monotonic()
        for i in np.linspace(0, len(order) - 4, 6, dtype=int):
            batch([seq[k] for k in order[i : i + 4]])
        print(
            "seconds for 24",
            time.monotonic() - start,
            "peak KiB",
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        )
        return
    logits = np.full((len(order), outputs), np.nan, dtype="f")
    start = time.monotonic()
    for pos in range(0, len(order), 100):
        block = order[pos : pos + 100]
        path = folder / f"chunk-{pos}.npz"
        if path.exists():
            with np.load(path) as old:
                assert old["digest"] == sig
                logits[block] = old["logits"]
            continue
        for i in range(0, len(block), 4):
            k = block[i : i + 4]
            logits[k] = batch([seq[r] for r in k])
        np.savez(folder / "partial.npz", digest=sig, logits=logits[block])
        (folder / "partial.npz").replace(path)
        print(
            pos + len(block),
            round(time.monotonic() - start, 1),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            flush=True,
        )
    assert np.isfinite(logits).all()
    np.savez(folder / "result.npz", digest=sig, logits=logits.reshape(shape))


if __name__ == "__main__":
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] in ("probe", "run"):
        evaluate(sys.argv[1] == "probe")
    else:
        raise SystemExit("prepare, probe or run")
