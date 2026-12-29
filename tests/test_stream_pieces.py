"""Client-visible range integrity and bounded post-live manifests, without network."""
import gzip
import io
import re
import threading
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from test_server import ts


def handler(headers=None):
    h = object.__new__(ts.H)
    h.path = "/companion/videoplayback?host=media.googlevideo.com&id=demo"
    h.headers = headers or {}
    h.wfile = io.BytesIO()
    h.close_connection = False
    h.sent = {}
    h.send_response = lambda status: h.sent.update(status=status)
    h.send_header = h.sent.__setitem__
    h.end_headers = lambda: None
    return h


class Pieces(unittest.TestCase):
    def setUp(self):
        self.data = bytes(range(251)) * 100
        self.requests = []
        self.cuts = {}
        self.errors = {}
        self.h = handler()
        self.enterContext(patch.multiple(ts, gv_fetch=self.fetch, GV_PIECE=1024, log=lambda *a, **k: None))

    def fetch(self, url, headers, timeout):
        start, end = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", headers["Range"]).groups())
        # A request for the next piece must never run ahead of the client.
        self.assertEqual(self.h.wfile.tell(), start - self.start)
        self.requests.append((start, end))
        if start in self.errors:
            raise self.errors[start]
        end = min(end, len(self.data) - 1)
        body = io.BytesIO(self.data[start:self.cuts.get(start, end + 1)])
        body.status = 206
        body.headers = {"Content-Range": f"bytes {start}-{end}/{len(self.data)}",
                        "Content-Length": str(end - start + 1), "Content-Type": "video/mp4"}
        return body

    def request(self, start, end):
        self.start = start
        self.h.headers = {"Range": f"bytes={start}-{end}"}
        self.h.stream()

    def test_long_range_and_end_of_file(self):
        self.request(5, 27000)
        self.assertEqual(self.h.wfile.getvalue(), self.data[5:])
        self.assertEqual(len(self.requests), 25)
        self.assertTrue(all(b - a < 1024 for a, b in self.requests))
        self.assertFalse(self.h.close_connection)
        self.assertEqual(self.h.sent, {"status": 206, "Content-Range": "bytes 5-25099/25100",
                                       "Content-Length": "25095", "Content-Type": "video/mp4"})

    def test_cut_twice_preserves_byte_order(self):
        self.cuts = {15: 83, 1107: 1120}
        self.request(15, 3099)
        self.assertEqual(self.requests, [(15, 1038), (83, 1106), (1107, 2130), (1120, 2143), (2144, 3099)])
        self.assertEqual(self.h.wfile.getvalue(), self.data[15:3100])

    def test_expired_second_piece_invalidates_stream(self):
        self.errors[1024] = urllib.error.HTTPError("url", 403, "expired", {}, None)
        with patch.object(ts, "gv_cut_off") as invalidate:
            self.request(0, 2300)
        self.assertEqual(self.h.wfile.getvalue(), self.data[:1024])
        self.assertTrue(self.h.close_connection)
        self.assertEqual(invalidate.call_args.args[1], "bytes=1024-")

    def test_client_left_no_next_request(self):
        def disconnected(data):
            raise BrokenPipeError()
        self.h.wfile.write = disconnected
        self.request(0, 2200)
        self.assertEqual(self.requests, [(0, 1023)])

    def test_true_threshold_and_unbounded_ranges(self):
        with patch.object(ts, "GV_PIECE", 10 << 20):
            for value in (None, "bytes=0-", "bytes=-500", "bytes=0-8,20-200", "bytes=1-10485760"):
                self.assertEqual(ts.gv_piece(value), (value, None))
            self.assertEqual(ts.gv_piece("bytes=1-10485761"), ("bytes=1-10485760", (1, 10485761)))

    def test_query_range_not_split(self):
        self.h.path += "&range=20-2099"
        self.request(20, 2099)
        self.assertEqual(self.requests, [(20, 2099)])

    def test_reject_inconsistent_partial_responses(self):
        for value in ("bytes 1-1024/2000", "bytes 0-1023/2200", "bytes 0-1020/2000", ""):
            with self.assertRaises(ValueError):
                ts.gv_piece_headers({"Content-Range": value}, 0, 1999, 2000)
        with self.assertRaises(ValueError):
            ts.gv_piece_headers({"Content-Range": "bytes 0-1023/2000", "Content-Length": "500"}, 0, 1999)


