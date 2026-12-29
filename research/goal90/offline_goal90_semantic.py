"""Evaluate the multilingual encoder against the unseen-channel development split."""

from research.goal90.offline_goal90_host import D, PRIVATE

from research.goal90.offline_goal90_encode import texts
import hashlib
import json
import numpy as np
from sklearn.preprocessing import normalize
from sklearn.linear_model import LogisticRegression
from scipy.special import softmax
from threadpoolctl import threadpool_limits


def main():
    data = np.load(PRIVATE / "vectors.npz", allow_pickle=False)
    assert data["sig"] == hashlib.sha256(json.dumps(texts()).encode()).hexdigest()
    targets = np.array([r[2] for r in json.loads((PRIVATE / "train.json").read_bytes())])
    n = len(targets)
    raw = data["x"].astype(float)
    x = normalize(raw - raw[:n].mean(axis=0))
    tr = x[:n]
    te = x[n:-26]
    assert len(te) == 2000
    prototype = softmax(20 * te @ x[-26:].T, axis=1)
    scores = {"prototype": prototype}
    for power in (0, 0.5):
        weights = (np.bincount(targets)[targets] / n * 26) ** (-power)
        model = LogisticRegression(C=20, max_iter=500).fit(tr, targets, sample_weight=weights)
        assert np.array_equal(model.classes_, np.arange(26))
        scores["balanced" if power else "semantic"] = model.predict_proba(te)
    onehot = np.eye(26)[targets]
    for temp in (15, 35):
        scores["near" + str(temp)] = np.vstack(
            [softmax(temp * (b @ tr.T), axis=1) @ onehot for b in np.array_split(te, 16)]
        )
    np.savez_compressed(D / "semantic.npz", **scores, emb=te)
    d = np.load(D / "signals.npz")
    for name, s in scores.items():
        valid = np.flatnonzero(~d["veto"] & (d["category"] != 10) & (s[:, :25].argmax(1) != 17))
        ix = valid[np.argsort(-s[valid, :25].max(1))[:1800]]
        print(name, len(ix), int((s[ix, :25].argmax(1) == d["y"][ix]).sum()))


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
