# TubeHaus server part, loaded by tubehaus_server.py into its shared namespace.
import collections
import copy
import math

# A separate profile is created only after explicit consent. Reading settings does not migrate it.
FORMAT_KEY = "format_profiles_v1"
REC_HISTORY_LIMIT = 20_000
FORMAT_PRIOR_HALF_LIFE = 60 * 86400  # imported evidence ages more slowly than a swipe


def _format_bucket():
    return {"ch": {}, "kw": {}, "names": {}}


def _format_record(d, x, now):
    split = d.get(FORMAT_KEY)
    if not isinstance(split, dict):
        return
    lane = split[x["kind"]]
    # The legacy profile keeps the seen list, seeds, deduplication and switches.
    # This scratch view mirrors only the channel and term tables for one format.
    target = dict(lane, seen={}, seeds=[], learn_titles=True)
    target[PERSONAL_SCOPE] = d.get(PERSONAL_SCOPE, {})
    if TAX_KEY in d:
        target[TAX_KEY] = d[TAX_KEY]
    _rec_apply(target, x, now)
    _rec_trim(target)
    if x["kind"] == "long" and TAX_KEY not in d:
        lane["topicVideos"] = target["topicVideos"]
    if x["kind"] == "short":
        lane["shortSkips"] = target.get("shortSkips", {})
    for k in ("ch", "kw", "names"):
        lane[k] = target[k]


def _format_for(d, kind, now=None):
    """Project one lane for ranking. Never feed projected scores back into learning."""
    split = d.get(FORMAT_KEY)
    if not isinstance(split, dict):
        # Older devices and backups have a shared table. Only filter its Home
        # view, since the same raw scores are still needed by Shorts.
        if kind == "long" and d.get("kw"):
            accept = _rec_video_filter(d)
            visible = {k: v for k, v in d["kw"].items() if accept(k)}
            confirmed = {w: score for w, score in visible.items() if len(_topic_support(d, w)) >= _TOPIC_MIN}
            return dict(d, kw=visible, query_kw=confirmed,
                        unconfirmed={w for w, score in visible.items() if score > 0 and w not in confirmed})
        return d
    if not d.get("learn"):
        return dict(d, ch={}, kw={}, seeds=[])
    lane = split[kind]
    prior = split.get("history", {})
    now = time.time() if now is None else now
    fade = 0.5 ** (max(0, now - split.get("at", now)) / FORMAT_PRIOR_HALF_LIFE)
    result = dict(d)
    for table in ("ch", "kw"):
        scores = dict(lane[table])
        # A negative score from this format overrides old implicit evidence.
        for key, value in prior.get(kind, {}).get(table, {}).items():
            current = scores.get(key, 0)
            if current >= 0 and value * fade >= 0.05:
                scores[key] = min(SH_CAP, current + value * fade)
        result[table] = scores
    # Imported title words are for local scoring only, never automatic search strings.
    result["query_kw"] = lane["kw"]
    if kind == "long":
        result["topicVideos"] = lane.get("topicVideos", {})
        result["query_kw"] = {w: score for w, score in lane["kw"].items()
                              if len(_topic_support(result, w)) >= _TOPIC_MIN}
    if kind == "long" and "long_feeds" in prior:
        # A channel can be popular entirely for Shorts. Use observed normal uploads
        # for discovery, without removing that channel from the ranked feed.
        live_channels = {k for k, v in lane["ch"].items() if v > 1}
        eligible = set(prior["long_feeds"]) | live_channels
        result["query_ch"] = {k: v for k, v in result["ch"].items() if k in eligible}
    elif kind == "short":
        result["live_ch"] = lane["ch"]
    _personal_project(d, result, kind)
    if kind == "long":
        # Old aggregate scores cannot prove distinct views. Preserve them in
        # settings, but keep unconfirmed automatic boosts out of ranking.
        result["unconfirmed"] = {w for w, score in lane["kw"].items()
                                 if score > 0 and w not in result["query_kw"]
                                 and w not in result["_personal"]["topics"]
                                 and prior.get("long", {}).get("kw", {}).get(w, 0) * fade < 0.05}
    _tax_project(d, result, kind, now)
    result.pop(FORMAT_KEY, None)
    return result


