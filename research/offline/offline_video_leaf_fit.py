"""Offline ordinary-video taxonomy replay. Reuse frozen routing and branch vetoes."""

import numpy as np
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from research.offline.offline_strategy_fit import leaf_model
from research.offline.offline_balanced_sample import ids, parents
from research.offline.offline_joint_compare import (
    ROOT,
    LAB,
    read,
    datasets,
    tokens,
    topic_features,
    _linear_tokens,
)


def fit(old, mapping, updates=None, output="approved113-input.npz"):
    blocks = datasets()
    keys_train = blocks.pop("train")
    assert set(updates or {}).issubset(keys_train)
    labels_by_id = {k: str((updates or {}).get(k, ids[k][2])) for k in keys_train}
    train = [k for k in keys_train if labels_by_id[k] in mapping]
    assert len(train) == (8604 if updates is not None else 8974)
    keys = sum(blocks.values(), [])
    assert np.array_equal(old["actual"], [ids[k][2] for k in keys])
    assert np.array_equal(old["block"], np.repeat(list(blocks), list(map(len, blocks.values()))))
    api = read(LAB / "api.json")
    prev = read(ROOT / "priority-test" / "balanced-api.json")
    X, query = features(train, blocks, api, prev)
    leaf = np.array([mapping[labels_by_id[k]] for k in train])
    y = np.array([parents[x] for x in leaf])
    flat = leaf_model(X, leaf)
    leaves = flat.classes_
    assert len(leaves) == 113
    direct = flat.predict_proba(query)
    siblings = np.zeros_like(direct)
    for group in sorted(set(y)):
        mask = y == group
        labels = np.unique(leaf[mask])
        cols = np.searchsorted(leaves, labels)
        siblings[:, cols] = (
            1.0 if len(labels) == 1 else leaf_model(X[mask], leaf[mask]).predict_proba(query)
        )
        assert np.allclose(siblings[:, cols].sum(axis=1), 1)
    assert np.allclose(direct.sum(axis=1), 1)
    np.savez_compressed(LAB / output, leaves=leaves, direct=direct, siblings=siblings)
    return dict(leaves=leaves, direct=direct, siblings=siblings)


def features(train, blocks, api, prev):
    keys = sum(blocks.values(), [])
    text = TfidfVectorizer(analyzer=tokens, binary=True, min_df=2, max_features=12000)
    topics = TfidfVectorizer(analyzer=tokens, binary=True, min_df=2)
    X = hstack(
        [
            text.fit_transform([_linear_tokens(ids[k]) for k in train]),
            topics.fit_transform([topic_features(k, api) for k in train]),
        ],
        format="csr",
    )
    query = hstack(
        [
            text.transform([_linear_tokens(ids[k]) for k in keys]),
            topics.transform(
                [
                    topic_features(k, prev if name == "prior" else api)
                    for name, b in blocks.items()
                    for k in b
                ]
            ),
        ],
        format="csr",
    )
    return X, query
