"""Private Raspberry trainer. Learn topic labels independently of preference scores."""
import base64
import hashlib
import json
from pathlib import Path
import time

if __package__:
    from .topics_train import api, sanitized, _topic_fit, _topic_local
    from server.parts.topic_local import _linear_tokens, _linear_decode
else:
    from topics_train import api, sanitized, _topic_fit, _topic_local
    from topic_local import _linear_tokens, _linear_decode


def fit(rows, kind):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    vec = TfidfVectorizer(analyzer=_linear_tokens, binary=True, min_df=2, max_features=12000)
    x = vec.fit_transform(rows)
    model = LogisticRegression(solver="liblinear", C=10, max_iter=150, random_state=0)
    model.fit(x, [r[2] for r in rows])
    return dict(kind=kind, classes=model.classes_.tolist(), bias=model.intercept_.tolist(),
                vocab={k:int(i) for k,i in vec.vocabulary_.items()}, idf=vec.idf_.tolist(),
                weights=base64.b64encode(model.coef_.T.astype("<f4").tobytes()).decode())


def fold(title):
    group = b"hybrid-v1:" + " ".join(title.casefold().split()).encode()
    return int.from_bytes(hashlib.sha256(group).digest()[:4], "big") % 5


def approve(kind, baseline, hybrid):
    n, correct = baseline
    calls, matched = hybrid
    floor = 804/885 if kind == "long" else 236/254
    return n > 0 and calls >= 100 and matched/calls >= max(floor, correct/n)


def evaluate(rows, kind, seed_count):
    baseline, hybrid = [0,0], [0,0]
    groups = [[] for _ in range(5)]
    for row in rows:
        groups[fold(row[0])].append(row)
    for i in range(5):
        training = [r for j,g in enumerate(groups) if j != i for r in g]
        rules = _topic_fit(row for row in rows[:seed_count] if fold(row[0]) != i)
        model = _linear_decode(fit(training, kind))
        for title, author, label in groups[i]:
            guess = _topic_local(rules, title, author)
            combined = _topic_local(rules, title, author, model)
            for counts, decision in ((baseline,guess), (hybrid,combined)):
                if decision:
                    counts[0] += 1
                    counts[1] += int(label == decision)
    return dict(test=len(rows), baseline=baseline, hybrid=hybrid,
                enabled=approve(kind, baseline, hybrid))


def samples(root, catalog, examples, kind):
    folder = root if kind == "long" else root/"shorts"
    history = json.loads((folder/"history.json").read_bytes())
    lane = catalog[kind]
    rows = {vid: [*sanitized(vid,history[vid]), lane["ids"][vid]]
            for vid in lane["seedIds"] if vid in history and lane["ids"].get(vid)}
    rows.update(examples[kind])
    return [row for vid,row in rows.items() if vid not in catalog.get("musicOnly", {})
            and row[2] in catalog["parents"] and row[0]]


def build(root):
    catalog = json.loads((root/"catalog.json").read_bytes())
    examples = json.loads((root/"topics.examples.json").read_bytes())
    if examples["owner"] != catalog["owner"]:
        raise ValueError("Trainer account mismatch")
    result = dict(version=1, owner=catalog["owner"], revision=examples["revision"])
    for kind in ("long", "short"):
        rows = samples(root, catalog, examples, kind)
        started = time.monotonic()
        metrics = evaluate(rows,kind,len(samples(root, catalog, {kind:{}}, kind)))
        print(kind,len(rows),metrics,flush=True)
        result[kind] = dict(fit(rows,kind), **metrics)
        print("seconds", round(time.monotonic()-started,2),flush=True)
    raw = api.encode(result)
    if len(raw) > 50_000_000:
        raise ValueError("Model too large")
    api.save(root/"topics.linear.json",raw)


if __name__ == "__main__":
    import os
    os.umask(0o077)
    build(Path.cwd())
