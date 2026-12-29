"""Evaluate confirmation only. Fit associations and cutoffs without test labels."""

import os
import argparse
from collections import defaultdict
import numpy as np
from research.offline.offline_video_context import ROOT, read, save, split, identity
from research.offline.offline_video_context import (
    POLICY,
    FROZEN,
    scores,
    vectors,
    decisions,
    confirm,
    _linear_decode,
    digest,
)
from research.offline.offline_compare import metrics
from research.offline.offline_youtube_topics import fold

TEST = ROOT / "priority-test"
SETTINGS = ROOT / "priority-policy.json"
GENERIC = {"Lifestyle (sociology)", "Hobby", "Knowledge", "Entertainment", "Society"}
VARIANTS = ("video", "reference", "weight", "specialist", "threshold", "generic", "all")


def topic_map(tags, channels, labels, width):
    results = {}
    for target_fold in (0, 1):
        table = defaultdict(lambda: defaultdict(list))
        for topics, c, y in zip(tags, channels, labels, strict=True):
            if fold(c) != target_fold:
                for t in sorted(set(topics)):
                    table[t][c].append(y)
        mapping = {}
        for t, per in table.items():
            n = len(per)
            if n < 3:
                continue
            vote = np.mean(
                [np.bincount(ys, minlength=width) / len(ys) for ys in per.values()],
                axis=0,
            )
            if vote.max() > 0.5:
                mapping[t] = ((vote * n + 1 / width) / (n + 1), n, float(vote.max()))
        results[target_fold] = mapping
    return results


def signal(tags, mapping, specialist, reduce_generic):
    available = [(t, *mapping[t]) for t in tags if t in mapping]
    if specialist:
        if len({int(vec.argmax()) for _, vec, _, _ in available}) != 1:
            return None
        available = [x for x in available if x[0] not in GENERIC and x[2] >= 5 and x[3] >= 0.80]
    if not available:
        return None
    # Shrink generic tags toward a uniform vote, even if they are the only signal.
    return np.mean(
        [
            0.25 * v + 0.75 / len(v) if reduce_generic and t in GENERIC else v
            for t, v, _, _ in available
        ],
        axis=0,
    )


def fields(path):
    sample = read(path / "balanced-sample.json")
    data = read(path / "balanced-api.json")
    videos = data["videos"]
    channels = [videos[v]["channel"] for v in sample]
    return (
        sample,
        channels,
        dict(
            video=[videos[v]["topics"] for v in sample],
            channel=[data["channels"].get(c, []) for c in channels],
        ),
    )


def calibrate(pred, gap, actual, classes, default):
    # At least ten accepted examples. Unsupported classes use the fixed threshold.
    cuts = {}
    for label in classes:
        mask = pred == label
        chosen = default
        for threshold in (
            0.64,
            0.70,
            0.75,
            0.80,
            0.83,
            0.86,
            0.90,
            0.93,
            0.95,
            0.97,
            0.99,
        ):
            if threshold < default:
                continue
            accepted = mask & (gap >= threshold)
            if accepted.sum() < 10:
                break
            if np.mean(actual[accepted] == label) >= 0.95:
                chosen = threshold
                break
            chosen = 0.95
        cuts[label] = chosen
    return cuts


