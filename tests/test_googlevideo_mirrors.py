import threading
import unittest
import urllib.error
from unittest.mock import Mock, patch

from test_server import ts


class GooglevideoMirrors(unittest.TestCase):
    """#642: a googlevideo server that can't be reached is given up on in seconds, and the stream comes from another
    of the servers its address names (mn=)"""
    def test_mirrors_from_the_address(self):
        u = "https://rr3---sn-aaa1.googlevideo.com/videoplayback?mn=sn-aaa1%2Csn-bbb2,sn-ccc3&itag=18"
        self.assertEqual(ts.gv_mirrors(u), ["rr3---sn-bbb2.googlevideo.com", "rr3---sn-ccc3.googlevideo.com"])
        self.assertEqual(ts.gv_mirrors("https://redirector.googlevideo.com/videoplayback?mn=sn-x"), [])
        self.assertEqual(ts.gv_mirrors("https://rr3---sn-aaa1.googlevideo.com/videoplayback?itag=18"), [])
        self.assertEqual(ts.gv_mirrors(u.replace("rr3", "rr12345")), [])
        self.assertEqual(ts.gv_mirrors(u.replace("sn-aaa1", "sn-" + "x" * 61)), [])
        dirty = "sn-aaa1,sn-a.invalid,sn-a%2Fhost,sn-" + "x" * 64 + ",sn-bbb2,sn-bbb2,sn-ccc3,sn-ddd4"
        self.assertEqual(ts.gv_mirrors(u.split("mn=")[0] + "mn=" + dirty), ts.gv_mirrors(u))

    def test_http_error_or_slow_read_does_not_change_hosts(self):
        url = "https://rr1---sn-a.googlevideo.com/videoplayback?mn=sn-a,sn-b"
        for error in (TimeoutError, urllib.error.HTTPError):
            c = Mock()
            if error is TimeoutError:
                c.getresponse.side_effect = TimeoutError()
            else:
                c.getresponse.return_value.status = 403
                c.getresponse.return_value.read.return_value = b"denied"
                c.getresponse.return_value.will_close = True
            with patch.object(ts, "_gv_conn", return_value=(c, False)) as conn:
                with self.assertRaises(error):
                    ts.gv_fetch(url, {}, 30)
                conn.assert_called_once_with("rr1---sn-a.googlevideo.com", 30)
                c.sock.settimeout.assert_called_once_with(30)

    def test_unreachable_server_goes_to_a_mirror(self):
        import http.client
        import http.server

        requests = []

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                requests.append((self.path, self.headers.get("Range")))
                self.send_response(206)
                self.send_header("Content-Length", "3")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(b"abc")

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        tried = []

        timeouts = []

        class Dead(http.client.HTTPConnection):
            def connect(self):
                timeouts.append(self.timeout)
                raise TimeoutError("no SYN-ACK")
        real = ts._gv_conn

        def conn(host, timeout):
            tried.append(host)
            if "sn-dead" in host:
                return Dead("127.0.0.1", 9, timeout=timeout), False
            return http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=timeout), False
        ts._gv_conn = conn
        self.addCleanup(setattr, ts, "_gv_conn", real)
        path = "/videoplayback?mn=sn-dead,sn-live&itag=140&sig=a%2Bb"
        r = ts.gv_fetch("https://rr1---sn-dead.googlevideo.com" + path, {"Range": "bytes=10-12"}, 30)
        self.assertEqual(r.read(), b"abc")
        self.assertEqual(requests, [(path, "bytes=10-12")])
        self.assertEqual(r.geturl(), "https://rr1---sn-live.googlevideo.com" + path)
        self.assertEqual(tried, ["rr1---sn-dead.googlevideo.com", "rr1---sn-live.googlevideo.com"])
        with self.assertRaises(OSError):                 # none left: the error, as before
            ts.gv_fetch("https://rr1---sn-dead.googlevideo.com/videoplayback?itag=18", {}, 4)
        self.assertEqual(timeouts, [8, 4])
