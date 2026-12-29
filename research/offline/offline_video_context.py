"""Offline ordinary-video fallback. All public information is read from static files."""

import argparse
import json
import os
import re
from pathlib import Path

import numpy as np
from research.offline.offline_compare import identity, metrics
from research.offline.offline_video_fallback import (
    ROOT,
    CORPUS,
    POLICY,
    FROZEN,
    digest,
    split,
    select,
    decisions,
    evaluate,
    samples,
    parent_of,
    save,
    vectors,
    scores,
    _linear_decode,
    _topic_local,
)

WEIGHTS = {"metadata": 0.4, "channel": 0.35}
MIN_UPLOADS, MAX_UPLOADS = 10, 20


def read(path):
    return json.loads(path.read_bytes())


def describe(video):
    keywords = dict.fromkeys(video.get("hashtags", []) + video.get("tags", []))
    return " ".join(
        (
            video.get("category", ""),
            " ".join(keywords)[:64],
            video.get("description", ""),
        )
    ).strip()[:160]


def uploads(channel, target, forbidden_ids, forbidden_titles):
    titles = channel.get("titles", {})
    # The public videos tab is newest first. If absent, only snapshot context is known.
    older = target not in titles
    seen = set(forbidden_titles)
    result = []
    for key, title in titles.items():
        if key == target:
            older = True
            continue
        token = identity((title,))
        if (
            not older
            or not token
            or key in forbidden_ids
            or token in seen
            or re.search(r"#shorts?\b", title, re.I)
        ):
            continue
        result.append(title)
        seen.add(token)
        if len(result) == MAX_UPLOADS:
            break
    if len(result) < MIN_UPLOADS:
        return []
    if channel.get("description"):
        result.append(channel["description"][:160])
    return result


def combine(base, evidence, weights=WEIGHTS):
    """Fixed score product. Missing context is neutral, never renormalize untouched rows."""
    out = base.copy()
    for i, sources in enumerate(evidence):
        if sources:
            row = base[i].copy()
            for name, vec in sources.items():
                row *= np.maximum(vec, 1e-8) ** weights[name]
            out[i] = row / row.sum()
    if not np.isfinite(out).all():
        raise ValueError("Invalid score")
    return out


def confirm(base, evidence, require_both=False, weights=WEIGHTS):
    """Reward strict agreement only. Preserve the winner and every accepted margin."""
    if len(evidence) != len(base):
        raise ValueError("Missing evidence row")
    filtered = []
    for row, sources in zip(base, evidence):
        winner = int(row.argmax())
        votes = {}
        if np.count_nonzero(row == row[winner]) == 1:
            for name, vec in sources.items():
                if vec.argmax() == winner and np.count_nonzero(vec == vec[winner]) == 1:
                    votes[name] = vec
        filtered.append({} if require_both and votes.keys() != weights.keys() else votes)
    candidate = combine(base, filtered, weights)
    labels = np.arange(base.shape[1])
    before, margin = decisions(base, labels)
    after, boosted = decisions(candidate, labels)
    use = (before == after) & (boosted > margin)
    return np.where(use[:, None], candidate, base)


