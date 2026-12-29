"""Public metadata only. Cache sanitized video fields locally on the Raspberry."""

from research.goal90.offline_goal90_host import ROOT, D
from research.offline.offline_unseen_fetch import guard, fetch
from research.offline.offline_e5 import vectors
from research.goal90.offline_goal90_cues import features
from research.goal90.offline_goal90_cv import group_mean
from research.goal90.offline_goal90_topics import score, build, condition
import hashlib
import json
import re
import sqlite3
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.preprocessing import normalize
from sklearn.model_selection import GroupKFold
from threadpoolctl import threadpool_limits


def sanitize(s):
    keep = []
    for line in s.splitlines():
        if re.search(
            r"https?://|www\.|@|\b(?:instagram|iscriviti|abbonati|sponsor|promo|tiktok|telegram|discord|patreon|twitch|subscribe|seguimi|copyright)\b",
            line,
            re.I,
        ):
            continue
        keep.extend(line.split())
    return " ".join(keep)[:320]


def load_fields(keys):
    folder = D / "details"
    folder.mkdir(exist_ok=True)
    records = {}
    guard()
    for i in range(0, len(keys), 50):
        batch = keys[i : i + 50]
        ids = ",".join(batch)
        file = folder / (hashlib.sha256(ids.encode()).hexdigest() + ".json")
        if not file.exists():
            items = fetch(
                "videos", part="snippet", id=ids, fields="items(id,snippet(description,tags))"
            )
            assert all(x["id"] in batch for x in items)
            rows = {
                v["id"]: [
                    sanitize(v["snippet"].get("description", "")),
                    sanitize(" ".join(v["snippet"].get("tags", []))),
                ]
                for v in items
            }
            file.write_text(json.dumps(rows))
        records.update(json.loads(file.read_bytes()))
    result = [records.get(k, ["", ""]) for k in keys]
    print(
        "metadata",
        len(records),
        "descriptions",
        sum(bool(r[0]) for r in result),
        "tagged",
        sum(bool(r[1]) for r in result),
        flush=True,
    )
    return result


def historical_model():
    from research.offline.offline_e5 import text

    with sqlite3.connect((ROOT / "e5.sqlite").as_uri() + "?mode=ro", uri=True) as db:
        data = dict(db.execute("select k,vec from v"))
    train = json.loads((D / "train.json").read_bytes())
    rows = [(data.get(hashlib.sha256(text(r).encode()).digest()), r[2]) for r in train]
    x = np.stack([np.frombuffer(v, dtype=np.float32) for v, _ in rows if v is not None])
    y = np.array([label for v, label in rows if v is not None])
    center = x.mean(0)
    model = LogisticRegression(C=10, class_weight="balanced", max_iter=400).fit(
        normalize(x - center), y
    )
    return model, center


def encoded(fields, d):
    cache = D / "details.npz"
    if not cache.exists():
        model, center = historical_model()
        scores = {}
        for i, k in enumerate(["desc", "tags"]):
            z = vectors([[r[i][:160], ""] for r in fields])
            p = model.predict_proba(normalize(z - center))
            p[np.array([not r[i] for r in fields])] = 0
            scores[k] = p[:, :25]
            scores[k + "_emb"] = z
        np.savez_compressed(cache, **scores)
    return dict(np.load(cache))


def evaluate():
    d = dict(np.load(D / "signals.npz"))
    g, y = d["groups"], d["y"]
    root = ROOT / "unseen2000"
    labels = json.loads((root / "labels.json").read_bytes())
    keys = np.load(root / "query.npz")["keys"].tolist()
    assert len(set(keys)) == 2000 and set(keys) == set(labels)
    rows = json.loads((D / "public.json").read_bytes())
    meta = json.loads((root / "meta.json").read_bytes())
    channels = json.loads((root / "channel_topics.json").read_bytes())
    music = np.array([str(labels[k]) == "117" for k in keys])
    fields = load_fields(keys)
    signal = encoded(fields, d)
    f = build(d, rows, [meta[k] for k in keys], channels, "words")
    desc, tags = features(fields, d["names"])
    raw = []
    for x in (signal["desc"], signal["tags"], desc, tags):
        raw.extend([x, group_mean(x, g), np.broadcast_to(x.max(1)[:, None], x.shape)])
    data = np.concatenate([f, np.stack(raw, axis=2)], axis=2)
    scores = np.zeros_like(d["router"])
    for tr, te in GroupKFold(5).split(y, groups=g):
        assert not set(g[tr]) & set(g[te])

        def design(ix, tr=tr):
            return np.concatenate([data[ix], condition(d, tr, ix)], axis=2).reshape(
                len(ix) * 25, -1
            )

        clf = HistGradientBoostingClassifier(
            max_iter=120,
            max_leaf_nodes=9,
            learning_rate=0.075,
            l2_regularization=2,
            early_stopping=False,
            random_state=0,
        )
        clf.fit(design(tr), (y[tr, None] == np.arange(25)).ravel())
        scores[te] = clf.predict_proba(design(te))[:, 1].reshape(-1, 25)
    results = {"details": scores}
    baseline = np.load(D / "cvblend.npz")["base_2"]
    results["fusion"] = 0.5 * baseline + 0.5 * scores**2
    summary = {k: score(d, v, music) for k, v in results.items()}
    for k, v in summary.items():
        print(k, v["1800"])
    (D / "cvdetails.json").write_text(json.dumps(summary, indent=2))
    np.savez_compressed(D / "cvdetails.npz", **results)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        evaluate()
