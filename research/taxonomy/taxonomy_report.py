"""Assemble the private, standalone review. No HTTP calls or library writes."""

from collections import Counter
import hashlib
import json
import re
from pathlib import Path
import sys
from datetime import datetime, timezone

from scripts.deepseek_full import api, sanitized
from research.paths import private_output


def read(root, name, default=None):
    f = root / (name + ".json")
    if default is not None and not f.exists():
        return default
    return json.loads(f.read_bytes())


def build(root):
    history, channels = read(root, "history"), read(root, "channels")
    first = read(root, "initial")
    second = read(root, "second", {})
    meta = read(root, "metadata", {})
    tree = api.taxonomy(read(root, "tree"))
    costs = read(root, "costs")
    stats = Counter()
    for entry in costs.values():
        if "at" not in entry:
            stats["unknown"] += 1
            continue
        dt = datetime.fromtimestamp(entry["at"], timezone.utc)
        peak = dt.weekday() < 5 and dt.hour in (1, 2, 3, 6, 7, 8, 9)
        stats["calls"] += 1
        stats["tokens"] += entry["input"] + entry["output"]
        stats["nano"] += (
            300 * (entry["input"] - entry["hit"]) + 6 * entry["hit"] + 1200 * entry["output"]
        ) / (1 if peak else 2)
    if set(first) != {vid for vid, row in history.items() if sanitized(vid, row)[0]}:
        raise ValueError("Prima classificazione incompleta")
    if any(first.get(vid) or vid not in history for vid in second):
        raise ValueError("Seconda classificazione incoerente")
    records, positions, names = [], {}, []
    subs = channels["subs"]

    def add(key, name):
        if key not in positions:
            positions[key] = len(names)
            names.append([name, key in subs])
        return positions[key]

    for key, name in subs.items():
        add(key, name)
    for vid, row in history.items():
        title, author = sanitized(vid, row)
        code = second.get(vid, first.get(vid, 0))
        if code and code not in tree:
            raise ValueError("Sottocategoria sconosciuta")
        details = meta.get(vid) or ["", "", ""]
        title = title or details[0]
        author = author or details[1]
        cid = channels["ids"].get(vid)
        channel = add(cid or "name/" + author, author) if (author or cid in subs) else -1
        method = (
            ("descrizione" if details[2] else "titolo recuperato") if vid in second else "titolo"
        )
        possible_short = bool(re.search(r"#shorts?\b", details[2], re.I))
        records.append(
            [
                title or "Titolo non disponibile",
                channel,
                code,
                method if title else "indisponibile",
                possible_short,
            ]
        )
    stats.update(
        markers=sum(r[4] for r in records),
        missing=len(history) - len(first),
        second=len(second),
        extra=sum(bool(k) for k in second.values()),
        descriptions=sum(bool(meta[k][2]) for k in second),
    )
    return dict(rows=records, names=names, tree=list(tree.values()), stats=dict(stats))


def render(data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    return template.replace("__KEY__", hashlib.sha256(raw.encode()).hexdigest()[:16]).replace(
        "__DATA__", raw.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    )


if __name__ == "__main__":
    result = build(Path.cwd())
    api.save(private_output(Path(sys.argv[1])), render(result).encode())
    print(
        result["stats"],
        "records",
        len(result["rows"]),
        "channels",
        len(result["names"]),
        "uncertain",
        sum(r[2] == 0 for r in result["rows"]),
    )
