# TubeHaus server, part "shorts_rec": loaded by tubehaus_server.py into its one namespace, in order
# ---------- Shorts recommendations, learned on this server only ----------
# No Google account and no cloud: every Short you watch reports how long you watched it,
# whether you looped, liked, disliked or swiped away. That moves a score per channel and
# per keyword (the video's tags, hashtags and genre). The next Shorts are picked from a few
# candidate pools and ranked by those scores, with some room for new things.
# With "Personal recommendations" switched on for an account, the same profile also learns from regular
# videos (one signal per viewing, never from resume points) and orders Home (home_rec). Off by default.
SHORTS = f"{STATE}/shorts.json"
sh_lock = threading.Lock()
sh_cand = {}                 # pool key -> (time, [items])
home_tired = {}              # account's profile file -> what Home showed it and it passed over (home_rec); in memory
                             # only, under sh_lock like the profile, so there is one lock and no order to keep
SH_DECAY = 0.97              # per day: old tastes fade
SH_CAP = 10.0                # an affinity never goes beyond +-10
SH_SEEN_DAYS = 30            # a Short you've seen doesn't come back for this long
REC_SKEW = 600               # seconds a device's clock may be behind: an event sent as it happens
REC_SKEW_QUEUED = 120        # the same for events a page sends later from its queue


def _sh_load():
    d = jload(_shorts_file(), {})
    d = d if isinstance(d, dict) else {}
    # learn: the account's "Learn from what I watch", home: its "Personal recommendations" (regular videos and
    # Home too), resetAt: signals from before the last reset don't count, homeAt: when "home" was last switched on
    # (a regular video watched before that doesn't count), ev: the last event ids, so none counts twice.
    # A value of the wrong type (a file edited by hand, a broken write) starts over instead of failing every request.
    def num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e12
    for k in ("ch", "kw", "seen"):
        d[k] = {t: v for t, v in d[k].items() if num(v)} if isinstance(d.get(k), dict) else {}
    d["names"] = {c: v for c, v in d["names"].items() if isinstance(v, str)} if isinstance(d.get("names"), dict) else {}
    for k in ("seeds", "ev"):
        d[k] = [v for v in d[k] if isinstance(v, str)] if isinstance(d.get(k), list) else []
    for k, v in (("learn", True), ("home", False)):
        if not isinstance(d.get(k), bool):
            d[k] = v
    for k in ("resetAt", "homeAt"):
        d[k] = int(d[k]) if num(d.get(k)) else 0
    if not num(d.get("decayed")):
        d["decayed"] = time.time()
    split = d.get(FORMAT_KEY)
    personal = d.get(PERSONAL_SCOPE)
    if isinstance(personal, dict) and isinstance(split, dict) and not split.get("explicitSettings"):
        personal.setdefault("settings", dict(PERSONAL_DEFAULTS, long=80, short=80, ignore=True))
    if FORMAT_KEY in d and not (isinstance(split, dict) and all(
            isinstance(split.get(k), dict) and
            all(isinstance(split[k].get(t), dict) for t in ("kw", "ch", "names"))
            for k in ("short", "long"))):
        # A partial profile must not prevent use of the original shared table.
        for key in (FORMAT_KEY, PERSONAL_SCOPE, "mixEnabled", "homeMix"):
            d.pop(key, None)
    for lane in (d, d.get(FORMAT_KEY, {}).get("short", {})):
        skips = lane.get("shortSkips")
        if "shortSkips" in lane:
            lane["shortSkips"] = {k: ids for k, ids in list(skips.items())[-500:]
                                  if isinstance(ids, list) and 1 <= len(ids) <= 3
                                  and all(isinstance(v, str) and len(v) == 11 for v in ids)
                                  and len(set(ids)) == len(ids)} if isinstance(skips, dict) else {}
    _tax_init(d)
    _rec_filter_automatic(d)
    for lane in (d, d.get(FORMAT_KEY, {}).get("long", {})):
        support = lane.get("topicVideos")
        if support is not None:
            lane["topicVideos"] = {w: ids for w, ids in list(support.items())[:500]
                                   if isinstance(ids, list) and 0 < len(ids) <= _TOPIC_MAX
                                   and len(_topic_support(lane, w)) == len(ids)} if isinstance(support, dict) else {}
            _trim_support(lane)
    return d


