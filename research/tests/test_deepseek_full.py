import json
from pathlib import Path
import tempfile
import unittest

from scripts.deepseek_full import consolidate, sanitized
from research.taxonomy.taxonomy_report import build, render


class FullAudit(unittest.TestCase):
    def test_metadata_minimisation(self):
        title, creator = sanitized(
            "abcdefghijk",
            ["Titolo abcdefghijk https://example.com x@example.org", "@social Canale"],
        )
        self.assertEqual((title, creator), ("Titolo", "Canale"))

    def test_merge_and_remove_overlap(self):
        tree = consolidate(
            dict(
                categorie={
                    "Geografia e luoghi": ["Mappe"],
                    "Viaggi e turismo": ["Guide"],
                    "Economia e finanza": ["Mercati", "Lavoro e carriere"],
                }
            )
        )
        self.assertIn(("Viaggi e geografia", "Mappe"), tree.values())
        self.assertIn(("Economia e finanza", "Fisco e tasse"), tree.values())
        self.assertNotIn(("Economia e finanza", "Lavoro e carriere"), tree.values())

    def test_channel_identity_and_no_identifiers_in_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = dict(
                history={"secretid001": ["</script>", "Same"], "secretid002": ["Video 2", "Same"]},
                channels=dict(
                    ids={"secretid001": "first", "secretid002": "second"},
                    subs={"first": "Same", "third": "Empty"},
                ),
                initial={"secretid001": 1, "secretid002": 0},
                second={"secretid002": 1},
                metadata={"secretid002": ["Video 2", "Same", "example #shorts"]},
                costs={},
                tree=dict(categorie={"Sport": ["Calcio"]}),
            )
            for k, v in data.items():
                (root / (k + ".json")).write_text(json.dumps(v))
            summary = build(root)
            self.assertEqual(len(summary["names"]), 3)
            self.assertEqual(summary["stats"]["markers"], 1)
            self.assertEqual(summary["stats"]["extra"], 1)
            self.assertNotEqual(summary["rows"][0][1], summary["rows"][1][1])
            page = render(summary)
            self.assertNotIn("secretid", page)
            self.assertNotIn('["</script>"', page)
