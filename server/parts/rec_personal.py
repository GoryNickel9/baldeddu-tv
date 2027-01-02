# TubeHaus server part, loaded by tubehaus_server.py into its shared namespace.
# Preferences and observations live in the account's existing atomic store.
# No user-specific data may be written into sh_cand or yt_feed.
PERSONAL_SCOPE = "personal_v4"  # Keep the existing on-disk account schema.
PERSONAL_DAY = 86400
PERSONAL_IDLE = 20 * 60
PERSONAL_KEEP = 2000
PERSONAL_TTL = 30 * PERSONAL_DAY
PERSONAL_DEFAULTS = {"long": 0, "short": 0, "dub": True, "unknown": True, "ignore": False}
PERSONAL_SHORT = {"interests": 35, "related": 25, "discovery": 20, "subscriptions": 10, "explore": 10}
PERSONAL_WORDS = {
    "it": set(
        "gli dei usare fare sul sui sulle nel nella alla allo perché della dello delle dagli alla alle una uno un per voi nel nella come perché perché cosa dal anche non senza quando sono quel il la questo questa questi che fra gli con tra chi oggi più fai faccio hai così devo abbiamo fatto fare nuova nuovo tutto tutti contro prima dopo sulla quanto perché dentro ogni cosa episodio puntata su è già può gioco miglior migliore vedere ecco italiani italiano italiana italia calcio".split()
    ),
    "en": set(
        "the an how this these what when why with your our about for was has have his her their using from and you are best first can would they need just into before after who which new will it's don't".split()
    ),
    "es": set("los las unos para cómo que más desde esto nunca todos por una nuevo".split()),
    "fr": set("les des dans pour avec cette pas est sur mon aux une pourquoi".split()),
    "de": set("der das die eine und wie mit sich von was auf für nicht".split()),
}


def _personal_init(state):
    p = state.setdefault(PERSONAL_SCOPE, {})
    for key in ("exposure", "channels", "daily", "long", "short"):
        p.setdefault(key, {})
    return p


def _personal_settings(p):
    return {**PERSONAL_DEFAULTS, **p.get("settings", {})}


def _personal_tag(text):
    return re.split(r"[-_.]", str(text or "").lower())[0][:3]


def _personal_audio(v):
    found = []
    for key in ("defaultAudioLanguage", "audioLanguage"):
        tag = _personal_tag(v.get(key))
        if re.fullmatch("[a-z]{2}", tag):
            found.append(tag)
    for a in (v.get("audioTracks") or [])[:20] if isinstance(v.get("audioTracks"), list) else ():
        if isinstance(a, dict):
            tag = _personal_tag(a.get("lang") or a.get("languageCode") or a.get("id"))
            if re.fullmatch("[a-z]{2}", tag):
                found.append(tag)
    return list(dict.fromkeys(found))[:12]


def _personal_text(text):
    tokens = set(re.findall(r"[^\W\d_]+", text.lower(), re.UNICODE))
    if tokens.intersection(("italiano", "italiana", "italiani", "italia", "ita", "doppiato")):
        return "it"
    if re.search(r"[\u0400-\u04ff\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af\u0600-\u06ff]", text):
        return "other"
    top = sorted(((len(words & tokens), tag) for tag, words in PERSONAL_WORDS.items()), reverse=True)
    if top[0][0] >= 2 and top[0][0] > top[1][0]:
        return top[0][1]
    if (
        top[0][0] == 1
        and top[1][0] == 0
        and tokens
        & {
            "perché",
            "cosa",
            "questo",
            "questa",
            "della",
            "delle",
            "sono",
            "ecco",
            "dello",
            "senza",
            "più",
            "faccio",
            "the",
            "your",
            "with",
            "how",
            "why",
        }
    ):
        return top[0][1]
    return "unknown"


def _personal_lang(v, p):
    tags = v.get("_audio", [])
    if tags:
        if tags[0] == "it":
            return "original"
        if "it" in tags and p["cfg"]["dub"]:
            return "dub"
        return "other"
    title = _personal_text(str(v.get("title", ""))[:300])
    if title == "unknown":
        title = _personal_text(str(v.get("description", ""))[:300])
    if title != "unknown":
        return "text" if title == "it" else "other"
    it, total = p.get("channels", {}).get(v.get("authorId"), [0, 0])
    if total >= 2 and it / total >= 0.65:
        return "channel"
    if total >= 3 and not it:
        return "other"
    return "unknown"


