"""Private, opt-in subscription downloads. The manual server library is never pruned here."""
import shutil as _smart_disk
import tempfile as _smart_temp

_SMART_WINDOW = 48 * 3600
_SMART_INTERVAL = 240
_SMART_RETRY = 15 * 60
_SMART_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_smart_lock = threading.RLock()


def _smart_dir():
    user = _udir(_uid())
    return os.path.join(user, "smart") if user else None


def _smart_allowed():
    return bool(_smart_dir() and env("HT_SMART_DOWNLOADS") == "1" and SAVED_MAX_GB > 0)


def _smart_config():
    d = _smart_dir()
    cfg = jload(os.path.join(d, "options.json"), {}) if d else {}
    return dict(enabled=cfg.get("enabled") is True, height=cfg.get("height", 1080),
                removeWatched=cfg.get("removeWatched") is True, favorites=cfg.get("favorites", []))


def smart_preferences(body):
    if not _smart_allowed() or not isinstance(body, dict) or body.get("account") != _uid():
        return 403, {"error": "Smart downloads are not available"}
    favorites = body.get("favorites")
    if (type(body.get("enabled")) is not bool or type(body.get("removeWatched")) is not bool
            or type(body.get("height")) is not int or body["height"] not in (360, 480, 720, 1080)
            or not isinstance(favorites, list) or len(favorites) > 100
            or any(not isinstance(c, str) or not re.fullmatch(r"UC[\w-]{22}", c) for c in favorites)):
        return 400, {"error": "Invalid download options"}
    with _smart_lock:
        folder = _smart_dir()
        os.makedirs(folder, exist_ok=True)
        jsave(os.path.join(folder, "options.json"), {k: body[k] for k in _smart_config()})
    return 200, _smart_config()


def _smart_index():
    d = _smart_dir()
    return jload(os.path.join(d, "index.json"), {}) if d else {}


def _smart_path(vid):
    folder = _smart_dir()
    if not folder or not _SMART_ID.fullmatch(vid):
        return None
    return os.path.join(folder, vid + ".mp4")


def _smart_file(vid):
    path = _smart_path(vid)
    if path and os.path.isfile(path) and vid in _smart_index():
        return path, "video/mp4"


def _smart_remove(vid):
    path = _smart_path(vid)
    with _smart_lock:
        index = _smart_index()
        if not path or vid not in index:
            return 404, {"error": "Not found"}
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        del index[vid]
        jsave(os.path.join(_smart_dir(), "index.json"), index)
    return 200, {"ok": True}


def _smart_seen(lib, ids):
    seen = {v["id"] for v in lib["hist"] if isinstance(v, dict) and v.get("id")}
    check = []
    for vid in ids:
        pos = lib["pos"].get(vid)
        if (isinstance(pos, list) and len(pos) >= 2 and all(type(n) in (float, int) for n in pos[:2])
                and pos[1] > 0):
            if pos[0] >= pos[1] * 0.9:
                seen.add(vid)
            else:
                seen.discard(vid)
        else:
            check.append(vid)
    with yt_lock:
        for i in range(0, len(check), 400):
            seen.update(_takeout_index(check=check[i:i+400]))
    return seen


def _smart_candidates(lib, cfg, now, skip):
    rows = {}
    for cid in set(lib["subs"]) - set(lib["blocked"]):
        for v in yt_feed["items"].get(cid) or []:
            vid = v.get("id", "")
            if (not _SMART_ID.fullmatch(vid) or vid in skip or _yt_kind(v) != "long"
                    or v.get("live") or v.get("upcoming") or v.get("isLive") or v.get("isUpcoming")
                    or not 0 <= now - int(v.get("published") or 0) < _SMART_WINDOW
                    or int(v.get("len") or 0) > 5400):
                continue
            rows[vid] = dict(v, authorId=cid)
    if not rows:
        return []
    skip = _smart_seen(lib, rows) | set(lib["dislikes"])
    with sh_lock:
        profile = _sh_load()
    lane = _format_for(profile, "long", now) if profile["learn"] and profile["home"] else None
    ranked = []
    for vid, v in rows.items():
        if vid in skip:
            continue
        cid = v["authorId"]
        score = 1 - (now - int(v["published"])) / _SMART_WINDOW
        if lane:
            score += max(-2, min(2, lane["ch"].get(cid, 0)))
            if _personal_text(v.get("title") or "") == "it":
                score += 0.5
            score, _ = _personal_score(lane, v, score, now)
            if score is None:
                continue
        ranked.append(((cid in cfg["favorites"], score, vid), v))
    return [v for _, v in sorted(ranked, reverse=True)]


