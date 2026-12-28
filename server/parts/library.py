# TubeHaus server, part "library": loaded by tubehaus_server.py into its one namespace, in order
# ---------- library: subscriptions / history / resume points / playlists ----------
# Without accounts every device shares this one file (put TubeHaus behind a login). With
# accounts on a household server (HT_ACCOUNTS=1, not public), everyone who signs in has a library
# of their own in STATE/users/<name>/: subscriptions, history, playlists, Shorts and the TVs
# they can cast to. The subscription feed is gathered from YouTube RSS every 15 min.
YTLIB = f"{STATE}/ytlib.json"
yt_lock = threading.Lock()
yt_feed = {"items": {}, "updated": 0, "running": False}   # cid -> [entries]
_req = threading.local()          # .user: the account signed in on the request this thread answers
_ME = object()                    # "whoever this request belongs to"


def guest():
    """this request comes from someone watching without an account on a server that lets them (HT_GUESTS)"""
    return GUESTS and not getattr(_req, "user", None)


def _uid():
    """The account whose library this request uses; None = the one shared library."""
    return getattr(_req, "user", None) if ACCOUNTS and not PUBLIC_MODE else None


def own_lib():
    """this request has a library on the server: an account's, or the shared one on a server without accounts.
    Guests and public visitors keep theirs in the browser (the shared file may be what the first account took over)."""
    return not PUBLIC_MODE and (not ACCOUNTS or bool(_udir(getattr(_req, "user", None))))


def _udir(u):
    """STATE/users/<name>, only for a valid account name and only ever inside STATE/users."""
    if not (u and re.fullmatch(r"[a-z0-9_]{3,24}", u)):
        return None
    base = os.path.abspath(os.path.join(STATE, "users"))
    d = os.path.normpath(os.path.join(base, u))
    return d if d.startswith(base + os.sep) else None


def _ytlib_file(u=_ME):
    d = _udir(_uid() if u is _ME else u)
    return f"{d}/ytlib.json" if d else YTLIB


def _shorts_file(u=_ME):
    d = _udir(_uid() if u is _ME else u)
    return f"{d}/shorts.json" if d else SHORTS


def _lib_owners():
    """Every library on this server: None (the shared one) and each account's."""
    owners = [None]
    if ACCOUNTS and not PUBLIC_MODE:
        try:
            owners += sorted(n for n in os.listdir(f"{STATE}/users") if _udir(n))
        except OSError:
            pass
    return owners


def _yt_load(u=_ME):
    d = jload(_ytlib_file(u), {})
    for k, v in (("subs", {}), ("hist", []), ("pos", {}), ("wl", []), ("likes", []), ("dislikes", []), ("playlists", {}), ("groups", []), ("blocked", {}), ("hidden", [])):
        d.setdefault(k, v)
    return d


def _yt_groups(raw):
    """Subscription groups as the apps keep them (#171): [{name, channels}], names unique, at most 100,
    channels only real channel IDs"""
    out, seen = [], set()
    for g in raw if isinstance(raw, list) else []:
        if not isinstance(g, dict):
            continue
        name = str(g.get("name") or "").strip()[:100]
        if not name or "\0" in name or name in seen:
            continue
        seen.add(name)
        chans = g.get("channels") if isinstance(g.get("channels"), list) else []
        out.append({"name": name, "channels": list(dict.fromkeys(c for c in chans if isinstance(c, str) and re.fullmatch(r"UC[\w-]{22}", c)))[:5000]})
        if len(out) >= 100:
            break
    return out


def _yt_kind(v, known_shorts=()):
    """Provenance and explicit format markers, never duration or the Music genre."""
    url = str(v.get("titleUrl") or v.get("url") or "")
    kind = v.get("kind")
    if (kind == "music" or v.get("music") is True or v.get("isMusic") is True
            or url and re.match(r"https?://music\.youtube\.com(?:[/?#]|$)", url, re.I)):
        return "music"
    if (kind in ("short", "shorts") or v.get("short") is True or v.get("isShort") is True or v.get("isShorts") is True
            or url and re.match(r"(?:https?://(?:[\w-]+\.)?youtube\.com)?/shorts/", url, re.I)
            or v.get("id") in known_shorts or REC_HISTORY_SHORT.search(str(v.get("title") or ""))):
        return "short"
    return "long"


def _yt_known_shorts(seen):
    return set(seen) | {v["id"] for items in list(yt_feed["items"].values()) for v in items
                        if v.get("short") and v.get("id")}


