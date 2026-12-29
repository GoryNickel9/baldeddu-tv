"""Private development data for local encoder. Ordinary video sources only."""

from research.goal90.offline_goal90_host import D

from research.offline.offline_neighbours113 import train_data
from research.offline.offline_balanced_sample import parents
from research.offline.offline_joint_compare import ROOT, read, datasets
from research.offline.offline_unseen_fetch import norm, normalized
import json


def training_rows():
    b = datasets()
    r, t = train_data(b)
    valid = read(ROOT / "validation113/labels.json")
    assert set(valid) == set(b["cal"] + b["fresh"] + b["prior"])
    t.update(valid)
    for source in [
        "blind2000",
        "digital113",
        "art113",
        "artmore113",
        "rare113",
        "active113",
    ]:
        d = ROOT / source
        if not (d / "pool.json").exists():
            continue
        for k, v in read(d / "labels.json").items():
            if k not in t:
                t[k] = v
        r.update(read(d / "pool.json"))
    unseen = read(ROOT / "unseen2000/pool.json")
    authors = {norm(v[1]) for v in unseen.values()}
    titles = {normalized(v) for v in unseen.values()}
    classes = sorted(set(parents.values()))
    result = []
    codes = []
    for k, v in t.items():
        if k not in r:
            continue
        a = r[k]
        if k in unseen or norm(a[1]) in authors or normalized(a) in titles:
            raise ValueError("overlap")
        if "#short" in a[0].lower():
            continue
        label = classes.index(parents[str(v)]) if str(v) not in ("0", "118") else 25
        result.append([a[0], a[1], label])
        codes.append(int(v))
    return result, codes


def main():
    import sys

    result, codes = training_rows()
    if "--leaves" in sys.argv:
        import hashlib

        path = D / "train.json"
        assert result == read(path)
        allowed = {r["id"] for r in read(ROOT / "approved113.json")["voci"]} | {0}
        assert set(codes) <= allowed
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (D / "train-leaf.json").write_text(json.dumps(dict(codes=codes, digest=digest)))
        return
    print(len(result))
    (D / "train.json").write_text(json.dumps(result))


if __name__ == "__main__":
    main()
