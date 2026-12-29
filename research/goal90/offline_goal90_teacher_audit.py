"""Audit stable and changing teacher results without changing the reference or fitting a model."""

from research.goal90.offline_goal90_host import ROOT, D
import hashlib, json, numpy as np, subprocess
from collections import Counter


def read(p):
    return json.loads(p.read_bytes())


def main():
    subprocess.run(["sha256sum", "--quiet", "-c", D / "third/frozen.sha256"], check=True)
    s = np.load(D / "signals.npz")
    parents = read(ROOT / "corpus/catalog.json")["parents"]
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]
    runs = [ROOT / "unseen2000", D / "repeat", D / "third"]
    assert len(set(keys)) == len(keys) == 2000
    codes = []
    for f in runs:
        l = read(f / "labels.json")
        assert set(l) == set(keys)
        codes.append(np.array([l[i] for i in keys]))

    def family(x):
        return 25 if x in (0, 118) else list(s["names"]).index(parents[str(x)][2:])

    y = np.array([[family(k) for k in row] for row in codes]).T
    assert np.array_equal(y[:, 0], s["y"])
    p = np.load(D / "cvbias.npz")["inclusive"]
    o = p.argmax(1)
    pool = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (o != 17))
    rank = pool[np.argsort(-p[pool].max(1), kind="stable")]
    ix = rank[:1800]
    assert len(ix) == 1800
    first = y[:, 0]
    hit = o == first
    same = (y[:, 1] == first) & (y[:, 2] == first)
    second_major = (y[:, 1] == y[:, 2]) & ~same
    first_major = ((y[:, 1] == first) | (y[:, 2] == first)) & ~same
    split = ~(same | second_major | first_major)
    assert np.all(same.astype(int) + second_major + first_major + split == 1)
    assert hit[ix].sum() == 1435
    support = (o[:, None] == y[:, 1:]).sum(1)
    report = {}
    for k, m in [
        ("unanimous", same),
        ("primary_majority", first_major),
        ("alternative_majority", second_major),
        ("split", split),
    ]:
        r = ix[m[ix]]
        miss = r[~hit[r]]
        report[k] = dict(
            n=len(r),
            hits=int(hit[r].sum()),
            misses=len(miss),
            neither=int(sum(support[miss] == 0)),
            once=int(sum(support[miss] == 1)),
            twice=int(sum(support[miss] == 2)),
            unusable=int(np.isin(first[miss], [17, 25]).sum()),
        )
        print(k, report[k])
    assert sum(r["n"] for r in report.values()) == 1800
    assert sum(r["misses"] for r in report.values()) == 365
    names = list(s["names"]) + ["Tema incerto o solo formato"]
    stable_errors = ix[same[ix] & ~hit[ix]]
    outcomes = dict(
        parts=report,
        correct=[int((o[ix] == yy[ix]).sum()) for yy in y.T],
        all_agree=int(same.sum()),
        stable_assignable=int(np.sum(~np.isin(first[stable_errors], [17, 25]))),
        fixed_ceiling=1800 - len(stable_errors),
        first_two_changed=int((first[ix] != y[ix, 1]).sum()),
        repeated_agreement=int(((o[ix] == y[ix, 1]) & (o[ix] == y[ix, 2])).sum()),
        unanimous_confusions=Counter(
            (names[first[i]] + " → " + names[o[i]]) for i in stable_errors
        ).most_common(8),
        charged=read(D / "third/summary.json")["charged"],
        monthly=read(D / "third/summary.json")["monthly"],
    )
    print(
        "correct",
        outcomes["correct"],
        "stable assignable",
        outcomes["stable_assignable"],
        "ceiling if only unstable fixed",
        outcomes["fixed_ceiling"],
    )
    (D / "teacher-audit.json").write_text(json.dumps(outcomes, indent=2))


if __name__ == "__main__":
    main()
