"""Score authors using only models fit to disjoint historical video examples."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_details import historical_model
from research.goal90.offline_goal90_cues import features
from sklearn.preprocessing import normalize
import json, numpy as np, resource


def main():
    f = D / "channel-cues"
    rows = json.loads((f / "text.json").read_bytes())
    digest = json.loads((f / "input.json").read_bytes())["digest"]
    vec = np.zeros((790, 384), np.float32)
    count = np.zeros(790, int)
    for path in (f / "vectors").glob("[0-9]*.npz"):
        with np.load(path) as a:
            assert a["digest"] == digest
            count[a["index"]] += 1
            vec[a["index"]] = a["vec"]
    assert (count == 1).all() and np.allclose(np.linalg.norm(vec, axis=1), 1)
    model, mu = historical_model()
    assert np.array_equal(model.classes_, np.arange(26))
    s = np.load(D / "signals.npz")
    out = {}
    for i, words in enumerate(features(rows, s["names"])):
        valid = np.array([bool(row[i]) for row in rows])
        p = model.predict_proba(normalize(vec[i::2] - mu))
        p[~valid] = 0
        out["text" + str(i)] = p[s["groups"]]
        out["words" + str(i)] = words[s["groups"]]
        print(i, valid.sum(), valid[s["groups"]].sum())
    np.savez(f / "scores.npz", **out)
    print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
