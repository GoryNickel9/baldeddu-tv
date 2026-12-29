"""Fetch public ordinary videos using generic Italian queries. No account data in requests."""

from collections import Counter
import sys
import os
import json
import re
import html
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
from research.offline.offline_balanced_sample import ids, old
from research.offline.offline_joint_compare import ROOT, read, save, identity
from research.offline.offline_youtube_topics_fetch import names, KEY, get_topics
from research.offline.offline_relabel37 import guard

folders = ["rare113", "digital113", "art113", "artmore113"]
folder = next((x for x in folders if "--" + x in sys.argv), "rare113")
D = ROOT / folder
queries = {
    24: "wargame da tavolo regolamento italiano",
    57: "giardinaggio orto potatura consigli",
    58: "sicurezza casa antifurto allarme domestico",
    59: "pulizie casa manutenzione elettrodomestici",
    63: "ingegneria ferroviaria come funzionano treni",
    65: "nutrizione dieta alimentazione nutrizionista",
    72: "lezione matematica scuola media esercizi",
    80: "trucco cosmetici tutorial make up italiano",
    84: "veterinario salute cani e gatti",
    91: "arte digitale disegno digitale procreate tutorial italiano",
    95: "educazione figli pedagogista genitori",
    100: "collezionismo monete rare collezione",
    102: "lavorare freelance come trovare clienti",
    104: "contratto lavoro stipendio busta paga",
    106: "nostalgia anni 90 2000 ricordi infanzia",
    109: "guida turistica itinerario cosa vedere viaggio",
    111: "consigli pratici organizzare viaggio valigia",
    112: "vivere all'estero trasferirsi esperienza",
    114: "geografia mappe confini strani",
    119: "spettacolo teatrale commedia teatro italiano",
    120: "danza contemporanea spettacolo di danza",
}
if folder == "art113":
    queries = {91: "arte digitale immersiva mostre opere artisti NFT arte digitale"}
if folder == "artmore113":
    queries = {91: "digital art exhibition immersive new media generative art"}


def fetch(kind, **params):
    req = Request(
        "https://www.googleapis.com/youtube/v3/" + kind + "?" + urlencode(params),
        headers={"X-Goog-Api-Key": KEY.read_text().strip()},
    )
    try:
        with urlopen(req, timeout=25) as r:
            return json.load(r)["items"]
    except HTTPError as e:
        raise SystemExit(f"{kind}: HTTP {e.code}") from None


def rare_pool():
    return read(D / "pool.json")


def main():
    guard()
    D.mkdir(exist_ok=True)
    if (D / "pool.json").exists():
        raise SystemExit("Frozen snapshot already present")
    live = read(ROOT.parent / "deepseek-full-v1/catalog.json")
    seen = set(ids) | set(old) | set(live["short"]["ids"]) | set(live["musicOnly"])
    titles = {identity(v) for v in [*ids.values(), *old.values()]}
    for previous in folders[: folders.index(folder)]:
        first = read(ROOT / previous / "pool.json")
        seen.update(first)
        titles.update(identity(v) for v in first.values())
    pool = {}
    videos = {}
    channels = Counter()
    for i, query in queries.items():
        path = D / f"query-{i}.json"
        if not path.exists():
            items = fetch(
                "search",
                part="snippet",
                type="video",
                q=query,
                regionCode="IT",
                relevanceLanguage="it",
                videoDuration="medium",
                maxResults=50,
                fields="items(id/videoId)",
            )
            keys = [v["id"]["videoId"] for v in items if v["id"].get("videoId")]
            assert keys and len(keys) <= 50
            results = fetch(
                "videos",
                part="snippet,topicDetails,contentDetails",
                id=",".join(keys),
                fields="items(id,snippet(title,channelTitle,channelId,categoryId),contentDetails/duration,topicDetails/topicCategories)",
            )
            save(path, results)
        for v in read(path):
            k = v["id"]
            s = v["snippet"]
            c = s["channelId"]
            row = [html.unescape(s["title"]), s["channelTitle"], str(i)]
            match = re.fullmatch(r"PT(\d+)M(?:\d+S)?", v["contentDetails"]["duration"])
            if (
                not match
                or int(match[1]) < 4
                or s["categoryId"] == "10"
                or re.search(r"#shorts?\b", row[0], re.I)
            ):
                continue
            if k in seen or identity(row) in titles or channels[c] >= 3:
                continue
            seen.add(k)
            titles.add(identity(row))
            channels[c] += 1
            pool[k] = row
            videos[k] = dict(
                channel=c,
                topics=names(v.get("topicDetails", {}).get("topicCategories", [])),
            )
        print(i, len(pool), flush=True)
    if not (D / "api.json").exists():
        save(
            D / "api.json",
            dict(
                videos=videos,
                channels=get_topics("channels", sorted(channels), KEY.read_text().strip()),
            ),
        )
    assert set(read(D / "api.json")["videos"]) == set(pool)
    save(D / "pool.json", pool)


if __name__ == "__main__":
    os.umask(0o077)
    main()
