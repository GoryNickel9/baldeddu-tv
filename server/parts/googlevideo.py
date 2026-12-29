# TubeHaus server, part "googlevideo": loaded by tubehaus_server.py into its one namespace, in order
def gv_url(path):
    """/companion/videoplayback?<query>&host=<YouTube's host> (the stream addresses the web player and the apps use) ->
    YouTube's address of that stream, or None when it isn't one"""
    u = urllib.parse.urlsplit(path)
    q = urllib.parse.parse_qsl(u.query, keep_blank_values=True)
    host = next((v for k, v in q if k == "host"), "")
    if not re.fullmatch(r"[\w-]+(\.[\w-]+)*\.googlevideo\.com", host or ""):
        return None
    rest = urllib.parse.urlencode([(k, v) for k, v in q if k != "host"])
    return "https://%s/videoplayback?%s" % (host, rest)


# Keep large, closed player ranges below the upstream throttling threshold.
# Only one request is open at a time. SABR and URL-encoded ranges stay untouched.
GV_PIECE = 10 << 20


def gv_piece(rng):
    match = re.fullmatch(r"bytes=(\d{1,20})-(\d{1,20})", (rng or "").strip())
    if not match:
        return rng, None
    start, last = map(int, match.groups())
    if last - start < GV_PIECE:
        return rng, None
    return "bytes=%d-%d" % (start, start + GV_PIECE - 1), (start, last)


def gv_piece_headers(headers, start, last, total=None):
    """Validate a partial reply before promising bytes from multiple requests."""
    m = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", (headers.get("Content-Range") or "").strip())
    if not m:
        raise ValueError("Missing range")
    a, e, size = map(int, m.groups())
    last = min(last, size - 1)
    if a != start or last < a or e != min(last, a + GV_PIECE - 1) or (total is not None and size != total):
        raise ValueError("Inconsistent range")
    length = headers.get("Content-Length")
    if length is not None and str(length) != str(e - a + 1):
        raise ValueError("Inconsistent length")
    out = {k: headers[k] for k in ("Content-Type", "Accept-Ranges", "Content-Disposition") if headers.get(k)}
    out["Content-Range"] = "bytes %d-%d/%d" % (a, last, size)
    out["Content-Length"] = str(last - a + 1)
    return out, size


def gv_agent(url):
    """the User-Agent of the client a stream address was made for (its c=): YouTube may refuse another one"""
    c = _qarg(url, "c") or ""
    for client, _cid, ua in ENG_PLAYERS + [ENG_VR]:
        if client["clientName"] == c:
            return ua
    return VIS_UA


def gv_open(url, rng=None, timeout=60):
    """one stream (a googlevideo.com address or our /companion/ path for it) through YT_PROXY, the address it was given to"""
    if url.startswith("/companion/sabr?"):
        m = re.search(r"&range=(\d+-\d*)$", url)
        if m:
            url, rng = url[:m.start()], "bytes=" + m.group(1)
        return sabr_get("/track?" + url.split("?", 1)[1], rng, timeout)
    if url.startswith("/"):
        url = gv_url(url) or ""
    if not url.startswith("https://"):
        raise ValueError("not a stream address")
    h = {"User-Agent": gv_agent(url), "Origin": "https://www.youtube.com", "Referer": "https://www.youtube.com/"}
    if rng:
        h["Range"] = rng
    return gv_fetch(url, h, timeout)


_gv_idle = {}                 # host -> [(when, connection)]: kept-open tunnels to googlevideo.com servers
# a stream YouTube sends slower than this (bytes a second, over GV_SLOW_S seconds of waiting for it) while more than
# GV_SLOW_LEFT bytes are still to come goes on over a new connection (#286)
GV_SLOW_S, GV_SLOW_BPS, GV_SLOW_LEFT = 3.0, 256e3, 1 << 20
# and "slower than" is relative to the stream too: a stream has to arrive at GV_SLOW_X times its own average bitrate
# (clen and dur in its address) for the player's buffer to fill, so a connection fast enough for a small stream but
# not for an HD one (5 Mbit/s and more at 1080p60) goes on over a new one as well. Never more than GV_SLOW_MAX
# (24 Mbit/s), so that a 4K stream doesn't drop connections a link can't do better than
GV_SLOW_X, GV_SLOW_MAX = 3.0, 3e6


