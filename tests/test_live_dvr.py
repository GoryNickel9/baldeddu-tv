"""Replay old HLS segments offline, including the serial requests of an HLS player."""
import io
import threading
import unittest
from unittest.mock import Mock, patch

from test_server import ts


class LiveDvr(unittest.TestCase):
    def setUp(self):
        # A one-second playlist ending at 10,000, without a network poller.
        with patch.object(threading.Thread, "start"):
            self.pull = ts.LivePull("abcdefghijk", "301")
        self.pull.last = 10_000
        self.pull.tmpl = "https://rr1.googlevideo.com/videoplayback/sq/10000/goap/x"
        self.fetch = self.enterContext(patch.object(ts.GV_POOL, "get", side_effect=self.segment))

    @staticmethod
    def segment(url, timeout):
        return 200, "video/mp2t", str(ts._sq(url)).encode()

    def drain(self):
        self.pull.q.put((9, -1))
        self.pull.worker()

    def test_short_route_pulls_in_parallel_more_than_ten_minutes_behind(self):
        # No worker may complete its first fetch until all three have started.
        barrier = threading.Barrier(ts.DVR_PENDING, timeout=3)

        def fetch(url, timeout):
            barrier.wait()
            return self.segment(url, timeout)

        self.fetch.side_effect = fetch
        workers = [threading.Thread(target=self.pull.worker) for _ in range(ts.DVR_PENDING)]
        for worker in workers:
            worker.start()
        try:
            h = Mock(path="/api/p/live/q/abcdefghijk/301/9300.ts", wfile=io.BytesIO())
            with patch.object(ts, "live_pull", return_value=self.pull), patch.object(ts.YT, "open") as direct:
                ts.H.live(h, h.path)
                direct.assert_not_called()
                h.send_response.assert_called_once_with(200)
                self.assertEqual(h.wfile.getvalue(), b"9300")
        finally:
            for worker in workers:
                self.pull.q.put((9, -1))
            for worker in workers:
                worker.join(5)
        self.assertEqual(sorted(self.pull.dvr), [9300, 9301, 9302])
        self.assertEqual(self.fetch.call_count, 3)

    def test_seeks_bound_pending_work_and_keep_edge_cache_intact(self):
        self.pull.segs[9998] = ("video/mp2t", b"live")
        for start in range(9000, 9150, 10):
            self.assertIsNone(self.pull.segment(start, timeout=0))
            self.pull.segment(start, timeout=0)
            self.pull.segment(start + 5, timeout=0)
            self.assertEqual(self.pull.q.qsize(), ts.DVR_PENDING)
            self.drain()
            self.assertEqual(self.pull.segment(start), ("video/mp2t", str(start).encode()))
        self.assertEqual(len(self.pull.dvr), ts.DVR_KEEP)
        self.assertEqual(self.pull.segment(9998)[1], b"live")
        self.assertIsNone(self.pull.segment(0, timeout=0))
        self.assertTrue(self.pull.q.empty())

    def test_failed_fetch_releases_slot_and_does_not_cache_error(self):
        self.fetch.side_effect = [OSError("connection reset"), (403, None, b"expired"), (200, None, b"")]
        self.pull.segment(9300, timeout=0)
        self.drain()
        self.assertFalse(self.pull.dvr_pending)
        self.assertFalse(self.pull.dvr)
        self.fetch.side_effect = self.segment
        self.pull.segment(9300, timeout=0)
        self.drain()
        self.assertEqual(self.pull.segment(9300)[1], b"9300")
