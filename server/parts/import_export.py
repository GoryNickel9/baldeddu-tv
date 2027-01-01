# TubeHaus server, part "import_export": loaded by tubehaus_server.py into its one namespace, in order
# ---------- import / export: your data is never stuck here ----------
# Export: a full TubeHaus backup (re-importable), Invidious' export format, the CSV Google
# Takeout uses for subscriptions, or OPML for any feed reader.
# Import: any of those, plus NewPipe and FreeTube exports, Google Takeout's watch history and
# playlists, and a plain list of video links.
UCID = re.compile(r"UC[\w-]{22}")
VID = re.compile(r"[\w-]{11}")


def ytlib_export(fmt, d=None):
    given = d is not None
    if d is None:
        with yt_lock:
            d = _yt_load()
    else:   # public mode: the visitor's own library, sent from their browser
        d = {k: d.get(k) or ({} if k in ("subs", "pos", "playlists") else []) for k in
             ("subs", "hist", "pos", "wl", "likes", "dislikes", "playlists", "groups", "hidden")}
        d["groups"] = _yt_groups(d["groups"])
        d["hidden"] = _hide([], _hidden_ids(d["hidden"]))     # only video ids, at most 5,000, into the file (#622)
    day = time.strftime("%Y-%m-%d")
    if fmt == "invidious":
        body = {"subscriptions": list(d["subs"]), "watch_history": [h["id"] for h in d["hist"]], "preferences": {},
                "playlists": [{"title": p.get("title", ""), "description": "", "privacy": "Private",
                               "videos": [x["id"] for x in p.get("items", [])]} for p in d["playlists"].values()]}
        return f"invidious-export-{day}.json", "application/json", json.dumps(body, ensure_ascii=False, indent=1).encode()
    if fmt == "csv":
        import csv
        import io
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["Channel Id", "Channel Url", "Channel Title"])
        for cid, s in d["subs"].items():
            w.writerow([cid, f"http://www.youtube.com/channel/{cid}", s.get("name", "")])
        return f"subscriptions-{day}.csv", "text/csv; charset=utf-8", buf.getvalue().encode()
    if fmt == "opml":
        from xml.sax.saxutils import quoteattr
        rows = "".join(f'\n      <outline text={quoteattr(s.get("name") or cid)} title={quoteattr(s.get("name") or cid)} type="rss" '
                       f'xmlUrl="https://www.youtube.com/feeds/videos.xml?channel_id={cid}"/>' for cid, s in d["subs"].items())
        xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<opml version="1.1">\n  <head><title>Baldeddu TV subscriptions</title></head>\n'
               '  <body>\n    <outline text="YouTube" title="YouTube">' + rows + '\n    </outline>\n  </body>\n</opml>\n')
        return f"subscriptions-{day}.opml", "text/x-opml; charset=utf-8", xml.encode()
    sh = {}
    if not given:
        with sh_lock:
            sh = jload(_shorts_file(), {})
        sh = {k: v for k, v in sh.items() if k != "ev"} if isinstance(sh, dict) else {}   # (ev: only against counting twice)
        _rec_filter_automatic(sh)
        _yt_mark_history(d["hist"], sh.get("seen") or ())
    body = {"format": "tubehaus-backup", "version": 1, "exported": int(time.time()), **d, "shorts": sh}
    return f"tubehaus-backup-{day}.json", "application/json", json.dumps(body, ensure_ascii=False).encode()


def _yt_parse_ts(s):
    try:
        return int(datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp())
    except Exception:
        return 0


_TAKEOUT_SUFFIXES = ("-videos", "-video", "-동영상", "-vidéos", "-vídeos", "-videó", "-動画", "-视频", "-影片", "-видео", "-filmy")
_TAKEOUT_PREFIXES = ("فيديوهات ",)     # Arabic Takeout puts "videos" before the playlist name
_TAKEOUT_LIKED = {"liked videos", "video piaciuti", "video che mi piacciono", "좋아요 표시한 동영상", "vidéos j'aime", "videos que me gustan", "mag ich-videos", "高く評価した動画"}
_TAKEOUT_LATER = {"watch later", "guarda più tardi", "나중에 볼 동영상", "à regarder plus tard", "ver más tarde", "später ansehen", "後で見る"}


