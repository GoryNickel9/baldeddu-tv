"""Cross-fit only on other channels. Keep the primary reference unchanged."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_topics import condition, score, build
from research.goal90.offline_goal90_stack import extra
from research.offline.offline_balanced_sample import parents
import json
import numpy as np
from threadpoolctl import threadpool_limits
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold


def target(names, labels, keys):
    mapping = {"c:" + name: i for i, name in enumerate(names)}
    return np.array(
        [
            mapping[parents[str(labels[k])]] if str(labels[k]) not in ("0", "118") else 25
            for k in keys
        ]
    )


def main():
    d = dict(np.load(D / "signals.npz"))
    g, y = d["groups"], d["y"]
    root = ROOT / "unseen2000"
    labels = json.loads((root / "labels.json").read_bytes())
    second = json.loads((D / "repeat/labels.json").read_bytes())
    keys = np.load(root / "query.npz")["keys"]
    assert np.array_equal(target(d["names"], labels, keys), y)
    y2 = target(d["names"], second, keys)
    meta = json.loads((root / "meta.json").read_bytes())
    channels = json.loads((root / "channel_topics.json").read_bytes())
    videos = [meta[k] for k in keys]
    music = np.array([str(labels[k]) == "117" for k in keys])
    rows = json.loads((D / "public.json").read_bytes())
    f = build(d, rows, videos, channels, "words")
    suffix = "cvrepeat"
    if (D / "semantic.npz").exists():
        s = dict(np.load(D / "semantic.npz"))
        d["emb"] = s.pop("emb")
        f = np.concatenate([f, extra(rows, d, s.values())], axis=2)
        suffix = "cvrepeatsem"
    outputs = {k: np.zeros((len(y), 25)) for k in ("both_votes", "stable_weight")}
    for tr, te in GroupKFold(5).split(y, groups=g):
        assert not set(g[tr]) & set(g[te])

        def design(idx, tr=tr):
            return np.concatenate([f[idx], condition(d, tr, idx)], axis=2).reshape(
                len(idx) * 25, -1
            )

        x, z = design(tr), design(te)
        a = (y[tr, None] == np.arange(25)).ravel()
        b = (y2[tr, None] == np.arange(25)).ravel()
        changed = a != b
        for key, p in outputs.items():
            clf = HistGradientBoostingClassifier(
                max_iter=100,
                max_leaf_nodes=9,
                learning_rate=0.085,
                l2_regularization=2,
                early_stopping=False,
                random_state=0,
            )
            if key == "both_votes":
                clf.fit(
                    np.vstack([x, x[changed]]),
                    np.r_[a, b[changed]],
                    sample_weight=np.r_[np.where(changed, 0.5, 1.0), np.full(changed.sum(), 0.5)],
                )
            else:
                clf.fit(x, a, sample_weight=np.repeat(np.where(y[tr] == y2[tr], 1.0, 0.5), 25))
            p[te] = clf.predict_proba(z)[:, 1].reshape(-1, 25)
    result = {}
    for name, x in outputs.items():
        result[name] = score(d, x, music)
        print(name, result[name]["1800"], flush=True)
    (D / (suffix + ".json")).write_text(json.dumps(result, indent=2))
    np.savez_compressed(D / (suffix + ".npz"), **outputs)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
