"""Per-account video and Shorts taxonomy. No model or network call on request paths."""
import functools

TAX_KEY = "taxonomy_v1"


@functools.lru_cache(maxsize=4)
def _tax_read(path, stamp):
    catalog = jload(path, {})
    if not isinstance(catalog, dict) or catalog.get("version") != 1:
        return None
    return catalog


@functools.lru_cache(maxsize=8)
def _tax_has_history(path, stamp):
    library = jload(path, {})
    return isinstance(library, dict) and any(
        isinstance(row, dict) and isinstance(row.get("id"), str)
        and re.fullmatch(r"[\w-]{11}", row["id"]) and _yt_kind(row) != "music"
        for row in library.get("hist") or ()
    )


def _tax_catalog():
    if not _uid():
        return None
    directory = _udir(_uid())
    if not directory:
        return None
    path = _os.path.join(directory, "topics.catalog.json")
    try:
        catalog = _tax_read(path, _os.stat(path).st_mtime_ns)
        if not catalog or catalog.get("owner") != _uid():
            return None
        history = _ytlib_file()
        if _tax_has_history(history, _os.stat(history).st_mtime_ns):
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
    ids = source["ids"]
    manual = lane.get("manual", {})
    counts = collections.Counter()
    scores = collections.Counter()
    events = lane.get("events", {})
    labels = catalog["labels"]
    parents = catalog["parents"]
    if tax.get("seed"):
        for code, n in source["history"].items():
            counts[code] = n
            counts[parents[code]] += n
    for code, n in counts.items():
        scores[code] = min(3.0, math.log1p(n) * 0.45) if n >= 3 else 0
    for vid, (delta, at) in events.items():
        code = ids.get(vid)
        if not code:
            continue
        for key in (code, parents[code]):
            scores[key] += delta * SH_DECAY ** (max(0, now-at)/86400)
            if delta > 0 and not (tax.get("seed") and vid in source["seedIds"]):
                counts[key] += 1
    rows, values, queries = [], {}, {}
    for key, label in labels.items():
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
    result["_taxonomy"] = dict(source=source, labels=labels, parents=parents, values=values,
                               rows=rows, seed=tax.get("seed"), manual=manual)


def _tax_match(profile, video):
    model = profile["_taxonomy"]
    src = model["source"]
    vid = video["id"]
    key = src["ids"].get(vid)
    confidence = 1.0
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
    if not key:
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
    if not key:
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
