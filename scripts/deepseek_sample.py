"""Read-only input for the pilot. Run inside the server container."""
import json
from pathlib import Path
import random
import re
import sys
import unicodedata


def clean(value, size):
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFC", value)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    text = re.sub(r"(?i)(?:https?://|www\.|(?:music\.)?youtube\.com/|youtu\.be/)\S+|\S+@\S+\.\S+", "", text)
    return " ".join(text.split())[:size]


def sample(items, classify, count=500):
    unique = {}
    seen = set()
    for item in items:
        vid = item.get("id")
        if not isinstance(vid, str) or not re.fullmatch(r"[\w-]{11}", vid) or vid in unique:
            continue
        if classify(item) != "long":
            continue
        title = clean(item.get("title"), 160).replace(vid, "").strip()
        author = clean(item.get("author"), 80).replace(vid, "").strip()
        key = (title.casefold(), author.casefold())
        if len(title) < 4 or not author or key in seen or re.search(
            r"(?i)^(?:video (?:privato|rimosso|eliminato)|(?:private|deleted) video|hai guardato)$", title
        ):
            continue
        seen.add(key)
        unique[vid] = [title, author]
    if len(unique) < count:
        raise ValueError("Campione insufficiente")
    return random.Random(20261214).sample(list(unique.values()), count)


if __name__ == "__main__":
    sys.path.insert(0, "/app/server")
    import tubehaus_server as server

    directory = Path(sys.argv[1])
    state = json.loads((directory / "shorts.json").read_text(encoding="utf-8"))
    library = json.loads((directory / "ytlib.json").read_text(encoding="utf-8"))
    known = server._yt_known_shorts(state.get("seen", {}))
    print(json.dumps(sample(library["hist"], lambda v: server._yt_kind(v, known)), ensure_ascii=True))
