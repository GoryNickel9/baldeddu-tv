"""Regression checks with synthetic paths and no access to the private corpus."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research import paths


class ResearchBoundaries(unittest.TestCase):
    def test_unconfigured_experiments_fail_closed(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                paths.require_pi("demo", "aarch64", Path("missing"))
            with self.assertRaises(ValueError):
                paths.monthly_limit()
            with self.assertRaises(ValueError):
                paths.container_name("SERVER")

    def test_wrong_device_or_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            model = root / "model"
            model.write_bytes(b"Raspberry Pi")
            env = dict(
                BTV_RESEARCH_LAB=str(root),
                BTV_RESEARCH_SOURCE=str(paths.SOURCE),
                BTV_RESEARCH_HOST="demo",
            )
            with patch.dict(os.environ, env), patch.object(paths, "ROOT", root):
                with self.assertRaises(RuntimeError):
                    paths.require_pi("demo", "aarch64", model)
                with patch.object(Path, "cwd", return_value=root):
                    with self.assertRaises(RuntimeError):
                        paths.require_pi("another-host", "aarch64", model)
                    with self.assertRaises(RuntimeError):
                        paths.require_pi("demo", "x86_64", model)
                    model.write_bytes(b"Other device")
                    with self.assertRaises(RuntimeError):
                        paths.require_pi("demo", "aarch64", model)

    def test_limits_and_names(self):
        with patch.dict(
            os.environ, BTV_RESEARCH_SERVER_CONTAINER="demo-1", BTV_RESEARCH_LIMIT_MICRO_USD="1000"
        ):
            self.assertEqual(paths.container_name("SERVER"), "demo-1")
            self.assertEqual(paths.monthly_limit(), 1000)
        for value in ("0", "-1", "5000001", "nan"):
            with patch.dict(os.environ, BTV_RESEARCH_LIMIT_MICRO_USD=value):
                with self.assertRaises(ValueError):
                    paths.monthly_limit()
        with patch.dict(os.environ, BTV_RESEARCH_SERVER_CONTAINER="--help"):
            with self.assertRaises(ValueError):
                paths.container_name("SERVER")

    def test_manifest_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            with patch.object(paths, "ROOT", root):
                self.assertEqual(paths.manifest_path(root / "pool.json"), "pool.json")
                with self.assertRaises(ValueError):
                    paths.manifest_path(root.parent / "another.json")

    def test_html_templates_have_no_payload(self):
        directory = paths.SOURCE / "taxonomy"
        taxonomy = (directory / "taxonomy_report.html").read_text(encoding="utf-8")
        topics = (directory / "topic_audit.html").read_text(encoding="utf-8")
        self.assertIn('id="data">__DATA__</script>', taxonomy)
        self.assertIn("<tbody>@rows@</tbody>", topics)

    def test_reports_cannot_replace_versioned_files(self):
        for path in (
            "taxonomy/topic_audit.html",
            "taxonomy/taxonomy_report.html",
            "../history.json",
        ):
            with self.assertRaises(ValueError):
                paths.private_output(paths.SOURCE / path)
        allowed = paths.SOURCE / "private" / "report.html"
        self.assertEqual(paths.private_output(allowed), allowed)