class Replay(unittest.TestCase):
    vid = "ended000001"

    def setUp(self):
        def fmt(tag, kind, query):
            return {"itag": tag, "type": kind, "bitrate": 150000, "size": "1280x720",
                    "url": "https://media.googlevideo.com/videoplayback?itag=" + tag + query}
        self.formats = [fmt("136", 'video/mp4; codecs="avc1.4d401f"', "&other=$test"),
                        fmt("140", 'audio/mp4; codecs="mp4a.40.2"', "&xtags=acont=dubbed:lang=en"),
                        fmt("140", 'audio/mp4; codecs="mp4a.40.2"', "&xtags=acont=original:lang=it"),
                        fmt("140", 'audio/mp4; codecs="mp4a.40.2"', "&xtags=acont=descriptive:lang=it")]
        self.formats[2]["isDrc"] = True
        self.d = {"isPostLiveDvr": True, "videoId": self.vid, "lengthSeconds": 500, "adaptiveFormats": self.formats}
        self.head = {"X-Head-Seqnum": "99", "X-Head-Time-Millis": "495000"}
        self.asked = []
        self.enterContext(patch.multiple(ts, gv_open=self.open, _video_json=lambda vid: self.d, sq_cache={},
                                         hls_cache={}, hls_wait={}))
        self.enterContext(patch.object(ts.HLS_WARM_POOL, "submit"))

    def open(self, url, rng, timeout):
        self.asked.append((url, rng))
        self.assertIn("&sq=", url)
        self.assertEqual(rng, "bytes=0-1023")
        body = io.BytesIO(b"\0\0\0\x18ftyp" + bytes(16) + b"\0\0\x02\x60moov" + bytes(600))
        body.headers = self.head
        return body

    def test_numbered_dash_and_seek_offset(self):
        self.d["lengthSeconds"] = 300
        root = ET.fromstring(ts.dash_mpd(self.vid))
        self.assertEqual(root.get("mediaPresentationDuration"), "PT300.000S")
        templates = root.findall(".//{*}SegmentTemplate")
        self.assertEqual(len(templates), 4)
        self.assertTrue(any("$$test" in t.get("media") for t in templates))
        for t in templates:
            self.assertEqual((t.get("startNumber"), t.get("duration"), t.get("presentationTimeOffset")),
                             ("40", "5000000", "200000000"))
            self.assertIn("&sq=$Number$", t.get("media"))
        self.assertEqual(len(self.asked), 1)

    def test_hls_audio_and_transition_back_to_indexes(self):
        self.assertIn("RESOLUTION=1280x720", ts.hls_master(self.vid))
        text = ts.hls_media(self.vid, "140")
        self.assertIn("acont=original:lang=it", text)
        self.assertIn('&sq=0",BYTERANGE="632@0"', text)
        self.assertEqual(text.count("#EXTINF:5.000,"), 100)
        self.assertTrue(text.endswith("&sq=99\n#EXT-X-ENDLIST\n"))
        self.assertEqual(ts.hls_media(self.vid, "140"), text)
        self.assertEqual(len(self.asked), 2)
        self.assertIn("descriptive:lang=it", ts.hls_media(self.vid, "140-it-ad"))
        self.assertIn("dubbed:lang=en", ts.hls_media(self.vid, "140-en"))
        for f in self.formats:
            f.update(init="0-631", index="632-900")
        self.assertIn("SegmentBase", ts.dash_mpd(self.vid))
        ts.hls_master(self.vid)
        self.assertFalse(ts.hls_cache)
        self.assertFalse(ts.sq_cache)

    def test_concurrent_dash_requests_share_a_probe(self):
        start = threading.Barrier(4)
        def request(_):
            start.wait(timeout=5)
            return ts.dash_mpd(self.vid)
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(len(set(pool.map(request, range(4)))), 1)
        self.assertEqual(len(self.asked), 1)
        self.assertFalse(ts.hls_wait)

    def test_bad_timeline_is_bounded_and_retryable(self):
        self.head.update({"X-Head-Seqnum": "1000000000", "X-Head-Time-Millis": "5000000000000"})
        self.d["lengthSeconds"] = 0
        with self.assertRaises(ValueError):
            ts.dash_mpd(self.vid)
        self.assertEqual(len(self.asked), 3)
        self.assertFalse(ts.hls_wait or ts.sq_cache)
        self.head.update({"X-Head-Seqnum": "99", "X-Head-Time-Millis": "495000"})
        self.assertIn("PT500.000S", ts.dash_mpd(self.vid))

    def test_ordinary_and_live_keep_existing_paths(self):
        for override in ({"liveNow": True}, {"isPostLiveDvr": False},
                         {"adaptiveFormats": [{"url": "/companion/sabr?v=ended000001"}]}):
            self.assertFalse(ts._replay_formats(dict(self.d, **override)))

    def test_long_playlist_compact_cache_and_gzip_negotiation(self):
        self.head.update({"X-Head-Seqnum": "8639", "X-Head-Time-Millis": "43195000"})
        self.d["lengthSeconds"] = 43200
        text = ts.hls_media(self.vid, "136")
        self.assertEqual(text.count("#EXTINF:"), 8640)
        self.assertLess(len(repr(ts.hls_cache)), 500)
        for accept, compressed in [("gzip", True), ("br, gzip;q=0.5", True), ("gzip;q=0", False), ("", False)]:
            h = handler({"Accept-Encoding": accept})
            h.hls("/api/p/hls/" + self.vid + "/136.m3u8")
            body = h.wfile.getvalue()
            self.assertEqual(h.sent.get("Content-Encoding") == "gzip", compressed)
            self.assertEqual(int(h.sent["Content-Length"]), len(body))
            self.assertEqual(gzip.decompress(body) if compressed else body, text.encode())
