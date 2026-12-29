"""Independent channel holdout. Public searches only. Never send account data."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import os
import html
import re
import time
import hashlib
import unicodedata
from research.offline.offline_balanced_sample import ids, old
from research.offline.offline_joint_compare import ROOT, read, save
from research.offline.offline_balanced_sample import history
from research.offline.offline_rare113 import fetch, names, guard, folders
from research.offline.offline_blind_sample import normalized

D = ROOT / "unseen2000"
QUERIES = "tecnologia|intelligenza artificiale|videogiochi|giochi da tavolo|cinema|finanza|divulgazione scientifica|comicità|politica|storia|sport|cucina|casa fai da te|motori|salute|scuola|lavoro|moda|animali|arte|famiglia|viaggi|geografia|musica|poker|notizie italiane|fotografia|cultura italiana|recensioni|economia".split(
    "|"
)


def rank(x):
    return hashlib.sha256(("unseen-20261215:" + x).encode()).hexdigest()


def norm(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", html.unescape(s)).casefold())


def exclude():
    live = ROOT.parent / "deepseek-full-v1"
    channels = set(read(ROOT / "meta-channels.json"))
    nameset = set()
    seen = set()
    titles = set()

    def add(data):
        seen.update(data)
        for r in data.values():
            if r and r[0]:
                titles.add(normalized(r))
            if len(r) > 1 and r[1]:
                nameset.add(norm(r[1]))

    for a in [ids, old, history, read(live / "topics.examples.json")["long"]]:
        add(a)
    for k in ("short", "long"):
        seen.update(read(live / "catalog.json")[k]["ids"])
    seen.update(read(live / "catalog.json")["musicOnly"])
    account = read(live / "channels.json")
    channels.update(account["ids"].values())
    channels.update(account["subs"])
    for f in [
        "balanced-api",
        "priority-test/balanced-api",
        "joint-lab/api",
        "meta-videos",
        "blind2000/meta",
    ]:
        a = read(ROOT / (f + ".json"))
        channels.update(a.get("channels", {}))
        channels.update(r["channel"] for r in a.get("videos", a).values() if r.get("channel"))
    for v in read(ROOT / "meta-channels.json").values():
        add({k: [t] for k, t in v["titles"].items()})
    add(read(ROOT / "blind2000/pool.json"))
    for folder in folders + ["active113", "partial113", "validation2000"]:
        d = ROOT / folder
        channels.update(f.stem for f in d.glob("UC??????????????????????.json"))
        if folder in folders:
            add(read(d / "pool.json"))
            channels.update(read(d / "api.json")["channels"])
            paths = d.glob("query-*.json")
        elif folder == "validation2000":
            paths = d.glob("?" * 64 + ".json")
        else:
            paths = d.glob("batch-*.json")
        for path in paths:
            for v in read(path):
                s = v["snippet"]
                channels.add(s["channelId"])
                add({v["id"]: [html.unescape(s["title"]), s["channelTitle"]]})
    return (
        {k for k in channels if re.fullmatch(r"UC[\w-]{22}", k)},
        nameset,
        seen,
        titles,
    )


def cached(path, kind, params):
    if not path.exists():
        for i in range(3):
            try:
                val = fetch(kind, **params)
                break
            except SystemExit as exc:
                if "404" in str(exc):
                    val = []
                    break
                if i == 2 or "403" in str(exc) or kind == "search":
                    raise
            except OSError:
                if i == 2:
                    raise
            time.sleep(i + 1)
        save(path, val)
    return read(path)


def main():
    guard()
    D.mkdir(exist_ok=True)
    if (D / "pool.json").exists():
        raise SystemExit("Frozen")
    forbidden, authors, seen, titles = exclude()

    def search(i):
        return cached(
            D / f"search-{i}.json",
            "search",
            dict(
                part="snippet",
                type="channel",
                q=QUERIES[i] + " italiano",
                regionCode="IT",
                relevanceLanguage="it",
                maxResults=50,
                fields="items(id/channelId,snippet/title)",
            ),
        )

    channels = {}
    with ThreadPoolExecutor(max_workers=3) as executor:
        for i, items in enumerate(executor.map(search, range(len(QUERIES)))):
            for v in items:
                k = v["id"]["channelId"]
                if k not in forbidden and norm(v["snippet"]["title"]) not in authors:
                    channels.setdefault(k, i)
    print("new channels", len(channels), flush=True)

    def uploads(c):
        return [
            v["contentDetails"]["videoId"]
            for v in cached(
                D / (c + ".json"),
                "playlistItems",
                dict(
                    part="contentDetails",
                    playlistId="UU" + c[2:],
                    maxResults=28,
                    fields="items(contentDetails/videoId)",
                ),
            )
        ]

    def get(batch):
        token = ",".join(batch)
        return cached(
            D / (rank(token) + ".json"),
            "videos",
            dict(
                part="snippet,topicDetails,contentDetails",
                id=token,
                fields="items(id,snippet(title,channelTitle,channelId,categoryId,liveBroadcastContent),contentDetails/duration,topicDetails/topicCategories)",
            ),
        )

    pool = defaultdict(list)
    ordered = sorted(channels, key=rank)
    with ThreadPoolExecutor(max_workers=6) as executor:
        for i in range(0, len(ordered), 100):
            batch = ordered[i : i + 100]
            q = list(
                dict.fromkeys(
                    k for group in executor.map(uploads, batch) for k in group if k not in seen
                )
            )
            for group in executor.map(get, [q[j : j + 50] for j in range(0, len(q), 50)]):
                for v in group:
                    k = v["id"]
                    s = v["snippet"]
                    c = s["channelId"]
                    row = [html.unescape(s["title"]), s["channelTitle"], "unseen"]
                    t = normalized(row)
                    match = re.fullmatch(
                        r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?",
                        v.get("contentDetails", {}).get("duration", ""),
                    )
                    if (
                        not match
                        or sum(int(x or 0) * y for x, y in zip(match.groups(), (3600, 60, 1)))
                        <= 180
                    ):
                        continue
                    if (
                        s["liveBroadcastContent"] != "none"
                        or re.search(r"#shorts?\b", row[0], re.I)
                        or not t
                        or t in titles
                        or k in seen
                        or c not in batch
                        or not norm(row[1])
                        or norm(row[1]) in authors
                    ):
                        continue
                    seen.add(k)
                    titles.add(t)
                    pool[c].append(
                        (
                            k,
                            row,
                            dict(
                                channel=c,
                                category=s["categoryId"],
                                topics=names(v.get("topicDetails", {}).get("topicCategories", [])),
                                profile=False,
                            ),
                        )
                    )
            cap = sum(min(6, len(v)) for v in pool.values())
            print(i + len(batch), len(pool), cap, flush=True)
            if cap >= 2050:
                break
    for v in pool.values():
        v.sort(key=lambda x: rank(x[0]))
    selected = [v[j] for j in range(12) for c in sorted(pool, key=rank) if len(v := pool[c]) > j][
        :2000
    ]
    assert len(selected) == 2000 and len({normalized(v) for k, v, m in selected}) == 2000
    selected.sort(key=lambda x: rank(x[0]))
    save(D / "meta.json", {k: m for k, r, m in selected})
    save(D / "pool.json", {k: r for k, r, m in selected})
    print(
        "excluded",
        len(forbidden),
        len(authors),
        "searches represented",
        len(set(channels[m["channel"]] for k, r, m in selected)),
    )


if __name__ == "__main__":
    os.umask(0o077)
    main()
