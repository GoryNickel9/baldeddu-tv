import time
import unittest
from unittest.mock import Mock, patch
from test_formats import FormatTests as _Base


class RefreshTests(unittest.TestCase):
    setUp = _Base.setUp
    profile = _Base.profile

    def test_player_recovers_missing_history_without_faking_progress(self):
        s = self.s
        vid = "abcdefghijk"
        event = dict(kind="long", id=vid, title="Example", authorId=self.cid, watched=44,
                     len=90, ev="play1", ensureHistory=True, at=int(time.time()))
        self.assertEqual(s.rec_signal(event)[1]["applied"], 1)
        self.assertEqual(s.rec_signal(event)[1]["dup"], 1)
        lib = s._yt_load()
        self.assertEqual([x["id"] for x in lib["hist"]], [vid])
        self.assertEqual(lib["hist"][0]["authorId"], self.cid)
        self.assertNotIn(vid, lib["pos"])
        self.assertEqual(s.ytlib_query("/yt/pos", {"ids": vid, "history": "1"})["history"], [vid])
        view = s._home_view(lib)
        s._mix_filter(lib, view, [[{"id": vid}]])
        self.assertIn(vid, view["skip"])
        s.ytlib_post("/yt/watched", {"id": vid, "watched": False})
        s.rec_signal(dict(event, ev="late"))
        self.assertEqual(s._yt_load()["hist"], [])

    def test_learning_alone_does_not_restore_history(self):
        s = self.s
        event = dict(kind="long", id="abcdefghijk", title="Example", authorId=self.cid, watched=44, len=90)
        s.rec_signal(event)
        s.rec_signal(dict(event, ensureHistory=True, watched=0, liked=True))
        s.rec_signal(dict(event, ensureHistory=True, kind="short"))
        s.rec_signal({"events": [dict(event, ensureHistory=True)]})
        self.assertEqual(s._yt_load()["hist"], [])

    def test_thumbnail_error_cache_and_saturation(self):
        s = self.s
        for code, policy in [(200, "public, max-age=86400"), (502, "no-store"), (404, "no-store")]:
            handler = Mock()
            with patch.object(s, "eng_img", return_value=(code, "image/jpeg", b"")):
                s.H.image(handler)
            handler.send_header.assert_any_call("Cache-Control", policy)
        srv = object.__new__(s.Server)
        srv.slots = Mock()
        srv.slots.acquire.return_value = False
        req = Mock()
        srv.process_request(req, None)
        response = req.sendall.call_args.args[0]
        self.assertIn(b"503 Service Unavailable", response)
        self.assertIn(b"Cache-Control: no-store", response)

    def test_retention_replay_and_reset(self):
        s = self.s
        first, second = "aaaaaaaaaaa", "bbbbbbbbbbb"
        with patch.object(s, "HIST_MAX", 1):
            for vid in (first, second):
                self.assertEqual(s.ytlib_post("/yt/watched", {"id": vid, "watched": True})[0], 200)
        s.ytlib_post("/yt/pos/del", {"all": True})
        s.ytlib_post("/yt/pos", {"id": first, "t": 22, "len": 200})
        query = {"history": "1", "ids": first + "," + second}
        self.assertEqual(set(s.ytlib_query("/yt/pos", query)["history"]), {first, second})
        lib = s._yt_load()
        view = s._home_view(lib)
        s._mix_filter(lib, view, [[{"id": first}, {"id": second}]])
        self.assertTrue({first, second} <= view["skip"])
        s._req.user = "separate"
        self.assertEqual(s.ytlib_query("/yt/pos", query)["history"], [])
        s._req.user = "example"
        s.ytlib_post("/yt/watched", {"id": first, "watched": False})
        self.assertEqual(s.ytlib_query("/yt/pos", query)["history"], [second])
        s.ytlib_post("/yt/hist/del", {"all": True})
        self.assertEqual(s.ytlib_query("/yt/pos", query)["history"], [])

    def test_legacy_positions_without_metadata(self):
        s = self.s
        vid = "aaaaaaaaaaa"
        for sec in (90, 15):
            s.ytlib_post("/yt/pos", dict(id=vid, t=sec, len=100))
        s.ytlib_post("/yt/pos/del", {"all": True})
        self.assertEqual(s._takeout_index(check=[vid]), {vid})

    def test_existing_position_cleared_without_forgetting_completion(self):
        s = self.s
        done, started = "aaaaaaaaaaa", "bbbbbbbbbbb"
        s.jsave(s._ytlib_file(), {"pos": {done: [91, 100, 1], started: [20, 100, 2]}})
        s.ytlib_post("/yt/pos/del", {"ids": [done, started]})
        self.assertEqual(s._takeout_index(check=[done, started]), {done})

    def test_expansion_uses_new_seeds_and_respects_disabled_sources(self):
        s = self.s
        ids = [str(i).zfill(11) for i in range(12)]
        fresh = "newvideo001"
        s.jsave(s._ytlib_file(), {"hist": [{"id": vid} for vid in ids]})

        def related(vid, hl, region):
            return [{"id": i, "authorId": self.cid, "title": "pasta"} for i in (vid, fresh)] if vid == ids[2] else []

        with patch.object(s, "ytlib_query", return_value={"items": []}), \
                patch.object(s, "_home_chan", return_value=[]), \
                patch.object(s, "_home_search", return_value=[]), \
                patch.object(s, "_home_rel", side_effect=related) as fetch:
            for args in ({"reserve": "1", "rel": "0"}, {"reserve": "99"}, {"reserve": "1"}):
                code, payload = s.home_next(dict(args, trend="0"))
                self.assertEqual(code, 200, payload)
                expected = [fresh] if args == {"reserve": "1"} else []
                self.assertEqual([v["id"] for v in payload["items"]], expected)
                if "rel" in args:
                    fetch.assert_not_called()
            self.assertEqual({call.args[0] for call in fetch.call_args_list}, set(ids[:4]))


del _Base
