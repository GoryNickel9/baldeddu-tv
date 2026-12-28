"""Private, opt-in Home preparation. Never call home_next or record a synthetic impression."""
_PREP_INTERVAL = 20 * 60
_PREP_PLAY_INTERVAL = 5 * 60
_prepare_activity = {}


def _prepare_lookup(directory, data, pools, now):
    """Read only the current candidates from a complete, atomically replaced index."""
    import sqlite3
    from contextlib import closing
    from pathlib import Path
    uri = (Path(directory) / "categories.db").absolute().as_uri() + "?mode=ro&immutable=1"
    ids = list(dict.fromkeys(v["id"] for pool in pools for v in pool if v))
    labels = data.get("labels")
    if not ids or not isinstance(labels, list):
        return {}
    found = {}
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=0)) as db:
            db.execute("PRAGMA cache_size=-256")
            for start in range(0, len(ids), 400):
                group = ids[start:start+400]
                marks = ",".join("?" for _ in group)
                for vid, leaf in db.execute(
                        f"SELECT id,leaf FROM categories WHERE id IN ({marks}) AND until>?",
                        [*group, now]):
                    if type(leaf) is int and 0 <= leaf < len(labels):
                        found[vid] = labels[leaf]
    except sqlite3.Error:
        return {}
    return found


def _prepare_playing(user, now):
    # Accepted seconds, never a seek position. Keep no video or channel IDs.
    if _udir(user) and os.path.isdir(os.path.join(STATE, ".btv-v7-pilot", user)):
        _prepare_activity[user] = now


def _prepare_due(schedule, user, now):
    if now < schedule.get("retry", 0):
        return
    if now >= schedule.get("next", 0):
        return "background"
    if _prepare_uploads(schedule.get("channels", ()), now).difference(schedule.get("uploads", ())):
        return "upload"
    last = _prepare_activity.get(user, 0)
    if (0 < last <= now and now-last < 90 and last > schedule.get("played", 0)
            and now >= schedule.get("again", 0)):
        return "playing"


def _prepare_uploads(channels, now):
    # The existing feed workers replace the channel lists. Never start a second RSS poll.
    return {v["id"] for cid in channels for v in yt_feed["items"].get(cid, ())
            if now-86400 < (v.get("published") or 0) <= now and v.get("id")
            and type(v.get("len")) is int and v["len"] > 180 and not v.get("live")
            and not v.get("upcoming") and not v.get("isUpcoming") and _yt_kind(v) == "long"}


def _prepare_emit(pilot, lane, ids):
    """The account directory is private. Publish complete, distinct messages only."""
    if not ids or not pilot or pilot[1].get("prefetch") != 1:
        return
    import uuid
    path = os.path.join(pilot[0], "job-" + uuid.uuid4().hex + ".json")
    job = dict(at=time.time(), lane=lane, ids=list(dict.fromkeys(ids))[:120])
    if lane == "first":
        # Snapshot loaded before ranking. Later classification must not inflate readiness.
        job["ready"] = sum(vid in pilot[1]["scores"] for vid in job["ids"])
    jsave(path, job)


def _prepare_permit(now, schedule):
    """Renew the worker's short lease only for the existing opt-in and nonempty history."""
    user = _uid()
    if now < schedule.get("renew", 0):
        return schedule.get("enabled", False)
    state = jload(_shorts_file(), {})
    catalog = _tax_catalog() if (state.get("learn") and state.get("home")
                                 and TAX_KEY in state and FORMAT_KEY in state) else None
    enabled = bool(catalog and catalog.get("preview") is True)
    path = os.path.join(STATE, ".btv-v7-pilot", user, "permit.json")
    jsave(path, dict(owner=user, at=now, enabled=enabled))
    if not enabled:
        schedule.clear()
        _prepare_activity.pop(user, None)
    schedule.update(renew=now+30, enabled=enabled)
    return enabled