def _sh_tokens(title="", keywords=(), genre="", *, accept=None):
    """Words that describe a Short: its tags, the #hashtags in the title, its genre."""
    out = []
    for k in list(keywords or [])[:15] + re.findall(r"#([^\s#]{2,40})", title or ""):
        k = str(k).strip().lstrip("#")
        if _rec_it_stop(k):
            continue
        k = k.lower()
        if 2 <= len(k) <= 40 and k not in ("shorts", "short", "youtubeshorts", "viral", "fyp", "trending"):
            if accept is None or accept(k):
                out.append(k)
    if genre:
        out.append("genre:" + str(genre).lower())
    return list(dict.fromkeys(out))[:20]


def _sh_engagement(watched, length, liked=False, disliked=False):
    """How much one viewing says you liked it: swiped away < 0 < watched < looped < liked."""
    length = max(1.0, float(length or 0))
    watched = max(0.0, float(watched or 0))
    ratio = watched / length
    if ratio < 0.2:
        e = -1.0
    elif ratio < 0.8:
        # The channel receives 0..1. A tag receives half, from 0 to +0.50.
        e = (ratio - 0.2) / 0.6
    else:
        e = 1.0 + 0.5 * min(3, int(ratio) - 1 if ratio >= 2 else 0)
    if liked:
        e += 2.0
    if disliked:
        e -= 4.0
    return e


def _short_topic(d, x, word, engagement, weight):
    """Separate channel skips from topic evidence. Keep only recent distinct IDs, never a viewing log."""
    skips = d.setdefault("shortSkips", {})
    if engagement >= 0 or x["disliked"]:
        skips.pop(word, None)
        return engagement * weight
    previous = skips.get(word, [])
    if x["id"] in previous:
        return 0
    skips.pop(word, None)
    recent = (previous + [x["id"]])[-3:]
    skips[word] = recent
    if len(skips) > 500:
        del skips[next(iter(skips))]
    return -0.2 * weight if len(recent) == 3 else 0


def _sh_decay(d, now):
    days = (now - d.get("decayed", now)) / 86400
    if days >= 0.25:
        f = SH_DECAY ** days
        for table in ("ch", "kw"):
            d[table] = {k: round(v * f, 4) for k, v in d[table].items() if abs(v * f) >= 0.05}
        split = d.get(FORMAT_KEY)
        if isinstance(split, dict):
            for lane in (split["long"], split["short"]):
                for key in ("ch", "kw"):
                    lane[key] = {k: round(v * f, 4) for k, v in lane[key].items() if abs(v * f) >= 0.05}
                lane["names"] = {k: v for k, v in lane["names"].items() if k in lane["ch"]}
        d["decayed"] = now


def _rec_engagement(kind, watched, length, liked=False, disliked=False):
    """A Short as _sh_engagement; a regular video with a gentler curve (few watch one to the end)."""
    if kind == "short":
        return _sh_engagement(watched, length, liked, disliked)
    watched, length = max(0.0, float(watched or 0)), max(0.0, float(length or 0))
    if not length:          # length unknown: only the time watched
        e = -0.8 if watched < 2 else 0.2 if watched < 120 else 0.6
    else:
        ratio = watched / max(1.0, length)
        e = -0.8 if watched < 2 or ratio < 0.15 else 0.2 if ratio < 0.5 else 0.6 if ratio < 0.85 else 1.0
    if liked:
        e += 2.0
    if disliked:
        e -= 3.0
    return e


def _rec_num(x, cast=float):
    try:
        v = cast(float(x or 0))
    except (TypeError, ValueError, OverflowError):
        return 0
    return max(0, min(86400, v)) if v == v else 0


