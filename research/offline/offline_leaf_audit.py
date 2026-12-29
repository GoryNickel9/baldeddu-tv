"""Audit forced predictions from frozen ordinary-video experiments, without training."""

from collections import Counter
import os
import numpy as np
from research.offline.offline_balanced_sample import ids, parents, catalog
from research.offline.offline_joint_compare import LAB, read, save, datasets, choice


def analyze():
    blocks = datasets()
    api = read(LAB / "api.json")["videos"]
    prev = read(LAB.parent / "priority-test" / "balanced-api.json")["videos"]
    with np.load(LAB / "strategy-input.npz", allow_pickle=False) as data:
        leaves = data["leaves"]
        actual = data["actual"]
        family = np.array([parents[x] for x in leaves])
        right = np.array([parents[x] for x in actual])
        direct = choice(data["direct"], leaves)[0]
        siblings = choice(np.where(family[None, :] == right[:, None], data["siblings"], 0), leaves)[
            0
        ]
        split = data["block"]
    training = Counter(ids[k][2] for k in blocks["train"])
    assert (
        len(training) == 119
        and set(training) == set(leaves)
        and set(parents) - set(training) == {"88"}
    )
    assert all(not x or parents[x] == y for x, y in zip(siblings, right))

    def channel(k):
        return api.get(k, prev.get(k, {})).get("channel", "")

    train_channels = {
        k: Counter(channel(i) for i in blocks["train"] if ids[i][2] == k and channel(i))
        for k in training
    }
    result = dict(train=sum(training.values()), rows={}, samples={})
    for k in sorted(training, key=int):
        c = train_channels[k]
        result["rows"][k] = dict(
            label=catalog["labels"][k],
            group=catalog["labels"][parents[k]],
            train=training[k],
            channels=len(c),
            known=sum(c.values()),
            largest=max(c.values(), default=0),
        )
    for name in ("cal", "prior", "fresh"):
        mask = split == name
        keys = blocks[name]
        assert [ids[k][2] for k in keys] == actual[mask].tolist()
        pairs = {}
        for pred, mode in ((direct, "direct"), (siblings, "siblings")):
            by_pair = Counter()
            channels = {}
            for key, x, y in zip(keys, actual[mask], pred[mask], strict=True):
                if x != y and y:
                    by_pair[x, y] += 1
                    if channel(key):
                        channels.setdefault((x, y), set()).add(channel(key))
            pairs[mode] = [
                [x, y, n, len(channels.get((x, y), ()))] for (x, y), n in sorted(by_pair.items())
            ]
        result["samples"][name] = dict(n=len(keys), pairs=pairs)
        for k, r in result["rows"].items():
            m = mask & (actual == k)
            r[name] = dict(
                n=int(m.sum()),
                direct=int((direct[m] == k).sum()),
                siblings=int((siblings[m] == k).sum()),
                outside=sum(bool(y) and parents[y] != parents[k] for y in direct[m]),
                direct_ties=int((direct[m] == "").sum()),
                siblings_ties=int((siblings[m] == "").sum()),
            )
        for mode in pairs:
            assert sum(
                r[name][mode] + r[name][mode + "_ties"] for r in result["rows"].values()
            ) + sum(t[2] for t in pairs[mode]) == len(keys)
    return result


if __name__ == "__main__":
    os.umask(0o077)
    save(LAB / "leaf-audit.json", analyze())
