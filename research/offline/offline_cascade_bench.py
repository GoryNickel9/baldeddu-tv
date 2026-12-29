"""Paired CPU timing for the general-category model. Only ordinary verification videos."""

from research.offline.offline_partial_encode import encode, corpus
from research.offline.offline_joint_compare import ROOT, save
from sklearn.preprocessing import normalize
from scipy.special import softmax
import os
import sys
import time
import numpy as np

D = ROOT / "cascade113"
if __name__ == "__main__":
    os.umask(0o077)
    _, values, y, keys, _ = corpus()
    which = sys.argv[1]
    with np.load(D / "dispatch.npz", allow_pickle=False) as data:
        mask = data[which]
        assert not np.any(data["band"] & ~data["full"])
    texts = [v for v, use in zip(values[len(y) : len(y) + len(keys)], mask, strict=True) if use]
    x, info = encode("base", texts, True)
    with np.load(D / "category.npz", allow_pickle=False) as c:
        t = time.perf_counter()
        z = normalize(x - c["center"]).astype(np.float64)
        prob = softmax(z @ c["coef"].T + c["bias"], axis=1)
        info["classification"] = time.perf_counter() - t
        info["changed_top"] = int(np.sum(prob.argmax(axis=1) != c["prob"][mask].argmax(axis=1)))
    np.save(D / (which + ".npy"), prob, allow_pickle=False)
    save(D / (which + ".json"), info)
    print(info, flush=True)
