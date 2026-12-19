"""Per-account video and Shorts taxonomy. No remote model or network call on request paths."""
import functools

TAX_KEY = "taxonomy_v1"


def _tax_file_cache(max_paths):
    # A filesystem may recycle an inode after two atomic replacements in
    # one clock tick. Never keep multiple generations of the same path.
    def decorate(load):
        @functools.lru_cache(maxsize=max_paths)
        def reader(path):
            @functools.lru_cache(maxsize=1)
            def latest(stamp):
                return load(path)
            return latest

        @functools.wraps(load)
        def cached(path):
            return reader(path)(_tax_stamp(path))

        cached.cache_clear = reader.cache_clear
        return cached
    return decorate


@_tax_file_cache(max_paths=4)
def _tax_read(path):
    catalog = jload(path, {})
    if not isinstance(catalog, dict) or catalog.get("version") != 1:
        return None
    if catalog.get("linear"):
        model_path = _os.path.join(_os.path.dirname(path), "topics.linear.json")
        try:
            with open(model_path, "rb") as stream:
                models = _linear_load(stream.read(50_000_001), catalog)
            for kind, model in models.items():
                catalog[kind]["_linear"] = model
        except (ValueError, KeyError, TypeError, OSError):
            log("topics", "Linear classifier unavailable, keeping rules")
    return catalog


@_tax_file_cache(max_paths=8)
def _tax_has_history(path):
    library = jload(path, {})
    return isinstance(library, dict) and any(
        isinstance(row, dict) and isinstance(row.get("id"), str)
        and re.fullmatch(r"[\w-]{11}", row["id"]) and _yt_kind(row) != "music"
        for row in library.get("hist") or ()
    )


def _tax_stamp(path):
    # jsave atomically replaces a file. Two saves can share a timestamp on
    # coarse clocks, so include the identity and size of the replacement.
    st = _os.stat(path)
    return st.st_mtime_ns, st.st_ctime_ns, st.st_ino, st.st_size


def _tax_catalog():
    if not _uid():
        return None
    directory = _udir(_uid())
    if not directory:
        return None
    path = _os.path.join(directory, "topics.catalog.json")
    try:
        catalog = _tax_read(path)
        if not catalog or catalog.get("owner") != _uid():
            return None
        history = _ytlib_file()
        if _tax_has_history(history):
            return catalog
    except OSError:
        return None


def _tax_init(state):
    if FORMAT_KEY not in state:
        return
    migrating = TAX_KEY not in state
    if migrating:
        catalog = _tax_catalog()
        if not catalog or catalog.get("owner") != _uid():
            return
        state[TAX_KEY] = {"long": {}, "short": {}, "seed": True}
    # The catalog is provisioned out of band only for enrolled accounts. Never
    # transfer free text adjustments, exclusions or old aggregate topic scores.
    personal = _personal_init(state)
    for kind in ("long", "short"):
        personal[kind] = {}
        personal.pop("removed_"+kind, None)
        split = state[FORMAT_KEY]
        for lane in (split[kind], split.get("history", {}).get(kind, {})):
            lane["kw"] = {}
            lane.pop("topicVideos", None)
            lane.pop("shortSkips", None)
    personal.pop("kept_short", None)
    state["kw"] = {}
    state.pop("shortSkips", None)
    state.pop("topicVideos", None)
    if migrating:
        jsave(_shorts_file(), state)


def _tax_record(state, event, now):
    if TAX_KEY not in state or FORMAT_KEY not in state:
        return
    catalog = _tax_catalog()
    if not catalog:
        return
    kind, vid = event["kind"], event["id"]
    lane = state[TAX_KEY][kind]
    events = lane.setdefault("events", {})
    strength = _rec_engagement(kind, event["watched"], event["len"], event["liked"], event["disliked"])
    # A replay replaces the previous vote. One clip cannot supply three confirmations.
    events.pop(vid, None)
    events[vid] = [round(max(-1, min(1, strength)) * 0.5, 4), int(now)]
    while len(events) > 2000:
        del events[next(iter(events))]
    cached = catalog[kind]["ids"]
    if "pending" in lane:
        lane["pending"] = {k:True for k in lane["pending"] if k not in cached}
    if vid not in cached:
        queue = lane.setdefault("pending", {})
        queue[vid] = True  # only the worker reads metadata, from the current library
        while len(queue) > 500:
            del queue[next(iter(queue))]