def gv_slow_bps(url):
    """the slowest (bytes a second) a stream may arrive before it goes on over a new connection"""
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    try:
        clen, dur = int(q["clen"][0]), float(q["dur"][0])
        bps = GV_SLOW_X * clen / dur
    except (KeyError, ValueError, OverflowError, ZeroDivisionError):
        return GV_SLOW_BPS
    if clen <= 0 or not 0 < bps < float("inf"):        # not usable, or two negatives cancelling
        return GV_SLOW_BPS
    return min(GV_SLOW_MAX, max(GV_SLOW_BPS, bps))


_gv_lk = threading.Lock()
GV_KEEP, GV_IDLE_S = 6, 50    # per host; YouTube drops an idle connection after about a minute


def _gv_conn(host, timeout):
    now = time.time()
    with _gv_lk:
        kept = _gv_idle.get(host) or []
        while kept:
            at, c = kept.pop()
            if now - at < GV_IDLE_S and c.sock:
                c.timeout = timeout
                c.sock.settimeout(timeout)
                return c, True
            c.close()
    if YT_PROXY:
        ph, _, pp = YT_PROXY.rpartition(":")
        c = http.client.HTTPSConnection(ph, int(pp), timeout=timeout, context=TLS)
        c.set_tunnel(host, 443)
    else:
        c = http.client.HTTPSConnection(host, 443, timeout=timeout, context=TLS)
    return c, False


def _gv_keep(host, c):
    with _gv_lk:
        kept = _gv_idle.setdefault(host, [])
        if len(kept) < GV_KEEP:
            kept.append((time.time(), c))
            return
    c.close()


class _GvResp:
    """an answer on a kept-open connection; the connection goes back to the pool once the body is read to its end,
    and is closed if the reader stops early"""
    def __init__(self, url, host, c, r):
        self.url, self.host, self.c, self.r = url, host, c, r
        self.status = self.code = r.status
        self.headers = r.headers
        self.done = False

    def read(self, n=-1, _one=False):
        try:
            data = self.r.read1(n) if _one else self.r.read() if n is None or n < 0 else self.r.read(n)
        except Exception:
            self.close()
            raise
        # the whole body read: Python before 3.12 (the Docker image has 3.11) leaves an answer read with read1 open
        # at its end, so the connection never went back to the pool and every chunk paid for a new TLS connection
        if not self.done and (self.r.isclosed() or self.r.length == 0):
            self.r.close()
            self.done = True
            if self.r.will_close:
                self.c.close()
            else:
                _gv_keep(self.host, self.c)
        return data

    def read1(self, n=-1):
        # what has arrived (up to n), without waiting for all n: the player sees each piece as it comes
        return self.read(n, True)

    def geturl(self):
        return self.url

    def close(self):
        if not self.done:
            self.done = True
            self.c.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


GV_CONNECT_S = 8              # a googlevideo server that doesn't answer is given up on after this, not after the read timeout


def gv_mirrors(url):
    """other servers that hold the same stream: YouTube names them in the address (mn=, the first being its own
    host's), and a player that can't reach its server goes to one of these (#642: some of YouTube's servers
    unreachable from one home connection, every stream sent there hanging for a minute and then failing)"""
    u = urllib.parse.urlsplit(url)
    m = re.fullmatch(r"(rr[0-9]{1,4})---(sn-[a-z0-9_-]{1,60})\.googlevideo\.com", u.hostname or "")
    if not m:
        return []
    mirrors = []
    for name in (_qarg(url, "mn") or "").lower().split(","):
        if not re.fullmatch(r"sn-[a-z0-9_-]{1,60}", name) or name == m.group(2):
            continue
        label = "%s---%s" % (m.group(1), name)
        host = label + ".googlevideo.com"
        if len(label) <= 63 and host not in mirrors:
            mirrors.append(host)
            if len(mirrors) == 2:
                break
    return mirrors


