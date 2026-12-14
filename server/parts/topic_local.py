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


def _topic_local(rules, title, author):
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
    return next(iter(votes)) if consistent and strong else None
