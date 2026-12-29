"""Video-only shadow evaluation. No model training, no production writes."""

import argparse
import json
import os
from pathlib import Path

import numpy as np
from research.offline.offline_compare import (
    _linear_decode,
    _topic_local,
    calibrate,
    decisions,
    future_rows,
    metrics,
    split,
    vectors,
)
from research.offline.offline_hierarchy import (
    ROOT,
    CORPUS,
    POLICY,
    digest,
    parent_of,
    scores,
    select,
    summarize,
    save,
)
from scripts.topics_linear import samples

FROZEN = ROOT / "fallback.long.frozen.json"


def evaluate(truth, reference, extra, parents, excluded):
    empty = reference == ""
    if len(extra) != int(empty.sum()):
        raise ValueError("General predictions must cover only abstentions")
    assigned = iter(extra)
    combined = np.array([parents[code] if code else next(assigned) for code in reference])
    result = summarize(truth, combined, reference, parents, excluded)
    target = parent_of(truth[empty], parents)
    result["additional"] = metrics(target, extra)
    restricted = {parents[k] for k in excluded}
    allowed = np.where(np.isin(extra, list(restricted)), "", extra)
    result["additional_usable"] = metrics(target, allowed)
    usable = iter(allowed)
    final = np.array([parents[code] if code else next(usable) for code in reference])
    result["after_review_hold"] = metrics(parent_of(truth, parents), final)
    assert np.array_equal(combined[~empty], parent_of(reference[~empty], parents))
    assert result["category"]["local"] == int((~empty).sum()) + result["additional"]["local"]
    return result


def compare(future_path):
    catalog = json.loads((CORPUS / "catalog.json").read_bytes())
    examples = json.loads((CORPUS / "topics.examples.json").read_bytes())
    bundle = json.loads(POLICY.read_bytes())
    raw_path = ROOT / "long.frozen.json"
    if digest(raw_path) != bundle["long"]["sha"] or any(
        digest(CORPUS / f) != bundle["snapshot"][f]
        for f in ("catalog.json", "history.json", "topics.examples.json")
    ):
        raise ValueError("Frozen snapshot changed")
    raw = json.loads(raw_path.read_bytes())
    model = _linear_decode(raw["raw"])
    broad = _linear_decode(bundle["long"]["raw"])
    parents, excluded = catalog["parents"], catalog["excluded"]
    rows = samples(CORPUS, catalog, examples, "long")
    group = np.array([split(r) for r in rows])
    training = [(t, a, parents[y]) for (t, a, y), g in zip(rows, group) if g >= 2]
    embedding = vectors(rows)
    if future_path:
        policy = json.loads(FROZEN.read_bytes())
        if digest(POLICY) != policy["hierarchy_sha"]:
            raise ValueError("Threshold source changed")
        items = future_rows(future_path, "long", rows)
        if not items:
            return dict(test=0)
        x = vectors(items)
        cal = np.zeros(len(items), dtype=bool)
    else:
        items = [r for g, r in zip(group, rows) if g < 2]
        x = embedding[group < 2]
        cal = group[group < 2] == 1
    truth = np.array([r[2] for r in items])
    base = np.array([_topic_local(raw["rules"], r[0], r[1], model) or "" for r in items])
    empty = base == ""
    pred = np.array([], dtype=str)
    margins = np.array([])
    if empty.any():
        uncertain = [r for r, flag in zip(items, empty) if flag]
        pred, margins = decisions(
            scores(broad, training, embedding[group >= 2], uncertain, x[empty]), broad["classes"]
        )
    if not future_path:
        # Fixed comparison point plus a conservative cutoff calibrated only on missed videos.
        train_mask = cal[empty]
        target = metrics(parent_of(truth[cal], parents), parent_of(base[cal], parents))["agreement"]
        conservative = calibrate(
            pred[train_mask],
            margins[train_mask],
            parent_of(truth[cal & empty], parents),
            max(0.95, target or 0),
        )
        old = bundle["long"]["parent_cut"]
        policy = dict(
            hierarchy_sha=digest(POLICY),
            target=max(0.95, target or 0),
            standard=old,
            conservative=max(old, conservative) if conservative is not None else None,
        )
    test = ~cal
    actual, original = truth[test], base[test]
    base_result = summarize(actual, parent_of(original, parents), original, parents, excluded)
    if not future_path:
        historical = json.loads((ROOT / "hierarchy.json").read_bytes())
        if base_result != historical["long"]["models"]["reference"]:
            raise ValueError("Reference mismatch")
    out = dict(test=len(actual), reference=base_result, policy=policy)
    for name in ("standard", "conservative"):
        extra = select(pred[test[empty]], margins[test[empty]], policy[name])
        out[name] = evaluate(actual, original, extra, parents, excluded)
        assert out[name]["subcategory"] == base_result["subcategory"]
    if not future_path:
        save(FROZEN, policy)
    return out


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--future", type=Path)
    args = parser.parse_args()
    result = compare(args.future)
    save(ROOT / ("fallback.long.future.json" if args.future else "fallback.long.json"), result)
    print("Evaluated videos", result["test"])