def _freetube_meta(v, at_ms):
    """A FreeTube playlist item or history entry; FreeTube keeps times in milliseconds."""
    def sec(t):
        try:
            t = int(t or 0)
        except Exception:
            return 0
        return t // 1000 if t > 100_000_000_000 else t
    if not isinstance(v, dict):
        return None
    m = _yt_meta({"id": v.get("videoId"), "title": v.get("title"), "author": v.get("author"),
                  "authorId": v.get("authorId") if UCID.fullmatch(str(v.get("authorId") or "")) else "",
                  "len": v.get("lengthSeconds"), "published": sec(v.get("published")), "views": v.get("viewCount")})
    if m:
        m["at"] = sec(at_ms)
    return m


def _takeout_cells(text):
    """the insides of Takeout's <div class="content-cell ... body-1"> cells, found with str.find: a
    regular expression here took quadratic time on a file of opening tags that never close"""
    pos = 0
    while True:
        i = text.find('<div class="content-cell', pos)
        if i < 0:
            return
        j = text.find('">', i)
        k = text.find("</div>", j) if j >= 0 else -1
        if k < 0:
            return
        previous, pos = pos, k + 6
        head = text[i + 12:j]                  # content-cell mdl-cell ... body-1
        if head.endswith("body-1") and '"' not in head and k - j < 20000:
            # The product header precedes the activity, even when its link points to www.youtube.com.
            heading = text[max(previous, i - 2048):i]
            header = heading.rfind('<div class="header-cell')
            music = header >= 0 and bool(re.search(r"\bYouTube\s+Music\b", heading[header:].split("</div>", 1)[0], re.I))
            yield text[j + 2:k], music


def _takeout_url(url):
    """Return a YouTube video ID and the format indicated by its URL."""
    try:
        u = urllib.parse.urlsplit(str(url))
    except ValueError:
        return None
    if u.scheme not in ("http", "https"):
        return None
    if u.hostname == "youtu.be":
        vid = u.path.strip("/")
    elif u.hostname in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
        if u.path == "/watch":
            vid = urllib.parse.parse_qs(u.query).get("v", [""])[0]
        elif u.path.startswith("/shorts/"):
            vid = u.path[8:].rstrip("/")
        else:
            return None
    else:
        return None
    if not VID_RE.fullmatch(vid):
        return None
    return vid, "music" if u.hostname == "music.youtube.com" else "short" if u.path.startswith("/shorts/") else "long"


def _takeout_html_entries(text):
    """HTML dates are localized. Use the original order, newest first."""
    import html
    now = int(time.time())
    for i, (cell, music) in enumerate(_takeout_cells(text)):
        v = re.search(r'href="([^"]+)"[^>]*>(.*?)</a>', cell, re.S)
        source = _takeout_url(html.unescape(v.group(1))) if v else None
        if not source:
            continue
        vid, kind = source
        ch = re.search(r'href="https?://(?:(?:www|music|m)\.)?youtube\.com/channel/(UC[\w-]{22})"[^>]*>(.*?)</a>', cell, re.S)
        yield dict(id=vid, kind="music" if music else kind, title=html.unescape(v.group(2)).strip(),
                   author=html.unescape(ch.group(2)).strip() if ch else "", authorId=ch.group(1) if ch else "", at=now - i)


