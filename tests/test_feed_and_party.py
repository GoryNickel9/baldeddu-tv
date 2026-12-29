"""Offline checks for subscription transport, date parsing and room occupancy."""
import io
import unittest
import urllib.error
from unittest.mock import Mock, patch

from test_server import ts


class FeedConnections(unittest.TestCase):
    url = "https://www.youtube.com/feeds/videos.xml?channel_id=test"

    def setUp(self):
        self.enterContext(patch.object(ts, "_IMG_CONNS", {}))
        self.enterContext(patch.object(ts, "_img_proxied", return_value=False))
        self.pic = self.enterContext(patch.object(ts.PIC, "open"))
        self.pic.return_value = io.BytesIO(b"redirect")
        self.pic.return_value.headers = {}
        self.connect = self.enterContext(patch.object(ts.http.client, "HTTPSConnection"))
        self.conn = self.connect.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.response.getheader.return_value = None
        self.response.read.return_value = b"feed"

    def test_one_connection_and_no_cached_bodies(self):
        for i in range(10):
            self.assertEqual(ts.get(self.url + str(i)), b"feed")
        self.assertEqual(self.connect.call_count, 1)
        self.assertEqual(self.conn.request.call_count, 10)
        self.assertEqual(self.conn.request.call_args.kwargs["headers"]["User-Agent"], "Mozilla/5.0")
        self.pic.assert_not_called()

    def test_stale_pool_reopens_once(self):
        stale = Mock()
        stale.request.side_effect = ConnectionResetError()
        idle = Mock()
        ts._IMG_CONNS["www.youtube.com"] = [idle, stale]
        self.assertEqual(ts.get(self.url), b"feed")
        stale.close.assert_called_once()
        idle.close.assert_called_once()
        self.connect.assert_called_once()
        self.pic.assert_not_called()

    def test_error_preserves_status_and_does_not_repeat(self):
        self.response.status = 503
        with self.assertRaises(urllib.error.HTTPError) as error:
            ts.get(self.url)
        self.assertEqual(error.exception.code, 503)
        self.pic.assert_not_called()

    def test_redirect_uses_checked_opener(self):
        self.response.status = 302
        self.assertEqual(ts.get(self.url), b"redirect")
        self.pic.assert_called_once()
        self.conn.close.assert_called_once()

    def test_proxy_and_non_feed_stay_on_opener(self):
        with patch.object(ts, "_img_proxied", return_value=True):
            self.assertEqual(ts.get(self.url), b"redirect")
        ts.get("https://www.youtube.com/watch?v=exampleabcd")
        self.assertEqual(self.pic.call_count, 2)
        self.connect.assert_not_called()

    def test_timeout_on_fresh_connection_not_retried(self):
        self.conn.request.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            ts.get(self.url)
        self.conn.close.assert_called_once()
        self.pic.assert_not_called()


class RelativeDates(unittest.TestCase):
    def test_short_and_localized_ages(self):
        now = 1800000000
        for age, days in [("13d ago", 13), ("2w ago", 14), ("3mo ago", 90), ("1Y AGO", 365),
                          ("Streamed 2w ago", 14), ("2 settimane fa", 14), ("13 days ago", 13)]:
            self.assertEqual(ts.eng_ago(age, now), now - days * 86400, age)
        for label in ["1D", "3mo", "13d agony", "2w", None]:
            self.assertEqual(ts.eng_ago(label, now), 0)


class RoomCapacity(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.multiple(ts, parties={}, log=lambda *a, **k: None))
        _, info = ts.party_create({"name": "Host", "v": "exampleabcd"})
        self.code = info["code"]
        self.host = info["me"]
        self.members = ts.parties[self.code]["members"]
        for i in range(19):
            self.members[str(i)] = {"name": str(i), "seen": ts.time.time() - 75}

    def test_inactive_members_do_not_reserve_seats(self):
        status, room = ts.party_join({"code": self.code, "name": "New"})
        self.assertEqual((status, len(room["members"])), (200, 2))
        status, room = ts.party_join({"code": self.code, "me": "0"})
        self.assertEqual((status, room["me"], len(room["members"])), (200, "0", 3))
        self.members["1"]["seen"] -= 1800
        ts.party_join({"code": self.code})
        self.assertNotIn("1", self.members)

    def test_twenty_active_clients_and_reconnection(self):
        for i in range(19):
            self.assertEqual(ts.party_join({"code": self.code})[0], 200)
        self.assertEqual(ts.party_join({"code": self.code})[0], 403)
        self.assertEqual(ts.party_join({"code": self.code, "me": self.host})[0], 200)
        stale = {"code": self.code, "me": "0"}
        for action in (ts.party_join, ts.party_wait, ts.party_update):
            self.assertEqual(action(stale)[0], 403)
        self.assertEqual(ts.party_update(dict(stale, leave=True))[0], 200)

    def test_invalid_times(self):
        for value in (float("inf"), "not a number", 10 ** 400):
            self.assertEqual(ts._party_state({"v": "exampleabcd", "t": value})["t"], 0)
        for cmd in ({"type": "play", "id": "exampleabcd", "t": float("inf")},
                    {"type": "seek", "to": float("inf")}):
            self.assertEqual(ts.cast_send({"to": "screen123", "cmd": cmd})[0], 400)
        self.assertEqual(ts.screen_state_post({"v": "exampleabcd", "pos": float("inf")})[0], 400)
