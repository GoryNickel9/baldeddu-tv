"""Cross-channel second stage using only fold-local exemplars on Raspberry Pi."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_ambiguity import folds
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from scipy.special import softmax
from research.goal90.offline_goal90_topics import score
from research.goal90.offline_goal90_cv import group_mean
import json, resource


def cosine(x):
    x = x.astype(np.float32)
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-5)


def reference_features(K, idx, bank, y, leaf, g):
    assert not set(g[idx]) & set(g[bank])
    sim = K[np.ix_(idx, bank)]
    Y = np.eye(26, dtype=np.float32)[y[bank]]
    z = [softmax(temp * sim, axis=1) @ Y for temp in (12, 30)]
    best = np.zeros_like(z[0])
    proto = np.zeros_like(best)
    counts = np.zeros_like(best)
    for k in np.unique(leaf[bank]):
        mask = leaf[bank] == k
        family = np.unique(y[bank][mask])
        assert len(family) == 1
        c = family[0]
        vals = sim[:, mask]
        best[:, c] = np.maximum(best[:, c], vals.max(1))
        m = vals.mean(1)
        improve = m > proto[:, c]
        counts[improve, c] = mask.sum()
        proto[:, c] = np.maximum(proto[:, c], m)
    return [*z, best, proto, counts]


def nested(K, tr, te, y, leaf, g):
    blocks = []
    groups = np.unique(g[tr], return_inverse=True)[1]
    seen = np.zeros(len(y), int)
    for a, b in [*((tr[a], tr[b]) for a, b in folds(groups)), (tr, te)]:
        assert not set(a) & set(te)
        vals = reference_features(K, b, a, y, leaf, g)
        if not blocks:
            blocks = [np.zeros((len(y), 26), np.float32) for _ in vals]
        for x, v in zip(blocks, vals, strict=True):
            x[b] = v
        seen[b] += 1
    assert (seen == 1).all()
    return blocks


def compare(values, g):
    feats = []
    for source in values:
        p = source[:, :25]
        avg = group_mean(p, g)
        for q in (p, avg):
            mx = q.max(1, keepdims=True)
            feats.extend([q, q - mx, np.broadcast_to(mx, p.shape)])
        if source.shape[1] == 26:
            feats.append(np.broadcast_to(source[:, 25:], p.shape))
    return np.stack(feats, axis=2).astype(np.float32)


def main():
    s = dict(np.load(D / "signals.npz"))
    g, y = s["groups"], s["y"]
    u = ROOT / "unseen2000"
    labels = json.loads((u / "labels.json").read_bytes())
    leaf = np.array([labels[k] for k in np.load(u / "query.npz")["keys"]])
    raw = [s["router"], s["lex"], s["knn"]]
    gram = np.zeros((len(y), len(y)), dtype=np.float32)
    for file, w in [
        ("semantic", 0.55),
        ("signals", 0.20),
        ("anchors", 0.20),
        ("historical", 0),
        ("details", 0),
    ]:
        with np.load(D / (file + ".npz")) as z:
            if w:
                emb = z["title_emb" if file == "anchors" else "emb"]
                E = cosine(emb - emb.mean(0))
                gram += w * (E @ E.T)
            if file != "signals":
                for k, v in z.items():
                    if v.shape in [(2000, 25), (2000, 26)]:
                        raw.append(v)
    topics = cosine(s["topics"])
    gram += 0.05 * (topics @ topics.T)
    fixed = compare(raw, g)
    base = np.load(D / "cvbank.npz")["control_log"]
    outputs = np.zeros_like(base)
    assigned = np.zeros(len(y), int)
    for i, (tr, te) in enumerate(folds(g)):
        fresh = compare(nested(gram, tr, te, y, leaf, g), g)

        def matrix(rows):
            return np.concatenate([fixed[rows], fresh[rows]], axis=2).reshape(len(rows) * 25, -1)

        clf = HistGradientBoostingClassifier(
            max_iter=115,
            max_leaf_nodes=8,
            l2_regularization=3,
            learning_rate=0.08,
            early_stopping=False,
            random_state=0,
        )
        clf.fit(matrix(tr), (y[tr, None] == np.arange(25)).ravel())
        outputs[te] = clf.predict_proba(matrix(te))[:, 1].reshape(len(te), 25)
        assigned[te] += 1
        print(i, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
    assert (assigned == 1).all()
    alt = outputs.clip(1e-8) ** 2
    geometric = base.clip(1e-8) ** 0.65 * alt**0.35
    different = base.argmax(1) != alt.argmax(1)
    choose = np.where(
        different[:, None] & (alt.max(1, keepdims=True) > base.max(1, keepdims=True)), alt, base
    )
    models = dict(nested=alt, geometric=geometric, choose=choose)
    report = {}
    for name, p in models.items():
        report[name] = score(s, p, leaf == 117)
        print(name, report[name]["1800"], flush=True)
    np.savez(D / "cvnested.npz", **models)
    (D / "cvnested.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
