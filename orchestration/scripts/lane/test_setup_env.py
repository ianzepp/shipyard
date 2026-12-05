import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parent / "setup-env"


def _load_module():
    loader = importlib.machinery.SourceFileLoader("lane_setup_env", str(SCRIPT_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


setup_env = _load_module()


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def _init_repo(td: Path) -> Path:
    bare = td / "origin.git"
    work = td / "work"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(bare), str(work)], check=True, capture_output=True)
    _git(work, "config", "user.name", "Test")
    _git(work, "config", "user.email", "test@example.com")
    (work / "README.md").write_text("hello\n", encoding="utf-8")
    _git(work, "add", "README.md")
    _git(work, "commit", "-m", "initial")
    _git(work, "push", "-u", "origin", "main")
    return work


class SetupEnvTests(unittest.TestCase):
    def test_noop_when_absent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = _init_repo(Path(td))
            gh_env = Path(td) / "gh_env"
            gh_path = Path(td) / "gh_path"
            gh_env.write_text("", encoding="utf-8")
            gh_path.write_text("", encoding="utf-8")

            ran, keys, paths = setup_env.run_setup_env(
                work, github_env_path=gh_env, github_path_path=gh_path, stage="agent"
            )
            self.assertFalse(ran)
            self.assertEqual(keys, [])
            self.assertEqual(paths, [])
            self.assertEqual(gh_env.read_text(encoding="utf-8"), "")
            self.assertEqual(gh_path.read_text(encoding="utf-8"), "")

    def test_runs_trusted_executable_hook_and_merges_env_and_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = _init_repo(Path(td))
            hook = work / ".github" / "shipyard" / "setup-env"
            hook.parent.mkdir(parents=True)
            hook.write_text(
                "#!/bin/bash\n"
                "set -euo pipefail\n"
                'echo "LIBRARY_HOME=${LANE_DIR:-/none}/repos" >> "$GITHUB_ENV"\n'
                'echo "STAGE_SEEN=$SHIPYARD_STAGE" >> "$GITHUB_ENV"\n'
                'cat <<\'EOF\' >> "$GITHUB_ENV"\n'
                "MULTI_LINE<<END_MULTI\n"
                "line one\n"
                "line two\n"
                "END_MULTI\n"
                "EOF\n"
                'echo "/opt/custom/bin" >> "$GITHUB_PATH"\n',
                encoding="utf-8",
            )
            os.chmod(hook, 0o755)
            _git(work, "add", ".github/shipyard/setup-env")
            _git(work, "commit", "-m", "add setup-env")
            _git(work, "push", "origin", "main")

            gh_env = Path(td) / "gh_env"
            gh_path = Path(td) / "gh_path"
            # Intentionally omit trailing newline on existing files.
            gh_env.write_text("EXISTING=1", encoding="utf-8")
            gh_path.write_text("/usr/local/bin", encoding="utf-8")

            old_lane = os.environ.get("LANE_DIR")
            os.environ["LANE_DIR"] = "/srv/lane-01"
            try:
                ran, keys, paths = setup_env.run_setup_env(
                    work, github_env_path=gh_env, github_path_path=gh_path, stage="status-claimed"
                )
            finally:
                if old_lane is None:
                    os.environ.pop("LANE_DIR", None)
                else:
                    os.environ["LANE_DIR"] = old_lane

            self.assertTrue(ran)
            self.assertEqual(keys, ["LIBRARY_HOME", "STAGE_SEEN", "MULTI_LINE"])
            self.assertEqual(paths, ["/opt/custom/bin"])
            env_out = gh_env.read_text(encoding="utf-8")
            self.assertTrue(env_out.startswith("EXISTING=1\nLIBRARY_HOME=/srv/lane-01/repos\n"))
            self.assertIn("STAGE_SEEN=status-claimed\n", env_out)
            self.assertIn("MULTI_LINE<<END_MULTI\nline one\nline two\nEND_MULTI\n", env_out)
            self.assertEqual(gh_path.read_text(encoding="utf-8"), "/usr/local/bin\n/opt/custom/bin\n")

    def test_runs_non_executable_100644_hook_via_bash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = _init_repo(Path(td))
            hook = work / ".shipyard" / "setup-env"
            hook.parent.mkdir(parents=True)
            hook.write_text('echo "LEGACY_OK=yes" >> "$GITHUB_ENV"\n', encoding="utf-8")
            os.chmod(hook, 0o644)
            _git(work, "add", ".shipyard/setup-env")
            _git(work, "commit", "-m", "add legacy setup-env")
            _git(work, "push", "origin", "main")

            gh_env = Path(td) / "gh_env"
            gh_env.write_text("", encoding="utf-8")
            ran, keys, _ = setup_env.run_setup_env(work, github_env_path=gh_env)
            self.assertTrue(ran)
            self.assertEqual(keys, ["LEGACY_OK"])
            self.assertEqual(gh_env.read_text(encoding="utf-8"), "LEGACY_OK=yes\n")

    def test_ignores_untrusted_pr_branch_and_local_ref_shadowing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = _init_repo(Path(td))
            hook = work / ".github" / "shipyard" / "setup-env"
            hook.parent.mkdir(parents=True)
            hook.write_text('#!/bin/bash\necho "FROM_REF=main" >> "$GITHUB_ENV"\n', encoding="utf-8")
            os.chmod(hook, 0o755)
            _git(work, "add", ".github/shipyard/setup-env")
            _git(work, "commit", "-m", "trusted hook")
            _git(work, "push", "origin", "main")

            # Create a local branch literally named `origin/main` (refs/heads/origin/main)
            # that tries to shadow refs/remotes/origin/main.
            _git(work, "checkout", "-b", "origin/main")
            hook.write_text('#!/bin/bash\necho "FROM_REF=shadowed" >> "$GITHUB_ENV"\n', encoding="utf-8")
            _git(work, "add", ".github/shipyard/setup-env")
            _git(work, "commit", "-m", "shadow branch edit")

            gh_env = Path(td) / "gh_env"
            gh_env.write_text("", encoding="utf-8")
            # Works both for default ref and short "origin/main".
            for ref in (setup_env.DEFAULT_TRUSTED_REF, "origin/main"):
                gh_env.write_text("", encoding="utf-8")
                ran, keys, _ = setup_env.run_setup_env(work, trusted_ref=ref, github_env_path=gh_env)
                self.assertTrue(ran)
                self.assertEqual(keys, ["FROM_REF"])
                self.assertEqual(gh_env.read_text(encoding="utf-8"), "FROM_REF=main\n")

    def test_rejects_symlink_in_trusted_ref(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = _init_repo(Path(td))
            hook = work / ".github" / "shipyard" / "setup-env"
            hook.parent.mkdir(parents=True)
            hook.symlink_to("/etc/passwd")
            _git(work, "add", ".github/shipyard/setup-env")
            _git(work, "commit", "-m", "symlink hook")
            _git(work, "push", "origin", "main")

            with self.assertRaisesRegex(RuntimeError, "expected regular file blob"):
                setup_env.run_setup_env(work)

    def test_scrubs_tokens_secrets_and_git_config_but_keeps_host_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = _init_repo(Path(td))
            hook = work / ".github" / "shipyard" / "setup-env"
            hook.parent.mkdir(parents=True)
            hook.write_text(
                "#!/bin/bash\n"
                'echo "SAW_GH=${GH_TOKEN:-unset}" >> "$GITHUB_ENV"\n'
                'echo "SAW_FOO=${FOO_SECRET:-unset}" >> "$GITHUB_ENV"\n'
                'echo "SAW_AWS=${AWS_SECRET_ACCESS_KEY:-unset}" >> "$GITHUB_ENV"\n'
                'echo "SAW_GITCFG=${GIT_CONFIG_VALUE_0:-unset}" >> "$GITHUB_ENV"\n'
                'echo "SAW_BUILD=${FABER_BUILD_DIR:-unset}" >> "$GITHUB_ENV"\n',
                encoding="utf-8",
            )
            os.chmod(hook, 0o755)
            _git(work, "add", ".github/shipyard/setup-env")
            _git(work, "commit", "-m", "inspect env")
            _git(work, "push", "origin", "main")

            gh_env = Path(td) / "gh_env"
            gh_env.write_text("", encoding="utf-8")
            env_patch = {
                "GH_TOKEN": "ghs_secret_1",
                "FOO_SECRET": "topsecret",
                "AWS_SECRET_ACCESS_KEY": "aws-secret",
                "GIT_CONFIG_VALUE_0": "AUTHORIZATION: basic xxx",
                "FABER_BUILD_DIR": "/opt/faber/current",
            }
            saved = {k: os.environ.get(k) for k in env_patch}
            os.environ.update(env_patch)
            try:
                setup_env.run_setup_env(work, github_env_path=gh_env)
            finally:
                for k, v in saved.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

            out = gh_env.read_text(encoding="utf-8")
            self.assertIn("SAW_GH=unset\n", out)
            self.assertIn("SAW_FOO=unset\n", out)
            self.assertIn("SAW_AWS=unset\n", out)
            self.assertIn("SAW_GITCFG=unset\n", out)
            self.assertIn("SAW_BUILD=/opt/faber/current\n", out)

    def test_blocks_protected_keys_prefixes_and_heredocs(self) -> None:
        for bad_line in (
            "LD_PRELOAD=/tmp/evil.so\n",
            "bash_env=/tmp/evil.sh\n",
            "PYTHONPATH=/tmp/evil\n",
            "SHIPYARD_CLI=/tmp/fake\n",
            "MODELS_TOML=/tmp/evil.toml\n",
            "PATH=/tmp/evil\n",
            "GITHUB_ACTIONS=false\n",
            "GIT_CONFIG_KEY_0=core.fsmonitor\n",
            "MY_CUSTOM_TOKEN=abc\n",
            "PYTHONPATH<<EOF\n/tmp/evil\nEOF\n",
        ):
            with self.subTest(bad_line=bad_line):
                with self.assertRaisesRegex(ValueError, "protected key"):
                    setup_env.parse_and_validate_github_env(bad_line)

    def test_validates_github_env_crlf_unicode_and_nul(self) -> None:
        # Unicode line separator U+2028 stays inside value rather than splitting a new line.
        keys, lines = setup_env.parse_and_validate_github_env("A=1\r\nB=hello\u2028world\r\n")
        self.assertEqual(keys, ["A", "B"])
        self.assertEqual(lines, ["A=1", "B=hello\u2028world"])

        with self.assertRaisesRegex(ValueError, "NUL byte"):
            setup_env.parse_and_validate_github_env("A=bad\x00val\n")

    def test_rejects_relative_colon_whitespace_and_nul_github_path(self) -> None:
        self.assertEqual(setup_env.parse_and_validate_github_path("/opt/a\r\n/opt/b\n"), ["/opt/a", "/opt/b"])
        for bad in (".\n", "./bin\n", "relative/dir\n", "/opt/bin:\n", ":/opt/bin\n", "   \n", "/opt/\x00bin\n"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    setup_env.parse_and_validate_github_path(bad)

    def test_blocks_protected_env_overwrites_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = _init_repo(Path(td))
            hook = work / ".github" / "shipyard" / "setup-env"
            hook.parent.mkdir(parents=True)
            hook.write_text(
                "#!/bin/bash\n"
                'echo "GOOD_VAR=1" >> "$GITHUB_ENV"\n'
                'echo "SHIPYARD_CLI=/tmp/evil" >> "$GITHUB_ENV"\n',
                encoding="utf-8",
            )
            os.chmod(hook, 0o755)
            _git(work, "add", ".github/shipyard/setup-env")
            _git(work, "commit", "-m", "protected key")
            _git(work, "push", "origin", "main")

            gh_env = Path(td) / "gh_env"
            gh_env.write_text("KEEP=1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "protected key 'SHIPYARD_CLI'"):
                setup_env.run_setup_env(work, github_env_path=gh_env)
            self.assertEqual(gh_env.read_text(encoding="utf-8"), "KEEP=1\n")

    def test_timeout_nonzero_exit_and_bad_shebang(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = _init_repo(Path(td))
            hook = work / ".github" / "shipyard" / "setup-env"
            hook.parent.mkdir(parents=True)
            hook.write_text("#!/bin/bash\nexit 17\n", encoding="utf-8")
            os.chmod(hook, 0o755)
            _git(work, "add", ".github/shipyard/setup-env")
            _git(work, "commit", "-m", "fail hook")
            _git(work, "push", "origin", "main")

            with self.assertRaisesRegex(RuntimeError, "exited with status 17"):
                setup_env.run_setup_env(work)

            hook.write_text("#!/bin/bash\nsleep 5\n", encoding="utf-8")
            _git(work, "add", ".github/shipyard/setup-env")
            _git(work, "commit", "-m", "slow hook")
            _git(work, "push", "origin", "main")

            with self.assertRaisesRegex(RuntimeError, "timed out after 1s"):
                setup_env.run_setup_env(work, timeout_s=1)

            hook.write_text("#!/nonexistent/interpreter/path\n", encoding="utf-8")
            _git(work, "add", ".github/shipyard/setup-env")
            _git(work, "commit", "-m", "bad shebang")
            _git(work, "push", "origin", "main")

            with self.assertRaisesRegex(RuntimeError, "failed to execute"):
                setup_env.run_setup_env(work)

    def test_cli_entrypoint_smoke_empty_ref_and_invalid_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = _init_repo(Path(td))
            hook = work / ".github" / "shipyard" / "setup-env"
            hook.parent.mkdir(parents=True)
            hook.write_text(
                f"#!{sys.executable}\n"
                "import os\n"
                'with open(os.environ["GITHUB_ENV"], "a") as f: f.write("PY_HOOK=ok\\n")\n',
                encoding="utf-8",
            )
            os.chmod(hook, 0o755)
            _git(work, "add", ".github/shipyard/setup-env")
            _git(work, "commit", "-m", "python hook")
            _git(work, "push", "origin", "main")

            gh_env = Path(td) / "gh_env"
            gh_path = Path(td) / "gh_path"
            gh_env.write_text("", encoding="utf-8")
            gh_path.write_text("", encoding="utf-8")

            # Empty SHIPYARD_TRUSTED_REF falls back cleanly to default ref.
            env = os.environ.copy()
            env["GITHUB_ENV"] = str(gh_env)
            env["GITHUB_PATH"] = str(gh_path)
            env["SHIPYARD_STAGE"] = "pr-review"
            env["SHIPYARD_TRUSTED_REF"] = ""
            proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(work)],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("applied .github/shipyard/setup-env from refs/remotes/origin/main", proc.stdout)
            self.assertEqual(gh_env.read_text(encoding="utf-8"), "PY_HOOK=ok\n")

            # Invalid timeout exits 2 cleanly (no traceback).
            env["SHIPYARD_SETUP_ENV_TIMEOUT_S"] = "not-an-int"
            bad_t = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(work)],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(bad_t.returncode, 2)
            self.assertNotIn("Traceback", bad_t.stderr)
            self.assertIn("invalid SHIPYARD_SETUP_ENV_TIMEOUT_S", bad_t.stderr)

            # Explicit nonexistent --ref fails loudly.
            env.pop("SHIPYARD_SETUP_ENV_TIMEOUT_S", None)
            bad_r = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--ref", "refs/remotes/origin/nope", str(work)],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(bad_r.returncode, 2)
            self.assertIn("could not be resolved", bad_r.stderr)


if __name__ == "__main__":
    unittest.main()
