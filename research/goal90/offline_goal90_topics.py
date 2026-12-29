"""Channel-held-out development comparison. All feature fitting stays within each fold."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_cv import group_mean
from research.goal90.offline_goal90_cues import features
import numpy as np
import json
from scipy.special import softmax
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

TOPICS = {
    0: ["Pet"],
    2: ["Film", "Television program"],
    3: ["Humour"],
    4: ["Food"],
    7: ["Business"],
    15: ["Fashion"],
    16: ["Vehicle"],
    17: [
        "Music",
        "Jazz",
        "Pop music",
        "Rock music",
        "Electronic music",
        "Classical music",
        "Hip hop music",
        "Music of Latin America",
        "Christian music",
    ],
    19: ["Health"],
    20: ["Politics", "Religion"],
    21: [
        "Sport",
        "Motorsport",
        "Physical fitness",
        "Association football",
        "Boxing",
        "Basketball",
        "Golf",
    ],
    22: ["Technology"],
    23: ["Tourism"],
    24: [
        "Video game culture",
        "Action-adventure game",
        "Role-playing video game",
        "Puzzle video game",
        "Simulation video game",
        "Strategy video game",
        "Action game",
        "Sports game",
        "Racing video game",
        "Casual game",
    ],
}
YTCAT = {1: 2, 2: 16, 10: 17, 15: 0, 17: 21, 19: 23, 20: 24, 23: 3, 25: 20, 27: 8, 28: 22}


def build(d, rows, meta, channel_topics, variant):
    g = d["groups"]
    mix = 0.6 * d["router"] + 0.2 * d["lex"] + 0.2 * d["knn"]
    title, author = features(rows, d["names"])

    def topic(a):
        return np.array(
            [[float(bool(set(t) & set(TOPICS.get(j, ())))) for j in range(25)] for t in a]
        )

    vid = topic([r["topics"] for r in meta])
    chan = topic([channel_topics.get(r["channel"], []) for r in meta])
    cat = np.eye(26)[[YTCAT.get(int(v), 25) for v in d["category"]], :25]
    raw = [mix, d["router"], d["lex"], d["knn"]]
    if variant in ("semantic", "full"):
        s = np.load(D / "semantic.npz")
        raw.extend(
            [s[k][:, :25] for k in ("balanced", "semantic", "near15", "near35", "prototype")]
        )
    if variant in ("words", "both", "full"):
        raw.extend([title, author, title + 0.5 * author])
    if variant in ("topics", "both", "full"):
        raw.extend([cat, vid, chan])

    def rep(x):
        return np.broadcast_to(np.array(x)[:, None], mix.shape)

    out = [rep(d["category"]), np.broadcast_to(np.arange(25), mix.shape), rep(np.bincount(g)[g])]
    for p in raw:
        out.extend([p, group_mean(p, g), rep(p.max(1)), rep(p.sum(1))])
    return np.stack(out, axis=2).astype(np.float32)


def condition(d, train, idx):
    # Estimate frequencies using only videos not from this channel.
    g = d["groups"]
    y = d["y"]
    valid = g[idx, None] != g[train]
    targets = np.eye(26)[y[train], :25]
    center = d["emb"][train].mean(axis=0)
    sim = normalize(d["emb"][idx] - center) @ normalize(d["emb"][train] - center).T
    sim[~valid] = -np.inf
    topics = normalize(d["topics"].astype(float))
    ts = topics[idx] @ topics[train].T
    ts[~valid] = -np.inf
    same = (d["category"][idx, None] == d["category"][train]) & valid
    return np.stack(
        [
            normalize(same.astype(float), norm="l1") @ targets,
            softmax(15 * sim, axis=1) @ targets,
            softmax(9 * ts, axis=1) @ targets,
            softmax(10 * sim + 3 * ts, axis=1) @ targets,
        ],
        axis=2,
    )


def score(d, x, music):
    out = x.argmax(1)
    pool = np.flatnonzero(~d["veto"] & (d["category"] != 10) & (out != 17))
    rank = pool[np.argsort(-x[pool].max(axis=1), kind="stable")]
    result = {}
    for n in (800, 1000, 1200, 1400, 1600, 1800):
        ix = rank[:n]
        hit = out[ix] == d["y"][ix]
        top3 = (x[ix].argsort()[:, -3:] == d["y"][ix, None]).any(axis=1)
        result[str(n)] = dict(
            n=len(ix),
            hits=int(hit.sum()),
            agreement=round(float(hit.mean()), 5),
            top3=int(top3.sum()),
            music=int(music[ix].sum()),
        )
    return result


def main():
    d = dict(np.load(D / "signals.npz"))
    g, y = d["groups"], d["y"]
    root = ROOT / "unseen2000"
    labels = json.loads((root / "labels.json").read_bytes())
    keys = np.load(root / "query.npz")["keys"]
    meta = json.loads((root / "meta.json").read_bytes())
    channel_topics = json.loads((root / "channel_topics.json").read_bytes())
    videos = [meta[k] for k in keys]
    music = np.array([str(labels[k]) == "117" for k in keys])
    rows = json.loads((D / "public.json").read_bytes())
    variants = ["plain", "words", "topics", "both"]
    if (D / "semantic.npz").exists():
        variants += ["semantic", "full"]
    fields = {v: build(d, rows, videos, channel_topics, v) for v in variants}
    scores = {v: np.zeros((len(y), 25)) for v in fields}
    counts = np.zeros(len(y))
    for tr, te in GroupKFold(5).split(y, groups=g):
        assert not set(g[tr]) & set(g[te])
        counts[te] += 1
        a, b = condition(d, tr, tr), condition(d, tr, te)
        for v, f in fields.items():

            def add(i, t):
                return np.concatenate([f[i], t], axis=2).reshape(len(i) * 25, -1)

            clf = HistGradientBoostingClassifier(
                max_iter=100,
                max_leaf_nodes=9,
                learning_rate=0.085,
                l2_regularization=2,
                early_stopping=False,
                random_state=0,
            )
            clf.fit(add(tr, a), (y[tr, None] == np.arange(25)).ravel())
            scores[v][te] = clf.predict_proba(add(te, b))[:, 1].reshape(-1, 25)
    assert (counts == 1).all()
    result = {}
    for v, x in scores.items():
        result[v] = score(d, x, music)
        print(v, result[v]["1800"], flush=True)
    (D / "cvtopics.json").write_text(json.dumps(result, indent=2))
    np.savez_compressed(D / "cvtopics.npz", **scores)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
