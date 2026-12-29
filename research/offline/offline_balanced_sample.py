"""Deterministic stratification before retrieval. Frozen holdout only."""

from research.offline.offline_video_context import (
    ROOT,
    CORPUS,
    read,
    samples,
    identity,
    split,
    save,
)
from research.offline.offline_video_context import _linear_decode, _topic_local
from scripts.topics_linear import sanitized
from collections import Counter, defaultdict
import hashlib
import re
import os

catalog = read(CORPUS / "catalog.json")
examples = read(CORPUS / "topics.examples.json")
history = read(CORPUS / "history.json")
lane = catalog["long"]
parents = catalog["parents"]
RESERVED = {parents[k] for k in catalog["excluded"]}
rows = samples(CORPUS, catalog, examples, "long")
frozen = read(ROOT / "long.frozen.json")
model = _linear_decode(frozen["raw"])


def ref(r):
    return _topic_local(frozen["rules"], r[0], r[1], model) or ""


ids = {
    v: [*sanitized(v, history[v]), lane["ids"][v]]
    for v in lane["seedIds"]
    if v in history and lane["ids"].get(v)
}
ids.update(examples["long"])
ids = {
    v: r
    for v, r in ids.items()
    if v not in catalog.get("musicOnly", {}) and r[2] in parents and r[0]
}
assert list(ids.values()) == rows


def rank(v):
    return hashlib.sha256(("balanced-20261215:" + v).encode()).digest()


pool = {}
old = read(ROOT / "meta-snapshot.json")
seen = set(map(identity, old.values()))
for v in sorted(ids, key=rank):
    r = ids[v]
    if (
        v not in old
        and split(r) == 0
        and identity(r) not in seen
        and re.fullmatch(r"[a-zA-Z0-9_-]{11}", v)
        and not re.search(r"#shorts?\b", r[0], re.I)
    ):
        pool[v] = r
        seen.add(identity(r))


def stratify(pool):
    groups = defaultdict(list)
    for v, r in pool.items():
        if not ref(r):
            groups[parents[r[2]]].append(v)
    ordered = sorted(groups, key=rank)
    assert set(ordered) == set(parents.values())
    output = {}
    while len(output) < 1000:
        previous = len(output)
        for label in ordered:
            if groups[label] and len(output) < 1000:
                v = groups[label].pop(0)
                output[v] = pool[v]
        if len(output) == previous:
            raise ValueError("Insufficient independent samples")
    return output


if __name__ == "__main__":
    os.umask(0o077)
    chosen = stratify(pool)
    assert len(set(map(identity, chosen.values()))) == 1000
    print(Counter(Counter(parents[r[2]] for r in chosen.values()).values()))
    save(ROOT / "balanced-sample.json", chosen)
