from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "readme-audit.py"
SPEC = importlib.util.spec_from_file_location("readme_audit", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
AUDIT = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = AUDIT
SPEC.loader.exec_module(AUDIT)


class SlugAndRemoteTests(unittest.TestCase):
    def test_parses_ssh_and_https_github_remotes(self) -> None:
        self.assertEqual("ianzepp/shipyard", AUDIT.parse_github_slug("git@github.com:ianzepp/shipyard.git"))
        self.assertEqual("ianzepp/shipyard", AUDIT.parse_github_slug("https://github.com/ianzepp/shipyard.git"))
        self.assertEqual("ianzepp/shipyard", AUDIT.parse_github_slug("https://github.com/ianzepp/shipyard/"))
        self.assertIsNone(AUDIT.parse_github_slug("https://gitlab.com/ianzepp/shipyard.git"))

    def test_github_slugify_handles_formatting_and_punctuation(self) -> None:
        self.assertEqual("quick-start", AUDIT.github_slugify("Quick Start"))
        self.assertEqual("prerequisites--install", AUDIT.github_slugify("Prerequisites & Install"))
        self.assertEqual("using-foo_bar-in-v2", AUDIT.github_slugify("Using `foo_bar` in [v2](https://example.com)"))


class MarkdownAuditTests(unittest.TestCase):
    def test_detects_broken_links_anchors_badges_and_rendering_hazards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
            (root / "assets").mkdir()
            (root / "assets" / "shot.png").write_bytes(b"png")

            readme = root / "README.md"
            content = """# Demo

[![CI](https://github.com/wrong/repo/actions/workflows/missing.yml/badge.svg)](https://github.com/wrong/repo)

[Good Doc](docs/guide.md)
[Bad Doc](docs/missing.md)
[Good Anchor](#install)
[Bad Anchor](#does-not-exist)

![Screenshot](assets/shot.png)

## Install

<details>
<summary>More options</summary>
| A | B |
| - | - |
</details>

> [!NOTE]
> First note.

> [!WARNING]
> Stacked right after note.

<style>.x { color: red; }</style>
<div style="color: blue">styled</div>

```bash
$ demo run
```

```markdown
<!-- Inside fence: must not trigger broken link or style warnings -->
[Fake](does/not/exist.md)
<style>ignored</style>
```
"""
            readme.write_text(content, encoding="utf-8")
            result = AUDIT.audit_readme_content(
                text=content,
                readme_path=readme,
                repo_root=root,
                github_slug="owner/repo",
                workflows=["ci.yml"],
            )
            kinds = {f["kind"] for f in result["findings"]}

            self.assertIn("badge-repo-mismatch", kinds)
            self.assertIn("missing-workflow-badge", kinds)
            self.assertIn("broken-link", kinds)
            self.assertIn("broken-anchor", kinds)
            self.assertIn("details-spacing", kinds)
            self.assertIn("stacked-alerts", kinds)
            self.assertIn("stripped-html", kinds)
            self.assertIn("inline-style", kinds)
            self.assertIn("copy-hostile-prompt", kinds)
            self.assertIn("dark-mode-image", kinds)

            # Verify fenced code block did NOT produce a second broken-link for does/not/exist.md
            broken_links = [f for f in result["findings"] if f["kind"] == "broken-link"]
            self.assertEqual(1, len(broken_links))
            self.assertIn("docs/missing.md", broken_links[0]["message"])

    def test_clean_modern_readme_has_zero_findings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets").mkdir()
            (root / "assets" / "logo-dark.svg").write_text("<svg/>", encoding="utf-8")
            (root / "assets" / "logo-light.svg").write_text("<svg/>", encoding="utf-8")
            (root / "LICENSE").write_text("MIT\n", encoding="utf-8")

            readme = root / "README.md"
            content = """<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg" />
  <img alt="Demo" src="assets/logo-light.svg" width="200" />
</picture>

[![CI](https://github.com/owner/demo/actions/workflows/ci.yml/badge.svg)](https://github.com/owner/demo/actions/workflows/ci.yml)

[Quick Start](#quick-start) · [License](LICENSE)

</div>

## Quick Start

```bash
demo check .
```

```mermaid
flowchart LR
    A["Input"] --> B["Output"]
```

<details>
<summary>More install options</summary>

```bash
cargo install demo
```

</details>

> [!TIP]
> Pass `--json` for machine-readable output.
"""
            readme.write_text(content, encoding="utf-8")
            result = AUDIT.audit_readme_content(
                text=content,
                readme_path=readme,
                repo_root=root,
                github_slug="owner/demo",
                workflows=["ci.yml"],
            )
            self.assertEqual([], result["findings"])
            self.assertEqual(1, result["metrics"]["mermaid_diagrams"])
            self.assertEqual(1, result["metrics"]["details_blocks"])
            self.assertEqual(1, result["metrics"]["github_alerts"])
            self.assertEqual(1, result["metrics"]["badges"])

    def test_duplicate_headings_resolve_numbered_anchors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            readme = root / "README.md"
            content = """# App

[First](#usage)
[Second](#usage-1)
[Third](#usage-2)

## Usage

First section.

## Usage

Second section.
"""
            readme.write_text(content, encoding="utf-8")
            result = AUDIT.audit_readme_content(
                text=content,
                readme_path=readme,
                repo_root=root,
                github_slug=None,
                workflows=[],
            )
            broken = [f for f in result["findings"] if f["kind"] == "broken-anchor"]
            self.assertEqual(1, len(broken))
            self.assertIn("#usage-2", broken[0]["message"])

    def test_four_backtick_fence_masks_nested_three_backtick_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            readme = root / "README.md"
            content = """# Demo

````markdown
```bash
$ not-a-real-warning
```
````
"""
            readme.write_text(content, encoding="utf-8")
            result = AUDIT.audit_readme_content(
                text=content,
                readme_path=readme,
                repo_root=root,
                github_slug=None,
                workflows=[],
            )
            self.assertEqual([], result["findings"])


class GitDriftTests(unittest.TestCase):
    def test_reports_commits_since_last_readme_edit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.com",
            }
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "Add readme"], cwd=root, check=True, env=env)

            (root / "src").mkdir()
            (root / "src" / "main.py").write_text("print('hi')\n", encoding="utf-8")
            subprocess.run(["git", "add", "src/main.py"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "Add main entrypoint"], cwd=root, check=True, env=env)

            report = AUDIT.build_report(root, "README.md", max_commits=10)
            self.assertTrue(report["readme_exists"])
            self.assertEqual(1, report["drift"]["commits_since_readme"])
            self.assertEqual({"src": 1}, report["drift"]["changed_areas_since_readme"])
            self.assertEqual("Add main entrypoint", report["drift"]["recent_commits_since_readme"][0]["subject"])


if __name__ == "__main__":
    unittest.main()
