"""Cross-fit reliability of the strongest candidate, including the unknown class."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_topics import condition, score, build
from research.goal90.offline_goal90_cv import group_mean
import json
import numpy as np
from threadpoolctl import threadpool_limits
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold


def extra(rows, d, signals):
    g = d["groups"]
    out = []

    def repeat(v):
        return np.broadcast_to(np.array(v)[:, None], (len(g), 25))

    for value in [
        np.array([len(r[0].split()) for r in rows]),
        np.array([sum(c.isalpha() for c in r[0]) for r in rows]),
        d["topics"].sum(1),
    ]:
        out.append(repeat(value))
    for x in signals:
        p = x[:, :25]
        avg = group_mean(p, g)
        out.extend([p, avg, repeat(x[:, 25]), repeat(p.max(1)), repeat(avg.max(1))])
    return np.stack(out, axis=-1).astype(np.float32)


def main():
    d = dict(np.load(D / "signals.npz"))
    g, y = d["groups"], d["y"]
    root = ROOT / "unseen2000"
    labels = json.loads((root / "labels.json").read_bytes())
    keys = np.load(root / "query.npz")["keys"]
    meta = json.loads((root / "meta.json").read_bytes())
    channels = json.loads((root / "channel_topics.json").read_bytes())
    videos = [meta[k] for k in keys]
    music = np.array([str(labels[k]) == "117" for k in keys])
    rows = json.loads((D / "public.json").read_bytes())
    f = build(d, rows, videos, channels, "words")
    h = dict(np.load(D / "historical.npz"))
    fields = {"history": np.concatenate([f, extra(rows, d, h.values())], axis=2)}
    variant = "cvhistory"
    if (D / "semantic.npz").exists():
        s = dict(np.load(D / "semantic.npz"))
        d["emb"] = s.pop("emb")
        fields = {
            "semantic": np.concatenate([f, extra(rows, d, s.values())], axis=2),
            "all": np.concatenate([f, extra(rows, d, [*h.values(), *s.values()])], axis=2),
        }
        variant = "cvhybrid"
    scores = {name: np.zeros((len(y), 25)) for name in fields}
    counts = np.zeros(len(y))
    for tr, te in GroupKFold(5).split(y, groups=g):
        assert not set(g[tr]) & set(g[te])
        counts[te] += 1
        a, b = condition(d, tr, tr), condition(d, tr, te)
        for name, field in fields.items():

            def add(i, t):
                return np.concatenate([field[i], t], axis=2).reshape(len(i) * 25, -1)

            clf = HistGradientBoostingClassifier(
                max_iter=130,
                max_leaf_nodes=9,
                learning_rate=0.075,
                l2_regularization=1.5,
                early_stopping=False,
                random_state=0,
            )
            clf.fit(add(tr, a), (y[tr, None] == np.arange(25)).ravel())
            scores[name][te] = clf.predict_proba(add(te, b))[:, 1].reshape(-1, 25)
    assert (counts == 1).all()
    result = {}
    for name, x in scores.items():
        result[name] = score(d, x, music)
        print(name, result[name]["1800"], flush=True)
    (D / (variant + ".json")).write_text(json.dumps(result, indent=2))
    np.savez_compressed(D / (variant + ".npz"), **scores)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
