from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "render-report.py"
SPEC = importlib.util.spec_from_file_location("render_report", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
RENDER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = RENDER
SPEC.loader.exec_module(RENDER)


class ValidationTests(unittest.TestCase):
    def test_starter_spec_passes_with_zero_errors_or_warnings(self) -> None:
        errors, warnings = RENDER.validate_spec(RENDER.starter_spec())
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_detects_missing_required_fields_and_mismatches(self) -> None:
        bad = {
            "title": "",
            "theme": "nonexistent-theme",
            "sections": [
                {
                    "title": "Bad Panel",
                    "column": "sideways",
                    "blocks": [
                        {"type": "unknown_widget"},
                        {
                            "type": "comparison_table",
                            "columns": ["Metric", "A", "B"],
                            "rows": [{"label": "Turns", "values": ["100"]}],
                        },
                        {
                            "type": "range_shifts",
                            "items": [
                                {"label": "Latency", "from": 50, "to": 30, "min": 100, "max": 20}
                            ],
                        },
                        {
                            "type": "code_block",
                            "code": "   ",
                            "highlight_lines": [0],
                        },
                        {
                            "type": "code_compare",
                            "layout": "diagonal",
                            "left": {"label": "", "code": "fn a() {}"},
                            "right": {"label": "After", "code": ""},
                        },
                    ],
                }
            ],
        }
        errors, _ = RENDER.validate_spec(bad)
        joined = "\n".join(errors)
        self.assertIn("title:", joined)
        self.assertIn("Unknown theme 'nonexistent-theme'", joined)
        self.assertIn("column: invalid value 'sideways'", joined)
        self.assertIn("unsupported block type 'unknown_widget'", joined)
        self.assertIn("expected 2 values to match 3 columns", joined)
        self.assertIn("'max' must be greater than 'min'", joined)
        self.assertIn("code: required non-empty code string", joined)
        self.assertIn("highlight_lines: must be a list of positive 1-based", joined)
        self.assertIn("layout: invalid value 'diagonal'", joined)
        self.assertIn("left.label: required non-empty label", joined)
        self.assertIn("right.code: required non-empty code string", joined)

    def test_warns_on_stacked_bar_sum_drift_and_placeholders(self) -> None:
        spec = {
            "title": "Draft Audit // TODO",
            "sections": [
                {
                    "title": "Breakdown",
                    "blocks": [
                        {
                            "type": "stacked_bar",
                            "title": "Shares",
                            "segments": [
                                {"label": "A", "pct": 40, "tone": "ink"},
                                {"label": "B", "pct": 30, "tone": "alert"},
                            ],
                        }
                    ],
                }
            ],
        }
        errors, warnings = RENDER.validate_spec(spec)
        self.assertEqual([], errors)
        joined = "\n".join(warnings)
        self.assertIn("sum to 70.00%", joined)
        self.assertIn("placeholder token 'TODO'", joined)
        self.assertIn("footer: omitted", joined)


class FormattingAndRenderingTests(unittest.TestCase):
    def test_inline_formatting_escapes_html_and_preserves_code_asterisks(self) -> None:
        from themes.formatting import format_inline

        rendered = format_inline("Cap **16K** in `a * b` <script>alert(1)</script> *note*")
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)
        self.assertIn("<strong>16K</strong>", rendered)
        self.assertIn('<code class="inline-code">a * b</code>', rendered)
        self.assertIn("<em>note</em>", rendered)

    def test_renders_all_blocks_and_inverted_range_shifts(self) -> None:
        spec = RENDER.starter_spec()
        spec["sections"].append(
            {
                "title": "Additional Drivers & Caveats",
                "column": "full",
                "blocks": [
                    {
                        "type": "bar_list",
                        "max": 100,
                        "items": [
                            {"label": "Cold builds", "value": 64, "display": "64%", "tone": "alert"},
                            {"label": "Network retries", "value": 21, "display": "21%", "tone": "ink"},
                        ],
                    },
                    {
                        "type": "notes",
                        "items": [
                            "**Scope:** excludes canary health checks.",
                            "Verified against `git log --since=60d`.",
                        ],
                    },
                    {
                        "type": "code_block",
                        "title": "Faber Postfix Static",
                        "lang": "faber",
                        "badge": "faber check",
                        "badge_tone": "positive",
                        "line_numbers": True,
                        "highlight_lines": [1],
                        "code": "fn norm2(x: f64) static -> f64 {\n    return x * x // <script>xss</script>\n}",
                        "output": "=> 4.0 <img onerror=1>",
                    },
                    {
                        "type": "code_compare",
                        "title": "Dual Surface Proof",
                        "left": {
                            "label": "English (en)",
                            "lang": "faber",
                            "code": "fn id(s: string) -> string { return s }",
                        },
                        "right": {
                            "label": "Latin (la)",
                            "tone": "positive",
                            "lang": "faber",
                            "code": "functio id(s: textus) -> textus { redde s }",
                        },
                    },
                ],
            }
        )

        errors, warnings = RENDER.validate_spec(spec)
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

        expected_themes = {
            "audit-broadsheet": "audit-broadsheet",
            "studio-dark": "studio-glow",
            "lab-notebook": "coffee-ring",
            "field-notebook": "field-pin",
            "blueprint": "bp-crease",
            "whiteboard-marker": "--sticky",
        }
        registered = {meta["id"] for meta in RENDER.list_themes()}
        self.assertEqual(set(expected_themes), registered)

        for theme_id, signature_marker in expected_themes.items():
            with self.subTest(theme=theme_id):
                theme = RENDER.get_theme(theme_id)
                html_doc = theme.render_document(spec)
                self.assertIn("<!DOCTYPE html>", html_doc)
                self.assertIn("Q4 ENGINEERING AUDIT", html_doc)
                self.assertIn("kpi-strip", html_doc)
                self.assertIn("stacked-bar-track", html_doc)
                self.assertIn("cmp-table", html_doc)
                self.assertIn("shift-marker-from", html_doc)
                self.assertIn("shift-marker-to", html_doc)
                self.assertIn("receipt-chip", html_doc)
                self.assertIn("bar-row-fill", html_doc)
                self.assertIn("notes-list", html_doc)
                self.assertIn("code-block-wrap", html_doc)
                self.assertIn("code-compare-wrap", html_doc)
                self.assertIn("functio", html_doc)
                self.assertNotIn("<script>xss</script>", html_doc)
                self.assertNotIn("<img onerror=1>", html_doc)
                self.assertIn("SHIPYARD REPORT", html_doc)
                if theme_id != "audit-broadsheet":
                    self.assertIn(signature_marker, html_doc)

    def test_cli_list_themes_validate_and_render(self) -> None:
        list_proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--list-themes"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, list_proc.returncode)
        for tid in (
            "audit-broadsheet",
            "studio-dark",
            "lab-notebook",
            "field-notebook",
            "blueprint",
            "whiteboard-marker",
        ):
            self.assertIn(tid, list_proc.stdout)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec_path = root / "spec.json"
            html_path = root / "out" / "report.html"
            spec_path.write_text(json.dumps(RENDER.starter_spec()), encoding="utf-8")

            val_proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--input",
                    str(spec_path),
                    "--validate-only",
                    "--strict",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, val_proc.returncode, val_proc.stderr)
            payload = json.loads(val_proc.stdout)
            self.assertTrue(payload["valid"])
            self.assertEqual("audit-broadsheet", payload["theme"])

            out_proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--input",
                    str(spec_path),
                    "--output",
                    str(html_path),
                    "--strict",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, out_proc.returncode, out_proc.stderr)
            self.assertTrue(html_path.is_file())
            self.assertIn("01 // PIPELINE EFFICIENCY", html_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
