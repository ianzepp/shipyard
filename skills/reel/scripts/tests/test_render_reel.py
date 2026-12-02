from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "render-reel.py"
SPEC = importlib.util.spec_from_file_location("render_reel", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
REEL = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = REEL
SPEC.loader.exec_module(REEL)


class ReelTests(unittest.TestCase):
    def test_starter_spec_validates_cleanly(self) -> None:
        errors, warnings = REEL.validate_spec(REEL.starter_spec())
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_detects_invalid_scenes_and_script_breakout_is_escaped(self) -> None:
        bad = {
            "brand": "",
            "theme": "missing",
            "fps": 5,
            "scenes": [
                {"type": "unknown", "headline": "Hi"},
                {"type": "code_type", "duration": 0.2, "headline": "", "code": ""},
            ],
        }
        errors, _ = REEL.validate_spec(bad)
        joined = "\n".join(errors)
        self.assertIn("brand:", joined)
        self.assertIn("unknown theme 'missing'", joined)
        self.assertIn("fps:", joined)
        self.assertIn("unsupported scene type 'unknown'", joined)
        self.assertIn("duration:", joined)
        self.assertIn("code: required non-empty", joined)

        # Ensure `</script>` inside code cannot break out of embedded JSON script tag
        spec = REEL.starter_spec()
        spec["scenes"][1]["code"] = 'let s = "</script><script>evil()</script>";'
        for tid in REEL.THEMES:
            html_doc = REEL.render_document(spec, theme_id=tid)
            self.assertNotIn("</script><script>evil()", html_doc)

    def test_all_six_scene_types_render_across_all_themes(self) -> None:
        spec = REEL.starter_spec()
        spec["scenes"].insert(
            2,
            {
                "type": "dual_code",
                "duration": 4.0,
                "headline": "Dual surfaces",
                "left": {"label": "EN", "code": "fn a() {}"},
                "right": {"label": "LA", "code": "functio a() {}"},
            },
        )
        spec["scenes"].insert(
            3,
            {
                "type": "pipeline_flow",
                "duration": 4.0,
                "headline": "Lowering",
                "steps": [
                    {"title": "Source", "detail": "AST"},
                    {"title": "Native", "detail": "JIT"},
                ],
            },
        )
        errors, warnings = REEL.validate_spec(spec)
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

        for tid in REEL.THEMES:
            html_doc = REEL.render_document(spec, theme_id=tid)
            self.assertIn("window.__setTime", html_doc)
            self.assertIn("dual-grid", html_doc)
            self.assertIn("pipe-grid", html_doc)

    @unittest.skipUnless(
        REEL.find_chrome_binary() and shutil.which("ffmpeg"),
        "Chrome and ffmpeg required for end-to-end MP4 smoke test",
    )
    def test_end_to_end_cdp_mp4_and_poster_export(self) -> None:
        mini = {
            "theme": "studio-dark",
            "aspect": "landscape",
            "fps": 12,
            "brand": "SMOKE // REEL",
            "provenance": "UNIT TEST",
            "scenes": [
                {
                    "type": "title_slam",
                    "duration": 1.0,
                    "kicker": "TEST",
                    "headline": "Deterministic Frame Stepping",
                    "pills": [{"text": "12 FPS", "tone": "positive"}],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec_path = root / "mini.json"
            mp4_path = root / "mini.mp4"
            poster_path = root / "mini.png"
            spec_path.write_text(json.dumps(mini), encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--input",
                    str(spec_path),
                    "--mp4",
                    str(mp4_path),
                    "--poster",
                    str(poster_path),
                    "--width",
                    "640",
                    "--height",
                    "360",
                    "--strict",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertTrue(mp4_path.is_file() and mp4_path.stat().st_size > 1000)
            self.assertTrue(poster_path.is_file() and poster_path.stat().st_size > 1000)

            if shutil.which("ffprobe"):
                probe = subprocess.run(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-select_streams",
                        "v:0",
                        "-show_entries",
                        "stream=codec_name,pix_fmt,width,height,nb_frames",
                        "-of",
                        "json",
                        str(mp4_path),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                info = json.loads(probe.stdout)["streams"][0]
                self.assertEqual("h264", info["codec_name"])
                self.assertEqual("yuv420p", info["pix_fmt"])
                self.assertEqual(640, info["width"])
                self.assertEqual(360, info["height"])
                self.assertEqual("12", str(info["nb_frames"]))


if __name__ == "__main__":
    unittest.main()