def _pilot_result(pilot, result, ranked, used):
    if not pilot:
        return
    # Keep the existing ramp signal (only real Home requests) independent of work.
    _pilot_queue(pilot, ranked, used)
    if not pilot[1].get("prefetch"):
        return
    try:
        for lane, start, end in (("first", 0, 20), ("second", 20, 40), ("tail", 40, 120)):
            ids = [v["id"] for v in result[start:end] if not v.get("live") and not v.get("upcoming")
                   and _yt_kind(v) == "long" and (v.get("len") or 0) > 180]
            _prepare_emit(pilot, lane, ids)
    except OSError:
        pass


def _prepare_candidates(profile, lib, view, pools, limit=80):
    """Round robin avoids spending the entire budget on the subscription pool."""
    from itertools import zip_longest
    _mix_filter(lib, view, pools)
    seen = set(view["skip"])
    result = []
    for row in zip_longest(*pools):
        for v in row:
            if (not v or v["id"] in seen or v.get("authorId") in view["blocked"]
                    or v.get("live") or v.get("upcoming") or v.get("len", 0) <= 180
                    or _yt_kind(v) != "long" or _tax_exclude(profile["_taxonomy"], v)):
                continue
            seen.add(v["id"])
            result.append(v["id"])
            if len(result) >= limit:
                return result
    return result


def _prepare_account(now, schedule, lane="background"):
    # Load already persisted state only. _sh_load can migrate a profile on disk.
    schedule["retry"] = now + 60
    state = jload(_shorts_file(), {})
    if not (state.get("learn") and state.get("home") and TAX_KEY in state and FORMAT_KEY in state):
        return
    profile = _format_for(state, "long", now)
    pilot = _pilot_home(profile, now)
    if not pilot or pilot[1].get("prefetch") != 1:
        return
    lib = _yt_load()
    view = _home_view(lib, state.get("seen", {}))
    channels = view["subs"] - view["blocked"]
    current = _prepare_uploads(channels, now)
    new = current.difference(schedule.get("uploads", ()))
    if new:
        uploads = [item for cid in channels for v in yt_feed["items"].get(cid, ())
                   if v.get("id") in new and (item := _home_item(v, "sub"))]
        uploads.sort(key=lambda v: v["published"], reverse=True)
        ids = _prepare_candidates(profile, lib, view, [uploads], 120)
        _prepare_emit(pilot, "upload", ids)
    schedule.update(channels=channels, uploads=current, retry=0)
    if lane == "upload":
        return
    prefs = jload(os.path.join(_udir(_uid()), "preferences.json"), {})
    hl = prefs.get("lang") or "it"
    if not re.fullmatch("[a-z]{2}", hl):
        hl = "it"
    region = pilot[1].get("region", "IT")
    if not re.fullmatch("[A-Z]{2}", region):
        region = "IT"
    feed = sorted((v for cid in view["subs"] - view["blocked"]
                   for v in yt_feed["items"].get(cid, ())),
                  key=lambda v: v.get("published") or 0, reverse=True)[:240]
    pools = home_candidates(profile, view, feed, region, hl,
                            rel=prefs.get("homeRelated", True),
                            trend=prefs.get("homeTrending", True) and not prefs.get("homeFocused"))
    _prepare_emit(pilot, lane, _prepare_candidates(profile, lib, view, pools))
    if lane == "background":
        schedule["next"] = now + _PREP_INTERVAL
    schedule.update(played=now, again=now + _PREP_PLAY_INTERVAL)


def _prepare_loop():
    schedules = {}
    while True:
        try:
            now = time.time()
            for user in os.listdir(os.path.join(STATE, ".btv-v7-pilot")):
                if not _udir(user):
                    continue
                schedule = schedules.setdefault(user, {})
                _req.user = user
                try:
                    if not _prepare_permit(now, schedule):
                        continue
                    lane = _prepare_due(schedule, user, now)
                    if lane:
                        _prepare_account(now, schedule, lane)
                finally:
                    _req.user = None
        except Exception as exc:
            log("home", "Preparation skipped: " + type(exc).__name__)
        time.sleep(5)
