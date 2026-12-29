"""Multilingual relevance ranking, title-to-topic and topic-to-title."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_marco_fetch import files, folder, verify
from research.goal90.offline_goal90_deberta import evaluate
from research.goal90.offline_goal90_hypotheses import inputs
from functools import partial
import os, json, sys
import numpy as np


def prepare():
    from tokenizers import Tokenizer

    verify("tokenizer.json", folder / "tokenizer.json", files)
    tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tok.enable_truncation(max_length=80)
    tok.no_padding()
    rows = json.loads((D / "public.json").read_bytes())
    names = np.load(D / "signals.npz")["names"]
    catalog = {r["id"]: r for r in json.loads((ROOT / "approved113.json").read_bytes())["voci"]}
    q = np.load(ROOT / "unseen2000/query.npz")
    leaves = q["leaves"].astype(int)
    parent = np.array([catalog[c]["categoria"] for c in leaves])
    special = q["special"]
    ix, choices = inputs()
    seq = []
    for i, group in zip(ix, choices):
        title, author = rows[i]
        text = title[:160] + " — " + author[:70]
        for c in group:
            ids = np.flatnonzero(parent == names[c])
            assert len(ids)
            row = catalog[leaves[ids[special[i, ids].argmax()]]]
            topic = str(names[c])
            detail = topic + ". " + row["nome"]
            for a, b in [(topic, text), (detail, text), (text, detail)]:
                seq.append(tok.encode(a, b).ids)
    questions = ["Come si prepara una pizza?", "Dove si trova Roma?", "Quando è nato Dante?"]
    answers = [
        "Per preparare la pizza si impastano farina, acqua e lievito.",
        "Roma si trova in Italia, nel Lazio.",
        "Dante Alighieri nacque nel 1265.",
    ]
    controls = [
        tok.encode(a, b).ids
        for i, a in enumerate(questions)
        for b in (answers[i], answers[(i + 1) % 3])
    ]
    assert all(x[0] == 0 and x.count(2) == 3 and x[-1] == 2 for x in controls + seq)
    data = json.dumps(
        dict(indices=ix.tolist(), choices=choices.tolist(), controls=controls, seq=seq)
    )
    path = folder / "input.json"
    if path.exists():
        assert path.read_text() == data
    else:
        path.write_text(data)
    print(len(seq), sum(map(len, seq)), flush=True)


if __name__ == "__main__":
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] in ("probe", "run"):
        evaluate(
            sys.argv[1] == "probe",
            folder=folder,
            verify=partial(verify, files=files),
            model_name="model_qint8_arm64.onnx",
            outputs=1,
            shape=(600, 3, 3),
        )
    else:
        raise SystemExit("prepare, probe or run")
