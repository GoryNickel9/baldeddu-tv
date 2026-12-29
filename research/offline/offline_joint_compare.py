"""Ordinary video lab. Offline fit and independent scoring, no live model writes."""

import os
import warnings
import argparse
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from scipy.sparse import hstack
from research.offline.offline_video_context import ROOT, read, save, split, identity
from research.offline.offline_compare import metrics, decisions
from server.parts.topic_local import _linear_tokens

LAB = ROOT / "joint-lab"
ALPHA = 0.70
MINIMUM = 50
TARGET = 0.95


def tokens(x):
    return x


def topic_features(key, api):
    v = api["videos"].get(key, {})
    return sorted(
        {"v:" + t for t in v.get("topics", [])}
        | {"c:" + t for t in api["channels"].get(v.get("channel"), [])}
    )


def combine(joint, topics, has):
    return np.where(has[:, None], ALPHA * joint + (1 - ALPHA) * topics, joint)


def choice(scores, classes):
    p, g = decisions(scores, classes)
    return np.where(g > 0, p, ""), g


def reserved_labels():
    from research.offline.offline_balanced_sample import RESERVED

    return RESERVED


def filter_votes(p, g, cut):
    if cut is None:
        return np.full(len(p), ""), 0
    keep = (g >= cut) & (p != "")
    held = keep & np.isin(p, list(reserved_labels()))
    return np.where(keep & ~held, p, ""), int(held.sum())


def calibrate(p, g, truth):
    # First passing cut on a fixed grid. Never consult either test sample.
    for i in range(1, 101):
        cut = i / 100
        out, _ = filter_votes(p, g, cut)
        n = int((out != "").sum())
        if n < MINIMUM:
            break
        if (out == truth).sum() / n >= TARGET:
            return cut
    return None


def datasets():
    from research.offline.offline_balanced_sample import ids, ref, old

    part = read(LAB / "split.json")
    prior = read(ROOT / "priority-test" / "balanced-sample.json")
    excluded = read(ROOT / "balanced-sample.json")
    blocks = _partitions(part, prior, excluded, old, ids, ref)
    assert len(prior) == 1000 and len(blocks["fresh"]) == 816
    return blocks


def _partitions(part, prior, excluded, old, ids, ref):
    occupied = set(old) | set(excluded)
    titles = set(map(identity, [*old.values(), *excluded.values()]))
    blocks = dict(
        train=part["train"],
        cal=[k for k in part["cal"] if not ref(ids[k])],
        prior=list(prior),
        fresh=part["fresh"],
    )
    for name, keys in blocks.items():
        assert not occupied.intersection(keys)
        names = set(identity(ids[k]) for k in keys)
        assert not titles.intersection(names) and len(names) == len(keys)
        occupied.update(keys)
        titles.update(names)
        for k in keys:
            g = split(ids[k])
            if name == "train":
                assert g >= 2
            else:
                assert not ref(ids[k])
                assert g == (1 if name == "cal" else 0)
    return blocks


def compare(fit):
    from research.offline.offline_balanced_sample import ids, parents, catalog

    warnings.simplefilter("error", ConvergenceWarning)
    blocks = datasets()
    api = read(LAB / "api.json")
    prev = read(ROOT / "priority-test" / "balanced-api.json")
    train = blocks["train"]

    def features(keys, source):
        return (
            [_linear_tokens(ids[k]) for k in keys],
            [topic_features(k, source) for k in keys],
        )

    def labels(keys):
        return np.array([parents[ids[k][2]] for k in keys])

    def channels(keys, source):
        return np.array([source["videos"].get(k, {}).get("channel", "") for k in keys])

    known = set(channels(train, api)) - {""}
    terms, topics = features(train, api)
    textvec = TfidfVectorizer(analyzer=tokens, binary=True, min_df=2, max_features=12000)
    topicvec = TfidfVectorizer(analyzer=tokens, binary=True, min_df=2)
    tx = textvec.fit_transform(terms)
    tp = topicvec.fit_transform(topics)
    has = tp.getnnz(axis=1) > 0
    y = labels(train)

    def classifier(x, y):
        model = LogisticRegression(solver="lbfgs", C=10, max_iter=500, tol=1e-5, random_state=0)
        model.fit(x, y)
        return model

    models = {
        "text": classifier(tx, y),
        "joint": classifier(hstack([tx, tp], format="csr"), y),
        "topics": classifier(tp[has], y[has]),
    }
    classes = models["text"].classes_
    assert set(classes) == set(parents.values()) and all(
        np.array_equal(m.classes_, classes) for m in models.values()
    )

    def inference(keys, source):
        texts, topics = features(keys, source)
        x, z = textvec.transform(texts), topicvec.transform(topics)
        ok = z.getnnz(axis=1) > 0
        scores = {
            "text": models["text"].predict_proba(x),
            "joint": models["joint"].predict_proba(hstack([x, z], format="csr")),
            "topics": models["topics"].predict_proba(z),
        }
        scores["topics"][~ok] = 0
        scores["blend"] = combine(scores["joint"], scores["topics"], ok)
        for a in scores.values():
            assert np.isfinite(a).all()
        return {k: choice(a, classes) for k, a in scores.items()}, ok

    config = LAB / "cuts.json"
    if fit:
        cal = blocks["cal"]
        scores, _ = inference(cal, api)
        policy = dict(
            train=len(train),
            cal=len(cal),
            all_cal=len(read(LAB / "split.json")["cal"]),
            train_topic_rows=int(has.sum()),
            train_videos_returned=sum(k in api["videos"] for k in train),
            train_channels=len(known),
            text_width=tx.shape[1],
            topic_width=tp.shape[1],
            alpha=ALPHA,
            minimum=MINIMUM,
            cuts={},
        )
        for name, (p, g) in scores.items():
            cut = calibrate(p, g, labels(cal))
            out, _ = filter_votes(p, g, cut)
            policy["cuts"][name] = dict(threshold=cut, calibration=metrics(labels(cal), out))
        if config.exists():
            assert read(config) == policy
        else:
            save(config, policy)
        print(policy)
        return
    policy = read(config)
    result = dict(policy=policy)
    for name in ("prior", "fresh"):
        source = prev if name == "prior" else api
        keys = blocks[name]
        scores, ok = inference(keys, source)
        actual = labels(keys)
        music = np.array([ids[k][2] in catalog["excluded"] for k in keys])
        chan = channels(keys, source)
        unseen = (chan != "") & ~np.isin(chan, list(known))
        masks = {catalog["labels"][c]: actual == c for c in classes}
        part = dict(
            n=len(keys),
            topics=int(ok.sum()),
            with_channel=int((chan != "").sum()),
            channels=len(set(chan) - {""}),
            unseen=int(unseen.sum()),
            music=int(music.sum()),
            categories={c: int(m.sum()) for c, m in masks.items()},
            variants={},
        )
        for arm, (p, g) in scores.items():
            rec = dict(top1=metrics(actual, p))
            for mode, cut in dict(
                standard=0.64,
                conservative=0.83,
                calibrated=policy["cuts"][arm]["threshold"],
            ).items():
                out, hold = filter_votes(p, g, cut)
                rec[mode] = dict(
                    accepted=metrics(actual, out),
                    review=hold,
                    leaks=int((music & (out != "")).sum()),
                    unseen=metrics(actual[unseen], out[unseen]),
                    by_category={c: metrics(actual[m], out[m]) for c, m in masks.items()},
                )
            part["variants"][arm] = rec
        result[name] = part
    save(LAB / "report.json", result)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--fit", action="store_true")
    compare(parser.parse_args().fit)