def _smart_pick(info, height):
    if (info.get("liveNow") or info.get("isUpcoming") or info.get("isLive") or info.get("live")
            or info.get("upcoming") or _yt_kind(info) != "long"
            or not 0 < int(info.get("lengthSeconds") or 0) <= 5400):
        return None
    videos, audios = [], []
    for f in info.get("adaptiveFormats") or []:
        mime = str(f.get("type", ""))
        if not f.get("url") or not str(f.get("itag", "")).isdigit():
            continue
        if mime.startswith("video/mp4") and "avc1" in mime:
            match = re.match(r"(\d+)p", f.get("resolution") or f.get("qualityLabel") or "")
            if match and 0 < int(match[1]) <= height:
                videos.append((int(match[1]), f))
        if mime.startswith("audio/mp4") and "mp4a" in mime:
            track = _atrack(f)
            if track.get("kind") != "descriptive":
                audios.append((track.get("lang") == "it", bool(track.get("orig")), f))
    if not videos or not audios:
        return None
    h, video = max(videos, key=lambda x: (x[0], int(x[1].get("bitrate") or 0)))
    audio = max(audios, key=lambda x: (x[0], x[1], int(x[2].get("bitrate") or 0)))[2]
    return h, video, audio


def _smart_usage():
    total = 0
    for user in _lib_owners():
        if user:
            folder = os.path.join(_udir(user), "smart")
            if os.path.isdir(folder):
                with os.scandir(folder) as files:
                    total += sum(f.stat().st_size for f in files if f.name.endswith(".mp4") and f.is_file())
    return total


def _smart_room(size, temporary):
    free = _smart_disk.disk_usage(STATE).free
    cap = min(env_int("HT_SMART_GB", 10) * 10**9, SAVED_MAX_GB * 10**9 - saved_size())
    return (0 < size <= cap - _smart_usage() and
            free - temporary >= env_int("HT_SMART_FREE_GB", 20) * 10**9)


def _smart_idle():
    with ytdl_lock:
        return not any(j["status"] in ("download", "merge") for j in ytdl_jobs.values())


def _smart_fetch(item, cfg):
    vid = item["id"]
    info = _video_json(vid)
    picked = _smart_pick(info, min(cfg["height"], MAX_HEIGHT or 1080))
    if not picked:
        return False
    height, video, audio = picked
    sizes = [eng_format_size(vid, str(f["itag"]), f["url"]) for f in (video, audio)]
    if not all(s and s > 0 for s in sizes):
        return False
    # Reserve both elementary streams and an output file with muxing overhead.
    limit = sum(sizes) * 105 // 100 + 1024**2
    if not _smart_room(limit, limit + sum(sizes)):
        raise InterruptedError("Waiting for storage")
    folder = _smart_dir()

    def active():
        return (_smart_allowed() and _smart_config() == cfg and _smart_idle()
                and _smart_disk.disk_usage(STATE).free >= env_int("HT_SMART_FREE_GB", 20) * 10**9 + limit)

    with _smart_temp.TemporaryDirectory(dir=folder, prefix="partial-") as work:
        paths = [os.path.join(work, name) for name in ("video", "audio")]
        for f, path, size in zip((video, audio), paths, sizes):
            if not active():
                raise InterruptedError("Automatic download paused")
            _ytdl_part(vid, str(f["itag"]), path, {}, f["url"], expected=size, allowed=active)
        if not active():
            raise InterruptedError("Automatic download paused")
        out = os.path.join(work, "result.mp4")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", paths[0], "-i", paths[1],
                        "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-movflags", "+faststart", out],
                       timeout=3600, capture_output=True, check=True)
        size = os.path.getsize(out)
        with _smart_lock:
            if not _smart_allowed() or cfg != _smart_config() or not _smart_room(size, 0):
                return False
            lib = _yt_load()
            if (vid in _saved_index() or vid in _smart_seen(lib, [vid]) or item["authorId"] not in lib["subs"]
                    or item["authorId"] in lib["blocked"] or vid in lib["dislikes"]):
                return False
            index = _smart_index()
            index[vid] = dict(id=vid, title=item.get("title", ""), author=item.get("author", ""),
                              authorId=item["authorId"], height=height, len=int(info["lengthSeconds"]),
                              file=vid + ".mp4", size=size, at=int(time.time()), smart=True)
            os.replace(out, _smart_path(vid))
            try:
                jsave(os.path.join(folder, "index.json"), index)
            except Exception:
                os.remove(_smart_path(vid))
                raise
    return True