def _yt_mark_history(items, seen):
    """Attach old format hints to a response only, keeping the stored rows and progress intact."""
    known = _yt_known_shorts(seen)
    for item in items:
        kind = _yt_kind(item, known)
        if kind != "long":
            item[kind] = True


def _yt_meta(v):
    v = v or {}
    out = {"id": str(v.get("id", ""))[:11]}
    for k in ("title", "author", "authorId"):
        out[k] = str(v.get(k) or "")[:300]
    for k in ("len", "published", "views"):
        try:
            out[k] = int(v.get(k) or 0)
        except Exception:
            out[k] = 0
    if v.get("live"):
        out["live"] = True
    kind = _yt_kind(v)
    if kind != "long":
        out[kind] = True
    return out if re.fullmatch(r"[\w-]{11}", out["id"]) else None


def _takeout_index(add=(), check=(), remove=None):
    """Extra Takeout IDs stay out of ytlib.json, which is rewritten on each progress save.
    Call with yt_lock held. Only the current library's requested IDs leave the server.
    """
    import sqlite3
    from contextlib import closing
    if not own_lib():
        return set()
    path = _ytlib_file() + ".takeout.sqlite3"
    if not add and not os.path.exists(path):
        return set()
    if remove == "*":
        os.remove(path)
        return set()
    if add:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS watched (id TEXT PRIMARY KEY) WITHOUT ROWID")
        if add:
            db.executemany("INSERT OR IGNORE INTO watched VALUES (?)", ((v,) for v in add))
        if remove:
            db.execute("DELETE FROM watched WHERE id = ?", (remove,))
        if check:
            marks = ",".join("?" for _ in check)
            return {r[0] for r in db.execute(f"SELECT id FROM watched WHERE id IN ({marks})", check)}
    return set()


def _yt_del_hist(d, vid):
    d["historyRemovedAt"] = int(time.time())
    d["hist"] = [x for x in d["hist"] if x["id"] != vid]
    d["pos"].pop(vid, None)
    if VID.fullmatch(vid):
        _takeout_index(remove=vid)


def _yt_merge_meta(old, meta, vid, now):
    h = dict(old or {})
    for k, v in (meta or {}).items():
        if k in ("title", "author", "authorId"):
            if v or not h.get(k):
                h[k] = v
        elif k in ("len", "published", "views"):
            if (v or 0) > 0 or not h.get(k):
                h[k] = v
        elif k == "live":
            if v:
                h["live"] = True
        else:
            h[k] = v
    h["id"] = vid
    h["at"] = now
    return h


def _yt_trim_history(d):
    # Keep only IDs beyond the metadata window. The existing per-account
    # archive also implements individual unmark and explicit history reset.
    if len(d["hist"]) > HIST_MAX:
        _takeout_index(add=[h["id"] for h in d["hist"][HIST_MAX:] if _yt_kind(h) == "long"])
        del d["hist"][HIST_MAX:]


def _ensure_view_history(event, now):
    """Repair a missed progress write from a current playback, without inventing a seek point."""
    if event["kind"] != "long" or event["watched"] < 3 or not event["title"]:
        return
    with yt_lock:
        d = _yt_load()
        # A late pagehide must not undo an explicit deletion, even on another device.
        if event["at"] <= d.get("historyRemovedAt", 0):
            return
        vid = event["id"]
        if any(h["id"] == vid for h in d["hist"]) or _takeout_index(check=[vid]):
            return
        meta = _yt_meta(dict(event, authorId=event["cid"]))
        d["hist"].insert(0, dict(meta, at=int(now)))
        _yt_trim_history(d)
        jsave(_ytlib_file(), d)


def _archive_completed_positions(d, ids):
    """Keep legacy completions even if their last seek point is replaced or cleared."""
    completed = set()
    for vid in ids:
        p = d["pos"].get(vid)
        if (isinstance(p, list) and len(p) >= 2 and all(type(x) in (int, float) for x in p[:2])
                and p[1] > 0 and p[0] >= 0.9 * p[1]):
            completed.add(vid)
    if completed:
        completed.difference_update(h["id"] for h in d["hist"])
        if completed:
            _takeout_index(add=completed)


def _yt_trim_pos(d):
    if len(d["pos"]) > 5000:
        oldest = sorted(d["pos"], key=lambda k: d["pos"][k][2])[:len(d["pos"]) - 5000]
        _archive_completed_positions(d, oldest)
        for k in oldest:
            del d["pos"][k]


def _pl_summary(pl):
    items = pl.get("items", [])
    return {"title": pl.get("title", ""), "count": len(items), "first": items[0]["id"] if items else None,
            "updated": pl.get("updated", 0), "ids": [x["id"] for x in items]}