def _rec_event(b, now):
    """One viewing as a page or an app sends it, checked and cut to size; a text says what is wrong with it."""
    if not isinstance(b, dict):
        return "bad event"
    if b.get("kind") not in ("long", "short"):
        return "bad kind"
    vid = str(b.get("id", ""))
    if not re.fullmatch(r"[\w-]{11}", vid):
        return "bad id"
    ev, title, kws = b.get("ev"), b.get("title"), b.get("keywords")    # title and tags: text only, the rest is left out
    try:
        at = int(b["at"]) if b.get("at") is not None else int(now)
    except (TypeError, ValueError, OverflowError):
        at = int(now)
    return {"_audio": _personal_audio(b), "kind": _yt_kind(b), "id": vid, "at": int(now) if at > now + 300 else at,
            "ev": ev if isinstance(ev, str) and re.fullmatch(r"[\w:.-]{1,64}", ev) else None,
            "cid": str(b.get("authorId") or ""), "author": str(b.get("author") or "")[:100],
            "title": title[:300] if isinstance(title, str) else "", "genre": str(b.get("genre") or "")[:40],
            "keywords": [k for k in kws if isinstance(k, str)][:15] if isinstance(kws, list) else [],
            "watched": _rec_num(b.get("watched")), "len": _rec_num(b.get("len"), int),
            "liked": bool(b.get("liked")), "disliked": bool(b.get("disliked"))}


_TOPIC_MIN = 3
_TOPIC_MAX = 6


def _topic_support(d, word):
    ids = d.get("topicVideos", {}).get(word)
    if not isinstance(ids, list):
        return set()
    return {i for i in ids[:_TOPIC_MAX] if isinstance(i, str) and re.fullmatch("[a-f0-9]{24}", i)}


def _trim_support(d):
    if "topicVideos" in d:
        d["topicVideos"] = {w: ids for w, ids in d["topicVideos"].items() if d["kw"].get(w, 0) > 0}


def _rec_apply(d, x, now):
    e = _rec_engagement(x["kind"], x["watched"], x["len"], x["liked"], x["disliked"])
    accept = _rec_video_filter(d) if x["kind"] == "long" else _rec_short_filter(d)
    toks = _sh_tokens(x["title"], x["keywords"], x["genre"], accept=accept)
    if re.fullmatch(r"UC[\w-]{22}", x["cid"]):
        d["ch"][x["cid"]] = max(-SH_CAP, min(SH_CAP, d["ch"].get(x["cid"], 0) + e))
        d["names"][x["cid"]] = x["author"]

    def update(word, weight):
        by = _short_topic(d, x, word, e, weight) if x["kind"] == "short" else e * weight
        if by:
            d["kw"][word] = max(-SH_CAP, min(SH_CAP, d["kw"].get(word, 0) + by))

    if TAX_KEY in d:
        if x["kind"] == "long":
            return e
        toks = []
    if x["kind"] == "long":
        import hashlib
        # A like still rewards the creator. It cannot multiply every publisher tag.
        strength = min(1.0, e)
        title_words = set(_rec_words(x["title"], accept=accept))
        fingerprint = hashlib.sha256(x["id"].encode()).hexdigest()[:24]
        evidence = d.setdefault("topicVideos", {})
        for word in dict.fromkeys(toks + sorted(title_words)):
            weight = 0.2 if word in title_words else 0.1
            d["kw"][word] = max(-SH_CAP, min(SH_CAP, d["kw"].get(word, 0) + strength * weight))
            if word.startswith("genre:"):
                continue
            ids = evidence.get(word, [])
            if strength > 0 and fingerprint not in ids:
                evidence[word] = (ids + [fingerprint])[-_TOPIC_MAX:]
            elif strength < 0 and fingerprint in ids:
                evidence[word] = [i for i in ids if i != fingerprint]
        return e
    for t in toks:
        update(t, 0.5)
    if x["kind"] == "short" and d.get("learn_titles") and TAX_KEY not in d:
        for w in _rec_words(x["title"], accept=accept):
            if w not in toks:
                update(w, 0.15)
    d["seen"][x["id"]] = int(now)
    if e >= 1.0:                                  # watched to the end or liked: YouTube's next Shorts after it
        d["seeds"] = ([x["id"]] + [v for v in d["seeds"] if v != x["id"]])[:5]
    return e