def _smart_clear_partials(folder):
    # Only the single worker can create these temporary files. After an abrupt
    # restart, reclaim known parts without ever traversing links or other folders.
    with os.scandir(folder) as files:
        for entry in files:
            if not (re.fullmatch(r"partial-[a-z0-9_]{8}", entry.name) and entry.is_dir(follow_symlinks=False)):
                continue
            for name in ("video", "audio", "result.mp4"):
                path = os.path.join(entry.path, name)
                if os.path.isfile(path) and not os.path.islink(path):
                    os.remove(path)
            if not os.listdir(entry.path):
                os.rmdir(entry.path)


def _smart_account(now, download):
    folder = _smart_dir()
    if not folder or not os.path.isdir(folder):
        return False
    _smart_clear_partials(folder)
    cfg, index = _smart_config(), _smart_index()
    if not index and not (download and cfg["enabled"] and _smart_allowed()):
        return False
    lib = _yt_load()
    seen = _smart_seen(lib, index) if cfg["enabled"] and cfg["removeWatched"] and index else set()
    manual = _saved_index()
    for vid, row in index.items():
        if vid in seen or now - row["at"] >= _SMART_WINDOW or vid in manual:
            _smart_remove(vid)
    if not (download and cfg["enabled"] and _smart_allowed() and _smart_idle() and _smart_room(1, 1)):
        return False
    attempts = os.path.join(folder, "attempts.json")
    tried = {k: v for k, v in jload(attempts, {}).items() if v > now - _SMART_WINDOW}
    candidates = _smart_candidates(lib, cfg, now, set(index) | set(manual) | set(tried))
    if not candidates:
        return False
    item = candidates[0]
    tried[item["id"]] = now
    jsave(attempts, tried)
    try:
        _smart_fetch(item, cfg)
    except (OSError, subprocess.SubprocessError) as exc:
        # Retry after transient network failures, disk pressure or a manual save.
        tried[item["id"]] = now - _SMART_WINDOW + _SMART_RETRY
        jsave(attempts, tried)
        log("smart", type(exc).__name__, every=_SMART_INTERVAL)
    return True


def _smart_pass(cursor):
    # Rotate first pick. Still expire files for every account on each pass.
    accounts = jload(USERS, {})
    users = sorted(accounts) if isinstance(accounts, dict) else []
    if not users:
        return 0
    cursor %= len(users)
    busy = False
    previous = getattr(_req, "user", None)
    for i, user in enumerate(users[cursor:] + users[:cursor]):
        _req.user = user
        try:
            if _smart_account(time.time(), not busy):
                busy = True
                cursor += i + 1
        except Exception as exc:
            log("smart", type(exc).__name__, every=_SMART_INTERVAL)
        finally:
            _req.user = previous
    return cursor


def smart_loop():
    cursor = 0
    while True:
        time.sleep(_SMART_INTERVAL)
        if ACCOUNTS and not PUBLIC_MODE:
            cursor = _smart_pass(cursor)
