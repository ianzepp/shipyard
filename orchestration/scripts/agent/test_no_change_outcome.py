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
        elapsed_s: int | None = None,
        action_count: int | None = None,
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

            elapsed_line = f'AGENT_ELAPSED="{elapsed_s}"' if elapsed_s is not None else 'AGENT_ELAPSED=""'
            actions_line = f'AGENT_ACTION_COUNT="{action_count}"' if action_count is not None else 'AGENT_ACTION_COUNT=""'
            harness = f"""
set -u
cd "{repo}"
MODE=new
ISSUE=14842
MAIN=abc1234
HERE="{AGENT_DIR}"
RUNNER_TEMP="{td_path}"
FINAL="{final}"
ACTIONS=""
{elapsed_line}
{actions_line}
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

    def test_zero_effort_early_fold_routes_to_retryable_end_round_not_no_change_open(self) -> None:
        dw = json.dumps({
            "items": [
                {"item": "Implement seven bit methods", "met": False, "evidence": "Not implemented; lowering remains open."},
            ]
        })
        res = self._run_zero_change_block(
            final_text="No implementation changes were made; all done-when items remain open.\n",
            done_when_content=dw,
            elapsed_s=74,
            action_count=6,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("END_ROUND:early-fold:", res.stdout)
        self.assertNotIn("OUTCOME=no-change-open", res.stdout)

    def test_fast_zero_change_with_substantiated_blocker_stays_no_change_open(self) -> None:
        dw = json.dumps({
            "items": [
                {"item": "Run CUDA verify", "met": False, "evidence": "Blocked: GPU hardware unavailable on this lane."},
            ]
        })
        res = self._run_zero_change_block(
            final_text="Cannot complete without CUDA hardware.\n",
            done_when_content=dw,
            elapsed_s=45,
            action_count=3,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("OUTCOME=no-change-open\n", res.stdout)
        self.assertNotIn("END_ROUND:early-fold:", res.stdout)

        # Leading-dot `.github/workflows/...` path is recognized as a real blocker (not an early-fold)
        res_wf = self._run_zero_change_block(
            final_text="Cannot edit `.github/workflows/ci.yml` from this lane.\n",
            done_when_content=json.dumps({"items": [{"item": "Edit CI", "met": False, "evidence": "Requires .github/workflows/ci.yml"}]}),
            elapsed_s=35,
            action_count=2,
        )
        self.assertIn("OUTCOME=no-change-open\n", res_wf.stdout)
        self.assertNotIn("END_ROUND:early-fold:", res_wf.stdout)

        # Bare compiler/GPU domain words (metal, operator, ruling, dependency, language:ruled)
        # do NOT mask a zero-effort fold when no actual external blocker is cited.
        res_domain = self._run_zero_change_block(
            final_text="No edits made; Metal operator lowering and dependency resolution remain unimplemented despite language:ruled.\n",
            done_when_content=json.dumps({"items": [{"item": "Lower operator", "met": False, "evidence": "Per the ruling, Metal lowering is not implemented yet."}]}),
            elapsed_s=60,
            action_count=5,
        )
        self.assertIn("END_ROUND:early-fold:", res_domain.stdout)
        self.assertNotIn("OUTCOME=no-change-open", res_domain.stdout)

    def test_long_investigation_or_claimed_complete_never_classified_as_early_fold(self) -> None:
        dw_partial = json.dumps({
            "items": [{"item": "Implement", "met": False, "evidence": "Not implemented."}]
        })
        res_long = self._run_zero_change_block(
            final_text="No changes made.\n",
            done_when_content=dw_partial,
            elapsed_s=240,
            action_count=4,
        )
        self.assertIn("OUTCOME=no-change-open\n", res_long.stdout)
        self.assertNotIn("END_ROUND:early-fold:", res_long.stdout)

        dw_all = json.dumps({
            "items": [{"item": "Already done", "met": True, "evidence": "Present in src/lib.rs"}]
        })
        res_all = self._run_zero_change_block(
            final_text="Present on main.\n",
            done_when_content=dw_all,
            elapsed_s=30,
            action_count=2,
        )
        self.assertIn("OUTCOME=no-change-open\n", res_all.stdout)
        self.assertNotIn("END_ROUND:early-fold:", res_all.stdout)

    def test_run_agent_brief_authorizes_cto_stages_and_plan_defaults(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("Follow any stated defaults in `Clarifications & Boundaries`", text)
        self.assertIn("explicitly defines\nnumbered implementation stages", text)
        self.assertIn("Never exit with zero edits solely because", text)


if __name__ == "__main__":
    unittest.main()
