"""Evaluate the paired 600-title ablation. Same choices, order and videos as MiniLM."""

from research.goal90.offline_goal90_deberta import D, folder, inputs
from research.goal90.offline_goal90_host import ROOT
from research.goal90.offline_goal90_stable_ranks import selection
from research.goal90.offline_goal90_topics import score
import numpy as np
import hashlib, json


def main(method="deberta"):
    if method == "marco":
        from research.goal90.offline_goal90_marco_fetch import folder as source
    elif method == "deberta":
        source = folder
    else:
        raise ValueError(method)
    ix, choices = inputs()
    raw = (source / "input.json").read_bytes()
    info = json.loads(raw)
    assert np.array_equal(ix, info["indices"]) and np.array_equal(choices, info["choices"])
    with np.load(source / "result.npz") as data:
        assert data["digest"] == hashlib.sha256(raw).hexdigest()
        z = data["logits"]
    assert z.shape == (600, 3, 3) and np.isfinite(z).all()
    prior = np.load(D / "cvcoverage.npz")["previous"]
    s = dict(np.load(D / "signals.npz"))
    original, keep = selection(s, prior)
    base = np.log(prior[ix[:, None], choices].clip(min=1e-10))
    assert np.array_equal(original[ix], choices[:, 0])
    rows = np.arange(len(ix))
    value = z[:, :, 0] - np.logaddexp(z[:, :, 1], z[:, :, 2])
    signals = {
        "inclusive": value,
        "contradiction": -z[:, :, 2] + np.logaddexp(z[:, :, 0], z[:, :, 1]),
        "contrast": z[:, :, 0] - z[:, :, 2],
    }
    if method == "marco":
        signals = {
            "category": z[:, :, 0],
            "detail": z[:, :, 1],
            "reverse": z[:, :, 2],
            "symmetric": z[:, :, 1:].mean(2),
        }
    outputs = {}
    votes = {}
    for name, evidence in signals.items():
        relative = evidence - evidence.mean(1, keepdims=True)
        adjustment = np.clip(relative, -2, 2) * 0.25
        permitted = choices != 17
        votes[name] = choices[rows, np.where(permitted, evidence, -np.inf).argmax(1)]
        choice = choices[rows, np.where(permitted, base + adjustment, -np.inf).argmax(1)]
        update = choice != choices[:, 0]
        i, j, k = ix[update], choices[update, 0], choice[update]
        out = prior.copy()
        out[i, k], out[i, j] = prior[i, j], prior[i, k]
        new, sel = selection(s, out)
        assert np.array_equal(new[ix], choice) and np.array_equal(sel, keep)
        assert np.array_equal(out.max(1), prior.max(1))
        assert np.array_equal(
            out[~np.isin(np.arange(len(out)), ix)], prior[~np.isin(np.arange(len(out)), ix)]
        )
        outputs[name] = out
    y = s["y"]
    labels = json.loads((ROOT / "unseen2000/labels.json").read_bytes())
    music = np.array([labels[i] == 117 for i in np.load(ROOT / "unseen2000/query.npz")["keys"]])
    reports = {}
    diag = dict(
        baseline=int((original[ix] == y[ix]).sum()),
        ceiling=int(((choices == y[ix, None]).any(1) & (y[ix] != 17)).sum()),
        effects={},
    )
    earlier = json.loads((D / "hypotheses-analysis.json").read_bytes())
    assert earlier["baseline"] == diag["baseline"] and earlier["ceiling"] == diag["ceiling"]
    for name, out in outputs.items():
        new = out.argmax(1)
        good = original[ix] == y[ix]
        changed = new[ix] == y[ix]
        fixed = int((changed & ~good).sum())
        lost = int((~changed & good).sum())
        reports[name] = score(s, out, music)
        assert reports[name]["1800"]["hits"] == int((keep & (original == y)).sum()) + fixed - lost
        diff = np.bincount(
            s["groups"][ix],
            weights=changed.astype(int) - good.astype(int),
            minlength=len(set(s["groups"])),
        )
        rng = np.random.default_rng(20261216)
        sample = np.array(
            [diff[rng.integers(len(diff), size=(100, len(diff)))].sum(1) for _ in range(100)]
        )
        diag["effects"][name] = [
            int((votes[name] == y[ix]).sum()),
            fixed,
            lost,
            int(changed.sum()),
            reports[name]["1800"]["hits"],
            *np.percentile(sample, [2.5, 97.5]).tolist(),
        ]
    print(diag)
    np.savez(D / f"cv{method}.npz", **outputs)
    (D / f"cv{method}.json").write_text(json.dumps(reports, indent=2))
    (D / f"{method}-analysis.json").write_text(json.dumps(diag, indent=2))


if __name__ == "__main__":
    import sys

    main(*sys.argv[1:])