def _takeout_json_entries(data):
    for x in data:
        if not isinstance(x, dict):
            continue
        source = _takeout_url(x.get("titleUrl"))
        if not source:
            continue
        vid, kind = source
        subtitles = x.get("subtitles")
        ch = subtitles[0] if isinstance(subtitles, list) and subtitles and isinstance(subtitles[0], dict) else {}
        cm = UCID.search(str(ch.get("url", "")))
        products = x.get("products")
        names = [x.get("header")] + (products if isinstance(products, list) else [])
        if any(str(name).strip().lower() == "youtube music" for name in names) or _yt_kind(x) == "music":
            kind = "music"
        elif kind != "music" and _yt_kind(x) == "short":
            kind = "short"
        yield dict(id=vid, kind=kind, title=re.sub(r"^(?:Watched|Hai guardato) ", "", str(x.get("title", ""))),
                   author=ch.get("name", ""), authorId=cm.group(0) if cm else "", at=_yt_parse_ts(x.get("time")))


def _takeout_history(out, entries):
    # Keep every watched ID, including YouTube Music and entries below the detail window.
    # A track never occupies a slot in the 20k video/Short history.
    ids = {}
    for entry in entries:
        ids[entry["id"]] = None
        if len(ids) > 500_000:
            break
        if entry["kind"] != "music" and len(out["hist"]) < HIST_MAX:
            out["hist"].append(dict(_yt_meta(entry), at=entry["at"]))
    if ids:
        out["format"] = "takeout-history"
        out["takeoutIds"] = "".join(ids)
    return out


def _takeout_rebuild_rows(text):
    """Offline input for _rec_rebuild_history. No HTML, timestamps, account fields or music leave this step."""
    text = text.lstrip("\ufeff").strip()
    entries = _takeout_json_entries(json.loads(text)) if text.startswith("[") else _takeout_html_entries(text)
    rows = []
    for entry in entries:
        if entry["kind"] == "music":
            continue
        meta = _yt_meta(entry)
        rows.append({k: meta[k] for k in ("id", "authorId", "title", "short") if k in meta})
        if len(rows) == REC_HISTORY_LIMIT:
            break
    return rows


def _takeout_playlist(text, name):
    """One Takeout playlist CSV (video ID, time added). The title is the older files' Title
    column, else the file name without Takeout's "-videos" (" - video" in some languages)."""
    import csv
    import io
    rows = list(csv.reader(io.StringIO(text)))
    items = []
    for r in rows:
        if len(r) > 1 and VID.fullmatch(r[0].strip()) and re.match(r"\d{4}-\d{2}-\d{2}", r[1].strip()):
            m = _yt_meta({"id": r[0].strip()})
            when = r[1].strip()
            m["at"] = _yt_parse_ts(when) or _yt_parse_ts(when.replace(" UTC", "+00:00").replace(" ", "T", 1))
            items.append(m)
    if not items:
        return None
    title = ""
    head = [c.strip().lower() for c in rows[0]] if rows else []
    if "title" in head and len(rows) > 1 and len(rows[1]) > head.index("title"):
        title = rows[1][head.index("title")].strip()
    if not title:
        base = re.sub(r"\.[^.]*$", "", re.split(r"[\\/]", str(name or ""))[-1])
        low = base.lower()
        title = next((base[:-len(t)] for s in _TAKEOUT_SUFFIXES for t in (s, " - " + s[1:]) if low.endswith(t)), None)
        if title is None:       # no suffix: the prefix style, where the playlist name follows "videos"
            title = next((base[len(p):] for p in _TAKEOUT_PREFIXES if base.startswith(p) and base[len(p):].strip()), base)
    return title.strip()[:150], items


# one video's link as people copy it: watch?v=, youtu.be/, shorts/, live/ or embed/ (not a playlist's embed/videoseries),
# with or without https://.
# The same rules as the apps' (ASCII only, as on the JVM): a watch link goes on after "&" or "#", the others after "?" or "#"
_VIDEO_LINK = re.compile(r"(?:https?://)?(?:(?:(?:www|m|music)\.)?youtube\.com/watch\?(?:[^&#\s]*&)*v=([\w-]{11})(?:[&#]\S*)?"
                         r"|youtu\.be/([\w-]{11})(?:[?#]\S*)?"
                         r"|(?:(?:www|m|music)\.)?youtube\.com/(?:shorts|live|embed)/(?!videoseries)([\w-]{11})(?:[?#]\S*)?)", re.A)


