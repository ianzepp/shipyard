import base64
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest import mock

with mock.patch.dict(os.environ, {"REPO": "org/repo"}, clear=False):
    loader = importlib.machinery.SourceFileLoader(
        'run_status_pick', str(Path(__file__).with_name('run-status-pick')))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    runner = importlib.util.module_from_spec(spec)
    loader.exec_module(runner)


def issue(number, labels=(), *, user='writer', assignees=(), blocked=0, state='open'):
    return {
        'number': number,
        'state': state,
        'labels': [{'name': name} for name in labels],
        'assignees': list(assignees),
        'user': {'login': user},
        'author_association': 'MEMBER' if user == 'writer' else 'NONE',
        'issue_dependencies_summary': {'blocked_by': blocked},
    }


def pr(number, linked, *, draft=False, stuck=False, repo='org/repo'):
    labels = ['status:stuck'] if stuck else []
    return {
        'number': number,
        'draft': draft,
        'labels': [{'name': name} for name in labels],
        'head': {'ref': f'shipyard/issue-{linked}', 'repo': {'full_name': repo}},
    }


class StatusPickTest(unittest.TestCase):
    def test_managed_repo_defers_to_installation(self):
        with mock.patch.object(runner, "read_config", return_value={"repo": {"fleet_gateway": "https://example.org/v1"}}), \
             mock.patch.object(runner, "api", side_effect=AssertionError):
            runner.main()

    def setUp(self):
        runner.REPO = 'org/repo'
        runner.ISSUE = ''
        runner.ACTOR = 'writer'
        runner.EVENT_NAME = 'issues'
        runner.TRUSTED_BOTS = {'github-actions[bot]'}
        runner._PERM_CACHE.clear()
        self.private = False
        self.toml = b'[repo]\n'
        self.org_toml = None
        self.prs = []
        self.claimed = []
        self.pick = []
        self.details = {}
        self.comments = {}
        self.events = {}
        self.deleted_labels = []
        self.posted_comments = []
        self.permissions = {'writer': 'write', 'reader': 'read', 'outsider': 'none'}
        self.writes = []
        self.patch = mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=self.gh)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def gh(self, args, **kwargs):
        self.assertEqual(args[0], 'api')
        path = args[1]
        if path.startswith("repos/org/.github/contents/"):
            if self.org_toml is None or "models.toml" in path:
                raise RuntimeError("HTTP 404")
            return json.dumps({"content": base64.b64encode(self.org_toml).decode()})
        method = args[args.index('-X') + 1] if '-X' in args else 'GET'
        data = json.loads(kwargs['inp']) if kwargs.get('inp') else None
        prefix = 'repos/org/repo'
        suffix = path[len(prefix):]
        if suffix == '/contents/.github/shipyard/models.toml?ref=main':
            raise RuntimeError('HTTP 404')
        if suffix == '/contents/.github/shipyard/config.toml?ref=main':
            if self.toml is None:
                raise RuntimeError('HTTP 404 not found')
            return json.dumps({'content': base64.b64encode(self.toml).decode()})
        if suffix == '':
            return json.dumps({'private': self.private})
        if suffix.startswith('/collaborators/'):
            login = suffix.removeprefix('/collaborators/').split('/')[0]
            return json.dumps({'permission': self.permissions.get(login, 'none')})
        if suffix.startswith('/pulls?'):
            return json.dumps([self.prs])
        if suffix.startswith('/issues?state=open&labels=status%3Aclaimed'):
            return json.dumps([self.claimed])
        if suffix.startswith('/issues?state=open&labels=status%3Apick'):
            return json.dumps([self.pick])
        if method == 'POST' and suffix.endswith('/labels'):
            self.writes.append((int(suffix.split('/')[2]), data['labels']))
            return '{}'
        if method == 'DELETE' and '/labels/' in suffix:
            self.deleted_labels.append((int(suffix.split('/')[2]), suffix.rsplit('/labels/', 1)[1]))
            return '{}'
        if method == 'POST' and suffix.endswith('/comments'):
            self.posted_comments.append((int(suffix.split('/')[2]), data['body']))
            return '{}'
        if method == 'GET' and suffix.startswith('/issues/') and '/comments?' in suffix:
            number = int(suffix.split('/')[2])
            return json.dumps([self.comments.get(number, [])])
        if method == 'GET' and suffix.startswith('/issues/') and '/events?' in suffix:
            number = int(suffix.split('/')[2])
            return json.dumps([self.events.get(number, [])])
        if method == 'GET' and suffix.startswith('/issues/'):
            number = int(suffix.rsplit('/', 1)[-1])
            if number in self.details:
                return json.dumps(self.details[number])
            return json.dumps(next(i for i in self.pick if i['number'] == number))
        raise AssertionError((path, method))

    def claimed_writes(self):
        return self.writes

    def test_counts_active_prs_and_claimed_issues_without_double_counting(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 4\n'
        self.prs = [
            pr(1, 1),
            pr(2, 2, draft=True),
            pr(3, 3, stuck=True),
            pr(4, 4, repo='other/repo'),
        ]
        self.claimed = [issue(3, ['status:claimed']), issue(5, ['status:claimed']),
                        issue(6, ['status:claimed'])]
        self.pick = [issue(10, ['status:pick', 'priority:p0']),
                     issue(11, ['status:pick', 'priority:p0'])]
        runner.main()
        # One active PR plus two claimed issues without PRs leaves one slot.
        # A stuck PR and its claimed issue are not counted twice.
        self.assertEqual(self.claimed_writes(), [(10, ['agent:t2', 'status:claimed'])])

    def test_ignored_candidate_is_not_claimed_or_counted(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 1\n'
        self.claimed = [issue(5, ['status:claimed', 'status:ignore'])]
        self.pick = [issue(10, ['status:pick', 'priority:p0', 'status:ignore']),
                     issue(11, ['status:pick', 'priority:p1'])]
        runner.main()
        self.assertEqual(self.claimed_writes(), [(11, ['agent:t2', 'status:claimed'])])

    def test_human_takeovers_release_capacity_without_label_writes(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 1\n'
        self.claimed = [issue(4, ['status:claimed'], assignees=[{'login': 'operator'}]),
                        issue(5, ['status:claimed', 'needs:human']),
                        issue(6, ['status:claimed', 'needs-human'])]
        self.pick = [issue(11, ['status:pick'])]
        runner.main()
        self.assertEqual(self.claimed_writes(), [(11, ['agent:t2', 'status:claimed'])])

    def test_takeover_before_claim_advances_to_next_candidate(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 1\n'
        self.pick = [issue(10, ['status:pick']), issue(11, ['status:pick'])]
        self.details[10] = issue(10, ['status:pick'], assignees=[{'login': 'operator'}])
        runner.main()
        self.assertEqual(self.claimed_writes(), [(11, ['agent:t2', 'status:claimed'])])

    def test_cap_reached_claims_nothing(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 2\n'
        self.prs = [pr(1, 1)]
        self.claimed = [issue(2, ['status:claimed'])]
        self.pick = [issue(10, ['status:pick', 'priority:p0'])]
        runner.main()
        self.assertEqual(self.claimed_writes(), [])

    def test_blocked_candidates_and_priority_order(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 6\nlow_priority_labels = ["size:small"]\n'
        self.pick = [
            issue(20, ['status:pick']),
            issue(21, ['status:pick', 'priority:p0'], blocked=1),
            issue(22, ['status:pick', 'priority:p1']),
            issue(23, ['status:pick', 'priority:p2']),
            issue(24, ['status:pick', 'priority:p3']),
            issue(25, ['status:pick', 'size:small']),
            issue(19, ['status:pick', 'priority:p0']),
        ]
        runner.main()
        self.assertEqual([number for number, _ in self.claimed_writes()], [19, 22, 23, 20, 24, 25])

    def test_existing_agent_label_is_preserved(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 1\n'
        self.pick = [issue(30, ['status:pick', 'priority:p0', 'agent:t1'])]
        runner.main()
        self.assertEqual(self.claimed_writes(), [(30, ['status:claimed'])])

    def test_remote_config_sets_limit_and_tier(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 1\ndefault_tier = "t0"\n'
        self.pick = [issue(40, ['status:pick', 'priority:p0']),
                     issue(41, ['status:pick', 'priority:p0'])]
        runner.main()
        self.assertEqual(self.claimed_writes(), [(40, ['agent:t0', 'status:claimed'])])

    def test_remote_config_can_claim_t3(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 1\ndefault_tier = "t3"\n'
        self.pick = [issue(42, ['status:pick', 'priority:p0'])]
        runner.main()
        self.assertEqual(self.claimed_writes(), [(42, ['agent:t3', 'status:claimed'])])

    def test_missing_remote_config_uses_defaults(self):
        self.toml = None
        self.pick = [issue(40, ['status:pick', 'priority:p0'])]
        runner.main()
        self.assertEqual(self.claimed_writes(), [(40, ['agent:t2', 'status:claimed'])])

    def test_public_dispatch_requires_trusted_actor(self):
        self.private = False
        runner.EVENT_NAME = 'workflow_dispatch'
        runner.ACTOR = 'outsider'
        self.pick = [issue(50, ['status:pick', 'priority:p0'])]
        runner.main()
        self.assertEqual(self.claimed_writes(), [])

    def test_public_repo_filters_untrusted_candidate_authors(self):
        self.private = False
        self.pick = [issue(60, ['status:pick', 'priority:p0'], user='outsider'),
                     issue(61, ['status:pick', 'priority:p0'], user='writer')]
        runner.main()
        self.assertEqual(self.claimed_writes(), [(61, ['agent:t2', 'status:claimed'])])

    def test_associated_authors_need_write_permission_unless_trusted_bot(self):
        member = issue(62, ['status:pick'], user='reader')
        member['author_association'] = 'MEMBER'
        collaborator = issue(63, ['status:pick'], user='reader')
        collaborator['author_association'] = 'COLLABORATOR'
        bot = issue(64, ['status:pick'], user='github-actions[bot]')
        self.pick = [member, collaborator, bot, issue(65, ['status:pick'])]
        runner.main()
        self.assertEqual([number for number, _ in self.claimed_writes()], [64, 65])

    def test_missing_or_invalid_dependency_summary_fails_closed(self):
        for value in (None, {}, {'blocked_by': None}, {'blocked_by': -1},
                      {'blocked_by': False}, {'blocked_by': '0'}):
            with self.subTest(value=value):
                candidate = issue(70, ['status:pick'])
                candidate.pop('issue_dependencies_summary')
                self.pick = [candidate]
                self.details[70] = dict(candidate)
                if value is not None:
                    self.details[70]['issue_dependencies_summary'] = value
                runner.main()
                self.assertEqual(self.claimed_writes(), [])

    def test_missing_list_summary_uses_valid_detail(self):
        candidate = issue(71, ['status:pick'])
        candidate.pop('issue_dependencies_summary')
        self.pick = [candidate]
        self.details[71] = issue(71, ['status:pick'])
        runner.main()
        self.assertEqual(self.claimed_writes(), [(71, ['agent:t2', 'status:claimed'])])

    def test_public_repo_unresolved_dependency_detail_is_filtered(self):
        self.private = False
        candidate = issue(70, ['status:pick', 'priority:p0'])
        candidate.pop('issue_dependencies_summary')
        self.pick = [candidate]
        self.details[70] = issue(70, ['status:pick', 'priority:p0'], blocked=2)
        runner.main()
        self.assertEqual(self.claimed_writes(), [])

    def test_inherited_org_implement_setting(self):
        self.org_toml = b'[repo]\nimplement=false\n'
        self.pick = [issue(80, ['status:pick', 'priority:p0'])]
        with mock.patch.dict(os.environ, {"SHIPYARD_ORG_CONFIG_DIR": "", "REPO": "org/repo"}):
            runner.main()
            self.assertEqual(self.claimed_writes(), [])
            self.toml = b'[repo]\nimplement=true\n'
            runner.main()
            self.assertTrue(self.claimed_writes())

    def test_implement_false_drains_without_claiming_new_picks(self):
        self.toml = b'[repo]\nimplement = false\n'
        self.pick = [issue(80, ['status:pick', 'priority:p0'])]
        runner.main()
        self.assertEqual(self.claimed_writes(), [])

    def test_invalid_implement_flag_raises_without_claiming(self):
        self.toml = b'[repo]\nimplement = "no"\n'
        self.pick = [issue(81, ['status:pick', 'priority:p0'])]
        with self.assertRaises(ValueError):
            runner.main()
        self.assertEqual(self.claimed_writes(), [])

    def test_circuit_breaker_parks_looping_candidate_and_claims_healthy_one(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 1\nmax_pick_cycles = 2\n'
        self.pick = [
            issue(10, ['status:pick', 'priority:p0']),
            issue(11, ['status:pick', 'priority:p1']),
        ]
        self.events[10] = [
            {'event': 'labeled', 'label': {'name': 'status:pick'}, 'created_at': f'2026-12-01T0{i}:00:00Z'}
            for i in range(3)
        ]
        self.events[11] = [
            {'event': 'labeled', 'label': {'name': 'status:pick'}, 'created_at': '2026-12-01T00:00:00Z'},
        ]
        runner.main()
        self.assertIn((10, ['status:parked', 'needs:human']), self.writes)
        self.assertIn((11, ['agent:t2', 'status:claimed']), self.writes)
        self.assertEqual(len(self.posted_comments), 1)
        self.assertEqual(self.posted_comments[0][0], 10)
        self.assertTrue(self.posted_comments[0][1].startswith('<!-- circuit-breaker'))
        self.assertIn((10, 'status%3Apick'), self.deleted_labels)

    def test_circuit_breaker_reset_comment_allows_fresh_window(self):
        self.toml = b'[repo]\nmax_concurrent_prs = 1\nmax_pick_cycles = 2\n'
        self.pick = [issue(12, ['status:pick', 'priority:p0'])]
        self.comments[12] = [
            {'body': '<!-- circuit-breaker picks:2/2 -->', 'created_at': '2026-12-01T05:00:00Z',
             'author_association': 'NONE', 'user': {'login': 'github-actions[bot]'}},
        ]
        self.events[12] = [
            {'event': 'labeled', 'label': {'name': 'status:pick'}, 'created_at': '2026-12-01T01:00:00Z'},
            {'event': 'labeled', 'label': {'name': 'status:pick'}, 'created_at': '2026-12-01T02:00:00Z'},
            {'event': 'labeled', 'label': {'name': 'status:pick'}, 'created_at': '2026-12-01T03:00:00Z'},
            {'event': 'labeled', 'label': {'name': 'status:pick'}, 'created_at': '2026-12-01T06:00:00Z'},
        ]
        runner.main()
        self.assertEqual(self.claimed_writes(), [(12, ['agent:t2', 'status:claimed'])])
        self.assertEqual(self.posted_comments, [])


if __name__ == '__main__':
    unittest.main()
