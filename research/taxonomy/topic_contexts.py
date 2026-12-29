"""Read the current account's video interests and sample titles for a local audit.
Run inside the server container with the account directory as sole argument.
"""

import json
from pathlib import Path
import re
import sys
import unicodedata


def words(text):
    return re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold())


def contexts(choices, history, limit=6):
    index = {}
    for row in choices:
        key = tuple(words(row["word"]))
        if key:
            index.setdefault(key, []).append(row)
        row.update(samples=[], matches=0)
    sizes = {len(k) for k in index}
    seen = set()
    for item in history:
        if not item.get("id") or not item.get("title") or item["id"] in seen:
            continue
        seen.add(item["id"])
        title = item["title"][:300]
        tokens = words(title)
        hits = {tuple(tokens[i : i + n]) for n in sizes for i in range(len(tokens) - n + 1)}
        for key in hits & index.keys():
            for row in index[key]:
                row["matches"] += 1
                if len(row["samples"]) < limit:
                    row["samples"].append(title)
    return dict(videos=len(seen), choices=choices)


def snapshot(directory):
    sys.path.insert(0, "/app/server")
    import tubehaus_server as server

    state = json.loads((directory / "shorts.json").read_text(encoding="utf-8"))
    library = json.loads((directory / "ytlib.json").read_text(encoding="utf-8"))
    server._rec_filter_automatic(state)
    rows = server._personal_state(state)["personal"]["choices"]["long"]
    known = server._yt_known_shorts(state.get("seen", {}))
    controls = [{"word": "analizziamo", "edited": False, "paused": False, "control": True}]
    return contexts(
        rows + controls, (v for v in library["hist"] if server._yt_kind(v, known) == "long")
    )


if __name__ == "__main__":
    print(json.dumps(snapshot(Path(sys.argv[1])), ensure_ascii=True))
