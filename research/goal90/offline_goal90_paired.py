"""Descriptive bootstrap by intact channels. Frozen choices and fixed decision counts."""

from research.goal90.offline_goal90_host import ROOT, D
import numpy as np, json


def main():
    s = np.load(D / "signals.npz")
    audit = json.loads((D / "audit.json").read_bytes())["methods"]
    y, g = s["y"], s["groups"]

    def decisions(name):
        arch, key = name.split("/")
        p = np.load(D / (arch + ".npz"))[key]
        pred = p.argmax(1)
        ix = np.flatnonzero(~s["veto"] & (s["category"] != 10) & (pred != 17))
        use = ix[np.argsort(-p[ix].max(1), kind="stable")[:1800]]
        hits = np.bincount(g[use], weights=pred[use] == y[use], minlength=395)
        counts = np.bincount(g[use], minlength=395)
        assert counts.sum() == 1800 and int(hits.sum()) == audit[name]["hits"]
        return np.stack([hits, counts], axis=1)

    pairs = [
        ("cvlate/control_blend", "cvlate/aligned_blend"),
        ("cvlate/control_blend", "cvnli/control_blend"),
        ("cvlate/aligned_blend", "cvnli/aligned_blend"),
        ("cvbank/control_log", "cvnli/direct"),
        ("cvhard/neighbors", "cvcandidate/blend"),
        ("cvlate/aligned_blend", "cvchannel/aligned_blend"),
        ("cvbank/control_log", max(audit, key=lambda k: (audit[k]["hits"], -audit[k]["music"]))),
    ]
    info = []
    for a, b in pairs:
        left, right = decisions(a), decisions(b)
        X = np.hstack([left, right])
        rng = np.random.default_rng(20261215)
        draws = []
        for _ in range(100):
            batch = X[rng.integers(0, 395, (100, 395))].sum(1)
            draws.extend(100 * (batch[:, 2] / batch[:, 3] - batch[:, 0] / batch[:, 1]))
        ci = np.percentile(draws, [2.5, 97.5]).round(2).tolist()
        info.append(
            dict(control=a, test=b, net=int(right[:, 0].sum() - left[:, 0].sum()), interval=ci)
        )
        print(info[-1])
    (D / "alignment-bootstrap.json").write_text(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
