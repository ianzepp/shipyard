"""Regression coverage for managed and legacy branch consumers."""
import importlib.machinery
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(SCRIPTS / path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class NamespaceTests(unittest.TestCase):
    def setUp(self):
        self.org = tempfile.TemporaryDirectory()
        self.addCleanup(self.org.cleanup)
        self.env = mock.patch.dict(os.environ, {"SHIPYARD_ORG_CONFIG_DIR": self.org.name, "REPO": "org/repo", "ISSUE": "7", "SHIPYARD_BRANCH_PREFIX": "custom/team", "PATH": os.environ.get("PATH", os.defpath)}, clear=True)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_agent_branch_defaults_and_resume(self):
        script = (SCRIPTS / "agent/run-agent").read_text()
        init = script[script.index('WORK=$(git rev-parse'):script.index('# The job\'s own tools')]
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["git", "init", "-q", td], check=True)
            env = dict(os.environ, ORG_TOOLS=str(SCRIPTS))
            def run(extra):
                return subprocess.check_output(["bash", "-c", init + '\nprintf "%s %s" "$BRANCH" "$WIP_PREFIX"'], cwd=td, env={**env, **extra}, text=True)
            self.assertEqual(run({}), "custom/team/issue-7 custom/team/wip/7")
            self.assertEqual(run({"BRANCH_IN": "human/topic"}), "human/topic custom/team/wip/7")
            self.assertEqual(run({"SHIPYARD_BRANCH_PREFIX": ""}), "shipyard/issue-7 shipyard/wip/7")
            config = Path(td) / ".shipyard"
            config.mkdir()
            (config / "config.toml").write_text('[repo]\nbranch_prefix = "from-config"\n')
            self.assertEqual(run({}), "from-config/issue-7 from-config/wip/7")

    def test_claimed_dispatches_configured_branch(self):
        claimed = load("namespace_claimed", "claimed/run-status-claimed")
        issue = {"state": "open", "labels": [{"name": "status:pick"}, {"name": "status:claimed"}]}
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"GH_TOKEN": "token", "RUNNER_TEMP": td}), \
             mock.patch.object(claimed, "MODELS_TOML", Path(td) / "absent"), \
             mock.patch.object(claimed, "AGENT_SCRIPT", SCRIPTS / "agent/run-agent"), \
             mock.patch.object(claimed, "gh_json", side_effect=[{"private": True}, issue, [[]], [[]], issue, issue]), \
             mock.patch.object(claimed.discovery, "is_discovery", return_value=False), \
             mock.patch.object(claimed, "has_open_pr", return_value=False), \
             mock.patch.object(claimed, "active_runs_in_repo", return_value=(set(), {}, {})), \
             mock.patch.object(claimed, "maybe_route_rejection"), \
             mock.patch.object(claimed.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
            self.assertEqual(claimed.main(), 0)
            self.assertEqual(run.call_args.kwargs["env"]["BRANCH_IN"], "custom/team/issue-7")

    def test_wip_preference_numeric_sort_and_legacy_fallback(self):
        script = (SCRIPTS / "agent/run-agent").read_text()
        block = script[script.index('find_wip() {'):script.index('\nif [ -n "$WIP_REF" ]')]
        with tempfile.TemporaryDirectory() as td:
            git = Path(td) / "git"
            git.write_text('#!/bin/sh\ncase "$4" in\n *custom/team*) printf "%s\\n" "a refs/heads/custom/team/wip/7/9" "a refs/heads/custom/team/wip/7/12" "a refs/heads/custom/team/wip/7/not-a-run";;\n *agent-wip*) printf "%s\\n" "a refs/heads/agent-wip/7/100";;\nesac\n')
            git.chmod(0o755)
            env = dict(os.environ, PATH=td + os.pathsep + os.defpath)
            def run(prefix):
                return subprocess.check_output(["bash", "-c", 'ISSUE=7; WIP_PREFIX="$1"\n' + block + '\nprintf "%s" "$WIP_REF"', "bash", prefix], env=env, text=True)
            self.assertEqual(run("custom/team/wip/7"), "custom/team/wip/7/12")
            self.assertEqual(run("empty/wip/7"), "agent-wip/7/100")

    def test_save_wip_creates_namespaced_ref(self):
        script = (SCRIPTS / "agent/run-agent").read_text()
        functions = script[script.index('rebase_in_progress() {'):script.index('\nfail() {')]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "work"
            root.mkdir()
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, text=True).strip()
            git("init", "-q")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.com")
            (root / "file").write_text("base")
            git("add", "file")
            git("commit", "-qm", "base")
            base = git("rev-parse", "HEAD")
            (root / "file").write_text("unfinished")
            origin = Path(td) / "origin.git"
            subprocess.run(["git", "init", "--bare", "-q", str(origin)], check=True)
            git("remote", "add", "origin", str(origin))
            env = dict(os.environ, AGENT_RAN="1", START=base, JOIN="", WIP_SAVED="", WIP_PREFIX="custom/team/wip/7",
                       GIT_COMMIT_NAME="Test", GIT_COMMIT_EMAIL="test@example.com", GITHUB_RUN_ID="101")
            subprocess.run(["bash", "-c", functions + '\nsay() { :; }; drop_wip() { :; }; save_wip'], cwd=root, env=env, check=True)
            saved = subprocess.check_output(["git", "--git-dir", str(origin), "show", "refs/heads/custom/team/wip/7/101:file"], text=True)
            self.assertEqual(saved, "unfinished")

    def test_scope_and_dropped_ref_on_owned_and_human_branches(self):
        script = (SCRIPTS / "agent/run-agent").read_text()
        functions = script[script.index('same_as() {'):script.index('# Resolve model, reasoning')]
        for branch, owned in (("custom/team/issue-7", True), ("agent/issue-7", True), ("human/issue-7", False)):
            with self.subTest(branch=branch), tempfile.TemporaryDirectory() as td:
                root = Path(td) / "work"
                root.mkdir()
                def git(*args):
                    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()
                git("init", "-q")
                git("config", "user.name", "Test")
                git("config", "user.email", "test@example.com")
                (root / "guard.txt").write_text("base")
                git("add", "guard.txt")
                git("commit", "-qm", "base")
                base = git("rev-parse", "HEAD")
                (root / "guard.txt").write_text("changed")
                git("commit", "-qam", "change")
                origin = Path(td) / "origin.git"
                subprocess.run(["git", "init", "--bare", "-q", str(origin)], check=True)
                git("remote", "add", "origin", str(origin))
                env = dict(os.environ, BRANCH=branch, BRANCH_PREFIX="custom/team", ISSUE="7", RUNNER_TEMP=td,
                           MAIN=base, START=git("rev-parse", "HEAD"), TITLE="", BODY="", GUARDED_PATHS="guard|guard.txt|^$",
                           GIT_COMMIT_NAME="Test", GIT_COMMIT_EMAIL="test@example.com", GITHUB_RUN_ID="101")
                subprocess.run(["bash", "-c", functions + '\nDROPPED_REF=""; say() { :; }; drop_strays'], cwd=root, env=env, check=True)
                self.assertEqual((root / "guard.txt").read_text(), "base" if owned else "changed")
                found = subprocess.run(["git", "--git-dir", str(origin), "show-ref", "--verify", "--quiet", "refs/heads/custom/team/dropped/7/101"]).returncode == 0
                self.assertEqual(found, owned)

    def test_workflows_path_is_always_dropped_even_when_named_in_issue(self):
        script = (SCRIPTS / "agent/run-agent").read_text()
        guard_def = script[script.index("GUARDED_PATHS='"):script.index("DROPPED=\"\"")]
        functions = script[script.index('same_as() {'):script.index('# Resolve model, reasoning')]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "work"
            root.mkdir()
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, text=True).strip()
            git("init", "-q")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.com")
            (root / ".github/workflows").mkdir(parents=True)
            (root / ".github/workflows/ci.yml").write_text("name: base\n")
            (root / ".github/shipyard").mkdir(parents=True)
            (root / ".github/shipyard/AGENTS.md").write_text("base\n")
            git("add", ".")
            git("commit", "-qm", "base")
            base = git("rev-parse", "HEAD")
            (root / ".github/workflows/ci.yml").write_text("name: mutated\n")
            (root / ".github/workflows/new.yml").write_text("name: new\n")
            (root / ".github/shipyard/AGENTS.md").write_text("updated\n")
            origin = Path(td) / "origin.git"
            subprocess.run(["git", "init", "--bare", "-q", str(origin)], check=True)
            git("remote", "add", "origin", str(origin))
            env = dict(
                os.environ,
                BRANCH="custom/team/issue-7",
                BRANCH_PREFIX="custom/team",
                ISSUE="7",
                RUNNER_TEMP=td,
                MAIN=base,
                START=base,
                TITLE="Add .github/workflows/new.yml and update .github/shipyard/AGENTS.md",
                BODY="Scope includes .github/workflows/new.yml and .github/workflows/ci.yml",
                GIT_COMMIT_NAME="Test",
                GIT_COMMIT_EMAIL="test@example.com",
                GITHUB_RUN_ID="102",
            )
            subprocess.run(
                ["bash", "-c", guard_def + "\nDROPPED=''; DROPPED_REF=''; : > \"$RUNNER_TEMP/dropped-$ISSUE.txt\"\n" + functions + "\nsay() { :; }; drop_strays"],
                cwd=root, env=env, check=True,
            )
            self.assertEqual((root / ".github/workflows/ci.yml").read_text(), "name: base\n")
            self.assertFalse((root / ".github/workflows/new.yml").exists())
            # Non-workflow .github/ file IS allowed because issue text named .github/
            self.assertEqual((root / ".github/shipyard/AGENTS.md").read_text(), "updated\n")

    def test_triage_checks_both_prefixes_even_if_one_query_fails(self):
        triage = load("namespace_triage", "triage/triage-post")
        calls = []
        def api(path):
            calls.append(path)
            if path == "repos/org/repo":
                return [{"private": True}]
            if path.endswith("/issues?state=open&per_page=100"):
                return []
            if path.endswith("/issues/7"):
                return [{"body": ""}]
            if "head=org:custom/team/issue-7" in path:
                raise RuntimeError("failed query")
            if "head=org:agent/issue-7" in path:
                return [{"number": 2, "state": "closed", "closed_at": "2026", "title": "legacy"}]
            return []
        with tempfile.TemporaryDirectory() as td, mock.patch.object(triage, "gh_items", side_effect=api), mock.patch.object(triage, "git", return_value=""):
            triage.material(td)
            self.assertIn("#2", (Path(td) / "failed-prs.md").read_text())
            self.assertTrue(any("head=org:custom/team/issue-7" in p for p in calls))
            self.assertTrue(any("head=org:agent/issue-7" in p for p in calls))

    def test_failed_pr_readers_choose_newest_across_namespaces(self):
        judge = load("namespace_judge", "judge/run-needs-judge")
        cto = load("namespace_cto", "cto/run-needs-cto")
        compact = load("namespace_compact", "compact/run-needs-compact")
        for newest in ("custom/team", "agent"):
            def api(*args, **kwargs):
                path = args[-1]
                if "head=org:custom/team/issue-7" in path:
                    return [{"number": 1, "state": "closed", "closed_at": "2026" if newest == "custom/team" else "2025", "title": "custom"}]
                if "head=org:agent/issue-7" in path:
                    return [{"number": 2, "state": "closed", "closed_at": "2026" if newest == "agent" else "2025", "title": "legacy"}]
                return []
            expected = 1 if newest == "custom/team" else 2
            for mod in (judge, cto, compact):
                with self.subTest(mod=mod.__name__, newest=newest), mock.patch.object(mod, "gh_json", side_effect=api):
                    if mod is judge:
                        self.assertEqual(mod.find_failed_pr([], False)["number"], expected)
                    elif mod is cto:
                        self.assertIn(f"#{expected}", mod.fetch_failed_pr_summary([], False))
                    else:
                        self.assertIn(f"#{expected}", mod.fetch_linked_prs([], False))

    def test_reader_quotes_prefix_in_query(self):
        judge = load("namespace_judge_quote", "judge/run-needs-judge")
        with mock.patch.dict(os.environ, {"SHIPYARD_BRANCH_PREFIX": "team+ops"}), \
             mock.patch.object(judge, "gh_json", return_value=[]) as api:
            judge.find_failed_pr([], False)
        self.assertTrue(any("head=org:team%2Bops/issue-7" in call.args[-1] for call in api.call_args_list))

    def test_ceo_board_and_close_guard_use_managed_prefixes(self):
        ceo = load("namespace_ceo_board", "ceo/run-needs-ceo")
        prs = [{"number": n, "head": {"ref": branch}, "labels": []}
               for n, branch in ((1, "custom/team/issue-7"), (2, "agent/issue-8"), (3, "human/issue-9"))]
        with mock.patch.object(ceo, "fetch_open_issues", return_value=[]), \
             mock.patch.object(ceo, "fetch_open_prs", return_value=prs), \
             mock.patch.object(ceo, "fetch_active_runs", return_value={"by_workflow": {}, "agent_busy_issues": set()}):
            state = ceo.collect_repo_state({"body": ""}, False, {})
        self.assertEqual(state["metrics"]["open_agent_prs"], 2)
        self.assertEqual(state["pr_by_issue"], {7: 1, 8: 2})
        for branch, accepted in (("custom/team/issue-7", True), ("agent/issue-7", True), ("human/issue-7", False)):
            info = {"state": "OPEN", "headRefName": branch, "labels": [{"name": "status:stuck"}]}
            with self.subTest(branch=branch), mock.patch.object(ceo, "_fetch_pr_rest", return_value=info), \
                 mock.patch.object(ceo, "gh_json", return_value={"state": "open", "labels": []}), \
                 mock.patch.object(ceo, "gh") as gh, mock.patch.object(ceo, "delete_label"):
                executed, rejected = ceo.execute_plan({"decision": "act", "pr_ops": [{"pr": 1, "action": "close"}]}, state)
                self.assertEqual(bool(executed), accepted)
                self.assertEqual(bool(rejected), not accepted)
                self.assertEqual(gh.called, accepted)
                if accepted:
                    gh.assert_called_once_with("api", "-X", "PATCH", "repos/org/repo/pulls/1", "-f", "state=closed")

    def test_ceo_merge_guard_accepts_only_managed_prefixes(self):
        ceo = load("namespace_ceo", "ceo/run-needs-ceo")
        pr = {"state": "OPEN", "headRefOid": "abc", "labels": [{"name": "status:stuck"}],
              "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN",
              "statusCheckRollup": [{"status": "COMPLETED", "conclusion": "SUCCESS"}]}
        for branch in ("custom/team/issue-7", "agent/issue-7"):
            self.assertTrue(ceo._is_pr_all_green(dict(pr, headRefName=branch), [], {"state": "closed"})[0])
        with mock.patch.dict(os.environ, {"SHIPYARD_BRANCH_PREFIX": ""}):
            self.assertTrue(ceo._is_pr_all_green(dict(pr, headRefName="shipyard/issue-7"), [], {"state": "closed"})[0])
        for branch in ("human/issue-7", "customXteam/issue-7", "custom/team/issue-7-extra"):
            self.assertFalse(ceo._is_pr_all_green(dict(pr, headRefName=branch), [], {"state": "closed"})[0])


if __name__ == "__main__":
    unittest.main()
