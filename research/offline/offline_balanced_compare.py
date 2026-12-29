"""Fixed sample, no network. Report only anonymous aggregates and frozen margins."""

import os
from collections import Counter
import numpy as np
from research.offline.offline_balanced_sample import (
    ROOT,
    read,
    save,
    rows,
    catalog,
    parents,
    split,
    ref,
    identity,
    old,
)
from research.offline.offline_video_context import (
    POLICY,
    FROZEN,
    scores,
    vectors,
    decisions,
    select,
    confirm,
    evaluate,
    _linear_decode,
    digest,
)
from research.offline.offline_compare import metrics
from research.offline.offline_youtube_topics import learn, fold


def run():
    sample = read(ROOT / "balanced-sample.json")
    data = read(ROOT / "balanced-api.json")
    videos = data["videos"]
    items = list(sample.values())
    assert len(items) == len(set(map(identity, items))) == 1000
    assert not set(sample).intersection(old) and not set(map(identity, items)).intersection(
        map(identity, old.values())
    )
    assert all(split(row) == 0 and not ref(row) for row in items)
    policy = read(FROZEN)
    assert digest(POLICY) == policy["hierarchy_sha"]
    model = _linear_decode(read(POLICY)["long"]["raw"])
    classes = list(model["classes"])
    train = [(t, a, parents[y]) for t, a, y in rows if split((t, a, y)) >= 2]
    tv = vectors([r for r in rows if split(r) >= 2])

    def infer(batch):
        return scores(model, train, tv, batch, vectors(batch))

    base = infer(items)
    pred, margin = decisions(base, classes)
    truth = np.array([r[2] for r in items])
    actual = np.array([parents[x] for x in truth])
    assert set(actual) == set(parents.values())
    labels = [classes.index(y) for y in actual]
    channels = [videos[k]["channel"] for k in sample]
    assert all(channels)
    halves = np.array([fold(k) for k in channels])
    assert not set(np.array(channels)[halves == 0]).intersection(np.array(channels)[halves == 1])
    known = {a.strip().casefold() for t, a, y in train}
    unfamiliar = np.array([a.strip().casefold() not in known for t, a, y in items])
    sources = {
        "category": [[videos[k]["category"]] for k in sample],
        "video": [videos[k]["topics"] for k in sample],
        "channel": [data["channels"].get(c, []) for c in channels],
    }
    result = dict(
        n=len(items),
        leaves=len(set(truth)),
        channels=len(set(channels)),
        channel_topics=sum(bool(v) for v in data["channels"].values()),
        youtube_categories=dict(Counter(v["category"] for v in videos.values())),
        fields={k: sum(bool(x) for x in v) for k, v in sources.items()},
        folds=[int((halves == i).sum()) for i in [0, 1]],
        unseen_author=int(unfamiliar.sum()),
        by_category={},
        variants={},
    )
    masks = {catalog["labels"][y]: actual == y for y in sorted(set(actual))}
    for name, mask in masks.items():
        result["by_category"][name] = dict(
            n=int(mask.sum()),
            channels=len(set(np.array(channels)[mask])),
            topics=sum(bool(z) for z, ok in zip(sources["video"], mask) if ok),
        )
    reserved = {parents[k] for k in catalog["excluded"]}
    original = {}

    def record(name, values):
        winner, gap = decisions(values, classes)
        assert np.array_equal(pred, winner) and (gap >= margin).all()
        result["variants"][name] = report = {"boosted": int((gap > margin).sum())}
        for threshold in ("standard", "conservative"):
            extra = select(winner, gap, policy[threshold])
            full = evaluate(truth, np.full(len(items), ""), extra, parents, catalog["excluded"])
            out = np.where(np.isin(extra, list(reserved)), "", extra)
            initial = original.setdefault(threshold, out)
            assert np.array_equal(out[initial != ""], initial[initial != ""])
            assert full["additional_usable"] == metrics(actual, out)
            report[threshold] = dict(
                accepted=full["additional_usable"],
                extra=metrics(actual[initial == ""], out[initial == ""]),
                review=full["review"],
                music=full["music_total"],
                leaks=full["music_leaks"],
                categories=sum(bool((out[m] != "").any()) for m in masks.values()),
                channels=len(set(np.array(channels)[out != ""])),
                unseen=metrics(actual[unfamiliar], out[unfamiliar]),
                folds=[metrics(actual[halves == i], out[halves == i]) for i in [0, 1]],
            )
            for label, mask in masks.items():
                result["by_category"][label].setdefault(name, {})[threshold] = metrics(
                    actual[mask], out[mask]
                )

    record("base", base)
    for mode in ("learned", "smoothed", "twofold"):
        ev = [{} for _ in items]
        for src, terms in sources.items():
            votes = learn(terms, channels, labels, len(classes), mode)
            single = [{src: v} if v is not None else {} for v in votes]
            record(mode + "_" + src, confirm(base, single, weights={src: 0.4}))
            if src != "category":
                for row, v in zip(ev, single):
                    row.update(v)
        record(mode + "_topics", confirm(base, ev, weights={"video": 0.4, "channel": 0.4}))
    return result


if __name__ == "__main__":
    os.umask(0o077)
    save(ROOT / "balanced-report.json", run())
