"""Cross-channel prior correction for historical listwise scores."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
import numpy as np
import json


def normalize(x):
    return x / x.sum(1, keepdims=True).clip(min=1e-12)


def adjust(p, source, target):
    ratio = np.clip(target / source, 0.1, 10)
    return normalize(p * ratio)


def em(p, prior):
    z = prior.copy()
    for _ in range(80):
        new = (adjust(p, prior, z).sum(0) + 50 * prior) / (len(p) + 50)
        if np.max(abs(new - z)) < 1e-7:
            return new
        z = new
    return z


def models():
    hist = np.load(D / "historical-choices.npz")
    s = np.load(D / "signals.npz")
    y = s["y"]
    prior = np.load(D / "cvbias.npz")["inclusive"]
    aux = np.load(D / "cvlist.npz")["ordinary"]
    p = normalize(np.column_stack([aux, np.maximum(0, 1 - aux.sum(1))]))
    source = np.bincount(hist["y"]) / len(hist["y"])
    corrected = np.zeros_like(p)
    inferred = np.zeros_like(p)
    assigned = np.zeros(len(y))
    for tr, te in folds(s["groups"]):
        assert not set(s["groups"][tr]) & set(s["groups"][te])
        target = (np.bincount(y[tr], minlength=26) + 50 * source) / (len(tr) + 50)
        corrected[te] = adjust(p[te], source, target)
        inferred[te] = adjust(p[te], source, em(p[tr], source))
        assigned[te] += 1
    assert (assigned == 1).all()
    out = {}
    for name, value in [("estimated", inferred), ("supervised", corrected)]:
        assert np.allclose(value.sum(1), 1)
        out[name] = value[:, :25]
        out[name + "_blend"] = prior**0.8 * value[:, :25] ** 0.4
        # Apply the prior shift only to the historical component.
        keep = np.maximum(prior.max(1, keepdims=True), 0.01)
        out[name + "_selective"] = prior * (
            value[:, :25].clip(min=0.001) ** (0.5 * np.clip(1 - keep, 0, 1))
        )
    return out


def main():
    s = np.load(D / "signals.npz")
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    out = models()
    report = {}
    for k, p in out.items():
        pred = p.argmax(1)
        ok = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (pred != 17))
        rank = ok[np.argsort(-p[ok].max(1), kind="stable")]
        metric = {}
        for n in (1000, 1400, 1600, 1800):
            ix = rank[:n]
            hits = int((s["y"][ix] == pred[ix]).sum())
            metric[str(n)] = dict(
                n=len(ix), hits=hits, music=int(music[ix].sum()), agreement=hits / len(ix)
            )
        report[k] = metric
        print(k, metric["1800"])
    np.savez(D / "cvtransfer.npz", **out)
    (D / "cvtransfer.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
