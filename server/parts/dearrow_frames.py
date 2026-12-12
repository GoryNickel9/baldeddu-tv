"""Extract a single high-resolution thumbnail from one indexed YouTube video segment."""
import sqlite3
from contextlib import closing

DA_MAX_SEGMENT = 8 << 20
DA_MAX_HEADER = 256 << 10
DA_MAX_JPEG = 512 << 10
DA_CACHE_ENTRIES = 1024
DA_CACHE_TTL = 7 * 86400
DA_PREVIEW_TIMEOUT = 2
_da_slots = threading.BoundedSemaphore(2)
_da_lock = threading.Lock()
_da_pending = {}
_da_misses = collections.OrderedDict()


def _da_cache(key, jpeg=None):
    """Bounded, shared across restarts. Store no stream URLs, cookies or account information."""
    try:
        with closing(sqlite3.connect(os.path.join(STATE, "dearrow-frames.sqlite3"), timeout=1)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS frames (key TEXT PRIMARY KEY, created INTEGER, jpeg BLOB)")
            now = int(time.time())
            if jpeg is None:
                row = db.execute("SELECT jpeg FROM frames WHERE key=? AND created>? AND length(jpeg)<=?",
                                 (key, now - DA_CACHE_TTL, DA_MAX_JPEG)).fetchone()
                return row[0] if row and _da_jpeg(row[0]) else None
            db.execute("INSERT OR REPLACE INTO frames VALUES (?, ?, ?)", (key, now, jpeg))
            db.execute("DELETE FROM frames WHERE created<=? OR rowid IN "
                       "(SELECT rowid FROM frames ORDER BY rowid DESC LIMIT -1 OFFSET ?)",
                       (now - DA_CACHE_TTL, DA_CACHE_ENTRIES))
    except sqlite3.Error:
        # A read-only or busy cache must not take down playback or a freshly decoded image.
        log("dearrow", "frame cache unavailable", every=60)


def _da_jpeg(data):
    return (isinstance(data, bytes) and 4 < len(data) <= DA_MAX_JPEG
            and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"))


def _da_range(url, start, size):
    end = start + size - 1
    with gv_open(url, "bytes=%d-%d" % (start, end), 6) as r:
        if r.status != 206 or not r.headers.get("Content-Range", "").startswith("bytes %d-%d/" % (start, end)):
            raise ValueError("unexpected video range")
        data = r.read(size)
        if len(data) != size:
            raise ValueError("incomplete video range")
        return data


def _da_extract(vid, seconds):
    if bot_walled():
        return None
    data = it_call("player", {"videoId": vid, "contentCheckOk": True, "racyCheckOk": True},
                   *ENG_PLAYERS[0], timeout=6)
    if (_dig(data, "videoDetails", "videoId") != vid or _dig(data, "playabilityStatus", "status") != "OK"
            or _dig(data, "videoDetails", "isLive")):
        return None
    # Do not request higher resolutions or create a 720p image by scaling up a small video.
    formats = _dig(data, "streamingData", "adaptiveFormats") or []
    candidates = [f for f in formats if f.get("height") == 720 and f.get("width") == 1280
                  and (f.get("mimeType") or "").startswith('video/mp4; codecs="avc1')
                  and f.get("initRange") and f.get("indexRange")
                  and re.fullmatch(r"https://[a-zA-Z0-9.-]+\.googlevideo\.com/videoplayback\?[^\s]+", f.get("url") or "")]
    if not candidates or (MAX_HEIGHT and MAX_HEIGHT < 720):
        return None
    f = min(candidates, key=lambda x: x.get("bitrate", 0))
    init_end = int(f["initRange"]["end"]) + 1
    start, end = int(f["indexRange"]["start"]), int(f["indexRange"]["end"])
    if not (0 < init_end <= start < end < DA_MAX_HEADER) or int(f["initRange"]["start"]) != 0:
        return None
    head = _da_range(f["url"], 0, end + 1)
    refs, offset = _sidx(head[start:])
    offset += start
    if offset <= end:
        return None
    # The first decoded timestamp is relative to the selected fragment. Never download the full video.
    for size, duration in refs:
        if size <= 0 or duration <= 0:
            return None
        if seconds < duration:
            break
        seconds -= duration
        offset += size
    else:
        return None
    if size > DA_MAX_SEGMENT or duration > 15:
        return None
    fragment = _da_range(f["url"], offset, size)
    # Restrict ffmpeg to an in-memory MP4. No URL, filename or shell input comes from the request.
    proc = subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error", "-threads", "2", "-filter_threads", "1",
        "-protocol_whitelist", "pipe", "-f", "mov", "-i", "pipe:0",
        "-ss", "%.6f" % seconds, "-map", "0:v:0", "-frames:v", "1", "-threads", "1",
        "-q:v", "3", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1",
    ], input=head[:init_end] + fragment, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15)
    return proc.stdout if not proc.returncode and _da_jpeg(proc.stdout) else None


def _da_frame_key(qs):
    vid, t = qs.get("v", ""), qs.get("t", "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid) or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,3})?", t):
        return None
    return hashlib.sha256(("%s:%.3f" % (vid, float(t))).encode()).hexdigest()


def dearrow_preview(qs):
    """Private, cheap lookup. Only /daframe can occupy a decoder slot."""
    key = _da_frame_key(qs)
    if not key:
        return 400, "text/plain", b"bad request"
    cached = _da_cache(key)
    if cached:
        return 200, "image/jpeg", cached
    if qs.get("remote") != "1":
        return 404, "text/plain", b"not cached"
    return dearrow_thumb(qs, timeout=DA_PREVIEW_TIMEOUT)


def dearrow_frame(qs):
    key = _da_frame_key(qs)
    if not key:
        return 400, b"bad request"
    cached = _da_cache(key)
    if cached:
        return 200, cached
    with _da_lock:
        if _da_misses.get(key, 0) > time.monotonic():
            return 404, b"no frame"
        pending = _da_pending.get(key)
        if pending is None:
            if not _da_slots.acquire(blocking=False):
                return 503, b"busy"
            _da_pending[key] = threading.Event()
    if pending is not None:
        pending.wait(24)
        cached = _da_cache(key)
        return (200, cached) if cached else (503, b"unavailable")
    try:
        try:
            jpeg = _da_extract(qs["v"], float(qs["t"]))
        except (EngError, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
                ArithmeticError, subprocess.SubprocessError, http.client.HTTPException) as ex:
            log("dearrow", "frame unavailable (%s)" % type(ex).__name__, every=60)
            jpeg = None
        if jpeg:
            _da_cache(key, jpeg)
            return 200, jpeg
        with _da_lock:
            _da_misses[key] = time.monotonic() + 120
            if len(_da_misses) > DA_CACHE_ENTRIES:
                _da_misses.popitem(last=False)
        return 404, b"no frame"
    finally:
        with _da_lock:
            _da_pending.pop(key).set()
            _da_slots.release()
