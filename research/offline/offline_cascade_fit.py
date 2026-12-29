"""Train a separate base-size classifier over the exact active training split."""

import os
import time
import warnings
import resource
import hashlib
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize
from research.offline.offline_partial_encode import corpus, OUT
from research.offline.offline_balanced_sample import parents
from research.offline.offline_joint_compare import read, save, LAB, ROOT

DEST = ROOT / "cascade113"


def main():
    warnings.simplefilter("error", ConvergenceWarning)
    order, _, y, keys, profile = corpus()
    info = read(OUT / "base-full.json")
    assert hashlib.sha256(" ".join(order).encode()).hexdigest() == info["hash"]
    z = np.load(OUT / "base.npy", allow_pickle=False)
    assert z.shape == (len(order), 768)
    y = [parents[k] for k in y]
    assert len(set(y)) == 25
    n = len(y)
    center = z[:n].mean(axis=0)
    z = normalize(z - center).astype(np.float64)
    t = time.perf_counter()
    model = LogisticRegression(C=10, solver="lbfgs", max_iter=600, tol=1e-5, random_state=0).fit(
        z[:n], y
    )
    elapsed = time.perf_counter() - t
    with np.load(LAB / "four113.npz", allow_pickle=False) as data:
        assert np.array_equal(data["branches"], model.classes_)
    pred = model.predict_proba(z[n:])
    assert np.allclose(pred.sum(axis=1), 1) and len(pred) == len(keys) + len(profile)
    np.savez_compressed(
        DEST / "category.npz",
        prob=pred[: len(keys)],
        recent=pred[len(keys) :],
        coef=model.coef_,
        bias=model.intercept_,
        center=center,
        leaves=model.classes_,
    )
    save(
        DEST / "fit.json",
        dict(
            train=n,
            seconds=elapsed,
            peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            iterations=int(model.n_iter_.max()),
        ),
    )


if __name__ == "__main__":
    os.umask(0o077)
    main()