def _video_links(text):
    """A plain list of video links, one per line (empty lines and yt-dlp's #, ; and ] comment lines
    skipped): its first 5,000 videos in the file's order, each once (a list shows a video once), or None
    when any other line is there."""
    items = {}
    for line in re.split(r"\r\n|\n|\r", text):
        line = line.strip()
        if not line or line[0] in "#;]":
            continue
        m = _VIDEO_LINK.fullmatch(line)
        if not m:
            return None
        vid = next(g for g in m.groups() if g)
        if len(items) < 5000 and vid not in items:
            items[vid] = _yt_meta({"id": vid})
    return list(items.values()) or None


def _list_words(s):
    return s.lower().replace("-", " ").replace("_", " ")


_LIKED_WORDS = [_list_words(w) for w in _TAKEOUT_LIKED]
_LATER_WORDS = [_list_words(w) for w in _TAKEOUT_LATER]


def _video_list_as(name, items, out):
    """The apps' videoListAs: a list of videos with no dates goes where its file's name says, liked
    videos, Watch later, or else a playlist of that name. Never history nor subscriptions."""
    stem = re.sub(r"\.[^.]*$", "", re.split(r"[\\/]", str(name or ""))[-1])
    # the whole stem, before a Takeout suffix comes off ("Mag ich-Videos" is German liked videos),
    # and the stem and the names the same way: lower case, "-" and "_" as spaces
    words = _list_words(stem)
    if any(w in words for w in _LIKED_WORDS) or re.search(r"\blike[sd]?\b", words):
        out["likes"] = items
    elif any(w in words for w in _LATER_WORDS):
        out["wl"] = items
    else:
        base = next((stem[:-len(s)] for s in _TAKEOUT_SUFFIXES if stem.lower().endswith(s)), stem).strip()
        out["playlists"].append({"title": (base or "Imported")[:150], "items": items})


