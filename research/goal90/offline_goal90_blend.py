"""Evaluate prespecified OOF ensemble reductions. Never tune weights against the holdout."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_topics import score
import numpy as np
import json
from threadpoolctl import threadpool_limits


def models(files):
    return {
        f"{stem}/{key}": mat
        for stem in files
        for key, mat in np.load(D / (stem + ".npz"), allow_pickle=False).items()
    }


def main():
    d = dict(np.load(D / "signals.npz"))
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]
    music = np.array([str(labels[k]) == "117" for k in keys])
    old = models(["cvcontext", "cvtopics", "cvpair", "cvhistory", "cvrepeat"])
    pools = {"base": old}
    suffix = "blend"
    if (D / "cvhybrid.npz").exists() and (D / "cvpairsem.npz").exists():
        new = models(["cvhybrid", "cvpairsem", "cvrepeatsem", "cvcontextsem"])
        new.update(
            {
                "cvtopics/full": np.load(D / "cvtopics.npz")["full"],
                "cvs/stack": np.load(D / "cvs.npz")["stack"],
            }
        )
        old = {k: v for k, v in old.items() if k not in ("cvtopics/full", "cvtopics/semantic")}
        pools = {"expanded": {**old, **new}, "new": new}
        suffix += "sem"
    result = {}
    scores = {}
    diagnostics = {}
    for pool, methods in pools.items():
        x = np.stack(list(methods.values()))
        assert x.shape == (len(methods), 2000, 25) and np.isfinite(x).all()
        valid = ~d["veto"] & (d["category"] != 10) & (d["y"] != 17)
        any_right = (x.argmax(2) == d["y"]).any(0)
        diagnostics[pool] = {
            "models": list(methods),
            "possible_hits": int((valid & any_right).sum()),
        }
        print(pool, len(methods), diagnostics[pool]["possible_hits"])
        for power in (0.5, 1, 2):
            name = pool + "_" + str(power)
            s = (x**power).mean(0)
            scores[name] = s
            result[name] = score(d, s, music)
            print(name, result[name]["1800"])
    (D / (suffix + "_diagnostics.json")).write_text(json.dumps(diagnostics, indent=2))
    (D / ("cv" + suffix + ".json")).write_text(json.dumps(result, indent=2))
    np.savez_compressed(D / ("cv" + suffix + ".npz"), **scores)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