def _tax_project(state, result, kind, now):
    if TAX_KEY not in state:
        return
    catalog = _tax_catalog()
    if not catalog or catalog.get("owner") != _uid():
        return
    tax = state[TAX_KEY]
    lane = tax[kind]
    source = catalog[kind]
    policy = _tax_policy(catalog, kind)
    excluded = policy["excluded"]
    if excluded:
        result["ch"] = {cid:score for cid,score in result["ch"].items()
                        if score <= 0 or source["channels"].get(cid) not in excluded}
    ids = source["ids"]
    manual = lane.get("manual", {})
    counts = collections.Counter()
    scores = collections.Counter()
    events = lane.get("events", {})
    labels = catalog["labels"]
    parents = catalog["parents"]
    if tax.get("seed"):
        for code, n in source["history"].items():
            if code in excluded:
                continue
            counts[code] = n
            counts[parents[code]] += n
    for code, n in counts.items():
        scores[code] = min(3.0, math.log1p(n) * 0.45) if n >= 3 else 0
    for vid, (delta, at) in events.items():
        code = ids.get(vid)
        if not code or code in excluded:
            continue
        for key in (code, parents[code]):
            scores[key] += delta * SH_DECAY ** (max(0, now-at)/86400)
            if delta > 0 and not (tax.get("seed") and vid in source["seedIds"]):
                counts[key] += 1
    rows, values, queries = [], {}, {}
    for key, label in labels.items():
        if key in excluded:
            continue
        edit = manual.get(key, 0)
        paused = edit is None
        parent = parents.get(key)
        score = 0 if paused else max(-10, min(10, scores[key]+edit))
        rows.append(dict(word=label, category=labels.get(parent), score=round(score, 2),
                         edited=key in manual, paused=paused, support=counts[key]))
        if paused or (parent and manual.get(parent, 0) is None):
            continue
        if key in manual or counts[key] >= 3 or score < 0:
            values[key] = score
    # Select at most one automatic search per category. No title words,
    # channel names, user-entered strings or one-off topics leave the service.
    used = set()
    for key in sorted(values, key=values.get, reverse=True):
        parent = parents.get(key)
        if (parent and parent not in used and counts[key] >= 3 and values[key] > 0
                and values.get(parent, 0) >= 0 and key not in manual and parent not in manual):
            queries[labels[key]] = values[key]
            used.add(parent)
    result["kw"] = {labels[k]:v for k,v in values.items()}
    result["query_kw"] = queries
    result["_taxonomy"] = dict(**policy, labels=labels, parents=parents, values=values,
                               rows=rows, seed=tax.get("seed"), manual=manual)



_tax_queue_lock = threading.Lock()
_tax_music_title = re.compile(
    r"\b(?:concerto completo|full concert|videoclip ufficiale|official (?:music |lyric )?video"
    r"|video ufficiale|official audio|lyric video|live (?:at|in) concert)\b", re.I)


def _tax_exclude(model, video):
    banned = model.get("excluded", ())
    if not banned:
        return False
    source = model["source"]
    vid = video["id"]
    key = source["ids"].get(vid) or source.get("predicted", {}).get(vid)
    if key:
        return key in banned
    if _topic_local(source.get("localRules"), video.get("title"), video.get("author"), source.get("_linear")) in banned:
        return True
    # Until classification, only use strong evidence. A music channel alone
    # should not suppress interviews or documentaries.
    title = video.get("title") or ""
    if model.get("music") and _tax_music_title.search(title):
        return True
    clues = {source["clues"].get(w) for w in _rec_words(title)}
    return bool(clues & banned) and not (clues - banned - {None})


