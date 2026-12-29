"""Confirm label ordering and pair construction on literal controls."""

from research.goal90.offline_goal90_host import D
from research.goal90.offline_goal90_fetch_nli import verify, folder
import json, sys, os
import numpy as np

samples = [
    ("Il gatto dorme sul divano.", "Il gatto non dorme sul divano."),
    ("Marco ha comprato una bicicletta.", "Marco non ha comprato una bicicletta."),
    ("La Terra gira intorno al Sole.", "La Terra non gira intorno al Sole."),
    ("The cat is sleeping on the sofa.", "The cat is not sleeping on the sofa."),
    ("Two men are playing football.", "No one is playing football."),
    ("The car is blue.", "The car is not blue."),
]
p = folder / "test-input.json"
if sys.argv[1] == "prepare":
    from tokenizers import Tokenizer

    verify("tokenizer.json", folder / "tokenizer.json")
    tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tok.no_padding()
    pairs = [tok.encode(a, b).ids for a, other in samples for b in (a, other)]
    assert all(x[0] == 0 and x[-1] == 2 and x.count(2) == 3 for x in pairs)
    p.write_text(json.dumps(pairs))
else:
    import onnxruntime as rt

    opt = rt.SessionOptions()
    opt.intra_op_num_threads = 1
    opt.inter_op_num_threads = 1
    opt.enable_cpu_mem_arena = False
    opt.add_session_config_entry("session.disable_prepacking", "1")
    verify("onnx/model_quantized.onnx", folder / "model_quantized.onnx")
    model = rt.InferenceSession(
        str(folder / "model_quantized.onnx"), opt, providers=["CPUExecutionProvider"]
    )
    pairs = json.loads(p.read_bytes())

    def evaluate(batch):
        ids = np.ones((len(batch), max(map(len, batch))), np.int64)
        mask = np.zeros_like(ids)
        for i, v in enumerate(batch):
            ids[i, : len(v)] = v
            mask[i, : len(v)] = 1
        feeds = dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids))
        return model.run(None, {k.name: feeds[k.name] for k in model.get_inputs()})[0]

    single = np.vstack([evaluate([r]) for r in pairs])
    batch = evaluate(pairs)
    truth = np.tile([0, 2], len(samples))
    for k, out in [("single", single), ("batch", batch)]:
        print(
            k,
            out.argmax(1),
            sum(out.argmax(1) == truth),
            sum((out[::2, 0] - out[::2, 2]) > (out[1::2, 0] - out[1::2, 2])),
        )
    np.savez(folder / "sanity.npz", single=single, batch=batch, truth=truth)
