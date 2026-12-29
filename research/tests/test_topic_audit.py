"""Audit logic must remain testable without downloading a model in server CI."""

from unittest import TestCase

from research.taxonomy.topic_audit import DROP, KEEP, MANUAL, REVIEW, decide, report
from research.taxonomy.topic_contexts import contexts


def topic(word, **kwargs):
    return dict(word=word, edited=False, paused=False, score=0.1) | kwargs


class TopicAudit(TestCase):
    def test_duplicates_and_whole_phrases(self):
        rows = [topic("intelligenza artificiale"), topic("arte")]
        history = [dict(id="a", title="Intelligenza artificiale ed altre carte")] * 2
        data = contexts(rows, history)
        self.assertEqual(data["videos"], 1)
        self.assertEqual([r["matches"] for r in rows], [1, 0])

    def test_manual_choice_and_ambiguity(self):
        for key in ["edited", "paused"]:
            self.assertEqual(
                decide(topic("analizziamo", **{key: True}), ["VERB"] * 2, "analizzare")[0], MANUAL
            )
        self.assertEqual(decide(topic("successo"), ["NOUN", "VERB"])[0], REVIEW)
        self.assertEqual(decide(topic("fallout"), ["PROPN"])[0], KEEP)
        self.assertEqual(decide(topic("impedire"), [], "impedire")[0], REVIEW)

    def test_false_positives_need_independent_confirmation(self):
        for word, tag in [("cantiere", "VERB"), ("nerd", "DET"), ("dndita", "VERB")]:
            self.assertEqual(decide(topic(word), [tag] * 6)[0], REVIEW)
        self.assertEqual(decide(topic("analizziamo"), ["VERB"], "analizzare")[0], REVIEW)
        self.assertEqual(decide(topic("analizziamo"), ["VERB"] * 2, "analizzare")[0], DROP)

    def test_escape_and_omit_original_titles(self):
        item = topic(
            "<script>bad()</script>",
            samples=["private"],
            matches=1,
            action=REVIEW,
            reason="test",
            labels="nome",
            lemma="",
        )
        page = report(dict(choices=[item], videos=1), 1, "test")
        self.assertNotIn("<script>bad()", page)
        self.assertNotIn("private", page)
        self.assertIn("&lt;script&gt;", page)
