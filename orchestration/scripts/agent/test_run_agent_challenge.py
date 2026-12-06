import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("run-agent")


class RunAgentChallengeTest(unittest.TestCase):
    def test_detection_removes_the_challenge_file_before_commit(self):
        script = SCRIPT.read_text()
        block = script[script.index("# Fix-round challenge:"):script.index("# An implementer that finished")]
        with tempfile.TemporaryDirectory() as td:
            tools = Path(td) / "tools"
            tools.mkdir()
            helper = tools / "review-challenge"
            helper.write_text(
                "#!/usr/bin/env python3\n"
                "print('{\"eligible\": true, \"pr\": 9, \"sha\": \"abc123\"}')\n")
            helper.chmod(0o755)
            repo = Path(td) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / ".shipyard-challenge.json").write_text('{"findings":[]}')
            harness = f'''
set -u
cd "{repo}"
ROUND=2; MODE=fix; ISSUE=4; REPO=org/repo; BRANCH=shipyard/issue-4; HERE="{tools}"
RUNNER_TEMP="{td}"; CHALLENGE_ELIGIBLE=""; CHALLENGE_PR=""; CHALLENGE_SHA=""; CHALLENGE_MARKDOWN=""
say() {{ echo "SAY:$*"; }}
''' + block + '''
printf 'ELIGIBLE=%s PR=%s SHA=%s\\n' "$CHALLENGE_ELIGIBLE" "$CHALLENGE_PR" "$CHALLENGE_SHA"
test ! -e .shipyard-challenge.json && echo REMOVED
git add -A
test -z "$(git diff --cached --name-only)" && echo NO_ARTIFACT
'''
            result = subprocess.run(["bash", "-c", harness], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("ELIGIBLE=1 PR=9 SHA=abc123", result.stdout)
            self.assertIn("REMOVED", result.stdout)

    def test_challenge_without_new_fixes_escalates_instead_of_no_change_open(self):
        script = SCRIPT.read_text()
        block = script[script.index("# A challenge with no new fixes"):script.index("# It also needs the agent")]
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            harness = f'''
set -u
cd "{repo}"
CHALLENGE_ELIGIBLE=1; CHALLENGE_SHA=abc123; OUTCOME=""
post_challenge() {{ echo "POST:$1"; }}
say() {{ echo "SAY:$*"; }}
status() {{ echo "NO_CHANGE_OPEN"; }}
''' + block + '''
echo "NOT_REACHED"
'''
            result = subprocess.run(["bash", "-c", harness], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("POST:abc123", result.stdout)
            self.assertNotIn("NO_CHANGE_OPEN", result.stdout)
            self.assertNotIn("NOT_REACHED", result.stdout)

    def test_post_challenge_posts_pr_marker_and_judge_label(self):
        script = SCRIPT.read_text()
        function = script[script.index("# Post a validated challenge"):script.index("# Paths a job commits")]
        with tempfile.TemporaryDirectory() as td:
            markdown = Path(td) / "challenge.md"
            markdown.write_text("## Challenged pr-review findings\n")
            cli = Path(td) / "cli"
            cli.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$CLI_LOG\"\n")
            cli.chmod(0o755)
            log = Path(td) / "calls"
            harness = f'''
set -u
REPO=org/repo; ISSUE=4; ROUND=2; SHIPYARD_CLI="{cli}"; CLI_LOG="{log}"
CHALLENGE_PR=9; CHALLENGE_MARKDOWN="{markdown}"; RUNNER_TEMP="{td}"
fail() {{ echo "FAIL:$*"; exit 1; }}
status() {{ echo "STATUS:$OUTCOME:$1"; }}
say() {{ echo "SAY:$*"; }}
''' + function + '''
post_challenge deadbeef
'''
            result = subprocess.run(["bash", "-c", harness], env=dict(os.environ, CLI_LOG=str(log)),
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("STATUS:challenge:challenge filed; the Judge decides", result.stdout)
            calls = log.read_text()
            self.assertIn("/issues/9/comments", calls)
            self.assertIn("labels[]=needs:judge", calls)
            self.assertIn("<!-- agent-challenge pr:9 sha:deadbeef round:2 -->", calls)


if __name__ == "__main__":
    unittest.main()