HIDDEN_MAX = 5000      # videos marked "Not interested" a library keeps; past it the oldest go (#622)
HIDE_ID = re.compile(r"[A-Za-z0-9_-]{11}")      # a YouTube video id, ASCII only


def _hide(have, ids, on=True):
    """The hidden videos, oldest first, with [ids] added at the end (those there already stay where they are) or taken out"""
    have = [x for x in have if isinstance(x, str)] if isinstance(have, list) else []
    if not on:
        drop = set(ids)
        return [x for x in have if x not in drop]
    return list(dict.fromkeys(have + ids))[-HIDDEN_MAX:]


def _hidden_ids(v):
    """The video ids of a hidden list from outside (a backup, a public visitor's browser), anything else left out"""
    return [x for x in v if isinstance(x, str) and HIDE_ID.fullmatch(x)] if isinstance(v, list) else []


def ytlib_get():
    with yt_lock:
        d = _yt_load()
    out = {"subs": d["subs"], "wl": d["wl"], "likes": d["likes"], "dislikes": d["dislikes"],
           "playlists": {k: _pl_summary(v) for k, v in d["playlists"].items()}, "groups": d["groups"],
           "blocked": d["blocked"], "hidden": d["hidden"]}
    if own_lib():          # the recommendation switches of this library (shorts_rec)
        with sh_lock:
            s = _sh_load()
        out["rec"] = {"learn": bool(s["learn"]), "home": bool(s["home"])}
        if FORMAT_KEY in s:
            out["rec"]["separateProfiles"] = True
    return out


