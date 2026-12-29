# TubeHaus server, part "images": loaded by tubehaus_server.py into its one namespace, in order
_IMG_CACHE = {}        # url -> (ts, ctype, bytes); insertion order = LRU
_IMG_CACHE_BYTES = 0
_IMG_CACHE_MAX = 512
_IMG_CACHE_MAX_BYTES = 32 * 1024 * 1024
_IMG_CACHE_TTL = 24 * 3600
_IMG_CACHE_LK = threading.Lock()
_IMG_CONNS = {}        # host -> [HTTPSConnection, ...]
_IMG_CONN_LK = threading.Lock()


def _img_proxied(host):
    """True when the environment sends https to this host through a proxy (HTTPS_PROXY, minus NO_PROXY)"""
    try:
        return bool(urllib.request.getproxies().get("https")) and not urllib.request.proxy_bypass(host)
    except Exception:
        return False


def _img_fetch_ka(url, timeout=15, *, agent=BROWSER_UA, fallback=True):
    """Fetch an image or subscription feed over a kept-alive HTTPS connection per host (avoids a full TCP+TLS handshake
    on every thumbnail). Redirects fall back to PIC so _GoogleOnly() enforces host safety."""
    if not google_host(url):
        raise ValueError("non-google image host")
    u = urllib.parse.urlsplit(url)
    host = u.hostname or ""
    # a server that reaches the internet only through HTTPS_PROXY: PIC honors it, a bare connection would not
    def via_opener():
        r = PIC.open(urllib.request.Request(url, headers={"User-Agent": agent}), timeout=timeout)
        return 200, r.headers.get("Content-Type") or "image/jpeg", r.read()

    if _img_proxied(host):
        return via_opener()
    path = u.path + ("?" + u.query if u.query else "")
    hdrs = {"User-Agent": agent, "Connection": "keep-alive"}
    for attempt in range(2):
        conn = None
        reused = False
        with _IMG_CONN_LK:
            pool = _IMG_CONNS.get(host)
            if pool:
                conn = pool.pop()
                reused = True
        if conn is None:
            conn = http.client.HTTPSConnection(host, timeout=timeout, context=TLS)
        try:
            if reused and getattr(conn, "sock", None):
                conn.sock.settimeout(timeout)
            conn.request("GET", path, headers=hdrs)
            r = conn.getresponse()
            body = r.read()
            status = r.status
            ctype = r.getheader("Content-Type") or "image/jpeg"
            if status in (301, 302, 303, 307, 308):
                conn.close()
                break  # Follow once via the restricted opener, outside the retry loop.
            if (r.getheader("Connection") or "").lower() != "close":
                with _IMG_CONN_LK:
                    pool = _IMG_CONNS.setdefault(host, [])
                    if len(pool) < 12:
                        pool.append(conn)
                    else:
                        conn.close()
            else:
                conn.close()
            return status, ctype, body
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            if reused and attempt == 0:
                # The other idle sockets often expired in the same interval.
                with _IMG_CONN_LK:
                    idle = _IMG_CONNS.pop(host, [])
                for stale in idle:
                    stale.close()
                continue
            if not fallback:
                raise
            break
    return via_opener()


def _img_cache_get(url, now):
    global _IMG_CACHE_BYTES
    with _IMG_CACHE_LK:
        hit = _IMG_CACHE.get(url)
        if not hit:
            return None
        if now - hit[0] >= _IMG_CACHE_TTL:
            _IMG_CACHE.pop(url, None)
            _IMG_CACHE_BYTES -= len(hit[2])
            return None
        _IMG_CACHE.pop(url, None)
        _IMG_CACHE[url] = hit
        return hit[1], hit[2]


def _img_cache_put(url, now, ctype, body):
    global _IMG_CACHE_BYTES
    if not body or len(body) > 2 * 1024 * 1024:
        return
    with _IMG_CACHE_LK:
        old = _IMG_CACHE.pop(url, None)
        if old:
            _IMG_CACHE_BYTES -= len(old[2])
        _IMG_CACHE[url] = (now, ctype, body)
        _IMG_CACHE_BYTES += len(body)
        while len(_IMG_CACHE) > _IMG_CACHE_MAX or _IMG_CACHE_BYTES > _IMG_CACHE_MAX_BYTES:
            ev = _IMG_CACHE.pop(next(iter(_IMG_CACHE)))
            _IMG_CACHE_BYTES -= len(ev[2])


_IMG_TYPES = {t: t for t in ("image/jpeg", "image/webp", "image/png", "image/gif", "image/avif", "text/plain")}


def eng_img(path):
    """/vi/<id>/<name>.jpg, /vi_webp/..., /ggpht/..., /sb/<i, i9...>/... -> (status, content type, bytes, from YouTube's picture servers"""
    m = re.fullmatch(r"/(vi|vi_webp)/([\w-]{11})/(\w+)\.(jpg|webp)", path.split("?")[0])
    if m:
        name = {"maxres": "maxresdefault"}.get(m.group(3), m.group(3))
        url = "https://i.ytimg.com/%s/%s/%s.%s" % (m.group(1), m.group(2), name, m.group(4))
    elif path.startswith("/ggpht/"):
        url = "https://yt3.ggpht.com/" + path[len("/ggpht/"):]
    else:
        m = re.fullmatch(r"/sb/(i\d?)/(.+)", path.split("?")[0])
        if not m:
            return 404, "text/plain", b"not found"
        url = "https://%s.ytimg.com/sb/%s" % (m.group(1), path.split("/", 3)[3])
    now = time.time()
    cached = _img_cache_get(url, now)
    if cached:
        return 200, cached[0], cached[1]
    try:
        status, ctype, body = _img_fetch_ka(url, timeout=20)
        if status == 200:
            _img_cache_put(url, now, ctype, body)
            return 200, ctype, body
        return status, "text/plain", b""
    except urllib.error.HTTPError as e:
        return e.code, "text/plain", b""
    except Exception:
        return 502, "text/plain", b""


AVATAR_HOSTS = ("lh3.googleusercontent.com", "yt3.googleusercontent.com", "yt3.ggpht.com", "i.ytimg.com")


def avatar_img(qs):
    """(status, content type, bytes): a channel avatar, fetched for the browser"""
    u = qs.get("u") or ""
    pu = urllib.parse.urlparse(u)
    if pu.scheme != "https" or pu.hostname not in AVATAR_HOSTS:
        return 400, "text/plain", b"bad picture"
    try:
        with YT.open(urllib.request.Request(u, headers={"User-Agent": BROWSER_UA}), timeout=15) as r:
            ctype = r.headers.get("Content-Type") or ""
            body = r.read(3_000_000)
            if not ctype.startswith("image/") or not body:
                return 404, "text/plain", b"no picture"
            return 200, ctype, body
    except Exception as ex:
        log("avatar", f"img FAIL {repr(ex)[:100]}")
        return 404, "text/plain", b"no picture"
