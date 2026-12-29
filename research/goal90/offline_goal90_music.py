"""Ablate music evidence. Every excluded video remains in the coverage denominator."""

from research.goal90.offline_goal90_host import ROOT, D
from research.goal90.offline_goal90_details import load_fields
from research.goal90.offline_goal90_topics import score
import json
import re
import numpy as np

MUSIC = re.compile(
    r"\b(?:music(?:a|al[ei]| video)?|concerto|concerti|concert|song|canzon[ei]|playlist|remix|album|official audio|official music video|festival musicale|karaoke|videoclip|lyrics|cantante|instrumental|rock band)\b",
    re.I,
)
GENRES = re.compile(r"\b(?:music|jazz|rhythm and blues)\b", re.I)


def signals(rows, fields, topics):
    direct = np.array([bool(MUSIC.search(r[0])) for r in rows])
    genre = np.array([any(GENRES.search(t) for t in tags) for tags in topics])
    support = np.array([bool(MUSIC.search(" ".join(v))) for v in fields])
    return {"topic": genre, "corroborated": (genre & support) | direct, "union": genre | direct}


def main():
    root = ROOT / "unseen2000"
    keys = np.load(root / "query.npz")["keys"].tolist()
    s = dict(np.load(D / "signals.npz"))
    labels = json.loads((root / "labels.json").read_bytes())
    meta = json.loads((root / "meta.json").read_bytes())
    rows = json.loads((D / "public.json").read_bytes())
    fields = load_fields(keys)
    topics = [meta[k]["topics"] for k in keys]
    music = np.array([str(labels[k]) == "117" for k in keys])
    primary = np.load(D / "cvdetails.npz")["fusion"]
    result = {}
    out = {}
    for name, block in signals(rows, fields, topics).items():
        z = primary.copy()
        z[block] = 0
        z[block, 17] = 1
        out[name] = z
        result[name] = score(s, z, music)
        print(name, result[name]["1800"], "extra veto", int((block & ~s["veto"]).sum()))
    np.savez_compressed(D / "cvmusic.npz", **out)
    (D / "cvmusic.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
