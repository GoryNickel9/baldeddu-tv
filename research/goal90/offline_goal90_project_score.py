"""Evaluate the historical projection using exactly the same scoring protocol."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_hard import fit, refs, score
import json, numpy as np


def main():
    s = np.load(D / "signals.npz")
    p = np.load(D / "cvbias.npz")["inclusive"]
    ref = refs()
    model = np.load(D / "projection.npz")
    outputs = {}
    for name in ["plain", "cross"]:
        prior = model[name + "_p"][:, :25]
        x = model[name]
        assert x.shape == (2000, 128) and np.allclose(np.linalg.norm(x, axis=1), 1)
        outputs[name] = prior
        outputs[name + "_duel"] = fit(s, p, ref, x @ x.T)
        outputs[name + "_blend"] = p**0.85 * prior.clip(min=1e-8) ** 0.30
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    report = {k: score(s, q, music) for k, q in outputs.items()}
    for k, v in report.items():
        print(k, v["1800"])
    np.savez(D / "cvproject.npz", **outputs)
    (D / "cvproject.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
