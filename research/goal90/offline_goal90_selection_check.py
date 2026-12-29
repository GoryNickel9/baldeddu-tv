"""Audit changes in coverage, third-place decisions and multi-theme channels."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_robust import refs
import numpy as np, json


def main():
    s = np.load(D / "signals.npz")
    y = s["y"]
    g = s["groups"]
    ref = refs()
    same = (ref == ref[:, :1]).all(1) & ~np.isin(y, [17, 25])
    mixed = np.array([len(set(y[(g == k) & same])) >= 2 for k in range(g.max() + 1)])[g]
    audit = json.loads((D / "audit.json").read_bytes())["methods"]
    results = {}
    for file in ("cvcandidate", "cvrescue", "cvchannel"):
        for name, p in np.load(D / (file + ".npz")).items():
            baseline = (
                "cvlate/aligned_blend"
                if file == "cvchannel" and name == "aligned_blend"
                else "cvhard/neighbors"
            )
            f, key = baseline.split("/")
            src = np.load(D / (f + ".npz"))[key]
            top = src.argsort(1)[:, ::-1][:, :3]
            a, keep = selection(s, src)
            b, used = selection(s, p)
            assert int((keep & (a == y)).sum()) == audit[baseline]["hits"]
            assert int((used & (b == y)).sum()) == audit[file + "/" + name]["hits"]
            common = keep & used
            corrected = int((common & (a != y) & (b == y)).sum())
            harmed = int((common & (a == y) & (b != y)).sum())
            add = int((~keep & used & (b == y)).sum())
            lost = int((keep & ~used & (a == y)).sum())
            delta = corrected - harmed + add - lost
            assert delta == audit[file + "/" + name]["hits"] - audit[baseline]["hits"]
            change = (used & (b == y)).astype(int) - (keep & (a == y)).astype(int)
            row = dict(
                baseline=baseline,
                replaced=int((keep & ~used).sum()),
                third=int((common & (a != b) & (b == top[:, 2])).sum()),
                fixed=corrected,
                harm=harmed,
                added=add,
                removed=lost,
                net=delta,
                mixed_net=int(change[mixed].sum()),
                first_three=[int((used & (b == v)).sum()) for v in ref.T],
            )
            results[file + "/" + name] = row
            print(file, name, row["net"], row["mixed_net"], row["first_three"])
    (D / "selection-change.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