def _format_reset(d, now):
    if FORMAT_KEY in d:
        d[FORMAT_KEY] = {"long": _format_bucket(), "short": _format_bucket(), "at": int(now), "explicitSettings": True}


def _format_cached_channel(cid):
    """Reuse the existing pool and in-flight map. Don't queue a Short behind six RSS calls."""
    key = "ch:" + cid
    cached = sh_cand.get(key)
    if cached and time.time() - cached[0] < 3600:
        return cached[1]
    with home_lock:
        if key not in home_busy and len(home_busy) < _PERSONAL_LIMIT:
            home_busy[key] = HOME_POOL.submit(_home_fill, key, 3600, lambda: _sh_channel(cid))
    return cached[1] if cached else []


REC_HISTORY_SHORT = re.compile(r"#(?:shorts?|youtubeshorts?|ytshorts?)\b", re.I)
REC_HISTORY_CID = re.compile(r"UC[\w-]{22}", re.ASCII)
REC_HISTORY_STOP = set(
    """gli che con per una uno come del dei dal dai nel sul tra fra non più mio tua tuo mia suoi ma da della
dello degli delle dalla dalle dagli alla alle sulle nella nello nelle questo questa questi queste quei quella
quello quelli chi cosa dove quando perché perché quale quanto tutto tutti tutta tutte noi loro voi sono sei hanno
abbiamo fare fatto fare dopo prima senza altro proprio meglio peggio grazie ogni sempre mai anche solo parte nuova
nuovo nuove nuovi degli fino cosi così oggi contro essere video shorts short italian italia italiano italiana
puntata episodio ep clip highlights live reaction reagisce reel reels tiktok virale trending channel subscribe
official that these those about from into only then when much most just does more shorts gameplay""".split()
)
# Position, not synthetic timestamps: Google HTML does not encode a portable watch duration.
REC_HISTORY_HALF_WINDOW = 6000  # distinct views, newest first
REC_HISTORY_MIN_WEIGHT = 0.035  # very old repeated interests still contribute, but cannot dominate
REC_HISTORY_CHANNEL_LIMIT = 300
REC_HISTORY_WORD_LIMIT = 500
REC_HISTORY_CHANNEL_MAX = 3.2
REC_HISTORY_WORD_MAX = 0.9


