"""Cross-channel stacking of title and author semantic signals."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_topics import score, build, condition
from research.goal90.offline_goal90_cv import group_mean
from research.goal90.offline_goal90_cues import features
from research.goal90.offline_goal90_stack import extra
import json
import numpy as np
from threadpoolctl import threadpool_limits
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import normalize
from scipy.special import softmax


def context(d, rows, anchors):
    g = d["groups"]
    title, author = features(rows, d["names"])
    out = []
    for src in ("title", "author"):
        for suffix in ("avg", "max"):
            z = anchors[src + "_" + suffix]
            out.extend((z, z - z.max(1, keepdims=True), group_mean(z, g), z.argsort().argsort()))
    z = anchors["title_emb"]
    a = anchors["author_emb"]
    common = group_mean(z, g)
    extra_title = np.column_stack(
        [
            (normalize(common) * z).sum(1),
            (a * z).sum(1),
            np.linalg.norm(common, axis=1),
            title.sum(1),
            author.sum(1),
        ]
    )
    out.extend([np.broadcast_to(v[:, None], title.shape) for v in extra_title.T])
    return np.stack(out, axis=-1).astype(np.float32)


def near(d, a, tr, ix):
    g, y = d["groups"], d["y"]
    tgt = np.eye(26)[y[tr], :25]
    out = []
    for name in ("title_emb", "author_emb"):
        vec = normalize(a[name] - a[name][tr].mean(0))
        sim = vec[ix] @ vec[tr].T
        sim[g[ix, None] == g[tr]] = -np.inf
        for temp in (10, 30):
            out.append(softmax(temp * sim, axis=1) @ tgt)
    return np.stack(out, axis=2)


def run():
    d = dict(np.load(D / "signals.npz"))
    g, y = d["groups"], d["y"]
    root = ROOT / "unseen2000"
    labels = json.loads((root / "labels.json").read_bytes())
    keys = np.load(root / "query.npz")["keys"]
    meta = json.loads((root / "meta.json").read_bytes())
    chan = json.loads((root / "channel_topics.json").read_bytes())
    videos = [meta[k] for k in keys]
    music = np.array([str(labels[k]) == "117" for k in keys])
    rows = json.loads((D / "public.json").read_bytes())
    a = dict(np.load(D / "anchors.npz"))
    raw = build(d, rows, videos, chan, "words")
    h = context(d, rows, a)
    suffix = "cvcontext"
    designs = {
        "item": np.concatenate([raw, h[:, :, :8]], axis=2),
        "item_and_channel": np.concatenate([raw, h], axis=2),
    }
    if (D / "semantic.npz").exists():
        s = dict(np.load(D / "semantic.npz"))
        d["emb"] = s.pop("emb")
        designs = {"extended": np.concatenate([raw, h, extra(rows, d, s.values())], axis=2)}
        suffix += "sem"
    results = {name: np.zeros_like(d["router"]) for name in designs}
    for tr, te in GroupKFold(5).split(y, groups=g):
        assert not set(g[tr]) & set(g[te])
        side = [np.concatenate((condition(d, tr, i), near(d, a, tr, i)), axis=2) for i in [tr, te]]
        for name, f in designs.items():
            n = -2 if name == "item" else None
            x, z = [
                np.concatenate([f[idx], m[:, :, :n]], axis=2).reshape(len(idx) * 25, -1)
                for idx, m in zip([tr, te], side, strict=True)
            ]
            clf = HistGradientBoostingClassifier(
                max_iter=135,
                max_leaf_nodes=10,
                learning_rate=0.07,
                l2_regularization=2,
                early_stopping=False,
                random_state=0,
            )
            clf.fit(x, (y[tr, None] == np.arange(25)).ravel())
            results[name][te] = clf.predict_proba(z)[:, 1].reshape(-1, 25)
    summary = {}
    for name, v in results.items():
        summary[name] = score(d, v, music)
        print(name, summary[name]["1800"], flush=True)
    (D / (suffix + ".json")).write_text(json.dumps(summary, indent=2))
    np.savez_compressed(D / (suffix + ".npz"), **results)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        run()
