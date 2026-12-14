"""Build a private offline model from confirmed historical labels only."""
import argparse
import hashlib
import json
from pathlib import Path
import time

if __package__:
    from server.parts.topic_local import _topic_fit, _topic_local
    from .deepseek_full import api, sanitized
else:
    import sys
    sys.path.append(str(Path(__file__).resolve().parents[1] / "server" / "parts"))
    from topic_local import _topic_fit, _topic_local
    from deepseek_full import api, sanitized


def benchmark(rows):
    # Each title group is scored only by a model fitted without that fold.
    parts = [[] for _ in range(5)]
    for row in rows:
        key = " ".join(row[0].casefold().split()).encode()
        parts[int.from_bytes(hashlib.sha256(key).digest()[:4], "big") % 5].append(row)
    for i in range(5):
        rules = _topic_fit(r for j, fold in enumerate(parts) if i != j for r in fold)
        start = time.perf_counter()
        covered = correct = 0
        for title, author, label in parts[i]:
            guess = _topic_local(rules, title, author)
            covered += bool(guess)
            correct += guess == label
        print("fold", i, len(parts[i]), covered, correct, "seconds", round(time.perf_counter()-start, 4))


def confirmed_rows(lane, history):
    return [(*sanitized(vid, history[vid][:2]), lane["ids"][vid])
            for vid in lane.get("confirmed", {})
            if vid in history and vid not in lane["seedIds"] and lane["ids"].get(vid)]


def train(root, catalog, evaluate=False, recent=None):
    for kind in ("long", "short"):
        lane = catalog[kind]
        folder = root if kind == "long" else root / "shorts"
        history = json.loads((folder/"history.json").read_bytes())
        rows = [(*sanitized(vid, history[vid]), lane["ids"][vid])
                for vid in lane["seedIds"] if vid in history and lane["ids"].get(vid)
                and vid not in catalog.get("musicOnly", {})]
        rows.extend(confirmed_rows(lane, (recent or {}).get(kind, {})))
        print(kind, len(rows))
        if evaluate:
            benchmark(rows)
        rules = _topic_fit(rows)
        print("rules", len(rules), len(api.encode(rules)))
        lane["localRules"] = rules


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    train(Path.cwd(), json.loads(Path("catalog.json").read_bytes()), args.evaluate)
