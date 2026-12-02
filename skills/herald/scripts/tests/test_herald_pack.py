from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERALD_SCRIPT = Path(__file__).parents[1] / "herald-pack.py"
SKILLS_ROOT = HERALD_SCRIPT.parents[2]
REPORT_SCRIPT = SKILLS_ROOT / "reporting" / "scripts" / "render-report.py"
CAROUSEL_SCRIPT = SKILLS_ROOT / "carousel" / "scripts" / "render-carousel.py"
REEL_SCRIPT = SKILLS_ROOT / "reel" / "scripts" / "render-reel.py"


class HeraldPackTests(unittest.TestCase):
    def test_intake_extracts_commits_from_shipyard_repo(self) -> None:
        repo_root = SKILLS_ROOT.parent
        proc = subprocess.run(
            [sys.executable, str(HERALD_SCRIPT), "intake", "--repo", str(repo_root), "--max-commits", "5"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, proc.returncode, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(1, len(data["repositories"]))
        self.assertGreaterEqual(len(data["repositories"][0]["sample_commits"]), 1)

    def test_build_html_only_renders_all_three_channels_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pack = Path(tmp) / "release-pack"
            specs = pack / "specs"
            specs.mkdir(parents=True)

            for script, target in (
                (REPORT_SCRIPT, specs / "broadsheet.json"),
                (CAROUSEL_SCRIPT, specs / "carousel.json"),
                (REEL_SCRIPT, specs / "reel.json"),
            ):
                out = subprocess.check_output([sys.executable, str(script), "--starter-spec"], text=True)
                target.write_text(out, encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable,
                    str(HERALD_SCRIPT),
                    "build",
                    "--pack",
                    str(pack),
                    "--theme",
                    "blueprint",
                    "--html-only",
                    "--strict",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, proc.returncode, proc.stderr)
            dist = pack / "dist"
            self.assertTrue((dist / "broadsheet.html").is_file())
            self.assertTrue((dist / "linkedin-carousel.html").is_file())
            self.assertTrue((dist / "x-reel.html").is_file())
            manifest = json.loads((dist / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual("blueprint", manifest["theme_override"])
            self.assertIn("broadsheet", manifest["artifacts"])
            self.assertIn("carousel", manifest["artifacts"])
            self.assertIn("reel", manifest["artifacts"])


if __name__ == "__main__":
    unittest.main()