def ytlib_parse_import(text, name=""):
    """Turn an export file from TubeHaus, Invidious, NewPipe, FreeTube (profiles, playlists,
    history), Google Takeout (CSV subscriptions, watch-history.json or .html, playlist CSVs), any
    OPML or a plain list of video links into one shape. [name], the file's name, only names a
    Takeout playlist or a list of links. Pure, so it can be tested."""
    out = {"format": None, "subs": {}, "hist": [], "playlists": [], "wl": [], "likes": [], "dislikes": [],
           "pos": {}, "shorts": None, "groups": [], "hidden": [], "blocked": {}}
    text = text.lstrip("﻿").strip()

    def sub(cid, name="", thumb=""):
        if cid and UCID.fullmatch(cid) and cid not in out["subs"]:
            out["subs"][cid] = {"name": str(name or cid)[:200], "thumb": str(thumb or "")[:500]}

    def meta(v):
        return _yt_meta(v) if isinstance(v, dict) else (_yt_meta({"id": v}) if isinstance(v, str) else None)

    data = None
    try:
        data = json.loads(text)
    except Exception:
        pass
    # FreeTube's .db exports: one JSON object per line, each a profile (its subscriptions), a
    # playlist or a watched video; playlists exported before 0.20 are one JSON array
    rows = None
    if data is None and text.startswith("{"):
        rows = []
        for line in text.splitlines():
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    elif isinstance(data, dict) and ("playlistName" in data or "timeWatched" in data):
        rows = [data]
    elif isinstance(data, list) and data and isinstance(data[0], dict) and "playlistName" in data[0]:
        rows = data
    if rows:
        for r in rows:
            if not isinstance(r, dict) or r.get("$deleted"):
                continue
            for s in r.get("subscriptions") or []:
                if isinstance(s, dict):
                    sub(s.get("id"), s.get("name"), s.get("thumbnail"))
            if isinstance(r.get("playlistName"), str):
                items = [m for m in (_freetube_meta(v, (v or {}).get("timeAdded") if isinstance(v, dict) else 0)
                                     for v in r.get("videos") or []) if m]
                out["playlists"].append({"title": r["playlistName"][:150], "items": items})
            elif "timeWatched" in r:
                m = _freetube_meta(r, r.get("timeWatched"))
                if m:
                    out["hist"].append(m)
        if out["subs"] or out["playlists"] or out["hist"]:
            out["format"] = "freetube"
            seen = set()
            out["hist"] = [h for h in sorted(out["hist"], key=lambda h: -h["at"])
                           if not (h["id"] in seen or seen.add(h["id"]))][:20000]
            return out
    if isinstance(data, dict) and data.get("format") == "tubehaus-backup":
        out["format"] = "tubehaus"
        for cid, s in (data.get("subs") or {}).items():
            sub(cid, (s or {}).get("name"), (s or {}).get("thumb"))
        for x in data.get("hist") or []:
            h = meta(x)
            if h:
                if isinstance(x, dict) and str(x.get("at", "")).isdigit():
                    h["at"] = int(x["at"])
                out["hist"].append(h)
        out["wl"] = [m for m in (meta(x) for x in data.get("wl") or []) if m]
        out["likes"] = [m for m in (meta(x) for x in data.get("likes") or []) if m]
        out["dislikes"] = [x for x in data.get("dislikes") or [] if isinstance(x, str) and VID.fullmatch(x)]
        out["hidden"] = _hide([], _hidden_ids(data.get("hidden")))
        blocked = data.get("blocked")
        if isinstance(blocked, dict):
            out["blocked"] = {cid: (name[:200] if isinstance(name, str) and name else cid)
                              for cid, name in blocked.items() if UCID.fullmatch(cid)}
        for pid, p in (data.get("playlists") or {}).items():
            out["playlists"].append({"id": pid, "title": str(p.get("title", ""))[:150],
                                     "items": [m for m in (meta(x) for x in p.get("items") or []) if m]})
        out["pos"] = {k: v for k, v in (data.get("pos") or {}).items()
                      if VID.fullmatch(k) and isinstance(v, list) and len(v) == 3}
        out["shorts"] = data.get("shorts") if isinstance(data.get("shorts"), dict) else None
        out["groups"] = _yt_groups(data.get("groups"))
        return out
    if isinstance(data, dict) and isinstance(data.get("subscriptions"), list):
        subs = data["subscriptions"]
        if subs and isinstance(subs[0], dict) and "url" in subs[0]:
            out["format"] = "newpipe"
            for s in subs:
                m = UCID.search(str(s.get("url", "")))
                if m and str(s.get("service_id", 0)) == "0":
                    sub(m.group(0), s.get("name"))
        elif subs and isinstance(subs[0], dict):
            out["format"] = "freetube"
            for s in subs:
                sub(s.get("id"), s.get("name"), s.get("thumbnail"))
        else:
            out["format"] = "invidious"
            for cid in subs:
                sub(str(cid))
        hist = [x for x in data.get("watch_history") or [] if isinstance(x, str) and VID.fullmatch(x)]
        now = int(time.time())
        out["hist"] = [dict(_yt_meta({"id": v}), at=now - i) for i, v in enumerate(hist[:HIST_MAX])]
        for p in data.get("playlists") or []:
            if isinstance(p, dict):
                ids = [v for v in p.get("videos") or [] if isinstance(v, str) and VID.fullmatch(v)]
                out["playlists"].append({"title": str(p.get("title") or "Imported")[:150],
                                         "items": [_yt_meta({"id": v}) for v in ids]})
        return out
    if isinstance(data, list) and data and isinstance(data[0], dict):
        if "titleUrl" in data[0] or "header" in data[0]:
            # Google Takeout watch-history.json
            return _takeout_history(out, _takeout_json_entries(data))
        out["format"] = "invidious-subscriptions"
        for s in data:
            sub(s.get("authorId") or s.get("id"), s.get("author") or s.get("name"))
        return out
    # a plain list of video links (#482): no Takeout history page, playlist nor OPML is ever one, and a
    # list's comment lines are left out whatever they hold. Before their reading (the playlist CSV's fails
    # on old Mac line ends), and before the channel IDs a link's extras might carry
    items = _video_links(text) if data is None else None
    if items:
        out["format"] = "video-list"
        _video_list_as(name, items, out)
        return out
    if data is None and "content-cell" in text:
        return _takeout_history(out, _takeout_html_entries(text))
    if data is None and "<opml" not in text[:500].lower() and "<outline" not in text:
        pl = _takeout_playlist(text, name)
        if pl:
            out["format"] = "takeout-playlist"
            title, items = pl
            if title.lower() in _TAKEOUT_LIKED:
                out["likes"] = items
            elif title.lower() in _TAKEOUT_LATER:
                out["wl"] = items
            else:
                out["playlists"].append({"title": title, "items": items})
            return out
    if "<opml" in text[:500].lower() or "<outline" in text:
        out["format"] = "opml"
        for tag in re.findall(r"<outline\b[^>]*>", text):
            m = UCID.search(tag)
            name = re.search(r"""\b(?:title|text)=(?:"([^"]*)"|'([^']*)')""", tag)
            if m:
                import html
                sub(m.group(0), html.unescape(name.group(1) or name.group(2) or "") if name else "")
        return out
    if UCID.search(text):
        import csv
        import io
        out["format"] = "csv"
        for row in csv.reader(io.StringIO(text)):
            cid = next((c.strip() for c in row if UCID.fullmatch(c.strip())), None)
            if not cid:
                m = UCID.search(",".join(row))
                cid = m.group(0) if m else None
            name = row[2].strip() if len(row) > 2 and not UCID.fullmatch(row[2].strip()) else ""
            sub(cid, name)
        return out
    return out


