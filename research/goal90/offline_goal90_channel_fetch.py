"""Private development snapshot of public channel descriptions and keywords only."""

from research.goal90.offline_goal90_host import ROOT, D
import hashlib, json, re
from research.offline.offline_unseen_fetch import guard, fetch
from research.goal90.offline_goal90_details import sanitize
import numpy as np

F = D / "channel-cues"


def get():
    guard()
    F.mkdir(exist_ok=True)
    metadata = json.loads((ROOT / "unseen2000/meta.json").read_bytes())
    ids = sorted({x["channel"] for x in metadata.values()})
    assert len(ids) == 395
    assert not set(ids) & {
        r["channel"] for r in json.loads((D / "validation/meta.json").read_bytes()).values()
    }
    records = {}
    for i in range(0, len(ids), 50):
        batch = ids[i : i + 50]
        key = ",".join(batch)
        file = F / (hashlib.sha256(key.encode()).hexdigest() + ".json")
        if not file.exists():
            items = fetch(
                "channels",
                part="snippet,brandingSettings",
                id=key,
                fields="items(id,snippet(description),brandingSettings(channel(keywords)))",
            )
            assert all(x["id"] in batch for x in items)
            chunk = {}
            for item in items:
                desc = item.get("snippet", {}).get("description", "")
                tags = item.get("brandingSettings", {}).get("channel", {}).get("keywords", "")
                clean = lambda v: re.sub(r"\+?\d[\d ()-]{7,}\d", " ", sanitize(v))
                chunk[item["id"]] = [clean(desc), clean(tags.replace('"', " "))]
            tmp = F / "partial"
            tmp.write_text(json.dumps(chunk))
            tmp.replace(file)
        records.update(json.loads(file.read_bytes()))
    arr = [records.get(k, ["", ""]) for k in ids]
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]
    group = np.load(D / "signals.npz")["groups"]
    assert [ids[i] for i in group] == [metadata[k]["channel"] for k in keys]
    print(
        "returned",
        len(records),
        "description",
        sum(bool(a) for a, b in arr),
        "keywords",
        sum(bool(b) for a, b in arr),
    )
    (F / "text.json").write_text(json.dumps(arr))


if __name__ == "__main__":
    get()