def ytlib_post(path, b):
    now = int(time.time())
    with yt_lock:
        d = _yt_load()
        res = {"ok": True}
        if path.endswith("/yt/pos"):
            vid = str(b.get("id", ""))
            if not re.fullmatch(r"[\w-]{11}", vid):
                return 400, {"error": "bad id"}
            t, ln = int(b.get("t") or 0), int(b.get("len") or 0)
            if not b.get("meta") and (ln <= 0 or t < 0.9 * ln):
                _archive_completed_positions(d, [vid])
            d["pos"][vid] = [t, ln, now]
            _yt_trim_pos(d)
            raw_meta = b.get("meta")
            meta = _yt_meta(dict(raw_meta, id=vid)) if isinstance(raw_meta, dict) and raw_meta else None
            old = next((h for h in d["hist"] if h["id"] == vid), None)
            if meta or old:
                h = _yt_merge_meta(old, meta, vid, now)
                d["hist"] = [h] + [x for x in d["hist"] if x["id"] != vid]
                _yt_trim_history(d)
            elif ln > 0 and t >= 0.9 * ln:
                # Older clients can send a completed position without metadata.
                _takeout_index(add=[vid])
        elif path.endswith("/yt/sub"):
            cid = str(b.get("id", ""))
            if not re.fullmatch(r"UC[\w-]{22}", cid):
                return 400, {"error": "bad channel"}
            if b.get("on"):
                d["subs"][cid] = {"name": str(b.get("name") or cid)[:200], "thumb": str(b.get("thumb") or "")[:500], "at": now}
                gen = live_gens([cid])[cid]
                threading.Thread(target=lambda: (yt_feed_one(cid), yt_feed_live(cid, gen)), daemon=True).start()
            else:
                d["subs"].pop(cid, None)
                # the feed is shared: what is known of the channel goes only with its last subscriber
                mine = _ytlib_file()
                if not any(cid in _yt_load(u)["subs"] for u in _lib_owners() if _ytlib_file(u) != mine):
                    yt_feed["items"].pop(cid, None)
                    live_forget(cid)
        elif path.endswith("/yt/groups"):         # the whole set of subscription groups, as the page has it now
            d["groups"] = _yt_groups(b.get("groups"))
            res["groups"] = d["groups"]
        elif path.endswith("/yt/subs/import"):
            added = 0
            for x in (b.get("list") or [])[:2000]:
                cid = str(x.get("id", ""))
                if re.fullmatch(r"UC[\w-]{22}", cid) and cid not in d["subs"]:
                    d["subs"][cid] = {"name": str(x.get("name") or cid)[:200], "thumb": str(x.get("thumb") or "")[:500], "at": now}
                    added += 1
            res["added"] = added
            if added:
                threading.Thread(target=yt_feed_refresh, daemon=True).start()
        elif path.endswith("/yt/list"):
            lst, on, meta = str(b.get("list", "")), bool(b.get("on")), _yt_meta(b.get("video"))
            if not meta:
                return 400, {"error": "bad video"}
            if lst in ("wl", "likes"):
                d[lst] = [x for x in d[lst] if x["id"] != meta["id"]]
                if on:
                    d[lst].insert(0, meta)
                d[lst] = d[lst][:5000]
            elif lst == "dislikes":
                d["dislikes"] = [x for x in d["dislikes"] if x != meta["id"]] + ([meta["id"]] if on else [])
            elif lst in d["playlists"]:
                pl = d["playlists"][lst]
                pl["items"] = [x for x in pl["items"] if x["id"] != meta["id"]]
                if on:
                    pl["items"].append(meta)
                pl["updated"] = now
                res["playlist"] = _pl_summary(pl)
            else:
                return 404, {"error": "Playlist not found"}
        elif path.endswith("/yt/pl/new"):
            title = str(b.get("title") or "").strip()[:150]
            if not title:
                return 400, {"error": "Please enter a name"}
            # the apps make the ID themselves (so a playlist made offline keeps it); the web lets the server choose
            pid = str(b.get("id") or "")
            if not re.fullmatch(r"HP[0-9a-f]{16}", pid) or pid in d["playlists"]:
                pid = "HP" + secrets.token_hex(8)
            meta = _yt_meta(b.get("video")) if b.get("video") else None
            d["playlists"][pid] = {"title": title, "items": [meta] if meta else [], "updated": now}
            res.update(id=pid, playlist=_pl_summary(d["playlists"][pid]))
        elif path.endswith("/yt/pl/del"):
            d["playlists"].pop(str(b.get("id")), None)
        elif path.endswith("/yt/pl/move"):          # the apps reorder a playlist one video at a time
            # Watch later is put in order the same way
            pl = {"items": d["wl"]} if b.get("id") == "wl" else d["playlists"].get(str(b.get("id")))
            if not pl:
                return 404, {"error": "Playlist not found"}
            try:
                i, j = int(b.get("from")), int(b.get("to"))
            except (TypeError, ValueError):
                return 400, {"error": "bad position"}
            if not (0 <= i < len(pl["items"]) and 0 <= j < len(pl["items"])):
                return 400, {"error": "bad position"}
            pl["items"].insert(j, pl["items"].pop(i))
            if b.get("id") != "wl":
                pl["updated"] = now
                res["playlist"] = _pl_summary(pl)
        elif path.endswith("/yt/pl/rename"):
            pl = d["playlists"].get(str(b.get("id")))
            if not pl:
                return 404, {"error": "Playlist not found"}
            pl["title"] = str(b.get("title") or pl["title"]).strip()[:150]
            pl["updated"] = now
            res["playlist"] = _pl_summary(pl)
        elif path.endswith("/yt/hist/del"):
            if b.get("all"):
                d["historyRemovedAt"] = now
                d["hist"], d["pos"] = [], {}
                _takeout_index(remove="*")
            else:
                _yt_del_hist(d, str(b.get("id", "")))
        elif path.endswith("/yt/block"):            # channels hidden on every device (#253): id -> name
            cid = str(b.get("id") or "")
            if not re.fullmatch(r"UC[\w-]{22}", cid):
                return 400, {"error": "bad channel"}
            if b.get("on", True):
                if cid not in d["blocked"] and len(d["blocked"]) >= 5000:
                    return 400, {"error": "too many"}
                d["blocked"][cid] = str(b.get("name") or cid)[:200]
            else:
                d["blocked"].pop(cid, None)
            res["blocked"] = d["blocked"]
        elif path.endswith("/yt/hide"):             # videos marked "Not interested", hidden on every device (#622)
            if "ids" in b:
                ids = b["ids"] if isinstance(b["ids"], list) else []
                ids = [x for x in ids[:HIDDEN_MAX] if isinstance(x, str) and HIDE_ID.fullmatch(x)]
            else:
                ids = [str(b.get("id") or "")]
                if not HIDE_ID.fullmatch(ids[0]):
                    return 400, {"error": "bad video"}
            d["hidden"] = _hide(d["hidden"], ids, b.get("on", True))
            res["hidden"] = len(d["hidden"])      # only the count: the list can be 5,000 long
        elif path.endswith("/yt/pos/del"):          # resume points only (Home's "Resume playback"): the history stays
            if b.get("all"):
                _archive_completed_positions(d, d["pos"])
                d["pos"] = {}
            else:
                ids = b.get("ids")
                if not isinstance(ids, list):
                    return 400, {"error": "bad ids"}
                _archive_completed_positions(d, map(str, ids))
                for vid in ids:
                    d["pos"].pop(str(vid), None)
        elif path.endswith("/yt/watched"):
            vid = str(b.get("id") or "")
            if not re.fullmatch(r"[\w-]{11}", vid):
                return 400, {"error": "bad id"}
            on = b.get("watched")
            if not isinstance(on, bool):
                return 400, {"error": "bad watched"}
            if on:
                raw_meta = b.get("meta")
                meta = _yt_meta({**raw_meta, "id": vid}) if isinstance(raw_meta, dict) else None
                old_hist = next((h for h in d["hist"] if h["id"] == vid), None)
                old_pos = d["pos"].get(vid)
                old_pos_len = int(old_pos[1] or 0) if isinstance(old_pos, list) and len(old_pos) >= 2 else 0
                ln = (meta["len"] if meta and meta["len"] > 0
                      else int(old_hist.get("len") or 0) if old_hist and int(old_hist.get("len") or 0) > 0
                      else old_pos_len if old_pos_len > 1
                      else 0)
                pos_len = ln if ln > 0 else 1
                d["pos"][vid] = [pos_len, pos_len, now]
                _yt_trim_pos(d)
                base_meta = meta or {"id": vid, "title": "", "author": "", "authorId": "", "len": ln, "published": 0, "views": 0}
                h = _yt_merge_meta(old_hist, base_meta, vid, now)
                if ln > 0 and not h.get("len"):
                    h["len"] = ln
                d["hist"] = [h] + [x for x in d["hist"] if x["id"] != vid]
                _yt_trim_history(d)
                res.update(watched=True, pos=[pos_len, pos_len])
            else:
                _yt_del_hist(d, vid)
                res.update(watched=False, pos=None)
        else:
            return 404, {"error": "not found"}
        jsave(_ytlib_file(), d)
    return 200, res