def run(dev):
    from research.offline.offline_balanced_sample import rows, parents, catalog, old, ref

    config = read(FROZEN)
    assert digest(POLICY) == config["hierarchy_sha"]
    model = _linear_decode(read(POLICY)["long"]["raw"])
    classes = list(model["classes"])
    prior, channels0, source0 = fields(ROOT)
    sample, channels, sources = fields(ROOT if dev else TEST)
    trainrows = [r for r in rows if split(r) >= 2]
    items = list(sample.values())
    assert len(sample) == 1000 and all(split(x) == 0 and not ref(x) for x in items)
    if not dev:
        assert not set(sample) & (set(prior) | set(old))
        assert not set(map(identity, items)) & set(
            map(identity, list(prior.values()) + list(old.values()))
        )
    base = scores(
        model,
        [(t, a, parents[y]) for t, a, y in trainrows],
        vectors(trainrows),
        items,
        vectors(items),
    )
    pred, initial = decisions(base, classes)
    training_labels = [classes.index(parents[r[2]]) for r in prior.values()]
    mappings = {
        src: topic_map(tags, channels0, training_labels, len(classes))
        for src, tags in source0.items()
    }
    keys = ("standard", "conservative")
    policy = {} if dev else read(SETTINGS)
    margins = {"base": initial}
    support = {}
    for variant in VARIANTS:
        emphasis = variant in ("weight", "all")
        weights = dict(video=0.55, channel=0.20) if emphasis else dict(video=0.40, channel=0.40)
        evidence = []
        for i, c in enumerate(channels):
            pair = {}
            for src, tags in sources.items():
                if variant == "video" and src == "channel":
                    continue
                vec = signal(
                    tags[i],
                    mappings[src][fold(c)],
                    src == "channel" and variant in ("specialist", "all"),
                    variant in ("generic", "all"),
                )
                if vec is not None:
                    pair[src] = vec
            evidence.append(pair)
        support[variant] = sum("channel" in pair for pair in evidence)
        winner, gap = decisions(confirm(base, evidence, weights=weights), classes)
        assert np.array_equal(pred, winner) and (gap >= initial).all()
        margins[variant] = gap
    truth = np.array([r[2] for r in items])
    actual = np.array([parents[x] for x in truth])
    hold = {parents[y] for y in catalog["excluded"]}
    music = np.isin(truth, catalog["excluded"])
    unseen = ~np.isin(channels, channels0)
    labels = catalog["labels"]
    report = dict(
        n=len(sample),
        channels=len(set(channels)),
        new_channels=len(set(channels) - set(channels0)),
        new_videos=int(unseen.sum()),
        leaves=len(set(truth)),
        music=int(music.sum()),
        support=support,
        video_topics=sum(map(bool, sources["video"])),
        channel_topics=sum(map(bool, sources["channel"])),
        categories={labels[y]: int((actual == y).sum()) for y in classes},
        variants={},
        by_category={},
    )
    for key in keys:
        default = config[key]
        if dev:
            policy[key] = {
                name: calibrate(pred, margins[name], actual, classes, default)
                for name in ("threshold", "all")
            }
        refout = None
        for name, gap in margins.items():
            limits = policy[key].get(name, {})
            accepted = gap >= np.array([limits.get(x, default) for x in pred])
            review = accepted & np.isin(pred, list(hold))
            out = np.where(accepted & ~review, pred, "")
            if name == "reference":
                refout = out
            rec = dict(
                accepted=metrics(actual, out),
                review=int(review.sum()),
                leaks=int(((out != "") & music).sum()),
                unseen=metrics(actual[unseen], out[unseen]),
                boosted=int((gap > initial).sum()),
                covered=int(len(set(actual[out != ""]))),
                folds=[],
            )
            for f in (0, 1):
                subset = np.array([fold(c) == f for c in channels])
                rec["folds"].append(metrics(actual[subset], out[subset]))
            if refout is not None:
                rec["gained"] = metrics(actual[refout == ""], out[refout == ""])
                rec["lost"] = metrics(actual[out == ""], refout[out == ""])
            report["variants"].setdefault(name, {})[key] = rec
            for y in classes:
                mask = actual == y
                report["by_category"].setdefault(labels[y], {}).setdefault(name, {})[key] = metrics(
                    actual[mask], out[mask]
                )
    if dev:
        prior_result = read(ROOT / "balanced-report.json")
        for key in keys:
            assert (
                report["variants"]["reference"][key]["accepted"]
                == prior_result["variants"]["twofold_topics"][key]["accepted"]
            )
        if SETTINGS.exists():
            assert policy == read(SETTINGS)
        else:
            save(SETTINGS, policy)
    report["thresholds"] = {
        k: {
            mode: {labels[y]: v for y, v in cuts.items() if v != config[k]}
            for mode, cuts in arms.items()
        }
        for k, arms in policy.items()
    }
    save(ROOT / ("priority-dev.json" if dev else "priority-final.json"), report)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--calibrate", action="store_true")
    run(parser.parse_args().calibrate)