def gv_fetch(url, headers, timeout=60):
    """GET a googlevideo.com stream on a kept-open tunnel (a new one costs ~150 ms of CONNECT + TLS through WARP,
    a kept one ~35 ms); redirects and anything odd go the old way. HTTPError like urllib for 4xx/5xx. A server that
    can't be reached within GV_CONNECT_S: the same stream from another of its servers (gv_mirrors)."""
    u = urllib.parse.urlsplit(url)
    host = u.hostname or ""
    if u.scheme != "https" or not host.endswith(".googlevideo.com"):
        return YT.open(urllib.request.Request(url, headers=headers), timeout=timeout)
    path = u.path + ("?" + u.query if u.query else "")
    hosts = [host] + gv_mirrors(url)
    for i, hst in enumerate(hosts):
        for attempt in range(2):
            c, reused = _gv_conn(hst, timeout)
            try:
                if not reused:
                    # connecting gets a short time of its own; the stream then the whole read timeout
                    c.timeout = min(timeout, GV_CONNECT_S)
                    c.connect()
                    c.sock.settimeout(timeout)
                    c.timeout = timeout
            except (http.client.HTTPException, OSError) as ex:
                c.close()
                if i + 1 < len(hosts):
                    log("stream", "%s unreachable (%s), trying %s" % (hst, type(ex).__name__, hosts[i + 1]), every=60)
                    break
                raise
            try:
                c.request("GET", path, headers=headers)
                r = c.getresponse()
            except (http.client.HTTPException, OSError):
                c.close()
                if reused and attempt == 0:
                    continue
                raise
            if 300 <= r.status < 400:
                c.close()
                return YT.open(urllib.request.Request("https://%s%s" % (hst, path), headers=headers), timeout=timeout)
            resp = _GvResp("https://%s%s" % (hst, path) if hst != host else url, hst, c, r)
            if r.status >= 400:
                body = resp.read()
                raise urllib.error.HTTPError(url, r.status, r.reason, r.headers, __import__("io").BytesIO(body))
            return resp
    raise OSError("no connection")


def eng_format_url(vid, itag):
    """YouTube's address of one format of a video (for downloads). A sound itag may come once per audio track (dubs,
    auto-dubs, stable volume), and YouTube does not always list the original first: the original track, not drc"""
    d = _video_json(vid)
    same = [f for f in (d.get("adaptiveFormats") or []) + (d.get("formatStreams") or []) if str(f.get("itag")) == str(itag) and f.get("url")]
    if not same:
        raise ValueError("no such format")
    for f in same:
        t = _atrack(f) if f.get("audioTrack") or "xtags=" in f["url"] else None
        if t and t["orig"] and not t["drc"]:
            return f["url"]
    for f in same:                                      # no original marked: at least not the stable-volume copy
        t = _atrack(f) if f.get("audioTrack") or "xtags=" in f["url"] else None
        if not t or not t["drc"]:
            return f["url"]
    return same[0]["url"]




def eng_format_size(vid, itag, url):
    """the byte size of one format: in its address (clen=), or, for one that has none there (a SABR format at
    /companion/sabr), in the format's own entry; None when neither says"""
    m = re.search(r"clen=(\d+)", url or "")
    if m:
        return int(m.group(1))
    try:
        d = _video_json(vid)
    except Exception:
        return None
    for f in (d.get("adaptiveFormats") or []) + (d.get("formatStreams") or []):
        if str(f.get("itag")) == str(itag) and f.get("url") == url:
            n = str(f.get("clen") or f.get("contentLength") or "")
            return int(n) if n.isdigit() and int(n) > 0 else None
    return None


def eng_json(path, timeout=None):
    """an Invidious API path as the JSON text Invidious would have sent (for the parts of this file that used to ask it)"""
    u = urllib.parse.urlsplit(path)
    code, obj = eng_api(u.path, dict(urllib.parse.parse_qsl(u.query)))
    if code != 200:
        raise EngError((obj or {}).get("error") or "HTTP %d" % code, code)
    return json.dumps(obj, ensure_ascii=False).encode()


def eng_caption_list(vid):
    """the caption tracks of a video: [{"label", "languageCode", "kind"}] (the original language's first)"""
    with eng_caps_lk:
        hit = eng_caps.get(vid)
    if not hit or time.time() - hit[0] > 3 * 3600:
        _video_json(vid)
        with eng_caps_lk:
            hit = eng_caps.get(vid)
    return [{"label": c["label"], "languageCode": c["language_code"], "kind": c["kind"],
             "url": "/companion/api/v1/captions/%s?label=%s" % (vid, urllib.parse.quote_plus(c["label"]))} for c in (hit[1] if hit else [])]