def _rec_prior(rows, lib, known_shorts=(), mix=None, *, state=None):
    """Only repeat interests receive a boost. Cap both head channels and generic title terms."""
    mix = mix or {}
    video_filter = _rec_video_filter(state or {})
    short_filter = _rec_short_filter(state or {})
    blocked = set(lib["blocked"])
    disliked = set(lib["dislikes"])
    positions = lib.get("pos", {})
    evidence = {}
    counts = collections.Counter()
    for kind in ("long", "short"):
        evidence[kind] = (
            collections.Counter(),
            collections.Counter(),
            collections.Counter(),
            collections.Counter(),
        )
    for i, (vid, cid, title) in enumerate(rows):
        if not REC_HISTORY_CID.fullmatch(cid) or cid in blocked or vid in disliked:
            continue
        p = positions.get(vid)
        if not (isinstance(p, list) and len(p) >= 2 and all(isinstance(x, (int, float)) for x in p[:2])):
            p = None
        if p and p[1] > 0 and p[0] / p[1] < 0.15:
            continue
        kind = "short" if REC_HISTORY_SHORT.search(title) or vid in known_shorts else "long"
        ch, kw, n, occurrences = evidence[kind]
        weight = REC_HISTORY_MIN_WEIGHT + (1 - REC_HISTORY_MIN_WEIGHT) * 0.5 ** (i / REC_HISTORY_HALF_WINDOW)
        if kind == "long" and cid in mix:
            weight *= 0.15 + 0.85 * mix[cid]
        # One vote per video regardless of repeats. A partly watched video contributes less.
        if p and p[1] > 0 and p[0] / p[1] <= 0.93:
            weight *= 0.5
        ch[cid] += weight
        n[cid] += 1
        counts[kind] += 1
        accept = video_filter if kind == "long" else short_filter
        tags = _sh_tokens(title, accept=accept)
        words = set(tags + _rec_words(title, accept=accept))
        for word in words:
            if word in REC_HISTORY_STOP or not 4 <= len(word) <= 35 or not word.isalpha():
                continue
            kw[word] += weight
            occurrences[word] += 1
    result = {}
    for kind, (ch, kw, n, occurrences) in evidence.items():
        # A channel needs two distinct views. Logarithmic growth leaves room for live feedback.
        channels = {
            k: round(min(REC_HISTORY_CHANNEL_MAX, 0.69 * math.log1p(value)), 4)
            for k, value in ch.most_common()
            if n[k] >= 2 and value >= 0.35
        }
        terms = {
            k: round(min(REC_HISTORY_WORD_MAX, 0.21 * math.log1p(kw[k])), 4)
            for k in sorted(kw, key=lambda x: (-kw[x], x))
            if 3 <= occurrences[k] <= max(10, counts[kind] * 0.025) and kw[k] >= 1.0
        }
        result[kind] = {
            "ch": dict(list(channels.items())[:REC_HISTORY_CHANNEL_LIMIT]),
            "kw": dict(list(terms.items())[:REC_HISTORY_WORD_LIMIT]),
        }
    result["long_feeds"] = sorted(cid for cid in result["long"]["ch"] if mix.get(cid, 1) >= 0.20)
    return result, dict(counts)


def _rec_initial(current, history, now=None):
    if FORMAT_KEY in current or not current["home"] or not current["learn"]:
        raise ValueError("Already initialized or personalization disabled")
    # Aggregate scores cannot be attributed to one format. Leave them in the
    # legacy table in case the account returns to a shared profile.
    lanes = {kind: _format_bucket() for kind in ("short", "long")}
    out = copy.deepcopy(current)
    out[FORMAT_KEY] = dict(lanes, history=history, at=int(now or time.time()), explicitSettings=True)
    return out


def _rec_history_from_items(items, lib, seen, *, state=None):
    """Keep distinct video and Short views in their original order. Never train on YouTube Music."""
    known = _yt_known_shorts(seen)
    rows = []
    unique = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        vid = item.get("id")
        if not isinstance(vid, str) or not VID_RE.fullmatch(vid) or vid in unique:
            continue
        kind = _yt_kind(item, known)
        if kind == "music":
            continue
        if kind == "short":
            known.add(vid)
        unique.add(vid)
        rows.append((vid, str(item.get("authorId") or ""), str(item.get("title") or "")[:300]))
        if len(rows) == REC_HISTORY_LIMIT:
            break
    mix = {
        cid: sum(not v.get("short") for v in vs) / len(vs)
        for cid, vs in list(yt_feed["items"].items())
        if cid in lib["subs"] and len(vs) >= 8
    }
    return _rec_prior(rows, lib, known, mix, state=state)


