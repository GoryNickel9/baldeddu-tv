"""No network. Only ordinary videos. Two mappings, one label-free and one cross-fitted."""

import hashlib
import os
from collections import defaultdict
import numpy as np
from research.offline.offline_video_context import (
    ROOT,
    CORPUS,
    POLICY,
    read,
    save,
    compare,
    confirm,
    _linear_decode,
)

MIN_CHANNELS = 3


def fold(channel):
    return hashlib.sha256(channel.encode()).digest()[0] % 2


def learn(terms, channels, labels, width, mode="learned"):
    """Exclude the entire held-out channel. Each remaining channel has unit weight."""
    table = defaultdict(lambda: defaultdict(list))
    for tags, c, y in zip(terms, channels, labels, strict=True):
        for tag in set(tags):
            table[tag][c].append(y)
    output = []
    for tags, held in zip(terms, channels, strict=True):
        votes = []
        for tag in sorted(set(tags)):
            rows = [
                np.bincount(ys, minlength=width) / len(ys)
                for c, ys in table[tag].items()
                if c != held and (mode != "twofold" or fold(c) != fold(held))
            ]
            if len(rows) >= MIN_CHANNELS:
                vote = np.mean(rows, axis=0)
                if vote.max() > 0.5:
                    # One pseudo-observation spread over all classes prevents zero-frequency certainty.
                    if mode in ("smoothed", "twofold"):
                        vote = (vote * len(rows) + 1 / width) / (len(rows) + 1)
                    votes.append(vote)
        output.append(np.mean(votes, axis=0) if votes else None)
    return output


def extension(targets, infer, evidence, base, cohorts, result):
    meta = read(ROOT / "meta-videos.json")
    snapshot = read(ROOT / "meta-snapshot.json")
    parents = read(CORPUS / "catalog.json")["parents"]
    classes = list(_linear_decode(read(POLICY)["long"]["raw"])["classes"])
    labels = [classes.index(parents[snapshot[k][2]]) for k in targets]
    channels = [meta[k]["channel"] for k in targets]
    sources = {
        "category": [[meta[k]["category"]] if meta[k].get("category") else [] for k in targets]
    }
    path = ROOT / "yt-topics.json"
    detail = {
        "api_available": path.exists(),
        "min_channels": MIN_CHANNELS,
        "sample": len(targets),
    }
    if path.exists():
        data = read(path)
        sources["video"] = [data["videos"].get(k, []) for k in targets]
        sources["channel_topic"] = [data["channels"].get(c, []) for c in channels]
        detail["returned"] = {k: len(v) for k, v in data.items()}
        detail["channels_with_topics"] = sum(bool(v) for v in data["channels"].values())
    detail["coverage"] = {}
    result["youtube"] = detail
    names = sorted({t for rows in sources.values() for tags in rows for t in tags})
    pool = dict(zip(names, infer([(t, "", "") for t in names])))
    output = {}
    for f in (0, 1):
        cohorts["fold_" + str(f)] = np.array([fold(c) == f for c in channels])
    for mode in ("semantic", "learned", "smoothed", "twofold"):
        signals = [{} for _ in targets]
        for name, rows in sources.items():
            present = np.array(list(map(bool, rows)))
            cohorts["has_" + name] = present
            info = detail["coverage"].setdefault(
                name,
                dict(
                    available=int(present.sum()),
                    distinct=len({t for tags in rows for t in tags}),
                ),
            )
            if not present.any():
                continue
            if mode == "semantic":
                votes = [
                    np.mean([pool[t] for t in tags], axis=0) if tags else None for tags in rows
                ]
            else:
                votes = learn(rows, channels, labels, len(classes), mode)
            info[mode] = sum(v is not None for v in votes)
            single = []
            for row, vec in zip(signals, votes, strict=True):
                single.append({name: vec} if vec is not None else {})
                if vec is not None and name != "category":
                    row[name] = vec
            output[mode + "_" + name] = confirm(base, single, weights={name: 0.4})
        if any(signals):
            output[mode + "_topics"] = confirm(
                base, signals, weights={"video": 0.4, "channel_topic": 0.4}
            )
    return output


if __name__ == "__main__":
    os.umask(0o077)
    result = compare(confirmation=True, extension=extension)
    frozen = read(ROOT / "confirm-comparison.json")
    for name, old in frozen["variants"].items():
        for key in ("standard", "conservative"):
            if any(
                result["variants"][name][key][k] != v for k, v in old[key].items() if k != "groups"
            ):
                raise ValueError("Reference changed")
    save(ROOT / "youtube-comparison.json", result)
