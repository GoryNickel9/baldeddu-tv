"""Cross-platform vocabulary, its generator and common false positives."""
from pathlib import Path
import subprocess
import sys
import unittest

import test_formats


class InterestLexicon(unittest.TestCase):
    setUp = test_formats.FormatTests.setUp

    def test_mobile_resource_is_current(self):
        root = Path(__file__).resolve().parents[1]
        subprocess.run([sys.executable, str(root / "scripts/build_interest_lexicon.py"), "--check"],
                       cwd=root, check=True)

    def test_regular_irregular_and_pronominal_forms(self):
        for word in ("analizziamo", "analizzarlo", "analizzeranno", "#Parleremmo!", "avrei voluto", "fossimo andati", "ho saputo", "dimmelo",
                     "guardandolo", "iscrivetevi", "iscriversi", "capiscilo", "usciranno",
                     "AMICHE", "mio figlio", "figlie", "papà", "took", "taken", "thinking", "my friends"):
            with self.subTest(word=word):
                self.assertTrue(self.s._rec_generic_interest(word))

    def test_preserve_specific_topics(self):
        for topic in ("analisi", "amici di scuola", "partita", "cooking", "robotica", "la fisica del volo",
                      "cambiamento climatico", "amicus", "intelligenza artificiale"):
            with self.subTest(topic=topic):
                self.assertFalse(self.s._rec_generic_interest(topic))
