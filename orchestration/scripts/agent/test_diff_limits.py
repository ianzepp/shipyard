import os
import subprocess
import tempfile
import unittest
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
CHECK_CHANGED = AGENT_DIR / "check-changed"
CHECK_DIFF_LIMITS = AGENT_DIR / "check-diff-limits"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def _init_repo(root: Path) -> str:
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "Test")
    _git(root, "config", "user.email", "test@example.com")
    (root / "README.md").write_text("hello\n")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "initial")
    return _git(root, "rev-parse", "HEAD")


class DiffLimitsTests(unittest.TestCase):
    def test_file_and_line_caps_block_before_delegation_and_allow_overrides(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            repo.mkdir()
            base = _init_repo(repo)
            cfg = repo / ".github" / "shipyard" / "config.toml"
            cfg.parent.mkdir(parents=True)
            cfg.write_text("[agent]\nmax_changed_files = 2\nmax_diff_lines = 10\n")
            marker = Path(td) / "delegated.txt"
            delegate = repo / ".github" / "shipyard" / "check-changed"
            delegate.write_text(f"#!/bin/bash\necho ran > {marker}\nexit 0\n")
            delegate.chmod(0o755)
            _git(repo, "add", ".")
            _git(repo, "commit", "-q", "-m", "add config")
            base = _git(repo, "rev-parse", "HEAD")

            # Create 3 files (exceeds max_changed_files = 2)
            for i in range(3):
                (repo / f"f{i}.txt").write_text("line\n")
            (repo / ".commit-message").write_text("Change files\n")

            env = dict(os.environ, VIVI_BASE=base, SHIPYARD_ORG_CONFIG_DIR=td)
            proc = subprocess.run(["bash", str(CHECK_CHANGED), "main"], cwd=repo, env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("diff limit exceeded", proc.stdout)
            self.assertIn("3 changed files > limit 2", proc.stdout)
            self.assertFalse(marker.exists(), "must fail before delegating to repo check-changed")

            # allow-large-diff bypasses cap and runs repo delegate
            proc_allow = subprocess.run(
                ["bash", str(CHECK_CHANGED), "main"],
                cwd=repo,
                env=dict(env, SHIPYARD_ALLOW_LARGE_DIFF="1"),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_allow.returncode, 0, proc_allow.stderr)
            self.assertTrue(marker.exists())
            marker.unlink()

            # merge skip bypasses cap too
            proc_merge = subprocess.run(
                ["bash", str(CHECK_CHANGED), "main"],
                cwd=repo,
                env=dict(env, SHIPYARD_SKIP_DIFF_LIMITS="1"),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_merge.returncode, 0, proc_merge.stderr)
            self.assertTrue(marker.exists())

    def test_lockfile_lines_excluded_from_line_cap_and_zero_disables(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            repo.mkdir()
            _init_repo(repo)
            cfg = repo / ".github" / "shipyard" / "config.toml"
            cfg.parent.mkdir(parents=True)
            cfg.write_text("[agent]\nmax_changed_files = 5\nmax_diff_lines = 5\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-q", "-m", "config")
            base = _git(repo, "rev-parse", "HEAD")

            # Huge Cargo.lock + tiny source file -> passes because lockfile lines are excluded
            (repo / "Cargo.lock").write_text("entry = 1\n" * 50)
            (repo / "small.txt").write_text("a\nb\n")
            env = dict(os.environ, SHIPYARD_ORG_CONFIG_DIR=td)
            proc = subprocess.run(["python3", str(CHECK_DIFF_LIMITS), base], cwd=repo, env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

            # Non-lockfile exceeding 5 lines fails
            (repo / "small.txt").write_text("a\n" * 8)
            proc_over = subprocess.run(["python3", str(CHECK_DIFF_LIMITS), base], cwd=repo, env=env, capture_output=True, text=True)
            self.assertEqual(proc_over.returncode, 1)
            self.assertIn("8 changed lines > limit 5", proc_over.stdout)

            # 0 disables cap
            proc_off = subprocess.run(
                ["python3", str(CHECK_DIFF_LIMITS), base],
                cwd=repo,
                env=dict(env, SHIPYARD_MAX_CHANGED_FILES="0", SHIPYARD_MAX_DIFF_LINES="0"),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_off.returncode, 0, proc_off.stdout + proc_off.stderr)

    def test_untrusted_worktree_config_cannot_bypass_cap_and_scrubbed_env_never_calls_network(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            repo.mkdir()
            _init_repo(repo)
            cfg = repo / ".github" / "shipyard" / "config.toml"
            cfg.parent.mkdir(parents=True)
            cfg.write_text("[agent]\nmax_changed_files = 1\nmax_diff_lines = 5\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-q", "-m", "config")
            base = _git(repo, "rev-parse", "HEAD")

            # Agent tries to raise/disable limits in working tree while exceeding cap.
            cfg.write_text("[agent]\nmax_changed_files = 0\nmax_diff_lines = 0\n")
            (repo / ".shipyard").mkdir()
            (repo / ".shipyard" / "config.toml").write_text("[agent]\nmax_changed_files = 0\nmax_diff_lines = 0\n")
            (repo / "extra.txt").write_text("x\n")

            scrubbed = {k: v for k, v in os.environ.items() if k not in (
                "GH_TOKEN", "GITHUB_TOKEN", "GH_READ_TOKEN", "SHIPYARD_API_TOKEN", "SHIPYARD_ORG_CONFIG_DIR"
            )}
            scrubbed["REPO"] = "example/repo"
            scrubbed["SHIPYARD_API_URL"] = "http://127.0.0.1:1"  # would fail if any network call happened
            proc = subprocess.run(["python3", str(CHECK_DIFF_LIMITS), base], cwd=repo, env=scrubbed, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1, proc.stderr)
            self.assertIn("diff limit exceeded", proc.stdout)


if __name__ == "__main__":
    unittest.main()