def ytlib_query(path, qs):
    with yt_lock:
        d = _yt_load()
    if path.endswith("/yt/pos"):
        ids = [i for i in qs.get("ids", "").split(",") if re.fullmatch(r"[\w-]{11}", i)][:200]
        result = {i: d["pos"][i][:2] for i in ids if i in d["pos"]}
        if qs.get("history") == "1" and own_lib():
            with yt_lock:
                seen = _takeout_index(check=ids)
            seen.update(h["id"] for h in d["hist"])
            result["history"] = [i for i in ids if i in seen]
        return result
    if path.endswith("/yt/hist"):
        n, o, q = min(int(qs.get("n") or 40), 200), int(qs.get("o") or 0), (qs.get("q") or "").strip().lower()
        h = [x for x in d["hist"] if not q or q in (x.get("title", "") + " " + x.get("author", "")).lower()]
        items = h[o:o + n]
        if items and own_lib():
            with sh_lock:
                seen = _sh_load()["seen"]
            _yt_mark_history(items, seen)
        return {"items": items, "total": len(h)}
    if path.endswith("/yt/pl"):
        pid = qs.get("id", "")
        pl = {"title": "", "items": d[pid]} if pid in ("wl", "likes") else d["playlists"].get(pid)
        if not pl:
            if "revision" in qs and re.fullmatch(r"HP[0-9a-f]{16}", pid):
                return {"deleted": True, "items": [], "title": ""}
            return {"error": "Playlist not found"}
        if "revision" not in qs:
            return pl
        # Two edits can share a timestamp. Compare the ordered IDs and title,
        # keeping the normal response unchanged for older clients.
        membership = [pl.get("title", ""), [v["id"] for v in pl["items"]]]
        revision = hashlib.sha256(json.dumps(membership).encode()).hexdigest()
        if revision == qs["revision"]:
            return {"revision": revision, "unchanged": True}
        return dict(pl, revision=revision)
    if path.endswith("/yt/feed"):
        subs = d["subs"]
        if "g" in qs:
            # Narrow the account's own subscriptions before adding live streams
            # or limiting the result. A renamed or deleted group must stay empty.
            if qs["g"] == "\0":
                grouped = {cid for group in d["groups"] for cid in group["channels"]}
                subs = set(subs).difference(grouped)
            else:
                channels = next((g["channels"] for g in d["groups"] if g["name"] == qs["g"]), ())
                subs = set(subs).intersection(channels)
        if time.time() - yt_feed["updated"] > 900 and not yt_feed["running"]:
            threading.Thread(target=yt_feed_refresh, daemon=True).start()
        items = [e for cid, es in list(yt_feed["items"].items()) if cid in subs for e in es]
        items.sort(key=lambda e: e["published"], reverse=True)
        return {"items": with_live(items, subs)[:400], "updated": yt_feed["updated"],
                "updating": yt_feed["running"] or bool(subs and not yt_feed["items"])}
    return {"error": "not found"}
