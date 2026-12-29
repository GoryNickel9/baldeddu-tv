"""Cross-channel auxiliary scores trained exclusively on historical ordinary videos."""

from research.goal90.offline_goal90_host import ROOT, D
from research.offline.offline_e5 import text
from research.goal90.offline_goal90_cues import features
import json
import sqlite3
import hashlib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from sklearn.linear_model import LogisticRegression
from scipy.special import softmax
from threadpoolctl import threadpool_limits


def main():
    old = json.loads((D / "train.json").read_bytes())
    rows = json.loads((D / "public.json").read_bytes())
    signals = np.load(D / "signals.npz")
    with sqlite3.connect((ROOT / "e5.sqlite").as_uri() + "?mode=ro", uri=True) as db:
        data = dict(db.execute("select k,vec from v"))

    def get(row):
        return data.get(hashlib.sha256(text(row).encode()).digest())

    old = [r for r in old if get(r)]
    assert len(set(r[1].casefold() for r in old).intersection(r[1].casefold() for r in rows)) == 0
    y = np.array([r[2] for r in old])
    n = len(old)
    labels = np.eye(26)[y]
    emb = np.stack([np.frombuffer(get(r), dtype=np.float32) for r in old + rows])
    assert np.allclose(emb[n:], signals["emb"])
    emb = normalize(emb - emb[:n].mean(axis=0))
    outputs = {}

    def fit(name, x, weight, c):
        clf = LogisticRegression(C=c, max_iter=400, tol=1e-4, class_weight=weight).fit(x[:n], y)
        assert np.array_equal(clf.classes_, np.arange(26))
        outputs[name] = clf.predict_proba(x[n:])
        print("fitted", name, flush=True)

    fit("balanced", emb, "balanced", 10)
    cues = features(old + rows, signals["names"])
    fit(
        "cues",
        np.column_stack([emb, np.minimum(cues[0], 2) * 0.35, np.minimum(cues[1], 2) * 0.25]),
        "balanced",
        10,
    )
    for name, analyzer, ngram in [("word", "word", (1, 2)), ("char", "char_wb", (3, 5))]:
        vectorizer = TfidfVectorizer(
            analyzer=analyzer,
            ngram_range=ngram,
            min_df=3,
            max_features=40000,
            sublinear_tf=True,
            strip_accents="unicode",
            dtype=np.float32,
        )
        train = vectorizer.fit_transform([r[0] for r in old])
        query = vectorizer.transform([r[0] for r in rows])
        p = []
        for start in range(0, len(rows), 80):
            sim = (query[start : start + 80] @ train.T).toarray()
            p.append((sim**3) @ labels)
        outputs[name] = normalize(np.vstack(p), norm="l1")
    for temp in (12, 30):
        outputs["near" + str(temp)] = np.vstack(
            [softmax(temp * (b @ emb[:n].T), axis=1) @ labels for b in np.array_split(emb[n:], 25)]
        )
    for name, x in outputs.items():
        assert x.shape == (2000, 26) and np.isfinite(x).all()
    np.savez_compressed(D / "historical.npz", **outputs)
    print("history", n, flush=True)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
