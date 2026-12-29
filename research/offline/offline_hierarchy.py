"""Isolated hierarchy evaluation. No production imports, publishing or API requests."""

import argparse
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

import numpy as np
from research.offline.offline_compare import (
    ROOT,
    CORPUS,
    dataset,
    vectors,
    split,
    future_rows,
    TARGET,
    fit,
    _linear_decode,
    _topic_local,
    decisions,
    independent,
    semantic,
    calibrate,
    metrics,
)

MIN_SUPPORT = 30
POLICY = ROOT / "hierarchy.frozen.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parent_of(values, parents):
    return np.asarray([parents.get(x, "") for x in values])


def scores(model, train_rows, train_vectors, items, item_vectors):
    labels = {code: i for i, code in enumerate(model["classes"])}
    ids = [labels[row[2]] for row in train_rows]
    tf = independent(model, items)
    e5 = semantic(train_vectors, ids, item_vectors, len(labels))
    return (tf + e5) / 2


def select(pred, margin, cut):
    if cut is None:
        return np.full(len(pred), "")
    return np.where(margin >= cut, pred, "")


def conditional(children, child_scores, accepted, parents):
    """Only compare siblings within an accepted parent. Never promote a tie."""
    keys = np.asarray(children)
    families = parent_of(keys, parents)
    labels = np.full(len(accepted), "", dtype=keys.dtype)
    margins = np.zeros(len(accepted))
    for group in set(accepted) - {""}:
        mask = accepted == group
        columns = families == group
        if not columns.any():
            continue
        selected = child_scores[mask][:, columns]
        # Absolute margin retains evidence against children of the other groups.
        alternatives = np.column_stack((selected, np.zeros(len(selected))))
        sorted_scores = np.sort(alternatives, axis=1)
        labels[mask] = keys[columns][selected.argmax(axis=1)]
        margins[mask] = sorted_scores[:, -1] - sorted_scores[:, -2]
    return labels, margins


def adaptive(root, leaf, old, support, parents):
    # Reuse a direct rule-assisted prediction only if supported and consistent.
    out = []
    for group, sub, direct in zip(root, leaf, old):
        if sub and support.get(sub, 0) >= MIN_SUPPORT:
            out.append(sub)
        elif (
            direct
            and support.get(direct, 0) >= MIN_SUPPORT
            and (not group or parents[direct] == group)
        ):
            out.append(direct)
        else:
            out.append("")
    return np.where(np.asarray(out) != "", parent_of(out, parents), root), np.asarray(out)


def summarize(truth, parent, leaf, parents, excluded):
    actual = parent_of(truth, parents)
    assert all(not c or parents[c] == p for p, c in zip(parent, leaf))
    restricted = {parents[k] for k in excluded}
    # A parent alone cannot distinguish a banned subtopic from its siblings.
    review = np.isin(parent, list(restricted)) & (leaf == "")
    blocked = np.isin(leaf, list(excluded))
    usable = (parent != "") & ~review & ~blocked
    banned = np.isin(truth, list(excluded))
    return dict(
        category=metrics(actual, parent),
        subcategory=metrics(truth, leaf),
        broad_only=int(((leaf == "") & (parent != "")).sum()),
        abstained=int((parent == "").sum()),
        review=int(review.sum()),
        blocked=int(blocked.sum()),
        usable=int(usable.sum()),
        usable_correct=int((usable & (parent == actual)).sum()),
        music_total=int(banned.sum()),
        music_leaks=int((banned & usable).sum()),
        false_blocks=int((~banned & blocked).sum()),
    )


def run(kind, rows, catalog, bundle, future):
    parents = catalog["parents"]
    source = ROOT / (kind + ".frozen.json")
    frozen = json.loads(source.read_bytes())
    flat = _linear_decode(frozen["raw"])
    groups = np.asarray([split(r) for r in rows])
    training = [r for g, r in zip(groups, rows) if g >= 2]
    broad_train = [(t, a, parents[y]) for t, a, y in training]
    if future is None:
        bundle[kind] = dict(
            raw=fit(broad_train, kind),
            sha=digest(source),
            support=dict(Counter(r[2] for r in training)),
        )
    policy = bundle[kind]
    if policy["sha"] != digest(source):
        raise ValueError("Reference changed")
    if future is not None and not future:
        return {"test": 0}
    model = _linear_decode(policy["raw"])
    assert len(model["classes"]) == len(set(parents.values()))
    matrix = vectors(rows)
    if future is None:
        items = [r for g, r in zip(groups, rows) if g < 2]
        x = matrix[groups < 2]
        cal = groups[groups < 2] == 1
    else:
        items = future
        x = vectors(items)
        cal = np.zeros(len(items), dtype=bool)
    test = ~cal
    actual = np.asarray([r[2] for r in items])
    reference = np.asarray([_topic_local(frozen["rules"], r[0], r[1], flat) or "" for r in items])
    top_scores = scores(model, broad_train, matrix[groups >= 2], items, x)
    child_scores = scores(flat, training, matrix[groups >= 2], items, x)
    pred, margins = decisions(top_scores, model["classes"])
    if future is None:
        policy["parent_cut"] = calibrate(
            pred[cal], margins[cal], parent_of(actual[cal], parents), TARGET[kind]
        )
    category = select(pred, margins, policy["parent_cut"])
    child, gaps = conditional(flat["classes"], child_scores, category, parents)
    if future is None:
        policy["child_cut"] = calibrate(child[cal], gaps[cal], actual[cal], TARGET[kind])
    fine = select(child, gaps, policy["child_cut"])
    models = {
        "reference": (parent_of(reference, parents), reference),
        "category_only": (category, np.full(len(items), "")),
        "hierarchical": (category, fine),
        "adaptive": adaptive(category, fine, reference, policy["support"], parents),
    }
    results = {
        name: summarize(actual[test], p[test], s[test], parents, catalog["excluded"])
        for name, (p, s) in models.items()
    }
    return dict(
        train=len(training),
        calibration=int(cal.sum()),
        test=int(test.sum()),
        parent_cut=policy["parent_cut"],
        child_cut=policy["child_cut"],
        eligible=sum(n >= MIN_SUPPORT for n in policy["support"].values()),
        models=results,
    )


def save(path, doc):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--future", type=Path)
    args = parser.parse_args()
    catalog = json.loads((CORPUS / "catalog.json").read_bytes())
    files = ("catalog.json", "history.json", "shorts/history.json", "topics.examples.json")
    snapshot = {name: digest(CORPUS / name) for name in files}
    bundle = json.loads(POLICY.read_bytes()) if args.future else dict(snapshot=snapshot)
    if bundle["snapshot"] != snapshot:
        raise ValueError("Corpus changed")
    report = {}
    for kind, rows in dataset().items():
        future = future_rows(args.future, kind, rows) if args.future else None
        report[kind] = run(kind, rows, catalog, bundle, future)
        print(kind, report[kind]["test"], flush=True)
    if not args.future:
        baseline = json.loads((ROOT / "comparison.json").read_bytes())
        for kind, stats in report.items():
            ref = stats["models"]["reference"]["subcategory"]
            assert ref == baseline[kind]["models"]["reference"]
        save(POLICY, bundle)
    save(ROOT / ("hierarchy.future.json" if args.future else "hierarchy.json"), report)