def _rec_trim(d):
    if len(d["seen"]) > 3000:
        for k in sorted(d["seen"], key=d["seen"].get)[:len(d["seen"]) - 3000]:
            del d["seen"][k]
    for table, keep in (("ch", 300), ("kw", 500)):
        if len(d[table]) > keep:
            d[table] = dict(sorted(d[table].items(), key=lambda kv: -abs(kv[1]))[:keep])
    _trim_support(d)
    d["names"] = {k: v for k, v in d["names"].items() if k in d["ch"]}


def _rec_when(d, x, now, one):
    """When a viewing counts as watched, against the last reset (and for a regular video, switching Home on).
    A device's clock can be a few minutes off: an event sent as it happens counts from now when its time is in
    the future or just before that line; one sent later from a page's queue keeps its time, with less leeway."""
    at, since = x["at"], max(d["resetAt"], d["homeAt"] if x["kind"] == "long" else 0)
    if one:
        return int(now) if at > now or since and since - REC_SKEW <= at < since else at
    return since if since and since - REC_SKEW_QUEUED <= at < since else at


def rec_signal(b):
    """What a viewing says about your taste: one event or {"events": [...]} (up to 50, a page sends what it
    couldn't before). A Short learns as always; a regular video only with "Personal recommendations" on."""
    if not own_lib():
        return 403, {"error": "Not available here"}
    if not isinstance(b, dict):
        return 400, {"error": "bad body"}
    one = "events" not in b
    evs = [b] if one else b["events"]
    if not isinstance(evs, list) or len(evs) > 50:
        return 400, {"error": "bad events"}
    now = time.time()
    xs = [_rec_event(x, now) for x in evs]
    if one and isinstance(xs[0], str):
        return 400, {"error": xs[0]}
    n = {"applied": 0, "dup": 0, "skipped": 0}
    with sh_lock:
        d = _sh_load()
        if not d["learn"]:
            return 200, {"ok": True, "off": True}
        _sh_decay(d, now)
        for x in xs:
            if not isinstance(x, str):
                # The event describes the current player. An older client may
                # have classified this same ID from duration alone.
                x["at"] = _rec_when(d, x, now, one)
            if isinstance(x, str) or x["kind"] == "music" or x["at"] < now - 30 * 86400 or x["at"] < d["resetAt"] \
                    or x["kind"] == "long" and (not d["home"] or x["at"] < d["homeAt"]):
                n["skipped"] += 1
            elif x["ev"] and x["ev"] in d["ev"]:
                n["dup"] += 1
            else:
                if _rec_apply(d, x, now) > 0 and x["kind"] == "long":
                    _home_untire(x)                   # opened and liked: Home's fatigue of it goes
                _format_record(d, x, now)
                _tax_record(d, x, now)
                _personal_watch(d, x, now)
                n["applied"] += 1
                if x["ev"]:
                    d["ev"] = (d["ev"] + [x["ev"]])[-200:]
        if n["applied"]:
            _rec_trim(d)
            jsave(_shorts_file(), d)
    # Only the current web player opts in. Queued learning events, old clients
    # and likes alone must never create history. Take yt_lock outside sh_lock.
    if one and n["applied"] and b.get("ensureHistory") is True:
        _ensure_view_history(xs[0], now)
    res = dict(n, ok=True)
    if one and xs[0]["kind"] == "short":
        x = xs[0]
        res["score"] = _rec_engagement("short", x["watched"], x["len"], x["liked"], x["disliked"])
    return 200, res


def shorts_signal(b):
    """The Shorts player's signal, as pages and apps from before rec_signal send it."""
    b = b if isinstance(b, dict) else {}
    keep = ("audioTracks", "id", "authorId", "author", "title", "keywords", "genre", "watched", "len", "liked", "disliked",
            "music", "isMusic", "url", "titleUrl")
    code, r = rec_signal(dict({k: b.get(k) for k in keep}, kind="short"))
    if code != 200 or r.get("off") or "score" not in r:
        return code, r
    return 200, {"ok": True, "score": r["score"]}


