"""Cross-encoder ablation on a fixed low-confidence subset, without reference labels."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_fetch_nli import verify, folder
from research.goal90.offline_goal90_nli import run
from research.goal90.offline_goal90_stable_ranks import selection
import numpy as np
import json, os, sys, hashlib

OUT = D / "hypotheses"
SHAPE = (600, 3, 3)


def inputs():
    s = np.load(D / "signals.npz")
    p = np.load(D / "cvcoverage.npz")["previous"]
    pred, keep = selection(s, p)
    rank = np.flatnonzero(keep)
    ix = rank[np.argsort(-p[rank].max(1), kind="stable")[-SHAPE[0] :]]
    choices = np.argsort(-p[ix], axis=1, kind="stable")[:, :3]
    assert np.array_equal(choices[:, 0], pred[ix])
    return ix, choices


def prepare():
    from tokenizers import Tokenizer

    verify("tokenizer.json", folder / "tokenizer.json")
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
    pairs = []
    for i, group in zip(ix, choices, strict=True):
        title, author = rows[i]
        premise = title[:160] + " — " + author[:70]
        for c in group:
            ids = np.flatnonzero(parent == names[c])
            assert len(ids)
            row = catalog[leaves[ids[special[i, ids].argmax()]]]
            generic = "Il video tratta di " + names[c].lower() + "."
            detail = "Il tema del video è " + row["nome"].lower() + "."
            if row["azione"] == "Chiarisci":
                detail += " " + row["criterio"].split(". ")[0]
            for a, b in [(title[:160], generic), (premise, generic), (premise, detail)]:
                pairs.append(tok.encode(a, b).ids)
    assert len(pairs) == np.prod(SHAPE)
    OUT.mkdir(exist_ok=True)
    file = OUT / "pairs.json"
    data = json.dumps(dict(indices=ix.tolist(), candidates=choices.tolist(), pairs=pairs))
    if file.exists():
        assert file.read_text() == data
    else:
        file.write_text(data)
    print(len(pairs), hashlib.sha256(file.read_bytes()).hexdigest())


if __name__ == "__main__":
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] == "encode":
        run(OUT, SHAPE)
    else:
        raise SystemExit("prepare or encode")
