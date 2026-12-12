"""Video-only topic filtering through learning, history, ranking and discovery."""
import random
import unittest
from pathlib import Path
from unittest.mock import patch

import test_formats


class VideoTopicPaths(unittest.TestCase):
    setUp = test_formats.FormatTests.setUp
    profile = test_formats.FormatTests.profile

    def signal(self, kind):
        status, response = self.s.rec_signal(dict(
            id="v" * 11, authorId=self.cid, kind=kind, watched=590, len=600,
            title="Guardare astronomia #Vedere #Orione",
            keywords=["Playing", "guardare le stelle", "astronomia"],
        ))
        self.assertEqual(status, 200)
        self.assertEqual(response["applied"], 1)

    def test_live_titles_tags_keywords_and_short_isolation(self):
        s = self.s
        self.signal("long")
        raw = s.jload(s._shorts_file(), {})
        for table in (raw["kw"], raw[s.FORMAT_KEY]["long"]["kw"]):
            self.assertEqual(set(table), {"astronomia", "orione", "guardare le stelle"})
        self.signal("short")
        self.assertTrue({"guardare", "vedere", "playing"} <= self.profile("short")["kw"].keys())
        self.assertEqual(self.profile("long")["query_kw"], raw[s.FORMAT_KEY]["long"]["kw"])

    def test_manual_zero_keeps_both_base_scores_removed_topics_stay_gone(self):
        s = self.s
        state = s._sh_load()
        p = s._personal_init(state)
        p["long"] = {"guardare": 0, "vedere": None}
        p["removed_long"] = ["astronomia", "orione"]
        split = state[s.FORMAT_KEY]
        old = {"guardare": 1.5, "vedere": 1, "playing": 2, "astronomia": 3, "orione": 4}
        for lane in (split, split["history"]):
            for kind in ("long", "short"):
                lane[kind]["kw"] = dict(old)
        s.jsave(s._shorts_file(), state)
        path = Path(s._shorts_file())
        before = path.read_bytes()
        choices = s.rec_get()[1]["personal"]["choices"]["long"]
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual({row["word"]: row["score"] for row in choices}, {"guardare": 3, "vedere": 0})
        self.assertFalse(self.profile("long")["query_kw"])
        self.signal("long")
        saved = s.jload(str(path), {})[s.FORMAT_KEY]
        for lane in (saved, saved["history"]):
            self.assertFalse({"astronomia", "orione", "playing"} & lane["long"]["kw"].keys())
            self.assertEqual(lane["short"]["kw"], old)
        self.assertGreater(saved["long"]["kw"]["guardare"], 1.5)
        self.assertEqual(saved["history"]["long"]["kw"], {"guardare": 1.5, "vedere": 1})
        self.assertEqual(set(self.profile("long")["query_kw"]), {"guardare le stelle"})

    def test_takeout_initial_and_rebuild_exclude_removed_and_keep_manual(self):
        s = self.s
        items = [dict(id=str(i).zfill(11), title="Guardare #Vedere #Orione astronomia",
                      authorId=self.cid, short=i >= 4) for i in range(8)]
        lib = dict(self.lib, subs={})
        prior, counts = s._rec_history_from_items(items, lib, ())
        self.assertEqual(counts, {"short": 4, "long": 4})
        self.assertEqual(set(prior["long"]["kw"]), {"orione", "astronomia"})
        self.assertEqual(set(prior["short"]["kw"]), {"orione", "astronomia", "guardare", "vedere"})
        state = s._sh_load()
        p = s._personal_init(state)
        p["long"] = {"vedere": 0}
        p["removed_long"] = ["astronomia"]
        s.jsave(s._shorts_file(), state)
        s.jsave(s._ytlib_file(), {"hist": items})
        preview = s._rec_rebuild_history(items)
        s._rec_rebuild_history(items, dry_run=False, expected=preview["revision"])
        history = s.jload(s._shorts_file(), {})[s.FORMAT_KEY]["history"]
        self.assertEqual(set(history["long"]["kw"]), {"orione", "vedere"})
        self.assertEqual(history["short"], prior["short"])

    def test_shared_import_excludes_video_queries_without_losing_short_scores(self):
        s = self.s
        s.rec_set({"separateProfiles": False})
        status, _ = s.rec_merge({"kw": {"guardare": 8, "guardare le stelle": 4}})
        self.assertEqual(status, 200)
        self.assertEqual(self.profile("short")["kw"]["guardare"], 4)
        self.assertEqual(self.profile("long")["kw"], {"guardare le stelle": 2})
        self.assertEqual(s.rec_get()[1]["learned"]["keywords"], 1)
        with patch.object(s, "_home_search", return_value=[]) as search:
            s.home_candidates(s._sh_load(), dict(subs={}, blocked={}), [], "IT", "it", rel=False, trend=False)
            search.assert_called_once_with("guardare le stelle", "it", "IT")

    def test_home_suggestions_respect_manual_and_removed_topics(self):
        s = self.s
        state = s._sh_load()
        p = s._personal_init(state)
        p["removed_long"] = ["orione"]
        lib = dict(subs={}, skip=set(), started=set(), blocked={})
        item = dict(id="x" * 11, authorId=self.cid, title="Guardare #Vedere", tags=["orione"], src="trend")

        def reason():
            d = s._format_for(state, "long")
            return s.home_rank(d, lib, [[item]], 1, rnd=random.Random(42))[0]["recReason"]

        self.assertIsNone(reason()["term"])
        p["long"]["guardare"] = 2
        self.assertEqual(reason()["terms"], ["guardare"])
        self.assertEqual(reason()["term"], "guardare")
