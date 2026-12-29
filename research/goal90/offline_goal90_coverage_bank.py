"""Public training expansion using taxonomy and historical bank only. Pi lab."""

from research.paths import manifest_path
from research.goal90.offline_goal90_bank import (
    ROOT,
    D,
    F,
    TEST,
    SOURCE,
    extra,
    read,
    norm,
    normalized,
    digest,
    cached,
    guard,
    names,
    key,
)
import json, re, html, sys, subprocess, fcntl

DEST = D / "coverage-bank"
QUERIES = {
    3: "modelli linguistici locali open source italiano",
    6: "programmare assistente coding intelligenza artificiale",
    15: "videogiochi di ruolo strategia recensioni italiano",
    17: "retrogaming console retro giochi recensione italiano",
    19: "sviluppare videogiochi indie italiano",
    20: "speedrun videogioco challenge italiano",
    21: "dungeons dragons giochi di ruolo italiano",
    23: "rompicapi puzzle logica soluzione italiano",
    24: "wargame strategia miniature gioco da tavolo",
    29: "riassunto trama serie tv film italiano",
    37: "biologia genetica divulgazione italiano",
    38: "matematica logica divulgazione italiano",
    41: "stand up comedy monologo italiano",
    57: "giardinaggio orto coltivare consigli",
    58: "sicurezza casa domotica sensori abitazione",
    59: "pulizia casa manutenzione elettrodomestici",
    72: "matematica lezione esercizi scuola media",
    74: "diritto cittadini avvocato legge spiegata",
    80: "makeup trucchi cosmetici tutorial italiano",
    82: "fauna selvatica documentario animali italiano",
    86: "sketch divertente parodia poker italiano",
    87: "casinò scommesse documentario italiano",
    97: "pokemon carte apertura pacchetti italiano",
    98: "yu gi oh magic carte mazzo italiano",
    99: "valore mercato carte collezionabili italiano",
    100: "collezionismo rarità collezione monete italiano",
    102: "freelance imprenditore aprire attività italiano",
    104: "stipendio busta paga contratto lavoro italiano",
    105: "fumetteria collezione fumetti manga italiano",
    106: "nostalgia ricordi anni 90 anni 2000 italiano",
    108: "fandom community fan cosplay italiano",
    111: "consigli viaggio preparare valigia organizzare vacanze",
    114: "geografia mappe confini curiosità italiano",
}


def verify():
    subprocess.run(["sha256sum", "--quiet", "-c", DEST / "training.sha256"], check=True)
    data = read(DEST / "pool.json")
    meta = read(DEST / "meta.json")
    assert set(meta) == set(data) and len(data) > 0
    channels = {m["channel"] for m in meta.values()}
    assert len(channels) == len(data) == len(set(map(normalized, data.values())))
    assert all(v["seconds"] > 180 for v in meta.values())
    for directory in [SOURCE, TEST, F]:
        other = read(directory / "pool.json")
        assert not channels & {v["channel"] for v in read(directory / "meta.json").values()}
        assert not set(other) & set(data)
        assert not {norm(r[1]) for r in other.values()} & {norm(r[1]) for r in data.values()}
        assert not set(map(normalized, other.values())) & set(map(normalized, data.values()))
    print("verified", len(data), "distinct channels", flush=True)


def collect():
    if (DEST / "training.sha256").exists():
        verify()
        return
    guard()
    blocked, authors, seen, titles = extra()
    for folder in (TEST, F):
        blocked.update(p.stem for p in folder.glob("UC??????????????????????.json"))
        blocked.update(m["channel"] for m in read(folder / "meta.json").values())
        for video, row in read(folder / "pool.json").items():
            authors.add(norm(row[1]))
            titles.add(normalized(row))
            seen.add(video)
    previous = read(F / "labels.json")
    info = read(F / "meta.json")
    data = {}
    meta = {}
    for code, query in QUERIES.items():
        assert len({info[k]["channel"] for k, v in previous.items() if v == code}) < 2
        items = cached(
            DEST / f"search-{code}.json",
            "search",
            dict(
                part="snippet",
                q=query,
                type="video",
                regionCode="IT",
                relevanceLanguage="it",
                videoDuration="medium",
                maxResults=50,
                fields="items(id/videoId)",
            ),
        )
        ids = [i["id"]["videoId"] for i in items if i["id"].get("videoId")]
        if not ids:
            continue
        videos = cached(
            DEST / f"videos-{code}.json",
            "videos",
            dict(
                part="snippet,topicDetails,contentDetails",
                id=",".join(ids),
                fields="items(id,snippet(title,channelTitle,channelId,categoryId,liveBroadcastContent),contentDetails/duration,topicDetails/topicCategories)",
            ),
        )
        added = 0
        for item in videos:
            video = item["id"]
            s = item["snippet"]
            c = s["channelId"]
            row = [html.unescape(s["title"]), s["channelTitle"], "coverage-bank"]
            duration = re.fullmatch(
                r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", item["contentDetails"]["duration"]
            )
            if not duration:
                continue
            secs = sum(int(v or 0) * w for v, w in zip(duration.groups(), [3600, 60, 1]))
            if (
                secs <= 180
                or s["liveBroadcastContent"] != "none"
                or video in seen
                or c in blocked
                or not norm(row[1])
                or norm(row[1]) in authors
                or not normalized(row)
                or normalized(row) in titles
                or re.search(r"#shorts?\b", row[0], re.I)
            ):
                continue
            data[video] = row
            meta[video] = dict(
                channel=c,
                category=s["categoryId"],
                seconds=secs,
                topics=names(item.get("topicDetails", {}).get("topicCategories", [])),
            )
            blocked.add(c)
            authors.add(norm(row[1]))
            seen.add(video)
            titles.add(normalized(row))
            added += 1
            if added == 18:
                break
        print(code, added, len(data), flush=True)
    for name, obj in [("pool", data), ("meta", meta)]:
        path = DEST / (name + ".json")
        path.with_suffix(".tmp").write_text(json.dumps({v: obj[v] for v in sorted(data, key=key)}))
        path.with_suffix(".tmp").replace(path)
    paths = [DEST / "pool.json", DEST / "meta.json", TEST / "inputs.sha256", F / "training.sha256"]
    (DEST / "training.sha256").write_text(
        "".join(f"{digest(p)}  {manifest_path(p)}\n" for p in paths)
    )
    verify()


if __name__ == "__main__":
    DEST.mkdir(exist_ok=True)
    with (DEST / "bank.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if "--collect" in sys.argv:
            collect()
        else:
            verify()
            import research.offline.offline_rare113 as source
            import research.offline.offline_validation113 as client

            client.OUT = source.D = DEST
            sys.argv.append("--rare")
            client.review()