def _rec_state(d):
    info = {}
    if FORMAT_KEY in d:
        info = {"separateProfiles": True, "homeMix": _mix_read(d), "mixEnabled": d.get("mixEnabled") is not False,
                "mixDefaults": dict(HOME_MIX_DEFAULT)}
        d = _format_for(d, "long" if d["home"] else "short")
    elif d["home"] and "_personal" not in d:
        d = _format_for(d, "long")
    return {**info, "learn": bool(d["learn"]), "home": bool(d["home"]),
            "learned": {"channels": len([1 for s in d["ch"].values() if s > 0]),
                        "keywords": len([1 for s in d["kw"].values() if s > 0])}}


def rec_get():
    if not own_lib():
        return 403, {"error": "Not available here"}
    with sh_lock:
        d = _sh_load()
    return 200, _personal_state(d)


def rec_set(b):
    """Update shared switches, format profiles, topic preferences or Home weights."""
    if not own_lib():
        return 403, {"error": "Not available here"}
    if not isinstance(b, dict):
        return 400, {"error": "bad body"}
    if "separateProfiles" in b:
        return _rec_select_profiles(b)
    if "personal" in b:
        with sh_lock:
            try:
                return _personal_action(_sh_load(), b["personal"])
            except (TypeError, ValueError):
                return 400, {"error": "Invalid preferences"}
    new = {k: b[k] for k in ("learn", "home") if k in b}
    if any(not isinstance(v, bool) for v in new.values()):
        return 400, {"error": "bad value"}
    with sh_lock:
        d = _sh_load()
        if "homeMix" in b or "mixEnabled" in b:
            if FORMAT_KEY not in d:
                return 409, {"error": "Home mix unavailable"}
            if "homeMix" in b:
                if not _mix_valid(b["homeMix"]):
                    return 400, {"error": "Invalid Home mix"}
                new["homeMix"] = dict(b["homeMix"])
            if "mixEnabled" in b:
                if type(b["mixEnabled"]) is not bool:
                    return 400, {"error": "Invalid mix switch"}
                new["mixEnabled"] = b["mixEnabled"]
        if any(d.get(k) != v for k, v in new.items()):
            if new.get("home") and not d["home"]:
                d["homeAt"] = int(time.time())
            d.update(new)
            if not d["learn"] or not d["home"]:
                _miss_clear()
            jsave(_shorts_file(), d)
            home_tired.pop(_shorts_file(), None)
            _SH_HISTORY.pop(_shorts_file(), None)
    return 200, _rec_state(d)


def rec_reset():
    """Start learning from scratch; the switches stay, and signals from before now no longer count."""
    if not own_lib():
        return 403, {"error": "Not available here"}
    now = time.time()
    with sh_lock:
        d = _sh_load()
        d.pop("topicVideos", None)
        _format_reset(d, now)
        if TAX_KEY in d:
            d[TAX_KEY] = {"long": {}, "short": {}, "seed": False}
        _miss_clear()
        if PERSONAL_SCOPE in d:
            d[PERSONAL_SCOPE] = {"settings": _personal_settings(d[PERSONAL_SCOPE])}
        d.pop("shortSkips", None)
        d.update(ch={}, kw={}, names={}, seen={}, seeds=[], ev=[], decayed=now, resetAt=int(now))
        jsave(_shorts_file(), d)
        home_tired.pop(_shorts_file(), None)
        _SH_HISTORY.pop(_shorts_file(), None)
    return 200, {"ok": True}


def shorts_reset():
    return rec_reset()


def _sh_item(v, src, tags=()):
    vid = v.get("videoId") or v.get("id")
    if not vid or not re.fullmatch(r"[\w-]{11}", vid):
        return None
    ln = int(v.get("lengthSeconds") or v.get("len") or 0)
    kind = _yt_kind(v)
    if kind == "music" or (src not in ("sub", "chan", "reel") and kind != "short"):
        return None
    tracks = _personal_audio(v)
    return {**({"_audio": tracks} if tracks else {}), "id": vid, "title": v.get("title", ""), "author": v.get("author", ""), "authorId": v.get("authorId", ""),
            "views": v.get("viewCount", v.get("views")), "published": v.get("published") or 0, "len": ln, "src": src,
            "tags": list(tags), "short": True}


