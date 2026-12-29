"""Private thresholds experiment. Run next to offline_compare.py in the isolated lab."""

import argparse
import hashlib
import json
import os
from pathlib import Path

import numpy as np
from research.offline.offline_compare import (
    ROOT,
    CORPUS,
    TARGET,
    dataset,
    vectors,
    split,
    future_rows,
    independent,
    semantic,
    decisions,
    metrics,
    _linear_decode,
    _topic_local,
)

LEVELS = ("category", "subcategory")
MINIMUMS = (30, 10)


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pick(pred, margin, truth, minimum, target):
    """Scan all ties together. Only the calibration partition is passed here."""
    for threshold in np.arange(1, 101) / 100:
        keep = margin >= threshold
        if keep.sum() < minimum:
            break
        if (pred[keep] == truth[keep]).mean() >= target:
            return float(threshold)
    return None


def learn(pred, margin, truth, parents, global_cut, minimum, target):
    policy = {"uniform": global_cut}
    for level in LEVELS:
        groups = np.array([parents[k] for k in pred]) if level == "category" else pred
        rules = {}
        for group in np.unique(groups):
            mask = groups == group
            inherited = global_cut
            if level == "subcategory":
                inherited = policy["category"].get(parents[group], {}).get("cut", global_cut)
            cut = pick(pred[mask], margin[mask], truth[mask], minimum, target)
            if cut is None:
                # A measurable failure at the inherited cut vetoes that group.
                if inherited is None or (margin[mask] >= inherited).sum() < minimum:
                    continue
            accepted = mask & (margin >= (cut if cut is not None else 2))
            rules[str(group)] = dict(
                cut=cut,
                inherited=inherited,
                n=int(mask.sum()),
                accepted=int(accepted.sum()),
                correct=int((pred[accepted] == truth[accepted]).sum()),
            )
        policy[level] = rules
    return policy


def choose(pred, margin, parents, policy, level):
    result = []
    for key, score in zip(pred, margin):
        cut = policy["uniform"]
        if level != "uniform":
            cut = policy["category"].get(parents[key], {}).get("cut", cut)
        if level == "subcategory":
            cut = policy["subcategory"].get(key, {}).get("cut", cut)
        result.append(key if cut is not None and score >= cut else "")
    return np.asarray(result)


def summarize(truth, predicted, reference, uniform):
    stats = metrics(truth, predicted)
    fallback = np.where(reference == "", predicted, reference)
    extra = reference == ""
    stats.update(
        errors=stats["local"] - stats["correct"],
        additional=metrics(truth[extra], predicted[extra]),
        fallback=metrics(truth, fallback),
        gained=metrics(truth[uniform == ""], predicted[uniform == ""]),
        lost=metrics(truth[predicted == ""], uniform[predicted == ""]),
    )
    return stats


def evaluate(kind, rows, catalog, policies, later=None):
    if later is not None and not later:
        return {"test": 0}
    path = ROOT / (kind + ".frozen.json")
    frozen = json.loads(path.read_bytes())
    model = _linear_decode(frozen["raw"])
    classes = model["classes"]
    parents = catalog["parents"]
    if later is None:
        policies[kind] = {"sha256": fingerprint(path), "models": {}}
    elif policies[kind]["sha256"] != fingerprint(path):
        raise ValueError("Frozen classifier changed")
    groups = np.asarray([split(r) for r in rows])
    matrix = vectors(rows)
    labels = [classes.index(r[2]) for r, g in zip(rows, groups) if g >= 2]
    if later is None:
        items = [r for r, g in zip(rows, groups) if g < 2]
        x = matrix[groups < 2]
        cal = groups[groups < 2] == 1
    else:
        items = later
        x = vectors(items)
        cal = np.zeros(len(items), dtype=bool)
    test = ~cal
    actual = np.asarray([r[2] for r in items])
    truth = actual[test]
    base = np.asarray([_topic_local(frozen["rules"], r[0], r[1], model) or "" for r in items])[test]
    report = dict(
        test=len(truth), calibration=int(cal.sum()), reference=metrics(truth, base), models={}
    )
    tf = independent(model, items)
    e5 = semantic(matrix[groups >= 2], labels, x, len(classes))
    for name, scores in (("tfidf", tf), ("e5", e5), ("ensemble", (tf + e5) / 2)):
        pred, margin = decisions(scores, classes)
        cut = frozen["thresholds"][name]
        if later is None:
            if pick(pred[cal], margin[cal], actual[cal], 30, TARGET[kind]) != cut:
                raise ValueError("Uniform threshold mismatch")
            policies[kind]["models"][name] = {
                str(n): learn(pred[cal], margin[cal], actual[cal], parents, cut, n, TARGET[kind])
                for n in MINIMUMS
            }
        pred, margin = pred[test], margin[test]
        uniform = np.where(margin >= (2 if cut is None else cut), pred, "")
        stats = {"uniform": summarize(truth, uniform, base, uniform)}
        for minimum in MINIMUMS:
            policy = policies[kind]["models"][name][str(minimum)]
            for level in LEVELS:
                decision = choose(pred, margin, parents, policy, level)
                entry = summarize(truth, decision, base, uniform)
                group_ids = np.asarray([parents[k] for k in pred]) if level == "category" else pred
                entry["groups"] = {}
                for group, rule in policy[level].items():
                    mask = group_ids == group
                    entry["groups"][group] = dict(
                        label=catalog["labels"][group],
                        rule=rule,
                        observed=metrics(truth[mask], decision[mask]),
                        uniform=metrics(truth[mask], uniform[mask]),
                    )
                stats[level + str(minimum)] = entry
        report["models"][name] = stats
    return report


def save(name, value):
    path = ROOT / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--future", type=Path)
    args = parser.parse_args()
    catalog = json.loads((CORPUS / "catalog.json").read_bytes())
    policies = json.loads((ROOT / "thresholds.frozen.json").read_bytes()) if args.future else {}
    output = {}
    for kind, rows in dataset().items():
        future = future_rows(args.future, kind, rows) if args.future else None
        output[kind] = evaluate(kind, rows, catalog, policies, future)
        print(kind, output[kind]["test"])
    if not args.future:
        baseline = json.loads((ROOT / "comparison.json").read_bytes())
        for kind, report in output.items():
            for name, result in report["models"].items():
                for key in ("n", "local", "correct"):
                    if result["uniform"][key] != baseline[kind]["models"][name][key]:
                        raise ValueError("Reference results changed")
        save("thresholds.frozen.json", policies)
    save("thresholds.future.json" if args.future else "thresholds.json", output)