def ytlib_import(b):
    text = str(b.get("text") or "")
    extra = b.get("takeoutIds", "")
    if not isinstance(extra, str):
        return 400, {"error": "Invalid Takeout IDs"}
    if len(text) + len(extra) > env_int("HT_MAX_IMPORT_CHARS", 40_000_000):
        return 413, {"error": "This file is too big"}
    p = ytlib_parse_import(text, str(b.get("name") or ""))
    if not p["format"] or not any((p["subs"], p["hist"], p["playlists"], p["wl"], p["likes"], p["hidden"],
                                  p.get("takeoutIds"), own_lib() and p["blocked"])):
        return 400, {"error": "Couldn't find anything to import in this file"}
    if PUBLIC_MODE or guest() or b.get("dry"):
        return 200, dict(p, dry=True)       # the browser merges it into its own library
    # Fixed-width IDs only. Limit validation and disk use independently of the HTTP body cap.
    if extra and (p["format"] != "takeout-history" or len(extra) > 11 * 500_000 or
                  len(extra) % 11 or not re.fullmatch(r"[a-zA-Z0-9_-]+", extra)):
        return 400, {"error": "Invalid or oversized Takeout ID index"}
    index = {ids[i:i + 11] for ids in (extra, p.get("takeoutIds", "")) for i in range(0, len(ids), 11)}
    if len(index) > 500_000:
        return 400, {"error": "Invalid or oversized Takeout ID index"}
    now = int(time.time())
    n = {"format": p["format"], "subs": 0, "hist": 0, "playlists": 0, "wl": 0, "likes": 0, "hidden": 0, "videos": 0}
    with yt_lock:
        d = _yt_load()
        for cid, s in p["subs"].items():
            if cid not in d["subs"]:
                d["subs"][cid] = dict(s, at=now)
                n["subs"] += 1
        have = {h["id"]: h for h in d["hist"]}
        by_id = {}
        for h in p["hist"]:
            vid = h["id"]
            if vid in have:
                # Re-importing can recover explicit Shorts URLs lost by older parsers.
                for flag in ("short", "music"):
                    if h.get(flag):
                        have[vid][flag] = True
                continue
            entry = dict(h, at=h.get("at") or now)
            prev = by_id.get(vid)
            if prev is None or entry["at"] > prev["at"]:
                by_id[vid] = entry
        if by_id:
            d["hist"] = sorted(d["hist"] + list(by_id.values()),
                               key=lambda h: -(h.get("at") or 0))
            _yt_trim_history(d)
            n["hist"] = len(by_id)
        for lst in ("wl", "likes"):
            ids = {x["id"] for x in d[lst]}
            added = []
            for m in p[lst]:
                if m["id"] not in ids:
                    ids.add(m["id"])
                    added.append(m)
            before = len(d[lst])
            d[lst] = (d[lst] + added)[:5000]
            n[lst] = max(0, len(d[lst]) - before)      # the new ones that fit
        d["dislikes"] = list(dict.fromkeys(d["dislikes"] + p["dislikes"]))
        # Merge channel blocks without replacing local names or evicting existing blocks.
        for cid, name in p["blocked"].items():
            if len(d["blocked"]) >= 5000:
                break
            if cid not in d["blocked"]:
                d["blocked"][cid] = name
                n["blocked"] = n.get("blocked", 0) + 1
        # "Not interested" (#622): both lists, at most 5,000; the library's own count as the newest, so when both
        # are too many the backup's oldest are left out, not what was hidden here. One in both lists goes in as the
        # library's, or the cap could drop it from where the backup had it
        mine = set(d["hidden"])
        d["hidden"] = _hide([x for x in p["hidden"] if x not in mine], d["hidden"])
        n["hidden"] = sum(x not in mine for x in d["hidden"])      # the new ones that fit: a backup of only these says so
        for k, v in p["pos"].items():
            if k not in d["pos"] or d["pos"][k][2] < v[2]:
                d["pos"][k] = v
        # groups: new ones added, the channels of one with the same name joined to it
        have_g = {g["name"]: g for g in d["groups"]}
        for g in p.get("groups") or []:
            if g["name"] in have_g:
                have_g[g["name"]]["channels"] = list(dict.fromkeys(have_g[g["name"]]["channels"] + g["channels"]))
            else:
                d["groups"].append(g)
        d["groups"] = _yt_groups(d["groups"])
        # Preserve stable IDs. Only infer an anonymous list's identity when its title is
        # unambiguous and it shares a video. A repeated backup adds no exact copies.
        def uniq(items):
            seen = set()
            return [x for x in items if not (x["id"] in seen or seen.add(x["id"]))]
        by_title = {}
        for k, have in d["playlists"].items():
            by_title.setdefault(have.get("title") or "Imported", []).append(k)
        for pl in p["playlists"]:
            items = uniq(pl["items"])[:5000]
            if not items:
                continue
            title = pl["title"] or "Imported"
            pid = pl.get("id") if re.fullmatch(r"HP[0-9a-f]{16}", str(pl.get("id"))) else None
            into = pid if pid in d["playlists"] else None
            if not into:
                matches = by_title.get(title, [])
                incoming = [x["id"] for x in items]
                if any([x["id"] for x in d["playlists"][k]["items"]] == incoming for k in matches):
                    continue
                if not pid and len(matches) == 1:
                    ids = {x["id"] for x in d["playlists"][matches[0]]["items"]}
                    if not ids.isdisjoint(incoming):
                        into = matches[0]
            if into:
                have = d["playlists"][into]
                previous = uniq(have["items"])
                combined = uniq(previous + items)[:5000]
                if combined != have["items"]:
                    have["items"] = combined
                    have["updated"] = now
                    n["merged"] = n.get("merged", 0) + max(0, len(combined) - len(previous))
                continue
            pid = pid or "HP" + secrets.token_hex(8)
            d["playlists"][pid] = {"title": title, "items": items, "updated": now}
            by_title.setdefault(title, []).append(pid)
            n["playlists"] += 1
        if index:
            _takeout_index(add=index)
        jsave(_ytlib_file(), d)
    got = _shorts_import(p["shorts"]) if p["shorts"] else None
    if got:
        with sh_lock:              # only into a profile that has learned no channel yet; its switches stay
            d = _sh_load()
            if not d["ch"]:
                d.update(got)
                jsave(_shorts_file(), d)
    every = p["hist"] + p["wl"] + p["likes"] + [i for pl in p["playlists"] for i in pl["items"]]
    untitled = list(dict.fromkeys(x["id"] for x in every if not x.get("title")))   # in order: a long list's first 500 get titles
    n["videos"] = len(untitled)
    threading.Thread(target=_yt_import_fill, args=(bool(n["subs"]), untitled[:500], _uid()), daemon=True).start()
    log("import", f"{p['format']}: {n}", every=0)
    return 200, n


