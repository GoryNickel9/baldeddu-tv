"""Offline confirmation on the original video sample. No new external requests."""

from collections import Counter
import os
from textwrap import wrap

import numpy as np
from research.offline.offline_video_context import ROOT, WEIGHTS, compare, confirm, read, save

# Same exponent per video source as the short metadata summary.
CONTEXT_WEIGHTS = {**WEIGHTS, "chapters": WEIGHTS["metadata"]}


def fields(v):
    raw = {"category": v.get("category", ""), "description": v.get("description", "")}
    for name in ("tags", "hashtags", "chapters"):
        raw[name] = " ".join(dict.fromkeys(v.get(name, [])))
    return {k: wrap(s, 160, break_on_hyphens=False) for k, s in raw.items() if s.strip()}


def extension(targets, infer, evidence, base, cohorts, result):
    data = read(ROOT / "extended-input.json")
    if set(data) != set(targets) or any("error" in data[k] for k in targets):
        raise ValueError("Requires complete ordinary-video sample")
    rows = [fields(data[k]) for k in targets]
    texts = sorted({t for row in rows for seq in row.values() for t in seq})
    pool = dict(zip(texts, infer([(t, "", "") for t in texts])))
    chapters = np.array(["chapters" in row for row in rows])
    cohorts["with_chapters"] = chapters
    cohorts["without_chapters"] = ~chapters
    result["extended"] = dict(
        weights=CONTEXT_WEIGHTS,
        fields=Counter(k for row in rows for k in row),
        origins=Counter(v["origin"] for v in data.values()),
        titles=sum(len(v["chapters"]) for v in data.values()),
        categories=Counter(v["category"] for v in data.values()),
    )
    signals = []
    for row, old in zip(rows, evidence):
        # Each field counts once, independent of how many text chunks it contains.
        means = {k: np.mean([pool[t] for t in seq], axis=0) for k, seq in row.items()}
        side = {}
        if "channel" in old:
            side["channel"] = old["channel"]
        if "chapters" in means:
            side["chapters"] = means.pop("chapters")
        if means:
            side["metadata"] = np.mean(list(means.values()), axis=0)
        signals.append(side)
    arms = {
        "extended_only": ("metadata",),
        "chapters_only": ("chapters",),
        "extended_chapters": ("metadata", "chapters"),
        "extended_channel": ("metadata", "channel"),
        "extended_full": tuple(CONTEXT_WEIGHTS),
    }
    return {
        name: confirm(
            base,
            [{k: r[k] for k in keys if k in r} for r in signals],
            weights=CONTEXT_WEIGHTS,
        )
        for name, keys in arms.items()
    }


if __name__ == "__main__":
    os.umask(0o077)
    result = compare(confirmation=True, extension=extension)
    previous = read(ROOT / "confirm-comparison.json")
    for name, old in previous["variants"].items():
        for key in ("standard", "conservative"):
            record = result["variants"][name][key]
            if any(record[k] != v for k, v in old[key].items() if k != "groups"):
                raise ValueError("Reference comparison changed")
    save(ROOT / "extended-comparison.json", result)
