"""Evaluate channel and leaf hypotheses at constant coverage and fixed video selection."""

from research.goal90.offline_goal90_hypotheses import D, ROOT, OUT, inputs, SHAPE
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
import numpy as np
import hashlib, json


def main():
    ix, candidates = inputs()
    raw = (OUT / "pairs.json").read_bytes()
    info = json.loads(raw)
    assert np.array_equal(ix, info["indices"]) and np.array_equal(candidates, info["candidates"])
    with np.load(OUT / "predictions.npz") as data:
        assert data["digest"] == hashlib.sha256(raw).hexdigest()
        assert np.array_equal(data["choices"], candidates)
        logits = data["logits"]
    assert logits.shape == (*SHAPE, 3) and np.isfinite(logits).all()
    s = dict(np.load(D / "signals.npz"))
    p = np.load(D / "cvcoverage.npz")["previous"]
    original, keep = selection(s, p)
    assert len(set(ix)) == 600 and keep[ix].all()
    row = np.arange(len(ix))
    first = candidates[:, 0]
    value = logits[:, :, :, 0] - np.logaddexp(logits[:, :, :, 1], logits[:, :, :, 2])
    title, author, leaf = value.transpose(2, 0, 1)
    scores = {
        "title": title,
        "channel": author,
        "leaf": leaf,
        "author_delta": author - title,
        "leaf_delta": leaf - author,
    }
    from research.goal90.offline_goal90_neutral import calibrate

    calibrated, length_corr = calibrate(value)
    scores.update(
        zip(["adjusted_title", "adjusted_channel", "adjusted_leaf"], calibrated.transpose(2, 0, 1))
    )
    outputs = {}
    votes = {}
    base = np.log(p[ix[:, None], candidates].clip(min=1e-10))
    for name, evidence in scores.items():
        relative = evidence - evidence.mean(1, keepdims=True)
        adjustment = np.clip(relative, -2, 2) * 0.25
        # The channel and definition deltas isolate their incremental contribution.
        permitted = candidates != 17
        votes[name] = candidates[row, np.where(permitted, evidence, -np.inf).argmax(1)]
        choice = candidates[row, np.where(permitted, base + adjustment, -np.inf).argmax(1)]
        update = choice != first
        i, j, k = ix[update], first[update], choice[update]
        out = p.copy()
        out[i, k], out[i, j] = p[i, j], p[i, k]
        new, sel = selection(s, out)
        assert np.array_equal(new[ix], choice)
        assert np.array_equal(sel, keep)
        assert np.array_equal(out.max(1), p.max(1))
        assert np.array_equal(
            out[~np.isin(np.arange(len(p)), ix)], p[~np.isin(np.arange(len(p)), ix)]
        )
        outputs[name] = out
    # Compare against a single reference only after all choices have been fixed.
    y = s["y"]
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    reports = {}
    diag = dict(
        correlation=length_corr,
        baseline=int((original[ix] == y[ix]).sum()),
        ceiling=int(((candidates == y[ix, None]).any(1) & (y[ix] != 17)).sum()),
        effects={},
    )
    for name, out in outputs.items():
        new = out.argmax(1)
        good = original[ix] == y[ix]
        changed = new[ix] == y[ix]
        fixed = int((changed & ~good).sum())
        lost = int((~changed & good).sum())
        reports[name] = score(s, out, music)
        assert reports[name]["1800"]["hits"] == int((keep & (original == y)).sum()) + fixed - lost
        diag["effects"][name] = [
            int((votes[name] == y[ix]).sum()),
            fixed,
            lost,
            int(changed.sum()),
            reports[name]["1800"]["hits"],
        ]
    print(diag)
    np.savez(D / "cvhypotheses.npz", **outputs)
    (D / "cvhypotheses.json").write_text(json.dumps(reports, indent=2))
    (D / "hypotheses-analysis.json").write_text(json.dumps(diag, indent=2))


if __name__ == "__main__":
    main()