def compare(future=None, confirmation=False, extension=None):
    catalog = read(CORPUS / "catalog.json")
    examples = read(CORPUS / "topics.examples.json")
    snapshot = read(ROOT / "meta-snapshot.json")
    policy, bundle = read(FROZEN), read(POLICY)
    raw_path = ROOT / "long.frozen.json"
    if (
        digest(POLICY) != policy["hierarchy_sha"]
        or digest(raw_path) != bundle["long"]["sha"]
        or any(
            digest(CORPUS / f) != bundle["snapshot"][f]
            for f in ("catalog.json", "history.json", "topics.examples.json")
        )
    ):
        raise ValueError("Model or training data changed")
    parents, excluded = catalog["parents"], catalog["excluded"]
    rows = samples(CORPUS, catalog, examples, "long")
    used = set(map(identity, rows))
    blocked = set(examples["long"])
    source = snapshot
    if future:
        current = read(future)
        if current["owner"] != examples["owner"]:
            raise ValueError("Wrong account")
        blocked.update(snapshot)
        used.update(map(identity, snapshot.values()))
        source = current["long"]
    test = {}
    unknown = 0
    for vid, row in source.items():
        if vid in blocked or identity(row) in used:
            continue
        if row[2] not in parents:
            unknown += 1
            continue
        test[vid] = row
        used.add(identity(row))
    if not future and len(test) != len(snapshot):
        raise ValueError("Invalid snapshot")
    result = dict(test=len(test), unknown_label=unknown, weights=WEIGHTS)
    if not test:
        return result
    raw = read(raw_path)
    model = _linear_decode(raw["raw"])
    broad = _linear_decode(bundle["long"]["raw"])
    items = list(test.values())
    truth = np.array([r[2] for r in items])
    reference = np.array([_topic_local(raw["rules"], t, a, model) or "" for t, a, _ in items])
    empty = reference == ""
    result["unresolved"] = int(empty.sum())
    if not empty.any():
        return result
    group = np.array([split(r) for r in rows])
    training = [(t, a, parents[y]) for (t, a, y), g in zip(rows, group) if g >= 2]
    tv = vectors(rows)[group >= 2]
    authors = {r[1].casefold().strip() for r in training}
    targets = [k for k, flag in zip(test, empty) if flag]
    unseen = np.array([test[k][1].casefold().strip() not in authors for k in targets])
    videos, channels = (read(ROOT / f"meta-{name}.json") for name in ("videos", "channels"))
    lookup = {v: cid for cid, c in channels.items() for v in c.get("titles", {})}
    forbidden_ids = set(snapshot) | set(test) | (set(source) - blocked)
    forbidden_titles = {
        identity((r[0][:160],)) for r in list(snapshot.values()) + list(test.values())
    }
    contexts = []
    ordered = 0
    profiled = set()
    for vid in targets:
        v = videos.get(vid, {})
        cid = v.get("channel") or lookup.get(vid)
        chan = channels.get(cid, {})
        info = describe(v)
        other = uploads(chan, vid, forbidden_ids, forbidden_titles)
        entry = {}
        if info:
            entry["metadata"] = [info]
        if other:
            entry["channel"] = other
            profiled.add(cid)
            ordered += int(vid in chan["titles"])
        contexts.append(entry)
    result["sources"] = dict(
        ordered=ordered,
        distinct_profiles=len(profiled),
        **{key: sum(key in c for c in contexts) for key in WEIGHTS},
        **{
            key: sum(bool(videos.get(k, {}).get(key)) for k in targets)
            for key in ("tags", "category", "description", "hashtags")
        },
    )

    def infer(batch):
        return scores(broad, training, tv, batch, vectors(batch))

    base = infer([test[k] for k in targets])
    texts = sorted({t for c in contexts for seq in c.values() for t in seq})
    pool = dict(zip(texts, infer([(t, "", "") for t in texts]))) if texts else {}
    evidence = [
        {k: np.mean([pool[t] for t in seq], axis=0) for k, seq in c.items()} for c in contexts
    ]
    actual = parent_of(truth[empty], parents)
    both = np.array([len(c) == 2 for c in contexts])
    cohorts = dict(
        all=np.ones(len(targets), dtype=bool),
        unseen=unseen,
        paired=both,
        paired_unseen=both & unseen,
    )
    result["variants"] = {}
    baseline = {}
    variants = [
        ("base", ()),
        ("metadata", ("metadata",)),
        ("channel", ("channel",)),
        ("combined", tuple(WEIGHTS)),
    ]
    if confirmation:
        variants.extend([("confirm_any", None), ("confirm_both", None)])
    extras = {}
    if extension:
        extras = extension(targets, infer, evidence, base, cohorts, result)
        variants.extend((name, None) for name in extras)
    for variant, keys in variants:
        if variant in extras:
            values = extras[variant]
        elif keys is None:
            values = confirm(base, evidence, require_both=variant == "confirm_both")
        else:
            values = combine(base, [{k: c[k] for k in keys if k in c} for c in evidence])
        pred, margin = decisions(values, broad["classes"])
        report = {"diagnostic_top1": {k: metrics(actual[m], pred[m]) for k, m in cohorts.items()}}
        if keys is None:
            initial, initial_margin = decisions(base, broad["classes"])
            if not np.array_equal(initial, pred) or (margin < initial_margin).any():
                raise ValueError("Confirmation changed winner or weakened margin")
            report["boosted"] = int((margin > initial_margin).sum())
        for name in ("standard", "conservative"):
            extra = select(pred, margin, policy[name])
            original = baseline.setdefault(name, extra)
            rec = evaluate(truth, reference, extra, parents, excluded)
            rec["threshold"] = policy[name]
            rec["groups"] = {k: metrics(actual[m], extra[m]) for k, m in cohorts.items()}
            rec["gained"] = metrics(actual[original == ""], extra[original == ""])
            rec["lost"] = metrics(actual[extra == ""], original[extra == ""])
            rec["changed"] = int(((original != "") & (extra != "") & (original != extra)).sum())
            if keys is None and (rec["lost"]["local"] or rec["changed"]):
                raise ValueError("Lost or changed baseline decision")
            report[name] = rec
        result["variants"][variant] = report
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--future", type=Path)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    output = "meta-future.json" if args.future else "meta-comparison.json"
    if args.confirm:
        output = "confirm-future.json" if args.future else "confirm-comparison.json"
    save(ROOT / output, compare(args.future, args.confirm))
