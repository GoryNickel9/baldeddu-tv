"""Audit direction of disagreements without storing individual results."""

import os
from collections import Counter
import numpy as np
from unittest.mock import patch
import research.offline.offline_balanced_compare as engine
from research.offline.offline_balanced_sample import ROOT, read, save, catalog


def audit():
    evaluate = engine.evaluate
    captures = []

    def track(truth, reference, extra, parents, excluded):
        hold = {parents[y] for y in excluded}
        captures.append(
            (
                np.array([parents[y] for y in truth]),
                np.where(np.isin(extra, list(hold)), "", extra),
            )
        )
        return evaluate(truth, reference, extra, parents, excluded)

    with patch.object(engine, "evaluate", track):
        result = engine.run()
    assert result == read(ROOT / "balanced-report.json")
    pairs = iter(captures)
    decision = {
        (variant, key): next(pairs)
        for variant in result["variants"]
        for key in ("standard", "conservative")
    }
    errors = {}
    for key in ("standard", "conservative"):
        actual, out = decision["twofold_topics", key]
        base = decision["base", key][1]
        video = decision["twofold_video", key][1]
        assert np.all(out[base != ""] == base[base != ""])

        def counts(mask):
            c = Counter(
                (catalog["labels"][a], catalog["labels"][b])
                for a, b in zip(actual[mask], out[mask])
                if a != b
            )
            return [dict(reference=a, prediction=b, n=n) for (a, b), n in c.most_common()]

        errors[key] = dict(
            all=counts(out != ""),
            extra=counts((out != "") & (base == "")),
            versus_video=dict(
                new=int(((out != "") & (video == "")).sum()),
                lost=int(((out == "") & (video != "")).sum()),
            ),
        )
        rec = result["variants"]["twofold_topics"][key]["extra"]
        assert sum(x["n"] for x in errors[key]["extra"]) == rec["local"] - rec["correct"]
    return errors


if __name__ == "__main__":
    os.umask(0o077)
    save(ROOT / "balanced-errors.json", audit())
