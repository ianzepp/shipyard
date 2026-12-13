import datetime as dt
import unittest
from unittest.mock import Mock

import allocation
import cadence
import lifecycle
import reconciliation


class ContractTests(unittest.TestCase):
    def test_human_and_ignore_are_terminal_for_automation(self):
        for hold in ('needs:human', 'needs-human', 'status:ignore'):
            issue = {'state': 'open', 'labels': [{'name': hold}, {'name': 'status:pick'}]}
            self.assertFalse(lifecycle.stage_open(issue, 'status:pick'))
            self.assertFalse(lifecycle.selectable(lifecycle.names(issue)))
            self.assertEqual(lifecycle.verification_action(issue, True, lambda: True), 'skip')

    def test_review_followup_requires_a_complete_marker(self):
        self.assertIsNone(lifecycle.followup_pr(None))
        self.assertIsNone(lifecycle.followup_pr('Example: <!-- pr-followup pr:999 -->'))
        self.assertIsNone(lifecycle.followup_pr('<!-- pr-followup pr:42 key:bad -->'))
        body = 'Example: <!-- pr-followup pr:3 key:0000000000 -->'
        self.assertEqual(lifecycle.followup_pr(body + '\n<!-- pr-followup pr:42 key:abcdef1234 -->\n'), 42)

    def test_verification_requires_close_ownership(self):
        issue = {'state': 'closed'}
        self.assertEqual(lifecycle.verification_action(issue, True, lambda: True), 'reopen')
        self.assertEqual(lifecycle.verification_action(issue, True, lambda: False), 'comment')

    def test_unknown_and_late_dependencies_are_holds(self):
        issue = {'number': 10, 'body': 'Depends on ' + ' '.join(f'#{n}' for n in range(1, 10))}
        read = lambda n: {'state': 'closed' if n < 9 else 'open'}
        self.assertTrue(lifecycle.blocked(issue, 'o/r', read))
        self.assertTrue(lifecycle.blocked(issue, 'o/r', lambda n: None))
        with self.assertRaises(TimeoutError):
            lifecycle.blocked(issue, 'o/r', Mock(side_effect=TimeoutError))
        self.assertTrue(lifecycle.blocked(dict(issue, body='Blocked by o/other#1'), 'o/r', read))

    def test_refill_requires_authorization_and_respects_headroom(self):
        rows = [({'number': n}, {'status:ready', name})
                for n, name in enumerate(['priority:p2', 'priority:p3', 'status:auto', 'priority:p1'])]
        for used, expected in [(0, [3, 2]), (1, [3]), (2, [])]:
            selected = allocation.replenishment(rows, used, 2, 5, lambda i: False, lifecycle.auto_ready)
            self.assertEqual([i['number'] for _, i, _ in selected], expected)

    def test_rerun_replaces_only_the_same_suite(self):
        bad = dict(name='build', id=1, status='completed', conclusion='failure', check_suite={'id': 1})
        good = dict(bad, id=2, conclusion='success')
        for suite, expected in [(1, 'success'), (2, 'failure')]:
            runs = [bad, dict(good, check_suite={'id': suite})]
            results = reconciliation.check_results(runs, [], ['build'])
            self.assertEqual(results['build'], expected)
            self.assertEqual('build' in reconciliation.resolve_checks(runs, [], ['build']), suite == 1)

    def test_shared_reconciliation(self):
        decide = reconciliation.decision
        self.assertEqual(decide({}), 'wait')
        self.assertEqual(decide({'review': None}), 'wait')
        self.assertEqual(decide({'review': 'success'}, hardware=True), 'hold')
        self.assertEqual(decide({'review': 'success'}, conflict=True), 'conflict')
        self.assertEqual(decide({'review': 'success'}), 'merge')
        self.assertEqual(decide({'review': 'failure'}, rounds=2), 'fix')
        self.assertEqual(decide({'review': 'failure'}, rounds=3), 'bounce')

    def test_clock_filters_branch_and_skips(self):
        now = dt.datetime.now(dt.timezone.utc)
        row = dict(status='completed', head_branch='main', created_at=now.isoformat())
        self.assertFalse(cadence.due(*cadence.history([row], 'refs/heads/main'), now, 60))
        self.assertTrue(cadence.due(*cadence.history([row], 'other'), now, 60))
        self.assertTrue(cadence.due(*cadence.history([dict(row, conclusion='skipped')], 'main'), now, 60))
        self.assertFalse(cadence.due(*cadence.history([dict(row, status='waiting')], 'main'), now, 60, True))

    def test_targeted_allocation_accounts_for_other_owners_and_drains(self):
        repos = {'o/a': {'implement': True}, 'o/b': {'implement': False, 'reconciler': True},
                 'o/c': {'implement': True, 'allocator': 'shipyard'}}
        self.assertEqual([r for r, _ in allocation.fleet_targets(repos)], ['o/a'])
        self.assertEqual(allocation.fleet_targets(repos, 'o/c'), [])
        self.assertEqual(allocation.occupancy_repos(repos, ['o/a']), list(repos))
        self.assertEqual(allocation.fleet_targets({}), [])

    def test_single_bad_schedule_cannot_suppress_other_jobs(self):
        sent = []
        errors = []
        cfg = {'workflows': {'a.yml': {'every': 'bad'}, 'b.yml': {'every': ' Hourly '}}}
        result = cadence.dispatch_due(cfg, dt.datetime.now(dt.timezone.utc), False, lambda name: [],
                                      lambda job, last: sent.append(job['workflow']),
                                      lambda name, exc: errors.append(name))
        self.assertEqual((result, sent, errors), (1, ['b.yml'], ['a.yml']))

    def test_circuit_breaker_counts_trust_and_reset_window(self):
        comments = [
            {'body': '<!-- bounced-to-triage -->\nfirst', 'created_at': '2026-12-01T00:00:00Z', 'trusted': True},
            {'body': '<!-- agent-outcome: pr run:1 -->', 'created_at': '2026-12-01T00:01:00Z', 'trusted': True},
            {'body': '<!-- triage-outcome: ready run:2 -->', 'created_at': '2026-12-01T00:02:00Z', 'trusted': True},
            # Untrusted spoofed reset and markers must be ignored
            {'body': '<!-- circuit-breaker picks:4/4 -->', 'created_at': '2026-12-01T00:03:00Z', 'trusted': False},
            {'body': '<!-- agent-outcome: pr run:99 -->', 'created_at': '2026-12-01T00:04:00Z', 'trusted': False},
            {'body': '<!-- agent-rejected run:3 -->', 'created_at': '2026-12-01T00:05:00Z', 'trusted': True},
        ]
        events = [
            {'event': 'labeled', 'label': {'name': 'status:pick'}, 'created_at': '2026-12-01T00:00:10Z'},
            {'event': 'labeled', 'label': {'name': 'status:ready'}, 'created_at': '2026-12-01T00:00:20Z'},
            {'event': 'labeled', 'label': {'name': 'status:pick'}, 'created_at': '2026-12-01T00:02:10Z'},
        ]
        counts = lifecycle.circuit_breaker_counts(comments, events, trusted=lambda c: c.get('trusted', False))
        self.assertEqual(counts, {'picks': 2, 'bounces': 2, 'agent_runs': 1, 'stage_runs': 1, 'reset_at': ''})

        # Trusted circuit-breaker comment resets all counters for a new human-approved window
        comments.extend([
            {'body': '<!-- circuit-breaker picks:4/4 -->', 'created_at': '2026-12-01T01:00:00Z', 'trusted': True},
            {'body': '<!-- agent-outcome: pr run:4 -->', 'created_at': '2026-12-01T02:00:00Z', 'trusted': True},
        ])
        events.append({'event': 'labeled', 'label': {'name': 'status:pick'}, 'created_at': '2026-12-01T01:30:00Z'})
        after_reset = lifecycle.circuit_breaker_counts(comments, events, trusted=lambda c: c.get('trusted', False))
        self.assertEqual(after_reset, {
            'picks': 1, 'bounces': 0, 'agent_runs': 1, 'stage_runs': 0, 'reset_at': '2026-12-01T01:00:00Z',
        })

    def test_circuit_breaker_action_thresholds_and_comment(self):
        limits = {'max_pick_cycles': 4, 'max_bounces': 3, 'max_agent_runs': 12, 'max_stage_runs': 8}
        # 4th pick with 3 bounces is allowed to claim, but cannot enter_pick again or bounce a 4th time
        counts = {'picks': 4, 'bounces': 3, 'agent_runs': 11, 'stage_runs': 7, 'reset_at': ''}
        self.assertIsNone(lifecycle.circuit_breaker_trip(counts, limits, action='claim'))
        enter_trip = lifecycle.circuit_breaker_trip(counts, limits, action='enter_pick')
        self.assertIsNotNone(enter_trip)
        self.assertEqual(enter_trip['reasons'], ['status:pick entries 4/4'])
        bounce_trip = lifecycle.circuit_breaker_trip(counts, limits, action='bounce')
        self.assertEqual(bounce_trip['reasons'], ['status:pick entries 4/4', 'bounces/rejections 3/3'])
        comment = lifecycle.circuit_breaker_comment(bounce_trip, context='pr-reconcile')
        self.assertTrue(comment.startswith('<!-- circuit-breaker picks:4/4 bounces:3/3 agent_runs:11/12 stage_runs:7/8 -->'))
        self.assertIn('pr-reconcile', comment)

        # Exceeding picks (> 4) or hitting agent_runs (12) or stage_runs (8) trips even on claim
        self.assertIsNotNone(lifecycle.circuit_breaker_trip(dict(counts, picks=5), limits, action='claim'))
        self.assertIsNotNone(lifecycle.circuit_breaker_trip(dict(counts, agent_runs=12), limits, action='claim'))
        self.assertIsNotNone(lifecycle.circuit_breaker_trip(dict(counts, stage_runs=8), limits, action='claim'))
        with self.assertRaises(ValueError):
            lifecycle.circuit_breaker_trip(counts, limits, action='bogus')
