"""Cross-channel evaluation combining descriptions, tags and semantic probes."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_topics import score, build, condition
from research.goal90.offline_goal90_stack import extra
from research.goal90.offline_goal90_context import context
from research.goal90.offline_goal90_cv import group_mean
from research.goal90.offline_goal90_cues import features
from research.goal90.offline_goal90_details import load_fields
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold
from threadpoolctl import threadpool_limits
import numpy as np
import json
import sys


def main():
    d = dict(np.load(D / "signals.npz"))
    g, y = d["groups"], d["y"]
    root = ROOT / "unseen2000"
    labels = json.loads((root / "labels.json").read_bytes())
    keys = np.load(root / "query.npz")["keys"].tolist()
    meta = json.loads((root / "meta.json").read_bytes())
    chan = json.loads((root / "channel_topics.json").read_bytes())
    videos = [meta[k] for k in keys]
    music = np.array([str(labels[k]) == "117" for k in keys])
    rows = json.loads((D / "public.json").read_bytes())
    fields = load_fields(keys)
    signal = dict(np.load(D / "details.npz"))
    raw = build(d, rows, videos, chan, "words")
    tags = []
    for x in (signal["desc"], signal["tags"], *features(fields, d["names"])):
        tags.extend([x, group_mean(x, g), np.broadcast_to(x.max(1)[:, None], x.shape)])
    details = np.stack(tags, axis=2)
    s = dict(np.load(D / "semantic.npz"))
    d["emb"] = s.pop("emb")
    semantic = extra(rows, d, s.values())
    baseline = np.concatenate([raw, details, semantic], axis=2)
    suffix = "cvcombined"
    if "--language" in sys.argv:
        lm = np.load(D / "public.npz")
        assert np.array_equal(lm["names"][:-1], d["names"]) and len(lm["scores"]) == len(rows)
        p = lm["scores"] ** 0.25
        p /= p.sum(1, keepdims=True)
        suffix = "cvlanguage"
        baseline = np.concatenate([baseline, extra(rows, d, [p])], axis=2)
    anchors = context(d, rows, dict(np.load(D / "anchors.npz")))
    designs = {"combined": baseline, "rich": np.concatenate([baseline, anchors], axis=2)}
    outputs = {k: np.zeros_like(d["router"]) for k in designs}
    for tr, te in GroupKFold(5).split(y, groups=g):
        assert not set(g[tr]) & set(g[te])
        side = [condition(d, tr, i) for i in [tr, te]]
        for name, f in designs.items():
            x, z = [
                np.concatenate([f[idx], m], axis=2).reshape(len(idx) * 25, -1)
                for idx, m in zip([tr, te], side, strict=True)
            ]
            clf = HistGradientBoostingClassifier(
                max_iter=135,
                max_leaf_nodes=9,
                learning_rate=0.07,
                l2_regularization=2,
                early_stopping=False,
                random_state=0,
            )
            clf.fit(x, (y[tr, None] == np.arange(25)).ravel())
            outputs[name][te] = clf.predict_proba(z)[:, 1].reshape(-1, 25)
    old = np.load(D / "cvdetails.npz")["fusion"]
    outputs["mean"] = (outputs["combined"] ** 2 + outputs["rich"] ** 2 + old) / 3
    summary = {}
    for name, v in outputs.items():
        summary[name] = score(d, v, music)
        print(name, summary[name]["1800"], flush=True)
    (D / (suffix + ".json")).write_text(json.dumps(summary, indent=2))
    np.savez_compressed(D / (suffix + ".npz"), **outputs)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