def _rec_rebuild_history(rows, *, dry_run=True, expected=None):
    """Offline maintenance for an existing, opted-in account, with the live writer stopped.

    Pass _takeout_rebuild_rows output. A write must match a preview of these exact inputs.
    Only the historical prior changes. Preserve its age, manual choices and all live scores.
    """
    user = _uid()
    if not user or not _udir(user) or not own_lib():
        raise ValueError("A private account is required")
    if type(dry_run) is not bool or not isinstance(rows, list) or not 1 <= len(rows) <= REC_HISTORY_LIMIT:
        raise ValueError("Invalid history window")
    for row in rows:
        if (not isinstance(row, dict) or set(row) - {"id", "authorId", "title", "short"}
                or not isinstance(row.get("id"), str) or not VID_RE.fullmatch(row["id"])
                or not isinstance(row.get("title"), str) or len(row["title"]) > 300
                or not isinstance(row.get("authorId"), str) or len(row["authorId"]) > 300
                or type(row.get("short", False)) is not bool):
            raise ValueError("Invalid history row")
    path = _shorts_file()
    with sh_lock:
        state = jload(path, {})
    split = state.get(FORMAT_KEY) if isinstance(state, dict) else None
    if (not isinstance(split, dict) or state.get("home") is not True or state.get("learn") is not True
            or not isinstance(split.get("history"), dict) or not isinstance(split.get("at"), (float, int))
            or not all(isinstance(split["history"].get(k), dict) and isinstance(split.get(k), dict)
                       for k in ("short", "long"))):
        raise ValueError("No active historical prior for this account")
    with yt_lock:
        lib = _yt_load()
        stored = {h["id"]: h for h in lib["hist"] if isinstance(h, dict) and h.get("id")}
        missing = list({row["id"] for row in rows} - stored.keys())
        indexed = set()
        for i in range(0, len(missing), 400):
            indexed.update(_takeout_index(check=missing[i:i + 400]))
    matched = []
    for row in rows:
        vid = row["id"]
        if vid not in stored and vid not in indexed:
            continue
        old = stored.get(vid, {})
        if _yt_kind(old) == "music":
            continue
        matched.append(dict(row, short=row.get("short") is True or _yt_kind(old) == "short",
                            authorId=row["authorId"] or old.get("authorId"), title=row["title"] or old.get("title")))
    prior, counts = _rec_history_from_items(matched, lib, state.get("seen") or (), state=state)
    if not counts:
        raise ValueError("No eligible prior evidence matched this account")
    before = split["history"]
    revision = hashlib.sha256(json.dumps([user, state, rows, prior], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    changed = before != prior
    if not dry_run:
        if expected != revision:
            raise ValueError("Preview missing or stale")
        with sh_lock:
            if user != _uid() or jload(path, {}) != state:
                raise ValueError("Account or profile changed during rebuild")
            if changed:
                split["history"] = prior
                jsave(path, state)
                home_tired.pop(path, None)
    return dict(dry_run=dry_run, revision=revision, changed=changed, at=split["at"], rows=len(rows), matched=len(matched),
                views=counts, channels={k: len(prior[k]["ch"]) for k in ("long", "short")},
                terms={k: len(prior[k]["kw"]) for k in ("long", "short")})


def _rec_select_profiles(body):
    """Opt in to the two formats. Reading existing history is a separate choice.
    Never hold yt_lock together with sh_lock or train while holding either lock.
    """
    enable = body["separateProfiles"]
    seed = body.get("useHistory", False)
    if type(enable) is not bool or type(seed) is not bool or (seed and not enable):
        return 400, {"error": "Invalid profile choice"}
    with sh_lock:
        current = _sh_load()
        if not enable:
            for field in (FORMAT_KEY, PERSONAL_SCOPE, "mixEnabled", "homeMix"):
                current.pop(field, None)
            jsave(_shorts_file(), current)
            home_tired.pop(_shorts_file(), None)
            return 200, _personal_state(current)
        if not current["home"] or not current["learn"]:
            return 409, {"error": "Turn on learning and personal recommendations first"}
        if FORMAT_KEY in current:
            return 200, _personal_state(current)
    history = {}
    if seed:
        with yt_lock:
            lib = _yt_load()
        history, _ = _rec_history_from_items(lib["hist"], lib, current["seen"])
    with sh_lock:
        d = _sh_load()
        if not d["learn"] or not d["home"] or any(d[k] != current[k] for k in ("homeAt", "resetAt")):
            return 409, {"error": "Settings changed during setup"}
        if FORMAT_KEY not in d:
            d = _rec_initial(d, history)
            jsave(_shorts_file(), d)
            home_tired.pop(_shorts_file(), None)
        return 200, _personal_state(d)
