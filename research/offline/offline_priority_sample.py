"""Prepare a disjoint sample before any new scores are computed."""

import os
from collections import defaultdict, Counter
from unittest.mock import patch
from research.offline.offline_balanced_sample import (
    ROOT,
    read,
    save,
    pool,
    parents,
    ref,
    rank,
    identity,
)
import research.offline.offline_balanced_fetch as api


def choose():
    prior = read(ROOT / "balanced-sample.json")
    groups = defaultdict(list)
    for k, r in pool.items():
        if k not in prior and not ref(r):
            groups[parents[r[2]]].append(k)
    ordered = sorted(groups, key=rank)
    assert sum(map(len, groups.values())) >= 1000
    chosen = {}
    while len(chosen) < 1000:
        for y in ordered:
            if groups[y] and len(chosen) < 1000:
                k = groups[y].pop(0)
                chosen[k] = pool[k]
    assert len(set(map(identity, list(prior.values()) + list(chosen.values())))) == 2000
    return chosen


if __name__ == "__main__":
    os.umask(0o077)
    folder = ROOT / "priority-test"
    folder.mkdir(exist_ok=True)
    chosen = choose()
    print(Counter(Counter(parents[r[2]] for r in chosen.values()).values()))
    file = folder / "balanced-sample.json"
    if file.exists():
        assert read(file) == chosen
    else:
        save(file, chosen)
    with patch.object(api, "ROOT", folder):
        api.fetch()
