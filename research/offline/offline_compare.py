"""Read-only comparison against a frozen copy of Baldeddu's classifier.

Run beside offline_e5.py in a private lab, separate from the production timer.
The only optional read of live data is the example file for a later holdout.
"""

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
from research.offline.offline_e5 import ROOT, CORPUS, dataset, vectors
from server.parts.topic_local import _linear_decode, _linear_tokens, _topic_fit, _topic_local
from scripts.topics_linear import fit

TARGET = {"long": 947 / 1037, "short": 239 / 256}
MIN_COVERED = 30


def identity(row):
    return " ".join(row[0].casefold().split())


def split(row):
    digest = hashlib.sha256(("e5-20261214:" + identity(row)).encode()).digest()
    return int.from_bytes(digest[:4], "big") % 5


def independent(model, rows):
    """Binary TF-IDF and one-vs-rest logits. No rule votes or rule-based gates."""
    weights = np.frombuffer(model["weights"], dtype=np.float32).reshape(-1, len(model["classes"]))
    idf = np.asarray(model["idf"])
    vocab = model["vocab"]
    result = np.zeros((len(rows), len(model["classes"])))
    for i, row in enumerate(rows):
        cols = [vocab[f] for f in _linear_tokens(row) if f in vocab]
        if cols:
            x = idf[cols]
            score = (x / np.linalg.norm(x)) @ weights[cols] + model["bias"]
            result[i] = np.exp(score - score.max())
            result[i] /= result[i].sum()
    return result


def semantic(train, labels, queries, width):
    """Cosine similarity to the 24 closest titles and one centroid per topic."""
    hot = np.eye(width, dtype=np.float32)[labels]
    centers = hot.T @ train
    centers /= np.maximum(1e-10, np.linalg.norm(centers, axis=1, keepdims=True))
    out = np.empty((len(queries), width), dtype=np.float32)
    k = min(len(train), 24)
    for start in range(0, len(queries), 128):
        chunk = queries[start : start + 128]
        sims = chunk @ train.T
        idx = np.argpartition(sims, -k, axis=1)[:, -k:]
        scores = np.take_along_axis(sims, idx, axis=1)
        w = np.exp((scores - scores.max(axis=1, keepdims=True)) / 0.03)
        votes = np.einsum("ij,ijk->ik", w, hot[idx])
        similarity = chunk @ centers.T
        prior = np.exp((similarity - similarity.max(axis=1, keepdims=True)) / 0.035)
        out[start : start + len(chunk)] = 0.8 * votes / votes.sum(
            axis=1, keepdims=True
        ) + 0.2 * prior / prior.sum(axis=1, keepdims=True)
    return out


def decisions(scores, classes):
    order = np.argsort(scores, axis=1)
    margin = scores.max(axis=1) - scores[np.arange(len(scores)), order[:, -2]]
    return np.asarray(classes)[order[:, -1]], margin


def calibrate(pred, margin, truth, target):
    """Use only the calibration fold. Include all ties at a selected threshold."""
    for threshold in np.arange(1, 101) / 100:
        keep = margin >= threshold
        if keep.sum() < MIN_COVERED:
            break
        if (pred[keep] == truth[keep]).mean() >= target:
            return float(threshold)
    return None


def metrics(truth, predicted):
    n = len(truth)
    count = int((predicted != "").sum())
    correct = int((truth == predicted).sum())
    interval = None
    if count:
        p = correct / count
        z = 1.96
        center = p + z * z / (2 * count)
        half = z * ((p * (1 - p) + z * z / (4 * count)) / count) ** 0.5
        interval = [round((center + sign * half) / (1 + z * z / count), 4) for sign in (-1, 1)]
    return dict(
        n=n,
        local=count,
        correct=correct,
        coverage=count / n if n else None,
        agreement=correct / count if count else None,
        wilson95=interval,
    )


def run(kind, rows, embeddings, later=None):
    path = ROOT / (kind + ".frozen.json")
    groups = np.array([split(row) for row in rows])
    training = [r for g, r in zip(groups, rows) if g >= 2]
    train_vectors = embeddings[groups >= 2]
    if later is None:
        raw = fit(training, kind)
        catalog = json.loads((CORPUS / "catalog.json").read_bytes())
        seed = sum(
            bool(catalog[kind]["ids"].get(v)) and v not in catalog.get("musicOnly", {})
            for v in catalog[kind]["seedIds"]
        )
        rules = _topic_fit(r for r in rows[:seed] if split(r) >= 2)
        frozen = dict(raw=raw, rules=rules, thresholds={})
        test = [r for g, r in zip(groups, rows) if g < 2]
        x = embeddings[groups < 2]
        validation = groups[groups < 2] == 1
    else:
        frozen = json.loads(path.read_bytes())
        test = later
        if not test:
            return {"n": 0}
        x = vectors(test)
        validation = np.zeros(len(test), dtype=bool)
    truth = np.array([r[2] for r in test])
    model = _linear_decode(frozen["raw"])
    classes = model["classes"]
    y = [classes.index(r[2]) for r in training]
    t = time.perf_counter()
    base = np.array([_topic_local(frozen["rules"], r[0], r[1], model) or "" for r in test])
    times = {"reference": time.perf_counter() - t}
    t = time.perf_counter()
    tf = independent(model, test)
    times["tfidf"] = time.perf_counter() - t
    t = time.perf_counter()
    sem = semantic(train_vectors, y, x, len(classes))
    times["e5_cached"] = time.perf_counter() - t
    report = {"reference": metrics(truth[~validation], base[~validation])}
    for name, scores in (("tfidf", tf), ("e5", sem), ("ensemble", (tf + sem) * 0.5)):
        pred, margin = decisions(scores, classes)
        if later is None:
            frozen["thresholds"][name] = calibrate(
                pred[validation], margin[validation], truth[validation], TARGET[kind]
            )
        threshold = frozen["thresholds"][name]
        chosen = np.where(margin >= (threshold if threshold is not None else 2), pred, "")
        entry = metrics(truth[~validation], chosen[~validation])
        undecided = (~validation) & (base == "")
        fallback = np.where(base == "", chosen, base)
        entry.update(
            threshold=threshold,
            unfiltered=metrics(truth[~validation], pred[~validation]),
            additional=metrics(truth[undecided], chosen[undecided]),
            fallback=metrics(truth[~validation], fallback[~validation]),
        )
        if later is None:
            entry["calibration"] = metrics(truth[validation], chosen[validation])
        report[name] = entry
    if later is None:
        path.write_text(json.dumps(frozen))
    return dict(
        train=len(training),
        calibration=int(validation.sum()),
        test=int((~validation).sum()),
        seconds=times,
        models=report,
    )


def future_rows(path, kind, rows):
    previous = json.loads((CORPUS / "topics.examples.json").read_bytes())
    current = json.loads(path.read_bytes())
    if previous["owner"] != current["owner"]:
        raise ValueError("Account mismatch")
    used = {identity(r) for r in rows}
    return [
        r for v, r in current[kind].items() if v not in previous[kind] and identity(r) not in used
    ]


if __name__ == "__main__":
    import resource

    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--future", type=Path)
    args = parser.parse_args()
    output = ROOT / ("future.json" if args.future else "comparison.json")
    result = {}
    for kind, rows in dataset().items():
        future = future_rows(args.future, kind, rows) if args.future else None
        result[kind] = run(kind, rows, vectors(rows), future)
        print(kind, result[kind].get("test", 0), flush=True)
    result["peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    tmp = output.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, indent=2))
    tmp.replace(output)
