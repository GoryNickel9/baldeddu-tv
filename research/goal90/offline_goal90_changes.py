"""Audit changes in assigned categories separately from changes in abstentions."""

from research.goal90.offline_goal90_host import ROOT, D
import numpy as np
import json


def main():
    s = np.load(D / "signals.npz")
    y = s["y"]
    audit = json.loads((D / "audit.json").read_bytes())["methods"]

    def selection(name):
        archive, key = name.split("/")
        p = np.load(D / (archive + ".npz"))[key]
        guess = p.argmax(1)
        valid = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (guess != 17))
        use = valid[np.argsort(-p[valid].max(1), kind="stable")[:1800]]
        keep = np.zeros(len(y), bool)
        keep[use] = True
        assert keep.sum() == 1800 and int((keep & (guess == y)).sum()) == audit[name]["hits"]
        return keep, guess

    before, a = selection("cvbank/control_log")
    out = {}
    for name in sorted(k for k in audit if k.startswith("cvnested/")):
        after, b = selection(name)
        both = before & after
        right = b == y
        old = a == y
        fix = int((both & right & ~old).sum())
        harm = int((both & ~right & old).sum())
        enter = int((after & ~before & right).sum())
        leave = int((before & ~after & old).sum())
        change = fix - harm + enter - leave
        assert change == audit[name]["hits"] - audit["cvbank/control_log"]["hits"]
        out[name] = dict(
            shared=int(both.sum()),
            changed=int((both & (a != b)).sum()),
            corrected=fix,
            introduced=harm,
            entered_hits=enter,
            exited_hits=leave,
            net=change,
            hits=audit[name]["hits"],
            music=audit[name]["music"],
        )
        print(name, out[name])
    assert len(out) == 3
    (D / "changes-nested.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
