"""Cross-channel kernel regression with independent public video examples."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
import json
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from scipy.linalg import solve
import resource
import subprocess


F = D / "training-extra"
U = ROOT / "unseen2000"


def read(p):
    return json.loads(p.read_bytes())


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-6)


def update(K, alpha, text, **options):
    tf = TfidfVectorizer(dtype=np.float32, sublinear_tf=True, min_df=2, **options).fit(text[2000:])
    X = tf.transform(text)
    for i in range(0, len(text), 160):
        K[i : i + 160] += alpha * (X[i : i + 160] @ X.T).toarray()


def build():
    subprocess.run(["sha256sum", "--quiet", "-c", F / "training.sha256"], check=True)
    s = np.load(D / "signals.npz")
    labels = read(U / "labels.json") | read(F / "labels.json")
    names = list(s["names"])
    parents = read(ROOT / "corpus/catalog.json")["parents"]
    data = read(U / "pool.json") | read(F / "pool.json")
    meta = read(U / "meta.json") | read(F / "meta.json")
    ext = np.load(F / "train.npz")
    keys = [*np.load(U / "predictions.npz")["keys"], *ext["keys"]]
    n = len(keys)
    assert set(keys) == set(data) == set(meta) == set(labels) and n == len(labels)
    y = np.array(
        [
            25 if labels[k] in (0, 118) else names.index(parents[str(labels[k])].removeprefix("c:"))
            for k in keys
        ]
    )
    assert np.array_equal(s["y"], y[:2000])
    Y = np.eye(26, dtype=np.float32)[y]
    channels = np.array([meta[k]["channel"] for k in keys])
    assert not set(channels[:2000]) & set(channels[2000:])
    text = [data[k][0] + " " + data[k][1] for k in keys]
    E = np.vstack([s["emb"], ext["emb"]]).astype(np.float32)
    E = unit(E - E[2000:].mean(0))
    K = E @ E.T
    for pos in range(0, n, 160):
        K[pos : pos + 160] *= 0.50 + 0.14 * K[pos : pos + 160]
    update(K, 0.19, text, analyzer="char_wb", ngram_range=(3, 5))
    update(K, 0.17, text, analyzer="word", ngram_range=(1, 2))
    update(K, 0.12, [" ".join(meta[k]["topics"]) for k in keys], analyzer="word")
    cat = np.array([int(meta[k]["category"]) for k in keys])
    for pos in range(0, n, 160):
        K[pos : pos + 160] += 0.06 * (cat[pos : pos + 160, None] == cat)
    out = {}
    for add in (False, True):
        z = np.zeros((2000, 26), dtype=float)
        for tr, te in folds(s["groups"]):
            if add:
                tr = np.r_[tr, np.arange(2000, n)]
            assert not set(channels[tr]) & set(channels[te])
            A = K[np.ix_(tr, tr)]
            A.flat[:: len(tr) + 1] += 0.22
            mu = Y[tr].mean(0)
            z[te] = mu + K[np.ix_(te, tr)] @ solve(
                A.T, Y[tr] - mu, assume_a="pos", overwrite_a=True
            )
            del A
        p = np.exp(7 * (z - z.max(1, keepdims=True)))
        p /= p.sum(1, keepdims=True)
        key = "extended" if add else "control"
        out[key] = p[:, :25]
        base = np.load(D / "cvcombined.npz")["mean"]
        out[key + "_blend"] = 0.8 * base + 0.2 * out[key]
        out[key + "_log"] = np.maximum(base, 1e-8) ** 0.8 * np.maximum(out[key], 1e-8) ** 0.2
        print(key, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
    return out


def evaluate(out):
    s = np.load(D / "signals.npz")
    truth = read(U / "labels.json")
    is_music = np.array([truth[k] == 117 for k in np.load(U / "predictions.npz")["keys"]])
    scores = {}
    for name, p in out.items():
        pred = p.argmax(1)
        eligible = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (pred != 17))
        rank = eligible[np.argsort(-p[eligible].max(1), kind="stable")]
        scores[name] = {}
        for n in (1000, 1400, 1600, 1800):
            ix = rank[:n]
            hits = int((pred[ix] == s["y"][ix]).sum())
            scores[name][str(n)] = dict(
                n=len(ix), hits=hits, agreement=hits / len(ix), music=int(is_music[ix].sum())
            )
        print(name, scores[name]["1800"], flush=True)
    np.savez(D / "cvbank.npz", **out)
    (D / "cvbank.json").write_text(json.dumps(scores, indent=2))


if __name__ == "__main__":
    evaluate(build())
