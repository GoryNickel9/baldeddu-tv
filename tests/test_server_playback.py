"""Offline regression tests for replay, downloads and live streaming."""
import io
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from test_server import ts


class ChannelAvatars(unittest.TestCase):
    def test_only_channel_image_hosts_are_contacted(self):
        with patch.object(ts.YT, "open") as fetch:
            for url in ("http://yt3.ggpht.com/a", "https://example.org/a"):
                self.assertEqual(ts.avatar_img({"u": url})[0], 400)
            fetch.assert_not_called()
            image = fetch.return_value.__enter__.return_value
            image.headers = {"Content-Type": "image/jpeg"}
            image.read.return_value = b"picture"
            self.assertEqual(ts.avatar_img({"u": "https://yt3.ggpht.com/a"}),
                             (200, "image/jpeg", b"picture"))
            image.headers = {"Content-Type": "text/html"}
            self.assertEqual(ts.avatar_img({"u": "https://yt3.ggpht.com/a"})[0], 404)


class PlaybackRecovery(unittest.TestCase):
    def test_temporary_errors_are_not_permanent_removals(self):
        for reason, expected in (("The video is private", True), ("Video removed", True),
                                 ("Temporary player error", False), ("Age check", False)):
            self.assertEqual(ts.video_gone({"playabilityStatus": {"status": "ERROR", "reason": reason}}), expected)

    def test_chat_replay_includes_original_position_and_limits_wait(self):
        line = {"id": "test", "message": {"runs": [{"text": "OK"}]}}
        item = {"addChatItemAction": {"item": {"liveChatTextMessageRenderer": line}}}
        action = {"replayChatItemAction": {"videoOffsetTimeMsec": "234", "actions": [item]}}
        continuation = {"timedContinuationData": {"timeoutMs": 30000, "continuation": "more"}}
        result = {"continuationContents": {"liveChatContinuation": {"actions": [action], "continuations": [continuation]}}}
        with patch.object(ts, "it_call", return_value=result) as call:
            with self.assertRaises(ts.EngError):
                ts.eng_chat("", True, "100", "it", "IT")
            call.assert_not_called()
            chat = ts.eng_chat("x" * 24, True, "100", "it", "IT")
            self.assertEqual(call.call_args.args[1]["currentPlayerState"]["playerOffsetMs"], "100")
        self.assertEqual((chat["items"][0]["offsetMs"], chat["items"][0]["text"]), (234, "OK"))
        self.assertEqual((chat["waitMs"], chat["next"]), (20000, "more"))

    def test_live_window_without_history(self):
        text = "#EXTM3U\n#EXTINF:1.0,\nhttps://rr1.googlevideo.com/videoplayback/sq/10000/goap/x"
        out = ts.live_window(text, "abcdefghijk", "301", back=False)
        self.assertNotIn("/api/p/live/q/", out)
        self.assertEqual(out.count("#EXTINF:"), ts.LIVE_WINDOW)

    def test_size_lookup_uses_exact_format_and_track(self):
        url = "/companion/sabr?track=2"
        formats = [{"itag": "4", "url": url + "a", "clen": 12}, {"itag": 4, "url": url, "contentLength": "9"}]
        with patch.object(ts, "_video_json", return_value={"adaptiveFormats": formats}):
            self.assertEqual(ts.eng_format_size("abcdefghijk", "4", url), 9)
            self.assertIsNone(ts.eng_format_size("abcdefghijk", "5", url))

    def test_expired_address_recovers_only_if_size_is_unchanged(self):
        url = "https://example.test/?clen=4"
        with tempfile.TemporaryDirectory() as d:
            for status, length in ((403, 4), (410, 4), (403, 5)):
                path = Path(d) / "segment"
                error = urllib.error.HTTPError(url, status, "expired", {}, None)
                with patch.object(ts, "eng_format_url", side_effect=[url, url[:-1] + str(length) + "&new=1"]), \
                     patch.object(ts, "gv_open", side_effect=[error, io.BytesIO(b"abcd")]) as fetch:
                    if length != 4:
                        with self.assertRaisesRegex(IOError, "stream changed"):
                            ts._ytdl_part("abcdefghijk", "4", path, {})
                        self.assertEqual(fetch.call_count, 1)
                    else:
                        ts._ytdl_part("abcdefghijk", "4", path, {})
                        self.assertEqual(path.read_bytes(), b"abcd")
                        self.assertIn("new=1", fetch.call_args.args[0])

    def test_explicit_audio_track_never_switches_after_expiry(self):
        url = "https://example.test/?clen=4"
        error = urllib.error.HTTPError(url, 403, "expired", {}, None)
        with tempfile.TemporaryDirectory() as d, patch.object(ts, "eng_format_url") as address, \
             patch.object(ts, "gv_open", side_effect=error):
            with self.assertRaisesRegex(IOError, "refused"):
                ts._ytdl_part("abcdefghijk", "4", Path(d) / "audio", {}, url)
            address.assert_not_called()