def _sh_pool(key, ttl, fetch):
    c = sh_cand.get(key)
    if c and time.time() - c[0] < ttl:
        return c[1]
    try:
        items = [x for x in fetch() if x]
    except Exception as ex:
        log("shorts", f"pool {key[:40]} FAIL {repr(ex)[:80]}")
        items = c[1] if c else []
    sh_cand[key] = (time.time(), items)
    if len(sh_cand) > 200:      # (Home's pools fill it from several threads)
        for k, _ in sorted(list(sh_cand.items()), key=lambda kv: kv[1][0])[:50]:
            sh_cand.pop(k, None)
    return items


def _sh_search(q, region, src, tag=None):
    path = "/api/v1/search?" + urllib.parse.urlencode({"q": q, "type": "video", "duration": "short", "region": region})
    return [_sh_item(v, src, [tag] if tag else ()) for v in json.loads(_inv(path, 30)) if isinstance(v, dict)]


def _sh_channel(cid):
    """A channel's latest Shorts from its public RSS feed (no Invidious round trip)."""
    yt_feed_one(cid)
    return [_sh_item(x, "chan") for x in yt_feed["items"].get(cid, []) if x.get("short")]


def _sh_after(seed):
    """The Shorts YouTube's own app plays after seed (its Shorts-only list, reel_watch_sequence), ids only.
    The list's key is what the Shorts page carries, protobuf {1: id, 5: {3: 12}}, made here from the id."""
    key = urllib.parse.quote(base64.b64encode(b"\x0a\x0b" + seed.encode() + b"\x2a\x02\x18\x0c").decode(), safe="")
    client, cid, ua = ENG_PLAYERS[0]
    d = it_call("reel/reel_watch_sequence", {"sequenceParams": key}, client, cid, ua, timeout=15)
    out = []
    for e in d.get("entries") or []:
        vid = (((e or {}).get("command") or {}).get("reelWatchEndpoint") or {}).get("videoId")
        if isinstance(vid, str) and VID_RE.fullmatch(vid) and vid != seed and vid not in out:
            out.append(vid)
    return [_sh_item({"videoId": v}, "reel") for v in out]


def shorts_candidates(d, region, seeds=(), subs=()):
    """Candidate pools: YouTube's next Shorts after ones you finished or liked, subscriptions, channels you
    like, words you like, what's popular."""
    pools = []
    for vid in list(dict.fromkeys([s for s in seeds if VID_RE.fullmatch(s)] + d.get("seeds", [])))[:2]:
        pools.append(_sh_pool("reel:" + vid, 1800, lambda vid=vid: _sh_after(vid)))
    pools.append([_sh_item(x, "sub") for cid in subs for x in yt_feed["items"].get(cid, []) if x.get("short")])
    liked_ch = [c for c, s in sorted(d["ch"].items(), key=lambda kv: -kv[1]) if s > 0.5 and c not in subs][:6]
    for cid in liked_ch:
        if "live_ch" in d and d["live_ch"].get(cid, 0) <= 0.5:
            pools.append(_format_cached_channel(cid))
        else:
            pools.append(_sh_pool("ch:" + cid, 3600, lambda cid=cid: _sh_channel(cid)))
    liked_kw = [k for k, s in sorted(d.get("query_kw", d["kw"]).items(), key=lambda kv: -kv[1]) if s > 0.5 and not k.startswith("genre:")][:5]
    for kw in liked_kw:
        pools.append(_sh_pool(f"kw:{region}:{kw}", 1800, lambda kw=kw: _sh_search(f"{kw} #shorts", region, "kw", kw)))
    pools.append(_sh_pool(f"pop:{region}", 1800, lambda: _sh_search("#shorts", region, "pop")))
    return pools


# Only the swipe sequence enriches unlabelled reels. Bound concurrent lookups
# across accounts and let late results warm the cache for the next request.
from concurrent.futures import ThreadPoolExecutor, wait as _sh_wait

_SH_NAMES = Cache("short_names", 2, 3600, count_keys=True)
_SH_LOOKUPS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="short-name")
_SH_SLOTS = threading.BoundedSemaphore(8)
_SH_WAIT = 0.25
_SH_HISTORY = {}


