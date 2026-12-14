import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import deepseek_pilot as pilot
from scripts.deepseek_sample import sample
from scripts.deepseek_report import report


class PilotTests(unittest.TestCase):
    def test_minimum_data_and_format(self):
        item = dict(id="abcdefghijk", title="Titolo https://example.com/abc", author="Canale",
                    at=123, username="private", kind="long")
        items = [item, item, dict(item, kind="short", id="x"*11), dict(item, kind="music", id="y"*11)]
        self.assertEqual(sample(items, lambda v: v["kind"], 1), [["Titolo", "Canale"]])
        with self.assertRaises(ValueError):
            sample(items, lambda v: v["kind"], 2)

    def test_reorder_and_reject_invalid(self):
        codes = pilot.taxonomy({"categorie": {"Arte": ["Pittura"]}})
        self.assertEqual(pilot.assignments({"risultati": [[2, 0], [1, 1]]}, codes, 2), [1, 0])
        for bad in ([], [[1, 1], [1, 0]], [[2, 9], [1, 1]], [[True, 1], [2, 0]]):
            with self.assertRaises(ValueError):
                pilot.assignments({"risultati": bad}, codes, 2)

    def test_offline_cache_and_spend_guard(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(pilot, "request") as post:
            path = Path(tmp)
            args = (path, "classify", [], 200)
            with self.assertRaises(RuntimeError):
                pilot.query(*args, False)
            post.return_value = dict(choices=[dict(finish_reason="stop", message=dict(content="{}"))],
                                     usage=dict(prompt_tokens=10, completion_tokens=5))
            pilot.query(*args, True)
            pilot.query(*args, False)
            pilot.save(path/"budget.json", pilot.encode({"prior":pilot.LIMIT}))
            with self.assertRaises(RuntimeError):
                pilot.query(path, "new", [], 200, True)
            post.assert_called_once()

    def test_html_escapes_titles(self):
        result = report([["<script>bad()</script>", "a"]], {1: ("Arte", "Pittura")}, [0],
                        dict(input=1, output=1, hit=0))
        self.assertNotIn("<script>bad()", result)
        self.assertIn("&lt;script&gt;", result)
