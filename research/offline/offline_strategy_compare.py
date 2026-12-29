"""Calibrate on fixed folds and report anonymous category and exact leaf decisions."""

import argparse
import os
import numpy as np
from research.offline.offline_joint_compare import (
    LAB,
    read,
    combine,
    choice,
    filter_votes,
    calibrate,
    metrics,
)
from research.offline.offline_video_context import save

POLICY = LAB / "strategy-cuts.json"


def reliability(pred, truth, classes):
    valid = pred != ""
    global_rate = (1 + np.sum((pred == truth) & valid)) / (2 + valid.sum())
    values = []
    for label in classes:
        mask = pred == label
        values.append(((truth[mask] == label).sum() + 20 * global_rate) / (mask.sum() + 20))
    return np.array(values)


def dynamic_weights(j, t, truth, classes):
    a, b = [reliability(choice(x, classes)[0], truth, classes) for x in (j, t)]
    # Precision odds, bounded to prevent any one source taking over.
    odds_a = a / (1 - a)
    odds_b = b / (1 - b)
    return np.clip(odds_a / (odds_a + odds_b), 0.2, 0.9)


def category_scores(j, t, w, classes):
    has = t.sum(axis=1) > 0
    fixed = combine(j, t, has)
    weighted = w * j + (1 - w) * t
    weighted /= weighted.sum(axis=1, keepdims=True)
    weighted[~has] = j[~has]
    a = choice(j, classes)[0]
    b = choice(t, classes)[0]
    agree = (a == b) & (a != "") & has
    return dict(
        joint=j,
        blend=fixed,
        mutual=fixed * agree[:, None],
        dynamic=weighted,
        dynamic_mutual=weighted * agree[:, None],
    )


def conditional(scores, leaves, parent, families, *, parent_by_leaf=None):
    # Only route through a predicted, accepted parent. Never use the true branch.
    if parent_by_leaf is None:
        from research.offline.offline_balanced_sample import parents as parent_by_leaf
    masked = np.where(families[None, :] == parent[:, None], scores, 0.0)
    pred, gap = choice(masked, leaves)
    assert all(not x or parent_by_leaf[x] == y for x, y in zip(pred, parent))
    return pred, gap


def process(data, name, policy):
    from research.offline.offline_balanced_sample import parents, catalog, RESERVED

    classes = data["classes"]
    leaves = data["leaves"]
    family = np.array([parents[x] for x in leaves])
    mask = data["block"] == name
    actual = data["actual"][mask]
    truth = np.array([parents[x] for x in actual])
    unseen = data["unseen"][mask]
    music = np.isin(actual, catalog["excluded"])
    j, t = data["joint"][mask], data["thematic"][mask]
    fit = name == "cal"
    weights = np.array([policy["weights"][c] for c in classes])
    predictions = category_scores(j, t, weights, classes)
    result = dict(
        n=len(actual),
        music=int(music.sum()),
        unseen=int(unseen.sum()),
        categories=len(set(truth)),
        leaves=len(set(actual)),
        agreement_candidates=int((predictions["mutual"].sum(axis=1) > 0).sum()),
        category={},
        leaf={},
    )
    labels = catalog["labels"]

    def measure(arm, level, p, g):
        target = truth if level == "category" else actual
        params = policy[level]
        if fit:
            params[arm] = calibrate(p, g, target)
        rec = dict(cut=params[arm])
        for setting, cut in (("calibrated", params[arm]), ("fixed", 0.83)):
            out, hold = filter_votes(p, g, cut)
            chosen = out != ""
            rec[setting] = dict(
                accepted=metrics(target, out),
                music_leaks=int(np.sum(music & chosen)),
                held=hold,
                unseen=metrics(target[unseen], out[unseen]),
                covered=len(set(truth[chosen])),
                by_category={
                    labels[c]: metrics(target[truth == c], out[truth == c]) for c in classes
                },
            )
            if level == "leaf":
                rec[setting]["wrong_branch"] = sum(
                    1 for y, x in zip(truth, out) if x and parents[x] != y
                )
        result[level][arm] = rec
        return filter_votes(p, g, params[arm])[0]

    direct, gap = choice(data["direct"][mask], leaves)
    direct = np.where(np.isin(direct, [k for k, y in parents.items() if y in RESERVED]), "", direct)
    measure("direct", "leaf", direct, gap)
    for arm, values in predictions.items():
        p, g = choice(values, classes)
        out = measure(arm, "category", p, g)
        child, margin = conditional(data["siblings"][mask], leaves, out, family)
        accepted = measure(arm, "leaf", child, margin)
        assert not np.any((out == "") & (accepted != ""))
        result["leaf"][arm]["parent_only"] = int(((out != "") & (accepted == "")).sum())
        if arm in ("joint", "blend"):
            baseline = read(LAB / "report.json")
            assert policy["category"][arm] == baseline["policy"]["cuts"][arm]["threshold"]
            if not fit:
                assert (
                    metrics(truth, out) == baseline[name]["variants"][arm]["calibrated"]["accepted"]
                )
    return result


def main(fit):
    from research.offline.offline_balanced_sample import parents

    with np.load(LAB / "strategy-input.npz", allow_pickle=False) as data:
        if fit:
            m = data["block"] == "weight"
            truth = np.array([parents[x] for x in data["actual"][m]])
            w = dynamic_weights(data["joint"][m], data["thematic"][m], truth, data["classes"])
            policy = dict(
                weights=dict(zip(data["classes"].tolist(), w.tolist())),
                category={},
                leaf={},
            )
            cal = process(data, "cal", policy)
            if POLICY.exists():
                assert read(POLICY) == policy
            else:
                save(POLICY, policy)
            save(LAB / "strategy-cal.json", cal)
            print(policy["category"], policy["leaf"])
        else:
            policy = read(POLICY)
            report = dict(policy=policy)
            for name in ("prior", "fresh"):
                report[name] = process(data, name, policy)
            save(LAB / "strategy-report.json", report)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--fit", action="store_true")
    main(parser.parse_args().fit)
