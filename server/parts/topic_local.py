"""Shared, offline selective classifier. No account data in global state."""
import re
from collections import Counter as _TopicCounts


def _topic_features(title, author):
    words = re.findall(r"[^\W_]{3,}", title[:160].casefold())
    channel = " ".join(author[:70].casefold().split())
    if not words:
        return
    if channel:
        yield "c:" + channel
    for i, word in enumerate(words):
        if word.isdecimal():
            continue
        yield "w:" + word
        if channel:
            yield "p:" + channel + "|" + word
        if i:
            yield "b:" + words[i-1] + " " + word


def _topic_fit(rows):
    counts = {}
    seen = set()
    for title, author, label in rows:
        identity = (title.casefold().strip(), author.casefold().strip())
        if not label or identity in seen:
            continue
        seen.add(identity)
        for token in set(_topic_features(title, author)):
            counts.setdefault(token, _TopicCounts())[label] += 1
    rules = {}
    for token, hits in counts.items():
        key, n = hits.most_common(1)[0]
        total = sum(hits.values())
        if n >= 3 and n / total >= 0.75:
            rules[token] = [key, n, total]
    return rules


def _topic_local(rules, title, author, classifier=None):
    """Return a topic code or abstain on conflict / insufficient evidence."""
    if not rules or not title:
        return None
    votes = set()
    features = set()
    strong = False
    for feature in _topic_features(title, author or ""):
        rule = rules.get(feature)
        if not rule:
            continue
        code, n, total = rule
        votes.add(code)
        if len(votes) > 1:
            return None
        features.add(feature[0])
        strong |= n >= 4 and n / total >= 0.90
    consistent = ("w" in features and len(features) >= 2) or {"b", "c", "p"} <= features
    base = next(iter(votes)) if consistent and strong else None
    if classifier and votes:
        return _linear_predict(classifier, rules, title, author, base)
    return base

def _linear_tokens(row):
    return sorted({f for f in _topic_features(row[0], row[1]) if not f.startswith("p:")})


def _linear_decode(model):
    """Portable data only. No estimator pickle or scientific libraries at inference."""
    import array
    import base64
    import sys
    weights = array.array("f")
    weights.frombytes(base64.b64decode(model["weights"], validate=True))
    if sys.byteorder != "little":
        weights.byteswap()
    classes = len(model["classes"])
    size = len(model["idf"])
    if (not 3 <= classes <= 250 or not 1 <= size <= 12000
            or len(weights) != classes * size or len(model["bias"]) != classes
            or sorted(model["vocab"].values()) != list(range(size))):
        raise ValueError("Invalid classifier dimensions")
    return dict(model, weights=weights)


def _linear_load(raw, catalog):
    import hashlib
    import json
    if not raw or hashlib.sha256(raw).hexdigest() != catalog.get("linear"):
        return {}
    doc = json.loads(raw)
    if doc.get("owner") != catalog.get("owner") or doc.get("version") != 1:
        return {}
    return {k: _linear_decode(doc[k]) for k in ("long", "short")
            if doc[k].get("enabled") and set(doc[k]["classes"]) <= catalog["parents"].keys()}


def _linear_predict(model, rules, title, author, base):
    """Reject weak rule matches. Resolve new cases only on agreement of multiple signals."""
    features = set(_topic_features(title, author or ""))
    votes = [rules[f][0] for f in features if f in rules]
    if (not base and len(votes) < 2) or len(set(votes)) != 1:
        return None
    vocab, idf = model["vocab"], model["idf"]
    indices = sorted(vocab[f] for f in features if f in vocab)
    if not indices:
        return None
    width = len(model["classes"])
    weights = model["weights"]
    norm = sum(idf[i] ** 2 for i in indices) ** 0.5
    scores = list(model["bias"])
    for i in indices:
        scale = idf[i] / norm
        offset = i * width
        for j in range(width):
            scores[j] += scale * weights[offset + j]
    best = max(range(width), key=scores.__getitem__)
    code = model["classes"][best]
    if base:
        threshold = -1 if model["kind"] == "short" else 0
        return code if code == base and scores[best] >= threshold else None
    if code != votes[0] or scores[best] <= 0:
        return None
    second = max(s for j, s in enumerate(scores) if j != best)
    if model["kind"] == "short":
        return code if len(votes) >= 4 and scores[best]-second > 3 else None
    words = [vocab[f] for f in features if f in vocab and not f.startswith("c:")]
    if not words or scores[best]-second <= 4:
        return None
    lexical = sum(weights[i*width+best] * idf[i] for i in words)
    lexical /= sum(idf[i] ** 2 for i in words) ** 0.5
    return code if lexical + model["bias"][best] > 1 else None
