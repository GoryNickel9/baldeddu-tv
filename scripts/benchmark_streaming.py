"""Compare two server trees against a loopback HTTPS fixture (Linux, Python 3.11+, openssl).

python3 scripts/benchmark_streaming.py /path/to/baseline /path/to/candidate
Print one JSON record per trial. No provider traffic or production credentials.
"""
import argparse
import hashlib
import http.client
import http.server
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

MIB = 1 << 20
SIZE = 12 * MIB
BLOCK = bytes(range(256)) * 256
COUNT = 30


class Fixture(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path.startswith("/feeds/"):
            body = b"<feed/>"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        start, end = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers["Range"]).groups())
        n = end - start + 1
        # Identical cap in the control. The second scenario simulates throttling.
        mbps = 30 if "limited" in self.path and n > 10 * MIB else 150
        self.send_response(206)
        self.send_header("Content-Length", str(n))
        self.send_header("Content-Range", f"bytes {start}-{end}/{SIZE}")
        self.end_headers()
        t = time.perf_counter()
        for i in range(0, n, len(BLOCK)):
            chunk = BLOCK[:n - i]
            deadline = t + (i + len(chunk)) * 8 / (mbps * 1_000_000)
            time.sleep(max(0, deadline - time.perf_counter()))
            self.wfile.write(chunk)


class Sink:
    def __init__(self):
        self.size = 0
        self.digest = hashlib.sha256()

    def write(self, data):
        self.digest.update(data)
        self.size += len(data)


def trial(root: Path, port: int, cert: str, scenario: str) -> None:
    with tempfile.TemporaryDirectory() as state:
        os.environ.update(HT_STATE=state, HT_WARP_ROTATE="0", HT_YT_PROXY="", NO_PROXY="*", no_proxy="*")
        spec = importlib.util.spec_from_file_location("tubehaus_server", root / "server/tubehaus_server.py")
        ts = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ts)
        tls = ssl.create_default_context(cafile=cert)
        https = http.client.HTTPSConnection
        initialize, connect, request = https.__init__, https.connect, https.request
        lookups, connections, requests = [], [], []

        def loopback(self, host, *args, **kwargs):
            initialize(self, "127.0.0.1", port, timeout=kwargs.get("timeout", 15), context=tls)

        def connected(self):
            connections.append(1)
            connect(self)

        def requested(self, method, url, *args, **kwargs):
            requests.append(url)
            return request(self, method, url, *args, **kwargs)

        resolve = socket.getaddrinfo

        def local_only(host, *args, **kwargs):
            if host != "127.0.0.1":
                raise ValueError("Non-local address")
            lookups.append(1)
            return resolve(host, *args, **kwargs)

        with patch.multiple(https, __init__=loopback, connect=connected, request=requested), \
                patch.object(socket, "getaddrinfo", local_only):
            h = object.__new__(ts.H)
            h.path = "/companion/videoplayback?host=fixture.googlevideo.com&case=" + scenario
            h.headers = {"Range": f"bytes=0-{SIZE - 1}"}
            h.wfile = Sink()
            h.close_connection = False
            h.send_response = lambda status: None
            h.send_header = lambda key, value: None
            h.end_headers = lambda: None
            cpu = time.process_time()
            start = time.perf_counter()
            if scenario == "feeds":
                for i in range(COUNT):
                    assert ts.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={i}") == b"<feed/>"
            else:
                h.stream()
            elapsed = time.perf_counter() - start
            used = time.process_time() - cpu
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            if scenario == "feeds":
                assert len(requests) == COUNT
            else:
                expected = hashlib.sha256()
                for _ in range(SIZE // len(BLOCK)):
                    expected.update(BLOCK)
                assert h.wfile.size == SIZE and not h.close_connection
                assert h.wfile.digest.digest() == expected.digest()
            print(json.dumps(dict(tree=root.name, scenario=scenario, ms=round(elapsed * 1000, 2),
                                  cpu_ms=round(used * 1000, 2), peak_kib=rss, requests=len(requests),
                                  getaddrinfo=len(lookups), connections=len(connections))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        cert, key = str(Path(temp) / "cert.pem"), str(Path(temp) / "key.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                        "-nodes", "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
                        "-keyout", key, "-out", cert], check=True, stderr=subprocess.PIPE)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
            server.socket = context.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                for i in range(args.rounds):
                    trees = [args.baseline, args.candidate]
                    for case in ("feeds", "control", "limited"):
                        for tree in (trees[::-1] if i % 2 else trees):
                            subprocess.run([sys.executable, "-B", __file__, "--trial", str(tree),
                                            str(server.server_port), cert, case], check=True)
            finally:
                server.shutdown()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--trial"]:
        trial(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5])
    else:
        main()