def _sh_preview(vid):
    try:
        data = json.loads(get("https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=" + vid, 3))
        info = (str(data.get("title") or "")[:500], str(data.get("author_name") or "")[:200])
        _SH_NAMES.put(vid, info)
    except (OSError, ValueError, TypeError, RuntimeError, AttributeError):
        _SH_NAMES.put(vid, ("", ""), ttl=60)
    finally:
        _SH_SLOTS.release()


def _sh_named(items, channels):
    ids = dict.fromkeys(v["id"] for v in items if v.get("src") == "reel" and not v.get("title")
                        and VID_RE.fullmatch(v["id"]))
    jobs = []
    for vid in ids:
        if len(jobs) >= 8:
            break
        if _SH_NAMES.get(vid) is None and _SH_SLOTS.acquire(blocking=False):
            jobs.append(_SH_LOOKUPS.submit(_sh_preview, vid))
    if jobs:
        _sh_wait(jobs, timeout=_SH_WAIT)
    out = []
    for v in items:
        info = _SH_NAMES.get(v["id"]) if v["id"] in ids and v.get("src") == "reel" and not v.get("title") else None
        if info and any(info):
            title, author = info
            v = dict(v, title=title, author=author, by=channels.get(author) or ("name:" + author if author else ""))
        out.append(v)
    return out


def _sh_key(v):
    return v.get("authorId") or v.get("by") or v["id"]


def _sh_topics(v):
    return [t for t in _sh_tokens(v.get("title"), v.get("tags") or ()) if not t.startswith("genre:")]


def _sh_recent(v, history):
    if not history:
        return False
    channel, topics = _sh_key(v), _sh_topics(v)
    return (sum(ch == channel for ch, _ in history) >= 2 or
            any(sum(t in tags for _, tags in history) >= 3 for t in topics))


def shorts_rank(d, items, n, skip=(), now=None, rnd=None, blocked=(), before=()):
    """Score, de-duplicate and diversify; skip: ids never to show, blocked: channels. Pure function so it can be tested."""
    import math
    import random
    rnd = rnd or random.Random()
    now = now or time.time()
    skip, blocked = set(skip), set(blocked)
    seen = {k for k, t in d["seen"].items() if now - t < SH_SEEN_DAYS * 86400}
    src_bonus = {"sub": 0.6, "reel": 0.8, "chan": 0.4, "kw": 0.2, "pop": 0.0}
    best = {}
    for v in items:
        if not v or v["id"] in skip or v["id"] in seen:
            continue
        who = v.get("authorId") or v.get("by") or ""
        channel = d["ch"].get(who, 0)
        toks = _sh_tokens(v.get("title", ""), v.get("tags") or ())
        kw = sum(d["kw"].get(t, 0) for t in toks) / math.sqrt(len(toks)) if toks else 0
        # A bare reel may precede or follow a search result for the same Short.
        # Personalized and taxonomy profiles have their own topic rules.
        title = 0
        if "_personal" not in d and "_taxonomy" not in d and d["kw"]:
            words = [w for w in _rec_words(v.get("title") or "") if w not in toks]
            if words:
                title = sum(d["kw"].get(w, 0) for w in words) / math.sqrt(len(words))
        rejected_topic = "_personal" not in d and "_taxonomy" not in d and min(kw, title) <= -1.0
        if who in blocked or channel <= -3 or rejected_topic:
            skip.add(v["id"])
            best.pop(v["id"], None)
            continue
        if "_taxonomy" in d:
            if _tax_exclude(d["_taxonomy"], v):
                skip.add(v["id"])
                best.pop(v["id"], None)
                continue
            kw, toks = _tax_match(d, v)
        s = (channel + 0.6 * kw + 0.3 * title + src_bonus.get(v.get("src"), 0)
             + 0.1 * math.log10(1 + (v.get("views") or 0)) / 7
             + (0.2 if v.get("published") and now - v["published"] < 3 * 86400 else 0)
             + rnd.gauss(0, 0.15))
        if "_personal" in d:
            s, v = _personal_score(d, v, s, now, terms=toks if "_taxonomy" in d else None)
            if s is None:
                continue
        if v["id"] not in best or best[v["id"]][0] < s:
            best[v["id"]] = (s, v)
    ranked = sorted(best.values(), key=lambda sv: -sv[0])
    _tax_candidates(d, ranked)
    if "_personal" in d:
        return _personal_shorts(d, ranked, n, rnd, before=before)
    out, per_ch, selected, held = [], {}, set(), []
    history = list(before)
    explore = [v for s, v in ranked if v.get("src") == "pop"]
    rnd.shuffle(explore)

    def offer(v, loose=False):
        ch = _sh_key(v)
        if v["id"] in selected or per_ch.get(ch, 0) >= 2:
            return False
        if not loose and _sh_recent(v, history):
            held.append(v)
            return False
        out.append(dict(v, why=v.get("why", v.get("src"))))
        selected.add(v["id"])
        per_ch[ch] = per_ch.get(ch, 0) + 1
        history.append((ch, _sh_topics(v)))
        return True

    for _, v in ranked:
        if len(out) >= n:
            break
        if len(out) % 4 == 3 and explore:
            offer(dict(explore.pop(), why="new"))
        if len(out) < n:
            offer(v)
    for v in held:
        if len(out) >= n:
            break
        offer(v, loose=True)
    return out