def _personal_italian(lang):
    return lang in ("original", "dub", "text", "channel")


def _personal_project(state, d, kind):
    p = state.get(PERSONAL_SCOPE, {})
    cfg = _personal_settings(p)
    topics = p.get(kind, {})
    removed = set(p.get("removed_" + kind, []))
    # A reviewed neutral term stays visible even after decay, without consuming
    # a manual adjustment or overriding subsequent learning.
    if kind == "short":
        for word in p.get("kept_short", ()):
            d["kw"].setdefault(word, 0)
    for word in removed:
        d["kw"].pop(word, None)
    for word, value in topics.items():
        if value is None:
            d["kw"].pop(word, None)
        else:
            d["kw"][word] = max(-SH_CAP, min(SH_CAP, d["kw"].get(word, 0) + value))
    # Manual topic choices and imported terms never generate network search queries.
    d["query_kw"] = {
        w: v for w, v in d.get("query_kw", {}).items() if w not in removed and w not in topics
    }
    d["_personal"] = dict(
        cfg=cfg,
        kind=kind,
        topics=topics,
        channels=p.get("channels", {}),
        exposure=p.get("exposure", {}) if cfg["ignore"] else {},
    )


def _personal_day(p, now):
    # Hourly, bounded, local counters. Include the current hour and previous 47.
    hour = int(now // 3600)
    table = p["daily"]
    for k in list(table):
        if int(k) <= hour - 48:
            del table[k]
    return table.setdefault(str(hour), {})


def _personal_bump(stats, key, amount=1):
    stats[key] = stats.get(key, 0) + amount


def _personal_observe(p, rows, now):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 60:
        raise ValueError("invalid batch")
    for x in rows:
        if (
            not isinstance(x, dict)
            or not isinstance(x.get("id"), str)
            or not VID_RE.fullmatch(x["id"])
            or x.get("event") not in ("shown", "opened")
        ):
            raise ValueError("invalid event")
    stats = _personal_day(p, now)
    table = p["exposure"]
    for row in rows:
        vid = row["id"]
        count, last, opened = table.get(vid, [0, 0, False])
        recent = now - last < PERSONAL_IDLE
        if row["event"] == "opened":
            if recent and opened:
                continue
            if not recent:
                _personal_bump(stats, "shown")
                if row.get("ita") is True:
                    _personal_bump(stats, "italian")
            _personal_bump(stats, "opened")
            table[vid] = [0, now, True]
        elif not recent:
            if now - last >= PERSONAL_TTL or (count >= 8 and now - last >= 14 * PERSONAL_DAY):
                count = 0
            _personal_bump(stats, "shown")
            _personal_bump(stats, "repeat", int(count > 0))
            if row.get("ita") is True:
                _personal_bump(stats, "italian")
            table[vid] = [min(8, count + 1), now, False]
        cid = row.get("channel")
        if isinstance(cid, str) and UCID.fullmatch(cid):
            # Keep only a bounded set of short account-local fingerprints for 48 h.
            import hashlib

            key = hashlib.sha256(cid.encode()).hexdigest()[:16]
            seen = stats.setdefault("authors", [])
            if key not in seen and len(seen) < 500:
                seen.append(key)
    p["exposure"] = {
        k: v for k, v in sorted(table.items(), key=lambda x: -x[1][1])[:PERSONAL_KEEP] if now - v[1] < PERSONAL_TTL
    }


def _personal_watch(state, x, now):
    if FORMAT_KEY not in state:
        return
    p = _personal_init(state)
    stats = _personal_day(p, now)
    kind = x["kind"]
    if x["len"] > 0:
        fraction = x["watched"] / x["len"]
        _personal_bump(stats, kind + "Views")
        _personal_bump(stats, kind + "Percent", round(100 * min(1, fraction)))
        _personal_bump(stats, kind + "Complete", int(fraction >= 0.80))
        if kind == "short":
            _personal_bump(stats, "swipes", int(fraction < 0.2 or x["watched"] < 2))
            _personal_bump(stats, "loops", int(fraction >= 2))
    if kind == "long" and x["id"] in p["exposure"]:
        # A played video is no longer an ignored recommendation.
        p["exposure"][x["id"]] = [0, int(now), True]
    audio = x.get("_audio", [])
    text = _personal_text(x.get("title", ""))
    if UCID.fullmatch(x["cid"]) and (audio or text != "unknown"):
        it, total = p["channels"].pop(x["cid"], [0, 0])
        if total >= 20:
            it, total = round(it / 2), 10
        p["channels"][x["cid"]] = [it + int("it" in audio if audio else text == "it"), total + 1]
        if len(p["channels"]) > 500:
            del p["channels"][next(iter(p["channels"]))]


def _personal_metrics(d):
    p = d.get(PERSONAL_SCOPE, {})
    stats, authors = {}, set()
    for hour, values in p.get("daily", {}).items():
        if int(hour) <= int(time.time() // 3600) - 48:
            continue
        for key, value in values.items():
            if key == "authors":
                authors.update(value)
            else:
                _personal_bump(stats, key, value)
    stats["channels"] = len(authors)
    return stats


def _personal_state(d):
    result = _rec_state(d)
    if FORMAT_KEY not in d:
        return result
    p = d.get(PERSONAL_SCOPE, {})
    stats = _personal_metrics(d)
    choices = {}
    for kind in ("long", "short"):
        profile = _format_for(d, kind)
        if "_taxonomy" in profile:
            choices[kind] = profile["_taxonomy"]["rows"]
            continue
        kw = profile["kw"]
        manual = p.get(kind, {})
        keys = list(manual) + sorted(
            (k for k in kw if k not in manual and not k.startswith("genre:")), key=lambda k: -kw[k]
        )
        choices[kind] = [
            dict(word=w, score=round(kw.get(w, 0), 2), paused=manual.get(w, 0) is None, edited=w in manual,
                 **({"support": len(_topic_support(profile, w))} if kind == "long" and w not in manual and kw[w] > 0 else {}))
            for w in keys
            if len(w) <= 40
        ]
    result["personal"] = dict(settings=_personal_settings(p), stats=stats, choices=choices)
    if TAX_KEY in d and d.get("learn") and _tax_catalog():
        result["personal"]["taxonomy"] = True
    return result


def _personal_action(d, b):
    if FORMAT_KEY not in d or not isinstance(b, dict):
        return 409, {"error": "Unavailable"}
    p = _personal_init(d)
    op = b.get("action")
    if op == "observe":
        if not (d["learn"] and d["home"] and _personal_settings(p)["ignore"]):
            return 200, {"ok": True, "off": True}
        if type(b.get("at")) is not int or b["at"] < max(d["resetAt"], d["homeAt"]):
            return 200, {"ok": True, "stale": True}
        _personal_observe(p, b.get("rows"), int(time.time()))
    elif op == "settings":
        cfg = b.get("settings")
        if not isinstance(cfg, dict) or cfg.keys() != PERSONAL_DEFAULTS.keys():
            raise ValueError()
        if any(type(cfg[k]) is not int or not 0 <= cfg[k] <= 100 or cfg[k] % 5 for k in ("short", "long")):
            raise ValueError()
        if any(type(cfg[k]) is not bool for k in ("dub", "unknown", "ignore")):
            raise ValueError()
        p["settings"] = dict(cfg)
        if not cfg["ignore"]:
            p["exposure"] = {}
            _miss_clear()
    elif op in ("add", "more", "less", "pause", "resume", "remove"):
        kind = b.get("kind")
        word = b.get("word")
        if kind not in ("short", "long") or not isinstance(word, str):
            raise ValueError()
        if TAX_KEY in d:
            return _tax_adjust(d, kind, word, op)
        word = " ".join(word.lower().split())
        if not 2 <= len(word) <= 40 or not re.fullmatch(r"[\w .+#&'’-]+", word) or not re.search(r"\w", word):
            raise ValueError()
        manual = p[kind]
        if word not in manual and len(manual) >= 100 and op not in ("remove", "resume"):
            return 400, {"error": "Limit of 100 topic adjustments per format"}
        if op in ("remove", "resume"):
            manual.pop(word, None)
            if op == "remove":
                split = d[FORMAT_KEY]
                split[kind]["kw"].pop(word, None)
                if kind == "long":
                    split[kind].get("topicVideos", {}).pop(word, None)
                    d.get("topicVideos", {}).pop(word, None)
                split.get("history", {}).get(kind, {}).get("kw", {}).pop(word, None)
                # Future signals and reimported history must respect this exclusion.
                removed = p.setdefault("removed_" + kind, [])
                if kind == "short":
                    if len(removed) >= 5000 and word not in removed:
                        return 400, {"error": "Limit of 5000 Shorts exclusions"}
                    for lane in (d, split[kind]):
                        lane.get("shortSkips", {}).pop(word, None)
                    if word in p.get("kept_short", ()):
                        p["kept_short"].remove(word)
                if word not in removed:
                    removed.append(word)
                    if kind == "long":
                        del removed[:-500]
        elif op == "pause":
            manual[word] = None
        else:
            amount = {"add": 2, "more": 1, "less": -1}[op]
            manual[word] = max(-8, min(8, (manual.get(word) or 0) + amount))
            removed = p.get("removed_" + kind, [])
            if word in removed:
                removed.remove(word)
    elif op == "clear":
        p["daily"], p["exposure"] = {}, {}
        _miss_clear()
    else:
        raise ValueError()
    jsave(_shorts_file(), d)
    if op == "observe":
        return 200, {"ok": True}
    return 200, _personal_state(d)


def _personal_lost(p, vid, now):
    count, at, opened = p["exposure"].get(vid, (0, 0, False))
    if opened or now - at >= (14 * PERSONAL_DAY if count >= 8 else PERSONAL_TTL):
        return 0
    return count


def _personal_score(d, v, score, now, *, terms=None):
    p = d.get("_personal")
    if not p:
        return score, v
    kind = p["kind"]
    lang = _personal_lang(v, p)
    count = 0
    if not (v.get("live") or v.get("upcoming")):
        if lang == "unknown" and not p["cfg"]["unknown"]:
            return None, v
        if "misses" in p:
            count, until = p["misses"].get(v["id"], (0, 0))
            if now < until:
                return None, v
        elif kind == "long":
            # Without account statistics the independent legacy observer still works.
            count = _personal_lost(p, v["id"], now)
            if count >= 8:
                return None, v
    target = p["cfg"][kind]
    if target and _personal_italian(lang):
        score += 0.7 * target / 100
    title = str(v.get("title") or "")
    if terms is None:
        accept = _rec_video_filter(d) if kind == "long" else None
        terms = list(dict.fromkeys(_sh_tokens(title, v.get("tags", ()), accept=accept)
                                  + _rec_words(title, accept=accept)))
    important = sorted((w for w in terms if w not in d.get("unconfirmed", ()) and d["kw"].get(w, 0) > 0),
                       key=lambda w: -d["kw"][w])
    flat = " " + " ".join(re.findall(r"[\w+#]+", title.casefold())) + " "
    for term, value in p["topics"].items():
        if value is None:
            continue
        if term in terms or (" " + term + " ") in flat:
            if value > 0 and term not in important:
                important.insert(0, term)
            # Phrases don't occur in individual token scores. Single words
            # receive the explicit preference even when there are no tags.
            score += 0.45 * value
    if kind == "short" and "_taxonomy" not in d:
        title_terms = [w for w in _rec_words(title) if w not in p["topics"]]
        score += max(-0.9, min(0.9, sum(d["kw"].get(w, 0) for w in title_terms) * 0.18))
    if "misses" in p:
        if count >= 2:
            score -= abs(score) * 0.30  # negative scores must not improve
    else:
        penalty = 0.5 if count >= 5 else 0.2 if count >= 3 else 0
        score -= max(abs(score), 1.0) * penalty
    term = next((w for w in important + terms if 2 <= len(w) <= 40 and re.fullmatch(r"[\w .+#&'’-]+", w)), None)
    info = dict(
        lang=lang,
        terms=important[:3],
        channel=d["ch"].get(v.get("authorId"), 0) > 0,
        term=term,
        kind=kind,
        ignored=count,
        boost=bool(target and _personal_italian(lang)),
        track=p["cfg"]["ignore"],
    )
    if "_taxonomy" in d:
        info.update(taxonomy=True, term=terms[0] if terms else None)
    return score, dict(v, recReason=info)


def _personal_wants_it(d, out, italian):
    p = d.get("_personal")
    if not p or not p["cfg"][p["kind"]]:
        return None
    return italian < int((len(out) + 1) * p["cfg"][p["kind"]] / 100 + 0.5)


def _personal_shorts(d, ranked, n, rnd, before=()):
    history = list(before)
    # Five source weights are targets, not a reason to return an empty page.
    groups = {k: [] for k in PERSONAL_SHORT}
    for _, v in ranked:
        src = v["src"]
        if src == "reel":
            key = "related"
        elif src == "sub":
            key = "subscriptions"
        elif src in ("chan", "kw") or v["recReason"]["channel"]:
            key = "interests"
        elif v["recReason"]["terms"] or src == "discover":
            key = "discovery"
        else:
            key = "explore"
        groups[key].append(v)
    rnd.shuffle(groups["explore"])
    if "misses" in d["_personal"]:
        groups["explore"].sort(key=lambda v: v["recReason"]["ignored"] >= 2)
    out, counts, credit = [], {}, dict.fromkeys(groups, 0)
    italian = 0
    while len(out) < n:
        available = [k for k, pool in groups.items() if pool]
        if not available:
            break
        for key in available:
            credit[key] += PERSONAL_SHORT[key]
        lane = max(available, key=credit.get)
        pool = groups[lane]
        choice = None
        wanted = _personal_wants_it(d, out, italian)
        for i, v in enumerate(pool):
            cid = _sh_key(v)
            count = counts.get(cid, 0)
            if count >= 2:
                continue
            mismatch = wanted is not None and _personal_italian(v["recReason"]["lang"]) != wanted
            cost = (count, mismatch, _sh_recent(v, history), i)
            if choice is None or cost < choice:
                choice = cost
        if choice is None:
            groups[lane] = []
            # An exhausted lane should not get credit at another lane's expense.
            for k in available:
                credit[k] -= PERSONAL_SHORT[k]
            continue
        credit[lane] -= sum(PERSONAL_SHORT[k] for k in available)
        v = pool.pop(choice[-1])
        cid = _sh_key(v)
        history.append((cid, _sh_topics(v)))
        counts[cid] = counts.get(cid, 0) + 1
        italian += int(_personal_italian(v["recReason"]["lang"]))
        out.append(dict(v, why=v["src"], mixSource=lane))
    return out


# Separate from HOME_POOL. No wait behind slow RSS when swiping.
_PERSONAL_FETCH = ThreadPoolExecutor(max_workers=3, thread_name_prefix="short-feed")
_PERSONAL_LIMIT = 18


def _personal_more(d, lib, items, skip, region, n):
    blocked = lib.get("blocked", {})
    subs = lib.get("subs", {})
    now = time.time()
    excluded = set(skip) | {k for k, t in d["seen"].items() if now - t < SH_SEEN_DAYS * 86400}

    def capacity():
        channels = {}
        for v in items:
            if not v or v["id"] in excluded or v.get("authorId") in blocked:
                continue
            cid = v.get("authorId") or v["id"]
            if d["ch"].get(cid, 0) > -3:
                channels.setdefault(cid, set()).add(v["id"])
        return sum(min(2, len(ids)) for ids in channels.values())

    # If the first six feeds already provide enough variety, avoid more traffic.
    if capacity() >= max(24, n + 4):
        return
    channels = [
        cid
        for cid, score in sorted(d["ch"].items(), key=lambda x: -x[1])
        if score > 0.25 and cid not in subs and cid not in blocked and UCID.fullmatch(cid)
    ]
    extra = channels[6:42]
    if extra:
        offset = (int(now // 3600) * 6 + len(skip) // 10 * 3) % len(extra)
        extra = (extra[offset:] + extra[:offset])[:12]
    jobs = []
    if d["_personal"]["cfg"]["short"]:
        jobs.append(("shorts:italia:" + region, lambda: _sh_search("#shorts italia", region, "discover")))
    jobs.extend(("ch:" + cid, lambda cid=cid: _sh_channel(cid)) for cid in extra)
    pending = []
    for key, fetch in jobs:
        cached = sh_cand.get(key)
        if cached:
            items.extend(cached[1])
            if now - cached[0] < 3600:
                continue
        if len(pending) >= 6 or capacity() >= max(24, n + 4):
            continue
        with home_lock:
            fut = home_busy.get(key)
            if not fut and len(home_busy) < _PERSONAL_LIMIT:
                fut = home_busy[key] = _PERSONAL_FETCH.submit(_home_fill, key, 3600, fetch)
            if fut:
                pending.append(fut)
    if pending and capacity() < n:
        done, _ = wait(pending, timeout=0.35)
        for f in pending:
            if f in done and not f.exception():
                items.extend(f.result())
