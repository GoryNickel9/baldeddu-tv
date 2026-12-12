"""Format attribution and isolated, opt-in history rebuilds. All account data is synthetic."""
import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import test_formats


class TakeoutFormats(unittest.TestCase):
    setUp = test_formats.FormatTests.setUp
    profile = test_formats.FormatTests.profile

    def cell(self, key, *, path="watch?v=", site="www", product="YouTube", title="Pasta", channel=None):
        return (f'<div class="header-cell mdl-cell"><p>{product}<br></p></div>'
                '<div class="content-cell mdl-cell mdl-typography--body-1">Hai guardato '
                f'<a href="https://{site}.youtube.com/{path}{key * 11}">{title}</a><br>'
                f'<a href="https://www.youtube.com/channel/{channel or self.cid}">Canale</a></div>')

    def test_html_video_window_excludes_music_keeps_all_watched_ids(self):
        s = self.s
        text = (self.cell("a", product="YouTube Music") + self.cell("b", site="music")
                + self.cell("c", path="shorts/") + self.cell("d", title="YouTube Music &amp; podcast")
                + self.cell("e", title="Notizie #Shorts") + self.cell("f"))
        with patch.object(s, "HIST_MAX", 3), patch.object(s, "REC_HISTORY_LIMIT", 3):
            preview = s.ytlib_import({"text": text, "dry": True})[1]
            self.assertEqual([x["id"] for x in preview["hist"]], [i * 11 for i in "cde"])
            self.assertEqual([s._yt_kind(x) for x in preview["hist"]], ["short", "long", "short"])
            self.assertEqual(preview["hist"][1]["title"], "YouTube Music & podcast")
            self.assertEqual(len(s._takeout_rebuild_rows(text)), 3)
            self.assertFalse(Path(s._ytlib_file() + ".takeout.sqlite3").exists())
            with patch.object(s, "_yt_import_fill"):
                self.assertEqual(s.ytlib_import({"text": text, "takeoutIds": "g" * 11})[1]["hist"], 3)
                self.assertEqual(s.ytlib_import({"text": text})[1]["hist"], 0)
        ids = [i * 11 for i in "abcdefg"]
        self.assertEqual(s.ytlib_query("/yt/pos", {"ids": ",".join(ids), "history": "1"})["history"], ids)
        self.assertEqual(len(s._yt_load()["hist"]), 3)

    def test_json_provenance_and_music_only_index(self):
        s = self.s
        def watch(key, **data):
            return dict(titleUrl="https://www.youtube.com/watch?list=q&v=" + key * 11, title="Hai guardato Pasta", **data)

        data = [watch("a", header="YouTube Music"), watch("b", products=["YouTube Music"]),
                {"titleUrl": "https://music.youtube.com/watch?v=" + "c" * 11}]
        with patch.object(s, "_yt_import_fill"):
            self.assertEqual(s.ytlib_import({"text": json.dumps(data)})[1]["hist"], 0)
        self.assertEqual(s._takeout_index(check=["a" * 11, "b" * 11, "c" * 11]), {i * 11 for i in "abc"})
        data.extend([watch("d", genre="Music"), {"titleUrl": "https://youtube.com/shorts/" + "e" * 11 + "?feature=share"},
                     watch("f", isShorts=True), {"titleUrl": "https://youtu.be/" + "g" * 11},
                     {"titleUrl": "https://example.com/watch?v=" + "h" * 11}, None])
        parsed = s.ytlib_parse_import(json.dumps(data))
        self.assertEqual([s._yt_kind(v) for v in parsed["hist"]], ["long", "short", "short", "long"])
        self.assertEqual(parsed["hist"][0]["title"], "Pasta")
        self.assertEqual([r["id"] for r in s._takeout_rebuild_rows(json.dumps(data))], [i * 11 for i in "defg"])

    def test_history_and_export_project_existing_short_evidence_without_mutation(self):
        s = self.s
        for key, flags in (("x", {}), ("a", {"short": True}), ("b", {"music": True}), ("c", {}), ("d", {}),
                           ("e", {"title": "Cucina #ytshorts"})):
            vid = key * 11
            meta = dict(len=40, **flags)
            s.ytlib_post("/yt/pos", dict(id=vid, t=10, len=40, meta=meta))
        state = s._sh_load()
        state["seen"]["c" * 11] = 12345
        s.jsave(s._shorts_file(), state)
        s.yt_feed["items"][self.cid] = [dict(id="d" * 11, short=True)]
        original = Path(s._ytlib_file()).read_bytes()
        for hist in (s.ytlib_query("/yt/hist", {})["items"], json.loads(s.ytlib_export("tubehaus")[2])["hist"]):
            self.assertEqual({h["id"] for h in hist if h.get("short")}, {i * 11 for i in "acde"})
            self.assertEqual({h["id"] for h in hist if h.get("music")}, {"b" * 11})
        view = s._home_view(s._yt_load(), state["seen"])
        self.assertEqual(view["recent"], ["x" * 11])
        self.assertEqual(view["started"], {"x" * 11})
        self.assertEqual(Path(s._ytlib_file()).read_bytes(), original)
        self.assertEqual(len(s._yt_load()["pos"]), 6)

    def test_no_music_cross_format_or_duration_only_learning(self):
        s = self.s
        s.rec_reset()
        event = dict(kind="long", id="a" * 11, authorId=self.alt, watched=39, len=40, title="Torino")
        for extra in (dict(music=True), dict(url="https://music.youtube.com/watch?v=" + "a" * 11)):
            self.assertEqual(s.rec_signal(dict(event, **extra))[1]["skipped"], 1)
        self.assertFalse(s._sh_load()["kw"])
        self.assertEqual(s.rec_signal(dict(event, genre="Music"))[1]["applied"], 1)
        self.assertIn("torino", self.profile("long")["kw"])
        self.assertFalse(self.profile("short")["kw"])
        self.assertEqual(s.rec_signal(dict(event, id="b" * 11, short=True, title="Palermo"))[1]["applied"], 1)
        self.assertIn("palermo", self.profile("short")["kw"])
        self.assertNotIn("palermo", self.profile("long")["kw"])
        self.assertIsNone(s._sh_item(event, "kw"))
        self.assertIsNotNone(s._sh_item(dict(event, short=True), "kw"))
        self.assertIsNotNone(s._home_item(event, "kw"))
        self.assertIsNone(s._home_item(dict(event, music=True), "kw"))
        old = s._sh_load()
        old.pop(s.FORMAT_KEY)
        separated = s._rec_initial(old, {})
        self.assertEqual(separated["kw"], old["kw"])
        for kind in ("short", "long"):
            self.assertFalse(s._format_for(separated, kind)["kw"])
            self.assertFalse(s._format_for(separated, kind)["ch"])

    def test_rebuild_keeps_age_profiles_manual_choices_history_and_watched_index(self):
        s = self.s
        text = ("".join(self.cell(k, site="music") for k in "abc")
                + "".join(self.cell(k, channel=self.alt, title="Torino") for k in "def")
                + "".join(self.cell(k, path="shorts/", title="Milano") for k in "ghi")
                + self.cell("i", title="Repeated") + self.cell("z", title="Unrelated"))
        rows = s._takeout_rebuild_rows(text)
        self.assertEqual([r["id"] for r in rows], [k * 11 for k in "defghiiz"])
        self.assertFalse(any("at" in r or "author" in r for r in rows))
        s.jsave(s._ytlib_file(), {"hist": [{"id": k * 11} for k in "abcdefg"]})
        s._takeout_index(add=["h" * 11, "i" * 11])
        s.rec_signal(dict(kind="long", id="j" * 11, title="Firenze", watched=260, len=270))
        raw = s._sh_load()
        raw[s.PERSONAL_SCOPE] = {"long": {"siamo": 3}, "short": {"cucina": None}}
        raw[s.FORMAT_KEY]["at"] = 1_722_000_000
        raw["kw"]["siamo"] = 1  # unrelated legacy data must not be rewritten by migration
        s.jsave(s._shorts_file(), raw)
        paths = [Path(s._ytlib_file()), Path(s._ytlib_file() + ".takeout.sqlite3"), Path(s._shorts_file())]
        before = [p.read_bytes() for p in paths]
        result = s._rec_rebuild_history(rows)
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["matched"], 7)
        self.assertEqual(result["views"], {"long": 3, "short": 3})
        self.assertEqual([p.read_bytes() for p in paths], before)
        with self.assertRaises(ValueError):
            s._rec_rebuild_history(rows, dry_run=False, expected="stale")
        s._rec_rebuild_history(rows, dry_run=False, expected=result["revision"])
        self.assertEqual([p.read_bytes() for p in paths[:2]], before[:2])
        saved = s.jload(s._shorts_file(), {})
        history = saved[s.FORMAT_KEY]["history"]
        self.assertEqual(set(history["long"]["ch"]), {self.alt})
        self.assertEqual(set(history["long"]["kw"]), {"torino"})
        self.assertEqual(set(history["short"]["kw"]), {"milano"})
        expected = copy.deepcopy(raw)
        expected[s.FORMAT_KEY]["history"] = history
        self.assertEqual(saved, expected)
        self.assertFalse(s._rec_rebuild_history(rows)["changed"])

    def test_rebuild_requires_an_existing_matching_opted_in_account(self):
        s = self.s
        rows = s._takeout_rebuild_rows(self.cell("a"))
        with self.assertRaises(ValueError):
            s._rec_rebuild_history(rows)  # unrelated account
        s.jsave(s._ytlib_file(), {"hist": [{"id": "a" * 11}]})
        with self.assertRaises(ValueError):
            s._rec_rebuild_history([dict(rows[0], unexpected=True)])
        s.rec_reset()
        with self.assertRaises(ValueError):
            s._rec_rebuild_history(rows)  # no prior
        s._req.user = None
        with self.assertRaises(ValueError):
            s._rec_rebuild_history(rows)
