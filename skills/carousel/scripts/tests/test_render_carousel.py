from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "render-carousel.py"
SPEC = importlib.util.spec_from_file_location("render_carousel", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
CAROUSEL = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CAROUSEL
SPEC.loader.exec_module(CAROUSEL)


class CarouselTests(unittest.TestCase):
    def test_starter_spec_validates_cleanly(self) -> None:
        errors, warnings = CAROUSEL.validate_spec(CAROUSEL.starter_spec())
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_detects_validation_errors_and_placeholder_warnings(self) -> None:
        bad = {
            "series": "",
            "theme": "nope",
            "aspect": "ultrawide",
            "slides": [
                {
                    "headline": "",
                    "blocks": [
                        {"type": "bogus"},
                        {"type": "code_block", "code": "   "},
                        {"type": "kpi_grid", "items": [{"value": "", "label": "X"}]},
                    ],
                }
            ],
        }
        errors, warnings = CAROUSEL.validate_spec(bad)
        joined = "\n".join(errors)
        self.assertIn("series:", joined)
        self.assertIn("unknown theme 'nope'", joined)
        self.assertIn("unknown aspect 'ultrawide'", joined)
        self.assertIn("slides[0].headline:", joined)
        self.assertIn("unsupported block type 'bogus'", joined)
        self.assertIn("code: required non-empty", joined)
        self.assertIn("provenance: omitted", "\n".join(warnings))

    def test_renders_all_blocks_across_all_six_themes_and_escapes_xss(self) -> None:
        deck = CAROUSEL.starter_spec()
        deck["slides"].append(
            {
                "kicker": "ARCHITECTURE",
                "headline": "Pipeline & <script>evil()</script>",
                "blocks": [
                    {
                        "type": "flow_steps",
                        "items": [{"title": "Gradus", "detail": "Kernels", "tone": "positive"}],
                    },
                    {
                        "type": "receipts",
                        "items": [{"ref": "v1.28", "text": "Verified `faber check`."}],
                    },
                ],
            }
        )
        deck["slides"].append(
            {
                "headline": "Notes & Callout",
                "blocks": [
                    {"type": "bullets", "items": ["**Fast:** native Cranelift."]},
                    {"type": "callout", "lead": "NOTE", "body": "Zero runtime fallbacks."},
                ],
            }
        )

        errors, warnings = CAROUSEL.validate_spec(deck)
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

        for tid in CAROUSEL.THEMES:
            with self.subTest(theme=tid):
                html_doc = CAROUSEL.render_document(deck, theme_id=tid, width=1080, height=1350)
                self.assertIn("<!DOCTYPE html>", html_doc)
                self.assertIn("@page {\n  size: 1080px 1350px;", html_doc)
                self.assertIn("01 / 06", html_doc)
                self.assertIn("06 / 06", html_doc)
                self.assertNotIn("<script>evil()</script>", html_doc)
                self.assertIn("&lt;script&gt;evil()&lt;/script&gt;", html_doc)

    def test_cli_validate_and_html_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec_file = root / "deck.json"
            html_file = root / "deck.html"
            spec_file.write_text(json.dumps(CAROUSEL.starter_spec()), encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--input",
                    str(spec_file),
                    "--output",
                    str(html_file),
                    "--strict",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertTrue(html_file.is_file())
            self.assertIn("Zero-Copy Streaming Landed", html_file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
