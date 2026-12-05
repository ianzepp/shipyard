import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


AGENT_DIR = Path(__file__).resolve().parent
SCRIPT = AGENT_DIR / "run-agent"


class NoChangeOutcomeTest(unittest.TestCase):
    def _run_zero_change_block(
        self,
        *,
        final_text: str,
        done_when_content: str | None = None,
        dropped: str = "",
    ) -> subprocess.CompletedProcess:
        script = SCRIPT.read_text(encoding="utf-8")
        start = script.index('# It also needs the agent\'s reply:')
        end = script.index('# 4. The proof, run by the job too:', start)
        block = script[start:end]

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            repo = td_path / "repo"
            repo.mkdir()
            final = td_path / "final.txt"
            final.write_text(final_text, encoding="utf-8")
            if done_when_content is not None:
                (repo / ".done-when").write_text(done_when_content, encoding="utf-8")

            harness = f"""
set -u
cd "{repo}"
MODE=new
MAIN=abc1234
HERE="{AGENT_DIR}"
RUNNER_TEMP="{td_path}"
FINAL="{final}"
DROPPED={json.dumps(dropped)}
DROPPED_REF=""
OUTCOME=""
git() {{
  case "$1" in
    diff) return 0 ;;   # zero diff against MAIN
    reset) return 0 ;;
    *) return 0 ;;
  esac
}}
drop_wip() {{ echo "DROP_WIP"; }}
say() {{ echo "SAY:$*"; }}
end_round() {{ echo "END_ROUND:$2:$1"; exit 0; }}
status() {{
  printf 'OUTCOME=%s\\n' "$OUTCOME"
  printf 'TITLE=%s\\n' "$1"
  printf 'BODY=%s\\n' "$2"
}}
""" + block + '\necho "FELL_THROUGH_TO_PROOF"\n'

            return subprocess.run(
                ["bash", "-c", harness],
                env=dict(os.environ, RUNNER_TEMP=str(td_path)),
                text=True,
                capture_output=True,
            )

    def test_no_change_without_done_when_routes_to_no_change_open_never_inspected(self) -> None:
        res = self._run_zero_change_block(
            final_text="No changes handed in: exact lowering remains unfinished; gfortran and fpc are unavailable.\n",
            done_when_content=None,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("OUTCOME=no-change-open\n", res.stdout)
        self.assertNotIn("OUTCOME=inspected", res.stdout)
        self.assertIn("did not write a `.done-when`", res.stdout)
        self.assertIn("DROP_WIP", res.stdout)
        self.assertNotIn("FELL_THROUGH_TO_PROOF", res.stdout)

    def test_no_change_with_partial_done_when_routes_to_no_change_open(self) -> None:
        dw = json.dumps({
            "items": [
                {"item": "Lower exact ints", "met": False, "evidence": "not implemented yet"},
            ]
        })
        res = self._run_zero_change_block(
            final_text="Both backends still need target-specific validators.\n",
            done_when_content=dw,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("OUTCOME=no-change-open\n", res.stdout)
        self.assertNotIn("OUTCOME=inspected", res.stdout)
        self.assertIn("Lower exact ints", res.stdout)
        self.assertIn("DROP_WIP", res.stdout)

    def test_no_change_with_complete_done_when_still_routes_to_review_not_autoclose(self) -> None:
        dw = json.dumps({
            "items": [
                {"item": "Feature already on main", "met": True, "evidence": "verified in src/lib.rs"},
            ]
        })
        res = self._run_zero_change_block(
            final_text="Already implemented on main.\n",
            done_when_content=dw,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("OUTCOME=no-change-open\n", res.stdout)
        self.assertNotIn("OUTCOME=inspected", res.stdout)
        self.assertIn("pending verification by `status:reject`", res.stdout)
        self.assertIn("Feature already on main", res.stdout)
        self.assertIn("DROP_WIP", res.stdout)

    def test_no_change_with_malformed_done_when_ends_round_bad_done_when(self) -> None:
        res = self._run_zero_change_block(
            final_text="Nothing changed.\n",
            done_when_content="{not valid json",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("END_ROUND:bad-done-when:", res.stdout)
        self.assertNotIn("OUTCOME=inspected", res.stdout)

    def test_no_change_with_dropped_strays_routes_to_no_change_open(self) -> None:
        res = self._run_zero_change_block(
            final_text="Tried editing workflow.\n",
            dropped="- `.github/workflows/ci.yml`",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("OUTCOME=no-change-open\n", res.stdout)
        self.assertNotIn("OUTCOME=inspected", res.stdout)
        self.assertNotIn("DROP_WIP", res.stdout)


if __name__ == "__main__":
    unittest.main()
