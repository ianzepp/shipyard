import importlib.machinery
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


class InfraFailureTests(unittest.TestCase):
    def test_stage_comments(self):
        os.environ.setdefault("SHIPYARD_ORG_CONFIG_DIR", tempfile.gettempdir())
        os.environ.setdefault("REPO", "example/app")
        os.environ.setdefault("ISSUE", "42")
        stages = {
            "triage": "triage-outcome: failed run:old blocked-by:",
            "plan": "agent-plan-failed run:old round:1",
            "reject": "reject-review-failed run:old",
        }
        for stage, marker in stages.items():
            loader = importlib.machinery.SourceFileLoader(f"infra_{stage}", str(ROOT / stage / f"run-status-{stage}"))
            spec = importlib.util.spec_from_loader(loader.name, loader)
            mod = importlib.util.module_from_spec(spec)
            loader.exec_module(mod)
            bot = {"id": 17, "user": {"login": "trusted[bot]"}, "body": f"<!-- {marker} -->\nold"}
            human = {"id": 18, "user": {"login": "person"}, "body": "hello"}
            cases = [
                ("first", [[]], None, 1),
                ("legacy", [[bot]], 17, 2),
                ("increment", [[dict(bot, body=f"<!-- {marker} attempts:4 -->\nold")]], 17, 5),
                ("intervening", [[bot], [human]], None, 1),
                ("intervening bot", [[bot, dict(human, user={"login": "trusted[bot]"})]], None, 1),
                ("untrusted marker", [[dict(bot, user={"login": "person"})]], None, 1),
                ("malformed count", [[dict(bot, body=f"<!-- {marker} attempts:{'9' * 5000} -->")]], 17, 2),
                ("bad user", [[dict(bot, user={"login": []})]], None, 1),
                ("other stage", [[dict(bot, body="<!-- other-failed run:old -->")]], None, 1),
                ("malformed lookup", None, None, 1),
            ]
            for name, pages, edit_id, attempts in cases:
                with self.subTest(stage=stage, case=name):
                    response = json.dumps(pages) if pages is not None else "bad json"
                    with mock.patch.object(mod, "REPO", "example/app"), mock.patch.object(mod, "ISSUE", 42), \
                         mock.patch.object(mod, "RUN_ID", "new"), mock.patch.object(mod, "RUN_URL", "https://new"), \
                         mock.patch.object(mod, "TRUSTED_BOTS", {"trusted[bot]"}), \
                         mock.patch.object(mod, "gh_json", return_value={"labels": []}), \
                         mock.patch.object(mod, "gh", side_effect=[response, ""]) as gh:
                        self.assertEqual(mod.post_infra_failure("latest reason"), 2)
                    lookup, write = gh.call_args_list
                    self.assertEqual(lookup.args, ("api", "--paginate", "--slurp", "repos/example/app/issues/42/comments?per_page=100"))
                    self.assertTrue(mod.gh_tokens.is_read_gh(lookup.args))
                    self.assertFalse(mod.gh_tokens.is_read_gh(write.args))
                    self.assertFalse(lookup.kwargs["check"])
                    self.assertFalse(write.kwargs["check"])
                    if edit_id:
                        self.assertEqual(write.args[:4], ("api", "-X", "PATCH", f"repos/example/app/issues/comments/{edit_id}"))
                    else:
                        self.assertEqual(write.args[:2], ("api", "repos/example/app/issues/42/comments"))
                    body = write.args[-1]
                    self.assertIn(f"attempts:{attempts} -->", body)
                    self.assertIn("run:new", body)
                    self.assertIn("latest reason", body)
                    self.assertIn("https://new", body)

    def test_api_errors_do_not_mask_failure(self):
        import infra_failure
        for responses in ([TimeoutError("lookup"), ""], ["[[]]", TimeoutError("post")],
                          [json.dumps([[{"id": 1, "user": {"login": "bot"}, "body": "<!-- fail -->"}]]), TimeoutError("patch")]):
            with self.subTest(responses=responses):
                gh = mock.Mock(side_effect=responses)
                infra_failure.post(gh, "a/b", 1, {"bot"}, "fail", lambda n: str(n))
                self.assertEqual(gh.call_count, 2)
