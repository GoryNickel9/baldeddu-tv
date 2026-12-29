"""Neutral prompts estimate hypothesis bias without any video metadata or outcomes."""

from research.goal90.offline_goal90_hypotheses import ROOT, D, folder, verify, OUT, SHAPE, run
import os, json, hashlib, sys
import numpy as np

CAL = D / "neutral"
prompts = [
    "Un video.",
    "Guarda il nuovo episodio.",
    "Ecco di cosa parliamo oggi.",
    "Approfondimento della settimana sul nostro canale.",
]


def prepare():
    from tokenizers import Tokenizer

    verify("tokenizer.json", folder / "tokenizer.json")
    tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tok.no_padding()
    info = json.loads((OUT / "pairs.json").read_bytes())
    # Only the second sentence, after the paired separator, is retained.
    tails = []
    for pair in info["pairs"]:
        split = pair.index(2)
        assert pair[split + 1] == 2 and pair[-1] == 2
        tails.append(tuple(pair[split + 1 :]))
    unique = sorted(set(tails))
    ids = {v: j for j, v in enumerate(unique)}
    pairs = [tok.encode(a).ids + list(b) for b in unique for a in prompts]
    assert all(len(x) <= 80 for x in pairs)
    data = json.dumps(dict(pairs=pairs, candidates=[ids[t] for t in tails], n=len(unique)))
    CAL.mkdir(exist_ok=True)
    file = CAL / "pairs.json"
    if file.exists():
        assert file.read_text() == data
    else:
        file.write_text(data)
    print(len(unique), len(pairs))


def calibrate(v):
    raw = (CAL / "pairs.json").read_bytes()
    info = json.loads(raw)
    with np.load(CAL / "predictions.npz") as data:
        assert data["digest"] == hashlib.sha256(raw).hexdigest()
        z = data["logits"]
        assert np.array_equal(data["choices"], info["candidates"])
    neutral = (z[:, :, 0] - np.logaddexp(z[:, :, 1], z[:, :, 2])).mean(1)
    bias = neutral[info["candidates"]].reshape(SHAPE)
    lengths = np.array(
        [
            len(row) - row.index(2) - 3
            for row in json.loads((OUT / "pairs.json").read_bytes())["pairs"]
        ]
    ).reshape(SHAPE)

    def corr(x):
        a, b = lengths[:, :, 2], x[:, :, 2]
        return float(
            np.corrcoef(
                (a - a.mean(1, keepdims=True)).ravel(), (b - b.mean(1, keepdims=True)).ravel()
            )[0, 1]
        )

    return v - bias, [corr(v), corr(v - bias)]


if __name__ == "__main__":
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] == "encode":
        run(CAL, (json.loads((CAL / "pairs.json").read_bytes())["n"], len(prompts)))
    else:
        raise SystemExit("prepare or encode")