def _tax_candidates(profile, ranked):
    model = profile.get("_taxonomy")
    if not model or not model.get("preview") or not _uid():
        return
    src = model["source"]
    queue = {}
    for _, video in ranked:
        vid = video["id"]
        if (not re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid) or vid in src["ids"]
                or vid in src.get("predicted", {}) or not video.get("title")
                or _yt_kind(video) == "music"
                or _topic_local(src.get("localRules"), video["title"], video.get("author"), src.get("_linear"))):
            continue
        queue[vid] = [video["title"][:160], (video.get("author") or "")[:70]]
        if len(queue) >= 100:
            break
    if not queue:
        return
    path = _os.path.join(_udir(_uid()), "topics.queue." + model["kind"] + ".json")
    try:
        with _tax_queue_lock:
            old = jload(path, {})
            now = int(time.time())
            rows = {k: v for k, v in old.items() if v[0] > now-86400
                    and k not in src["ids"] and k not in src.get("predicted", {})}
            for vid, pair in queue.items():
                rows.setdefault(vid, [now, *pair])
            jsave(path, dict(list(rows.items())[-500:]))
    except OSError:
        log("topics", "Could not write candidate queue")


def _tax_related(body):
    # Work on the account response after the shared HTTP cache.
    if not isinstance(body, dict) or not isinstance(body.get("recommendedVideos"), list) or not _uid():
        return body
    catalog = _tax_catalog()
    if not catalog or not (catalog.get("preview") or catalog.get("excluded")):
        return body
    state = jload(_shorts_file(), {})
    if not state.get("home") or not state.get("learn") or TAX_KEY not in state or FORMAT_KEY not in state:
        return body
    profiles = {}
    for kind in ("short", "long"):
        profiles[kind] = {"_taxonomy": _tax_policy(catalog, kind)}
    kept, queues = [], {"short":[], "long":[]}
    for row in body["recommendedVideos"]:
        if not isinstance(row, dict) or not row.get("videoId"):
            kept.append(row)
            continue
        video = dict(row, id=row["videoId"])
        kind = _yt_kind(video)
        if kind in profiles:
            if _tax_exclude(profiles[kind]["_taxonomy"], video):
                continue
            queues[kind].append((0, video))
        kept.append(row)
    for kind, ranked in queues.items():
        _tax_candidates(profiles[kind], ranked)
    return dict(body, recommendedVideos=kept)


def _tax_policy(catalog, kind):
    excluded = set(catalog.get("excluded", []))
    return dict(kind=kind, source=catalog[kind], excluded=excluded,
                preview=catalog.get("preview") is True,
                music=any(catalog["labels"].get(key) == "Musica e concerti" for key in excluded))


def _tax_match(profile, video):
    model = profile["_taxonomy"]
    src = model["source"]
    vid = video["id"]
    key = src["ids"].get(vid) or src.get("predicted", {}).get(vid)
    confidence = 1.0
    if not key and vid not in src["ids"]:
        key = _topic_local(src.get("localRules"), video.get("title"), video.get("author"), src.get("_linear"))
        confidence = 0.9
    if not key and vid not in src["ids"] and model["seed"]:
        # For unseen candidates, use only correlations measured in the labeled
        # corpus. Never save an estimate as a confirmed classification.
        votes = collections.Counter()
        for w in set(_rec_words(video.get("title") or "")):
            topic = src["clues"].get(w)
            if topic:
                votes[topic] += 1
        channel = src["channels"].get(video.get("authorId"))
        if channel:
            votes[channel] += 1
        if votes:
            top = votes.most_common(2)
            if len(top) == 1 or top[0][1] > top[1][1]:
                key = top[0][0]
                confidence = 0.35 if top[0][1] == 1 else 0.65
    if not key or key in model.get("excluded", ()):
        return 0, []
    parent = model["parents"][key]
    if any(model["manual"].get(k, 0) is None for k in (key, parent)):
        return 0, []
    values = model["values"]
    score = 0.75 * values.get(key, 0) + 0.25 * values.get(parent, 0)
    return confidence * score, [model["labels"][key], model["labels"][parent]]


def _tax_adjust(state, kind, word, op):
    catalog = _tax_catalog()
    if not catalog or op == "add":
        raise ValueError()
    key = next((k for k, label in catalog["labels"].items() if label == word), None)
    if not key or key in catalog.get("excluded", ()):
        raise ValueError()
    manual = state[TAX_KEY][kind].setdefault("manual", {})
    if op == "resume":
        manual.pop(key, None)
    elif op in ("pause", "remove"):
        manual[key] = None
    else:
        manual[key] = max(-10, min(10, (manual.get(key) or 0) + {"more":1, "less":-1}[op]))
    jsave(_shorts_file(), state)
    return 200, _personal_state(state)
