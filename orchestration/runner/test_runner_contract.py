"""Contract tests for the reference disposable runner image and its documentation."""
from __future__ import annotations

import os
import re
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

RUNNER_DIR = Path(__file__).resolve().parent
ORCH_DIR = RUNNER_DIR.parent
REPO_ROOT = ORCH_DIR.parent
ENTRYPOINT = RUNNER_DIR / "entrypoint.sh"
DOCKERFILE = RUNNER_DIR / "Dockerfile"
README = RUNNER_DIR / "README.md"


class EntrypointTest(unittest.TestCase):
    def run_entrypoint(self, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(ENTRYPOINT)], text=True, capture_output=True, env=env)

    def test_syntax_is_valid(self) -> None:
        subprocess.run(["bash", "-n", str(ENTRYPOINT)], check=True)

    def test_missing_jitconfig_fails_clearly(self) -> None:
        env = dict(os.environ)
        env.pop("RUNNER_JITCONFIG", None)
        result = self.run_entrypoint(env)
        self.assertEqual(result.returncode, 2)
        self.assertIn("RUNNER_JITCONFIG", result.stderr)

    def test_jitconfig_is_passed_to_run_sh(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            args_file = home / "args"
            run_sh = home / "run.sh"
            run_sh.write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "$ARGS_FILE"\n', encoding="utf-8")
            run_sh.chmod(0o755)
            env = dict(os.environ)
            env.pop("RUNNER_JITCONFIG", None)
            env.update(RUNNER_HOME=str(home), RUNNER_JITCONFIG="jit-value", ARGS_FILE=str(args_file))
            result = self.run_entrypoint(env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(args_file.read_text(encoding="utf-8").splitlines(),
                             ["--jitconfig", "jit-value"])


class ImageContractTest(unittest.TestCase):
    def test_dockerfile_provides_the_runtime_contract(self) -> None:
        text = DOCKERFILE.read_text(encoding="utf-8")
        self.assertIn("FROM debian:bookworm-slim", text)
        self.assertRegex(text, r"(?m)^ARG RUNNER_VERSION=")
        for package in ("ca-certificates", "coreutils", "curl", "gh", "git", "jq",
                        "python3", "ripgrep"):
            self.assertRegex(text, rf"(?m)^\s+{re.escape(package)}\s*\\$")
        self.assertIn("NODE_VERSION", text)
        self.assertIn("actions-runner-linux-", text)
        self.assertRegex(text, r"(?m)^USER runner$")
        self.assertIn('ENTRYPOINT ["/usr/local/bin/shipyard-runner-entrypoint"]', text)

    def test_documented_lane_initialization_precedes_runner(self) -> None:
        text = README.read_text(encoding="utf-8")
        section = text.split("## Disposable JIT mode", 1)[1].split("## Required environment", 1)[0]
        blocks = re.findall(r"```bash\n(.*?)\n```", section, re.DOTALL)
        init = [shlex.split(line.replace("\\\n", " ")) for line in blocks[0].splitlines()
                if line.startswith("docker volume create")]
        self.assertEqual(init, [["docker", "volume", "create", "shipyard-lane"]])
        command = shlex.split(blocks[0].split("\n", 1)[1].replace("\\\n", " "))
        self.assertEqual(command, ["docker", "run", "--rm", "--user", "0", "--entrypoint", "chown",
                                   "-v", "shipyard-lane:/lane", "shipyard-runner:local",
                                   "1000:1000", "/lane"])
        self.assertIn("-v shipyard-lane:/lane", blocks[1])
        self.assertIn("-e LANE_DIR=/lane", blocks[1])
        self.assertRegex(DOCKERFILE.read_text(encoding="utf-8"), r"useradd .*--uid 1000 .* runner")

    def test_documentation_names_the_contract(self) -> None:
        text = README.read_text(encoding="utf-8")
        for needle in ("LANE_DIR", "MODELS_TOML", "MODELS_TOML_URL", "SHIPYARD_LLM_ENV",
                       "SHIPYARD_TRUSTED_BOTS", "SHIPYARD_GIT_NAME", "SHIPYARD_GIT_EMAIL",
                       ".github/shipyard/models.toml", "--jitconfig", "persistent lane",
                       "pi", "claude", "codex"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertIn("runner/README.md", (ORCH_DIR / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
