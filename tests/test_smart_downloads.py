"""Subscription downloads and SABR options, without real accounts or remote media."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from test_server import ts


class SmartDownloads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cid = "UC" + "a" * 22
        self.other = "UC" + "b" * 22
        self.vid = "a" * 11
        self.now = 1800000000
        self.feed = {self.cid: [dict(id=self.vid, title="Example", published=self.now - 200, len=900)]}
        self.cfg = dict(account="alice", enabled=True, removeWatched=True, height=1080, favorites=[self.cid])
        self.enterContext(patch.multiple(ts, STATE=tmp.name, ACCOUNTS=True, PUBLIC_MODE=False,
                                        USERS=str(self.root / "users.json"), SAVED_MAX_GB=50, MAX_HEIGHT=0,
                                        _CFG={"HT_SMART_DOWNLOADS": "1"}, yt_feed={"items": self.feed}, ytdl_jobs={}))
        self.enterContext(patch.object(ts._req, "user", "alice", create=True))
        self.enterContext(patch.dict(ts.os.environ, HT_SMART_DOWNLOADS="", HT_SMART_GB="", HT_SMART_FREE_GB=""))
        self.enterContext(patch.object(ts._smart_disk, "disk_usage", return_value=Mock(free=40 * 10**9)))
        ts.jsave(ts.USERS, {"alice": {}, "bob": {}})
        ts.jsave(ts._ytlib_file(), {"subs": {self.cid: {}, self.other: {}}})
        self.assertEqual(ts.smart_preferences(self.cfg)[0], 200)

    def test_double_opt_in_and_validation(self):
        for cfg in [dict(self.cfg, height=2160), dict(self.cfg, enabled=1), dict(self.cfg, favorites=["../"])]:
            self.assertEqual(ts.smart_preferences(cfg)[0], 400)
        self.assertEqual(ts.smart_preferences(dict(self.cfg, account="bob"))[0], 403)
        with patch.object(ts, "_CFG", {}):
            self.assertNotIn("smart", ts.saved_list())
            self.assertFalse(ts._smart_account(self.now, True))
            self.assertEqual(ts.smart_preferences(self.cfg)[0], 403)
        ts._req.user = "bob"
        self.assertFalse(ts.saved_list()["smart"]["enabled"])
        ts._req.user = None
        self.assertEqual(ts.smart_preferences(self.cfg)[0], 403)
        self.assertNotIn("smart", ts.saved_list())

    def test_candidates_and_takeout(self):
        for i, props in enumerate([{"short": True}, {"live": True}, {"isUpcoming": True}, {"len": 5401},
                                   {"published": self.now - ts._SMART_WINDOW}, {"title": "#shorts"}]):
            row = dict(id=str(i)*11, published=self.now - 10)
            row.update(props)
            self.feed[self.cid].append(row)
        self.feed[self.other] = [dict(id="z"*11, title="Newer", published=self.now)]
        lib = ts._yt_load()
        def ids():
            return [item["id"] for item in ts._smart_candidates(lib, self.cfg, self.now, set())]
        self.assertEqual(ids(), [self.vid, "z"*11])
        with ts.yt_lock:
            ts._takeout_index(add=[self.vid])
        self.assertEqual(ids(), ["z"*11])
        lib["blocked"][self.other] = True
        self.assertEqual(ids(), [])

    def test_rank_is_read_only_and_respects_consent(self):
        self.feed[self.other] = [dict(id="z"*11, title="Newer", published=self.now)]
        cfg = dict(self.cfg, favorites=[])
        for learn, expected in [(True, self.vid), (False, "z"*11)]:
            ts.jsave(ts._shorts_file(), dict(learn=learn, home=True, ch={self.cid: 2}))
            source = Path(ts._shorts_file()).read_bytes()
            ranked = ts._smart_candidates(ts._yt_load(), cfg, self.now, set())
            self.assertEqual(ranked[0]["id"], expected)
            self.assertEqual(Path(ts._shorts_file()).read_bytes(), source)

    def test_storage_and_manual_priority(self):
        self.assertTrue(ts._smart_room(10**9, 2 * 10**9))
        self.assertFalse(ts._smart_room(11 * 10**9, 11 * 10**9))
        self.assertFalse(ts._smart_room(8 * 10**9, 21 * 10**9))
        with patch.object(ts, "SAVED_MAX_GB", 1):
            self.assertFalse(ts._smart_room(2 * 10**9, 4 * 10**9))
        ts.ytdl_jobs["manual"] = dict(status="merge")
        self.assertFalse(ts._smart_account(self.now, True))

    def streams(self):
        def video(h):
            return dict(itag="137", type="video/mp4; codecs=avc1", resolution=str(h)+"p", url="v?clen=4")
        def audio(lang):
            return dict(itag="140", type="audio/mp4; codecs=mp4a", audioTrack=dict(id=lang+".4"), url="a?clen=4")
        return dict(adaptiveFormats=[video(720), video(1080), video(2160), audio("en"), audio("it")], lengthSeconds=500)

    def test_format_and_limits(self):
        data = self.streams()
        self.assertEqual(ts._smart_pick(data, 720)[0], 720)
        self.assertEqual(ts._smart_pick(data, 1080)[2]["audioTrack"]["id"], "it.4")
        for extra in [dict(liveNow=True), dict(isUpcoming=True), dict(short=True), dict(lengthSeconds=5600)]:
            self.assertIsNone(ts._smart_pick(dict(data, **extra), 1080))

    def save(self):
        def merge(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(b"mp4")
        with patch.object(ts, "_video_json", return_value=self.streams()), patch.object(
                ts, "gv_open", side_effect=lambda *a, **k: io.BytesIO(b"data")), patch.object(
                ts.subprocess, "run", side_effect=merge), patch.object(ts.time, "time", return_value=self.now):
            self.assertTrue(ts._smart_account(self.now, True))
            self.assertFalse(ts._smart_account(self.now, True))
        self.assertEqual(ts.saved_list()["items"][0]["id"], self.vid)
        self.assertEqual(Path(ts.saved_file(self.vid)[0]).read_bytes(), b"mp4")

    def test_private_expiry_never_removes_manual_copy(self):
        self.save()
        private = Path(ts.saved_file(self.vid)[0])
        ts._req.user = "bob"
        self.assertEqual(ts.saved_list()["items"], [])
        self.assertIsNone(ts.saved_file(self.vid))
        self.assertEqual(ts.saved_del(dict(id=self.vid, smart=True))[0], 404)
        ts._req.user = "alice"
        manual = self.root / "manual"
        manual.write_bytes(b"manual")
        ts.saved_add(self.vid, str(manual), "mp4", {})
        ts._smart_account(self.now + ts._SMART_WINDOW, False)
        self.assertFalse(private.exists())
        self.assertEqual(Path(ts.saved_file(self.vid)[0]).read_bytes(), b"manual")
        self.assertEqual(ts.saved_del(dict(id=self.vid, smart=True))[0], 404)

    def test_remove_after_watching(self):
        self.save()
        lib = ts._yt_load()
        lib["pos"][self.vid] = [92, 100]
        ts.jsave(ts._ytlib_file(), lib)
        ts._smart_account(self.now + 1, False)
        self.assertIsNone(ts.saved_file(self.vid))

    def test_retry_after_manual_save_interrupts_automatic_transfer(self):
        with patch.object(ts, "_smart_fetch", side_effect=InterruptedError()) as get:
            self.assertTrue(ts._smart_account(self.now, True))
            self.assertFalse(ts._smart_account(self.now + 240, True))
            self.assertTrue(ts._smart_account(self.now + ts._SMART_RETRY, True))
            self.assertEqual(get.call_count, 2)

    def test_rotation_and_expiry_for_other_accounts(self):
        calls = []
        def account(now, download):
            calls.append((ts._req.user, download))
            return download
        with patch.object(ts, "_smart_account", side_effect=account):
            cursor = ts._smart_pass(0)
            ts._smart_pass(cursor)
        self.assertEqual(calls, [("alice", True), ("bob", False), ("bob", True), ("alice", False)])
        self.assertEqual(ts._req.user, "alice")

    def test_chunk_guard_and_changed_length(self):
        with patch.object(ts, "gv_open") as request:
            with self.assertRaises(InterruptedError):
                ts._ytdl_part(self.vid, "137", str(self.root / "part"), {}, "v?clen=4",
                              expected=4, allowed=lambda: False)
            with self.assertRaises(OSError):
                ts._ytdl_part(self.vid, "137", str(self.root / "part"), {}, "v?clen=4", expected=8)
            request.assert_not_called()

    def test_reclaims_only_interrupted_temporary_files(self):
        folder = Path(ts._smart_dir())
        work = folder / "partial-12345678"
        work.mkdir()
        (work / "audio").write_bytes(b"partial")
        (work / "other").write_bytes(b"preserve")
        (folder / "video").write_bytes(b"preserve")
        ts._smart_account(self.now, False)
        self.assertFalse((work / "audio").exists())
        self.assertEqual((work / "other").read_bytes(), b"preserve")
        self.assertTrue((folder / "video").exists())

    def test_expiry_without_manual_save(self):
        self.save()
        self.assertFalse(ts._smart_account(self.now + ts._SMART_WINDOW - 1, False))
        self.assertIsNotNone(ts.saved_file(self.vid))
        self.assertFalse(ts._smart_account(self.now + ts._SMART_WINDOW, False))
        self.assertIsNone(ts.saved_file(self.vid))

    def test_sabr_flags_and_counters(self):
        results = dict(warmed=1, warmErrors=0, fast=2, fallback=1, standard=4)
        ts._CFG["HT_SABR_FAST"] = "1"
        with patch.object(ts, "_sabr", {"ok": True, "proc": True}), patch.object(
                ts.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(results).encode())) as get:
            self.assertEqual(ts._sabr_sample(), results)
            self.assertEqual(json.loads(get.call_args.args[0].data), {"warm": False, "fast": True})
            get.return_value = io.BytesIO(b"{}")
            self.assertIsNone(ts._sabr_sample())