def _shorts_import(s):
    """What a backup's recommendation profile has learned, checked; None when there's nothing."""
    def num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e12

    def table(k):
        return s.get(k) if isinstance(s.get(k), dict) else {}
    ch = {k: max(-SH_CAP, min(SH_CAP, float(v))) for k, v in table("ch").items() if UCID.fullmatch(k) and num(v)}
    kw = {k: max(-SH_CAP, min(SH_CAP, float(v))) for k, v in table("kw").items() if 1 <= len(k) <= 60 and num(v) and not _rec_it_stop(k, stored=True)}
    seen = {k: int(v) for k, v in table("seen").items() if VID.fullmatch(k) and num(v)}
    out = {"ch": dict(sorted(ch.items(), key=lambda kv: -abs(kv[1]))[:300]),
           "kw": dict(sorted(kw.items(), key=lambda kv: -abs(kv[1]))[:500]),
           "seen": dict(sorted(seen.items(), key=lambda kv: -kv[1])[:3000]),
           "seeds": [v for v in s.get("seeds") or [] if isinstance(v, str) and VID.fullmatch(v)][:5]
           if isinstance(s.get("seeds"), list) else [],
           "decayed": float(s["decayed"]) if num(s.get("decayed")) else time.time()}
    out["names"] = {k: v[:100] for k, v in table("names").items() if k in out["ch"] and isinstance(v, str)}
    return out if out["ch"] or out["kw"] or out["seen"] else None


def _yt_import_fill(new_subs, ids, owner=None):
    """After an import: fetch the new channels' feeds, names and pictures, and the titles of
    videos that came as bare IDs (Invidious exports only list video IDs)."""
    if new_subs:
        yt_feed_refresh()
    got = {}
    for vid in ids:
        try:
            v = json.loads(_inv(f"/api/v1/videos/{vid}?fields=title,author,authorId,lengthSeconds,viewCount,published", 20))
            m = _yt_meta({"id": vid, "title": v.get("title"), "author": v.get("author"), "authorId": v.get("authorId"),
                          "len": v.get("lengthSeconds"), "views": v.get("viewCount"), "published": v.get("published")})
            if m:
                got[vid] = m
        except Exception:
            pass
    if not got:
        return
    with yt_lock:
        d = _yt_load(owner)
        for lst in [d["hist"], d["wl"], d["likes"]] + [pl["items"] for pl in d["playlists"].values()]:
            for i, x in enumerate(lst):
                if x["id"] in got and not x.get("title"):
                    lst[i] = dict(x, **{k: v for k, v in got[x["id"]].items() if v})
        jsave(_ytlib_file(owner), d)
    log("import", f"filled {len(got)}/{len(ids)} video titles", every=0)
