"""Offline regression tests for replay, downloads and live streaming."""
import io
import tempfile
import threading
import time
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


class DashStartup(unittest.TestCase):
    @staticmethod
    def track(kind, tag, ready=False):
        track = dict(type=kind + "/mp4", itag=tag, url="/fake/" + tag)
        if ready:
            track.update(init="0-7", index="8-15")
        return track

    def test_indexed_pair_does_not_wait_for_optional_tracks(self):
        tracks = [self.track("audio", "a", True), self.track("video", "v", True),
                  self.track("video", "slow")]
        with patch.object(ts, "_video_json", return_value={"adaptiveFormats": tracks}), \
                patch.object(ts, "gv_open") as fetch:
            result = ts.dash_mpd("synthetic")
            fetch.assert_not_called()
        self.assertIn('id="a"', result)
        self.assertIn('id="v"', result)
        self.assertNotIn("slow", result)

    def test_isolated_probe_compares_ranges_and_does_not_print_urls(self):
        from contextlib import redirect_stdout
        from scripts import probe_dash_cache as probe

        def fake_fetch(url, headers, timeout):
            self.assertEqual(headers["Range"], "bytes=8-15")
            response = io.BytesIO(b"abcdefgh")
            response.status = 206
            response.headers = {"Content-Range": "bytes 8-15/100"}
            return response

        def source(token):
            return {"adaptiveFormats": [
                dict(self.track(kind, tag, True), url=f"https://rr1.googlevideo.com/videoplayback?sig={token}")
                for kind, tag in [("audio", "140"), ("video", "399")]]}

        output = io.StringIO()
        with patch.object(probe, "snapshot", side_effect=[time.time() - 4915, time.time()]), \
                patch.object(probe.time, "sleep"), patch.object(ts, "gv_fetch", side_effect=fake_fetch) as fetch, \
                patch.object(ts, "_video_json", side_effect=[source("secret"), source("new")]), redirect_stdout(output):
            self.assertTrue(probe.compare(ts, "abcdefghijk", 4915))
            self.assertEqual(fetch.call_count, 4)
        self.assertNotIn("secret", output.getvalue())
        self.assertNotIn("googlevideo", output.getvalue())
        self.assertEqual(output.getvalue().count("same_index True"), 2)

    def test_confirmed_video_does_not_probe_avc_even_when_audio_needs_work(self):
        for mime, tag in [('video/mp4; codecs="av01.0.08M.08"', "399"),
                          ('video/webm; codecs="vp9"', "248"),
                          ('video/webm; codecs="vp09.00.41.08"', "247")]:
            for audio_ready in (True, False):
                with self.subTest(mime=mime, audio_ready=audio_ready):
                    tracks = [self.track("audio", "140", audio_ready),
                              dict(self.track("video", tag, True), type=mime),
                              dict(self.track("video", "137"), type='video/mp4; codecs="avc1.640028"')]
                    with patch.object(ts, "_video_json", return_value={"adaptiveFormats": tracks}), \
                            patch.object(ts, "_read_ranges", return_value=("0-7", "8-15")) as probe:
                        result = ts.dash_mpd("synthetic", ready_itag=tag)
                    self.assertEqual([c.args[0] for c in probe.call_args_list],
                                     [] if audio_ready else ["/fake/140"])
                    self.assertIn(f'id="{tag}"', result)
                    self.assertIn('id="140"', result)
                    self.assertNotIn('id="137"', result)

    def test_ready_av1_keeps_already_indexed_avc(self):
        tracks = [self.track("audio", "140", True),
                  dict(self.track("video", "399", True), type='video/mp4; codecs="av01.0.08M.08"'),
                  dict(self.track("video", "137", True), type='video/mp4; codecs="avc1.640028"')]
        with patch.object(ts, "_video_json", return_value={"adaptiveFormats": tracks}), \
                patch.object(ts, "_read_ranges") as probe:
            result = ts.dash_mpd("synthetic", ready_itag="399")
            probe.assert_not_called()
        self.assertIn("avc1.640028", result)
        self.assertIn("av01.0.08M.08", result)

    def test_stale_or_invalid_ready_tag_does_not_suppress_avc(self):
        for tag in ("140", "137", "399", "999", "248,399"):
            tracks = [self.track("audio", "140", True),
                      dict(self.track("video", "248", True), type='video/webm; codecs="vp9"'),
                      dict(self.track("video", "399"), type='video/mp4; codecs="av01.0.08M.08"'),
                      dict(self.track("video", "137"), type='video/mp4; codecs="avc1.640028"')]
            with patch.object(ts, "_read_ranges", return_value=("0-7", "8-15")) as probe:
                ts._dash_ranges(tracks, ready_itag=tag)
            probe.assert_called_once()
            self.assertEqual(probe.call_args.args[0], "/fake/137")

    def test_dash_handler_forwards_ready_tag_for_this_request_only(self):
        from unittest.mock import Mock
        handler = Mock()
        handler.qs.side_effect = [{"ready": "248"}, {}]
        with patch.object(ts, "dash_mpd", return_value="<MPD/>") as build:
            ts.H.dash(handler, "/dash/abcdefghijk.mpd")
            build.assert_called_with("abcdefghijk", ready_itag="248", diagnostics={})
            ts.H.dash(handler, "/dash/abcdefghijk.mpd")
            build.assert_called_with("abcdefghijk", ready_itag=None, diagnostics={})

    def test_dash_reports_the_copy_used_even_if_refresh_finishes_during_build(self):
        import json
        from unittest.mock import Mock

        full = "/api/v1/videos/abcdefghijk?hl=it"
        fast = full + "&fast=1"
        def body(tag):
            return json.dumps({"adaptiveFormats": [self.track("video", tag, True)]}).encode()

        cache = {full: (5085, 200, body("old")), fast: (9999, 200, body("quick"))}
        def refresh(*args):
            cache[full] = (10000, 200, body("fresh"))

        with patch.object(ts.time, "time", return_value=10000), patch.object(ts, "vid_cache", cache), \
                patch.object(ts, "_dash_ranges", side_effect=refresh), \
                patch.object(ts, "vid_fetch_once", return_value=(200, body("cold"))) as fetch:
            for expected, age in [("old", "4915"), ("fresh", "0"), ("quick", "1"), ("cold", "miss")]:
                handler = Mock()
                ts.H.dash(handler, "/dash/abcdefghijk.mpd")
                handler.send_header.assert_any_call("X-Video-Cache-Age", age)
                self.assertIn(f'id="{expected}"', handler.wfile.write.call_args.args[0].decode())
                if expected == "fresh":
                    cache[full] = (10000 - ts.VID_STALE, 200, body("expired"))
                if expected == "quick":
                    cache.clear()
            fetch.assert_called_once_with("/api/v1/videos/abcdefghijk")

    def test_indexed_av1_does_not_hide_unindexed_h264(self):
        for codec in ("avc1.640028", "avc3.4d401f"):
            with self.subTest(codec=codec):
                tracks = [self.track("audio", "140", True),
                          dict(self.track("video", "399", True), type='video/mp4; codecs="av01.0.08M.08"'),
                          dict(self.track("video", "137"), type=f'video/mp4; codecs="{codec}"')]
                with patch.object(ts, "_video_json", return_value={"adaptiveFormats": tracks}), \
                        patch.object(ts, "gv_open", return_value=io.BytesIO(b"\0\0\0\10moov\0\0\0\10sidx")) as fetch:
                    result = ts.dash_mpd("synthetic")
                self.assertIn(codec, result)
                self.assertIn("av01.0.08M.08", result)
                self.assertEqual(fetch.call_count, 1)
                self.assertEqual(fetch.call_args.args[0], "/fake/137")

    def test_optional_avc_timeout_preserves_existing_audio_and_video(self):
        tracks = [self.track("audio", "140", True), self.track("video", "399", True),
                  dict(self.track("video", "137"), encoding="h264")]
        with patch.object(ts, "_video_json", return_value={"adaptiveFormats": tracks}), \
                patch.object(ts, "_read_ranges", side_effect=TimeoutError()) as probe:
            result = ts.dash_mpd("synthetic")
            probe.assert_called_once()
        self.assertIn('id="140"', result)
        self.assertIn('id="399"', result)
        self.assertNotIn('id="137"', result)

    def test_optional_avc_wait_deadline_keeps_indexed_vp9(self):
        tracks = [self.track("audio", "140", True),
                  dict(self.track("video", "248", True), type='video/webm; codecs="vp9"'),
                  dict(self.track("video", "137"), type='video/mp4; codecs="avc1.640028"')]
        with patch.object(ts, "_video_json", return_value={"adaptiveFormats": tracks}), \
                patch.object(ts, "_read_ranges", return_value=None), \
                patch.object(ts, "_range_wait", return_value=(set(), set())) as wait:
            result = ts.dash_mpd("synthetic")
            wait.assert_called_once()
        self.assertIn('id="140"', result)
        self.assertIn('id="248"', result)
        self.assertNotIn('id="137"', result)

    def test_indexed_h264_skips_further_probes(self):
        tracks = [self.track("audio", "140", True),
                  dict(self.track("video", "137", True), encoding="h264"),
                  dict(self.track("video", "136"), type='video/mp4; codecs="avc1.4d401f"')]
        with patch.object(ts, "_read_ranges") as probe:
            ts._dash_ranges(tracks)
            probe.assert_not_called()

    def test_audio_beyond_first_24_formats_is_not_starved(self):
        tracks = [self.track("video", str(i)) for i in range(25)] + [self.track("audio", "a")]
        head = b"\0\0\0\10moov\0\0\0\10sidx"
        def fetch(url, byte_range, timeout):
            self.assertEqual(byte_range, "bytes=0-262143")
            self.assertLessEqual(timeout, ts.DASH_RANGE_BUDGET)
            return io.BytesIO(head)
        with patch.object(ts, "gv_open", side_effect=fetch):
            ts._dash_ranges(tracks)
        self.assertEqual(tracks[-1]["index"], "8-15")
        self.assertTrue(any(f.get("init") == "0-7" for f in tracks[:-1]))

    def test_deadline_does_not_join_or_accept_late_results(self):
        gate, done = threading.Event(), threading.Event()
        def slow(*args):
            gate.wait(2)
            done.set()
            return ("0-7", "8-15")
        tracks = [self.track("audio", "a", True), self.track("video", "v")]
        try:
            with patch.object(ts, "DASH_RANGE_BUDGET", .05), patch.object(ts, "_read_ranges", slow):
                start = time.monotonic()
                with self.assertRaises(TimeoutError):
                    ts._dash_ranges(tracks)
                self.assertLess(time.monotonic() - start, 1)
        finally:
            gate.set()
        self.assertTrue(done.wait(1))
        self.assertNotIn("index", tracks[1])

    def test_timeout_and_unusable_tracks_have_different_responses(self):
        from unittest.mock import Mock
        tracks = [self.track("video", "v", True), self.track("audio", "a")]
        for error, expected in [(TimeoutError(), 504), (ValueError(), 502)]:
            handler = Mock()
            with patch.object(ts, "_video_json", return_value={"adaptiveFormats": tracks}), \
                    patch.object(ts, "_read_ranges", side_effect=error):
                ts.H.dash(handler, "/dash/abcdefghijk.mpd")
            self.assertEqual(handler.send.call_args.args[0], expected)

    def test_expired_wait_before_clock_tick_is_a_timeout(self):
        tracks = [self.track("video", "v")]
        with patch.object(ts, "_read_ranges", return_value=None), \
                patch.object(ts, "_range_wait", return_value=(set(), set())):
            with self.assertRaises(TimeoutError):
                ts._dash_ranges(tracks)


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
