"""Private prediction matrices. No network, no live model writes."""

import os
import warnings
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from scipy.sparse import hstack
from research.offline.offline_balanced_sample import ids, parents
from research.offline.offline_joint_compare import (
    ROOT,
    LAB,
    read,
    datasets,
    identity,
    tokens,
    topic_features,
    _linear_tokens,
)


def leaf_model(x, y):
    # Same estimator family for direct and within-category decisions.
    clf = OneVsRestClassifier(
        LogisticRegression(solver="liblinear", C=10, max_iter=500, tol=1e-5, random_state=0),
        n_jobs=1,
    )
    return clf.fit(x, y)


def build():
    warnings.simplefilter("error", ConvergenceWarning)
    blocks = datasets()
    dev = read(ROOT / "balanced-sample.json")
    assert len(set(map(identity, dev.values()))) == 1000
    assert all(ids[k] == v for k, v in dev.items())
    blocks["weight"] = list(dev)
    api = read(LAB / "api.json")
    sources = {
        "weight": read(ROOT / "balanced-api.json"),
        "prior": read(ROOT / "priority-test" / "balanced-api.json"),
    }
    train = blocks.pop("train")
    y = np.array([parents[ids[k][2]] for k in train])
    leaf = np.array([ids[k][2] for k in train])
    keys = sum(blocks.values(), [])
    assert len(set(keys + train)) == len(keys + train)
    assert len(set(identity(ids[k]) for k in keys + train)) == len(keys + train)
    text = TfidfVectorizer(analyzer=tokens, binary=True, min_df=2, max_features=12000)
    topics = TfidfVectorizer(analyzer=tokens, binary=True, min_df=2)
    tx = text.fit_transform([_linear_tokens(ids[k]) for k in train])
    tp = topics.fit_transform([topic_features(k, api) for k in train])
    x = text.transform([_linear_tokens(ids[k]) for k in keys])
    z = topics.transform(
        [topic_features(k, sources.get(name, api)) for name, b in blocks.items() for k in b]
    )
    X = hstack([tx, tp], format="csr")
    query = hstack([x, z], format="csr")
    ok = tp.getnnz(axis=1) > 0

    def logistic(features, labels):
        return LogisticRegression(solver="lbfgs", C=10, max_iter=500, tol=1e-5, random_state=0).fit(
            features, labels
        )

    j = logistic(X, y)
    t = logistic(tp[ok], y[ok])
    assert np.array_equal(j.classes_, t.classes_)
    thematic = t.predict_proba(z)
    thematic[z.getnnz(axis=1) == 0] = 0
    joint = j.predict_proba(query)
    flat = leaf_model(X, leaf)
    direct = flat.predict_proba(query)
    siblings = np.zeros_like(direct)
    for group in j.classes_:
        mask = y == group
        child = leaf_model(X[mask], leaf[mask])
        cols = np.searchsorted(flat.classes_, child.classes_)
        assert np.array_equal(flat.classes_[cols], child.classes_)
        siblings[:, cols] = child.predict_proba(query)
        assert np.allclose(siblings[:, cols].sum(axis=1), 1)
    known = {api["videos"][k]["channel"] for k in train if k in api["videos"]}
    channel = [
        sources.get(name, api)["videos"].get(k, {}).get("channel", "")
        for name, b in blocks.items()
        for k in b
    ]
    np.savez_compressed(
        LAB / "strategy-input.npz",
        joint=joint,
        thematic=thematic,
        direct=direct,
        siblings=siblings,
        classes=j.classes_,
        leaves=flat.classes_,
        actual=np.array([ids[k][2] for k in keys]),
        block=np.repeat(list(blocks), list(map(len, blocks.values()))),
        unseen=np.array([bool(c) and c not in known for c in channel]),
    )
    print(len(train), len(keys), len(flat.classes_))


if __name__ == "__main__":
    os.umask(0o077)
    build()
