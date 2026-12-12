"""Automatic Italian topics, including suggestions learned before the filter."""
import unittest
from pathlib import Path

import test_formats


class ItalianTopics(unittest.TestCase):
    setUp = test_formats.FormatTests.setUp
    profile = test_formats.FormatTests.profile

    def test_title_articles_prepositions_pronouns_auxiliaries_and_case(self):
        s = self.s
        self.assertEqual(s._rec_words("Noi siamo gli autori dell’impresa e tu devi avere una strategia"),
                         ["autori", "impresa", "strategia"])
        self.assertEqual(s._rec_words("Hai detto ai tuoi amici che l’AI sarà nel cinema"),
                         ["detto", "amici", "ai", "cinema"])
        self.assertEqual(s._rec_words("Sono stati loro? Dalle stelle alle stelle!"), ["stelle"])
        self.assertEqual(s._rec_words("Lei avrebbe dovuto dirlo: io e lui"), ["dirlo"])
        self.assertEqual(s._rec_words("Eravamo fra i primi: Torino, devoluzione e calcio"), ["primi", "torino", "devoluzione", "calcio"])

    def test_tags_do_not_reintroduce_filtered_words(self):
        self.assertEqual(self.s._sh_tokens("#siamo #Devi! #pasta #AI", ["del", "IO", "coppa del mondo", "ai"]),
                         ["coppa del mondo", "pasta", "ai"])

    def test_takeout_and_live_learning(self):
        s = self.s
        rows = [(str(i).zfill(11), self.cid, "Devi vedere: siamo nella vigna #abbiamo") for i in range(5)]
        history, _ = s._rec_prior(rows, self.lib)
        self.assertIn("vigna", history["long"]["kw"])
        self.assertFalse({"devi", "siamo", "nella", "abbiamo"} & history["long"]["kw"].keys())
        for kind in ("short", "long"):
            status, reply = s.rec_signal(dict(kind=kind, id="1" * 11, authorId=self.cid, watched=20,
                                               len=25 if kind == "short" else 600,
                                               title="Devi essere forte #loro", keywords=["abbiamo", "pasta"]))
            self.assertEqual(status, 200)
            self.assertEqual(reply["applied"], 1)
            live = s._sh_load()[s.FORMAT_KEY][kind]["kw"]
            self.assertIn("forte", live)
            self.assertFalse({"devi", "essere", "loro", "abbiamo"} & live.keys())

    def test_previous_scores_cleaned_in_all_profiles_manual_choices_remain(self):
        s = self.s
        d = s._sh_load()
        profiles = d[s.FORMAT_KEY]
        d["kw"] = {"siamo": 4.0, "vino": 1.0}
        profiles["long"]["kw"] = {"dalle": 2.0, "siamo": 3.0}
        profiles["short"]["kw"] = {"devi": 2.0}
        profiles["history"]["long"]["kw"].update({"dovete": 2.0})
        profiles["history"]["short"]["kw"].update({"avuto": 1.0})
        personal = s._personal_init(d)
        personal["long"] = {"siamo": 1, "coppa del mondo": 3}
        personal["short"] = {"noi": None}
        s.jsave(s._shorts_file(), d)
        path = Path(s._shorts_file())
        original = path.read_bytes()
        choices = s.rec_get()[1]["personal"]["choices"]
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(set(self.profile("long")["kw"]), {"pasta", "siamo", "coppa del mondo"})
        self.assertFalse({"siamo", "dovete", "dalle", "devi", "avuto"} & self.profile("short")["kw"].keys())
        self.assertEqual([x["word"] for x in choices["short"] if x["paused"]], ["noi"])
        self.assertTrue(next(x["edited"] for x in choices["long"] if x["word"] == "siamo"))
        self.assertEqual(s._sh_load()["kw"], {"vino": 1.0})
        self.assertNotIn("siamo", self.profile("long")["query_kw"])
        self.assertEqual(s.rec_set({"personal": {"action": "more", "kind": "long", "word": "siamo"}})[0], 200)
        saved = s.jload(str(path), {})
        self.assertNotIn("siamo", saved["kw"])
        self.assertEqual(saved[s.PERSONAL_SCOPE]["long"]["siamo"], 2)
        self.assertIn(self.cid, self.profile("long")["ch"])

    def test_old_devices_and_backup_cannot_restore_noise(self):
        s = self.s
        imported = {"kw": {"Siamo": 1, "avrei": 2, "calcio": 2, "ai": 2}}
        self.assertEqual(s._shorts_import(imported)["kw"], {"calcio": 2, "ai": 2})
        code, result = s.rec_merge(imported)
        self.assertEqual(code, 200)
        self.assertEqual(result["added"]["keywords"], 2)
        self.assertEqual(s._sh_load()["kw"], {"calcio": 1, "ai": 1})