def shorts_next(qs):
    try:
        n = max(1, min(30, int(qs.get("n") or 10)))
    except ValueError:
        n = 10
    region = qs.get("region", "US")
    region = region if re.fullmatch(r"[A-Z]{2}", region) else "US"
    skip = [x for x in qs.get("skip", "").split(",") if re.fullmatch(r"[\w-]{11}", x)][:300]
    if own_lib():
        with sh_lock:
            d = _sh_load()
        with yt_lock:
            lib = _yt_load()
    else:   # guests and public visitors: nothing of the server's library, theirs is in the browser
        d, lib = {"ch": {}, "kw": {}, "seen": {}, "names": {}}, {}
    d = _format_for(d, "short")
    subs, skip = list(lib.get("subs", ())), skip + lib.get("dislikes", []) + lib.get("hidden", [])
    if "live_ch" in d and lib.get("blocked"):
        d = dict(d, ch={k: v for k, v in d["ch"].items() if k not in lib["blocked"]})
    # seq=1: the Shorts player, which only needs ids (YouTube's next Shorts come without titles, so not
    # on Home's shelf); seed: the Short it was opened on
    seeds = [qs.get("seed", "")] if qs.get("seq") == "1" else []
    pools = shorts_candidates(d, region, seeds, subs) if qs.get("seq") == "1" else shorts_candidates(dict(d, seeds=[]), region, (), subs)
    items = [v for pool in pools for v in pool]
    if "_personal" in d:
        _personal_more(d, lib, items, skip, region, n)
        _miss_load(d, items)
    if lib:
        skip = set(skip)
        _mix_filter(lib, {"skip": skip}, [items], shorts=True)
    me = _shorts_file() if qs.get("seq") == "1" and own_lib() else None
    before = []
    blocked = lib.get("blocked") or {}
    if me:
        if d["ch"] or d["kw"] or blocked:
            known = {name: cid for cid, name in d.get("names", {}).items() if name}
            if isinstance(blocked, dict):
                known.update({name: cid for cid, name in blocked.items() if isinstance(name, str) and name})
            cutoff = time.time() - SH_SEEN_DAYS * 86400
            items = _sh_named([v for v in items if v and v["id"] not in skip
                               and d["seen"].get(v["id"], 0) <= cutoff], known)
        with sh_lock:
            before = _SH_HISTORY.get(me, [])[-max(5, 15 - n):]
    out = shorts_rank(d, items, n, skip, blocked=blocked, before=before)
    if me and out:
        with sh_lock:
            history = _SH_HISTORY.pop(me, [])
            _SH_HISTORY[me] = (history + [(_sh_key(v), _sh_topics(v)) for v in out])[-15:]
            while len(_SH_HISTORY) > 64:
                _SH_HISTORY.pop(next(iter(_SH_HISTORY)))
    for v in out:
        v.pop("by", None)
    return {**({"taxonomy": True} if "_taxonomy" in d else {}),
            **({"personal": True} if "_personal" in d else {}), "items": out,
            "learned": {"channels": len([1 for s in d["ch"].values() if s > 0]), "keywords": len(d["kw"])}}
