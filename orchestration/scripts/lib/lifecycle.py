"""Repository lifecycle rules. Callers supply forge reads, capacity and writes."""
import re

PROTECTED = frozenset({'status:ignore', 'needs:human', 'needs-human'})
HOLDS = PROTECTED | {
    'status:parked', 'status:plan', 'status:plan-review', 'status:triage',
    'status:reject', 'status:bundled', 'status:split', 'status:stuck',
    'status:releasing', 'needs:judge', 'needs:cto', 'needs:mentat',
    'needs:compact', 'needs:auditor', 'needs:close-check', 'close-check-report',
    'needs:metal', 'needs:cuda',
}


def followup_pr(body):
    """Return the source PR from the review marker appended after the finding."""
    matches = re.findall(r"<!--\s*pr-followup\s+pr:([1-9][0-9]{0,17})\s+key:[0-9a-f]{10}\s*-->", body or "")
    return int(matches[-1]) if matches else None


def names(item):
    return {label['name'] for label in item.get('labels') or []}


def protected(item):
    return bool(item.get('assignees') or item.get('assignee') or names(item) & PROTECTED)


def stage_open(item, stage, *, manual=False):
    return (item.get('state') == 'open' and 'pull_request' not in item
            and not protected(item) and (manual or stage in names(item)))


HEAVY_HINTS = frozenset({"agent:t0", "agent:t1"})


def heavy_round_one(labels):
    """Priority orders the queue. Only explicit tier labels request extra effort."""
    return not HEAVY_HINTS.isdisjoint(labels)


def selectable(labels, gate='language', ruled='language:ruled'):
    return not (labels & HOLDS or (gate and gate in labels and ruled not in labels)
                or any(label == 'peer' or label.startswith('peer:') for label in labels))


def auto_ready(labels):
    return bool(labels & {'status:auto', 'priority:p0', 'priority:p1'})


def blocked(issue, repo, lookup):
    """Only a confirmed closed dependency clears a textual hold.

    Propagate errors so the caller can apply forge backoff without allocating
    from partial results. A missing or malformed issue remains a hold.
    """
    if (issue.get('issue_dependencies_summary') or {}).get('blocked_by', 0) != 0:
        return True
    lines = re.findall(r'(?im)^[ \t]*(?:blocked[ \t]+by|depends[ \t]+on)[ \t]*:?[ \t]*([^\n]+)',
                       issue.get('body') or '')
    seen = set()
    for line in lines:
        for target, raw in re.findall(r'([\w.-]+/[\w.-]+)?#(\d+)', line):
            key = ((target or repo).lower(), int(raw))
            if key in seen or key == (repo.lower(), issue.get('number')):
                continue
            seen.add(key)
            if key[0] != repo.lower() or not key[1]:
                return True
            if (lookup(key[1]) or {}).get('state') != 'closed':
                return True
    return False


def managed_main(pr, repo):
    head = pr.get('head') or {}
    return (pr.get('state') == 'open' and not pr.get('draft') and not protected(pr)
            and (pr.get('base') or {}).get('ref') == 'main'
            and (head.get('repo') or {}).get('full_name', '').lower() == repo.lower()
            and bool(head.get('sha') and head.get('ref')))


def same_revision(before, after, repo):
    return (managed_main(after, repo) and before['number'] == after['number']
            and all(before['head'][k] == after['head'][k] for k in ('sha', 'ref')))


def current_cycle(comments, created_at):
    cycle = []
    for comment in comments:
        if (comment.get('body') or '').startswith(('<!-- agent-bounced -->', '<!-- bounced-to-triage -->')):
            cycle.clear()
        elif not created_at or not comment.get('created_at') or comment['created_at'] >= created_at:
            cycle.append(comment)
    return cycle


def repository_settings(repo, read):
    """Load main-branch settings through the caller's forge adapter."""
    import base64
    import tomllib
    if __package__:
        from . import config
    else:
        import config

    try:
        obj = read(f'repos/{repo}/contents/.github/shipyard/config.toml?ref=main')
    except RuntimeError as exc:
        if not re.search(r'\b404\b', str(exc)):
            raise
        data = {}
    else:
        if obj.get('encoding', 'base64') != 'base64' or obj.get('type', 'file') != 'file':
            raise ValueError('invalid repository configuration response')
        raw = base64.b64decode(''.join(obj['content'].split()), validate=True)
        data = tomllib.loads(raw.decode('utf-8'))
    return config.remote_org_config(repo, data, read)


def verification_action(issue, failed, owns_close):
    if protected(issue):
        return 'skip'
    if failed and issue.get('state') == 'closed' and owns_close():
        return 'reopen'
    return 'comment'


CIRCUIT_BREAKER_MARK = '<!-- circuit-breaker'
AUTOMATION_LABELS = (
    'status:pick', 'status:claimed', 'status:ready', 'status:auto',
    'status:triage', 'status:plan', 'status:plan-review', 'status:reject',
)
_BOUNCE_MARKS = ('<!-- bounced-to-triage -->', '<!-- agent-bounced -->', '<!-- agent-rejected')
_AGENT_OUTCOME_MARK = '<!-- agent-outcome:'
_STAGE_RUN_MARKS = ('<!-- triage-outcome:', '<!-- agent-plan', '<!-- reject-review')


def circuit_breaker_counts(comments, events=None, *, trusted=None):
    """Count automation loop iterations since the latest trusted circuit-breaker reset."""
    bounces = 0
    agent_runs = 0
    stage_runs = 0
    reset_at = ''
    for comment in comments or ():
        if not isinstance(comment, dict):
            continue
        if trusted is not None and not trusted(comment):
            continue
        body = (comment.get('body') or '').lstrip()
        if body.startswith(CIRCUIT_BREAKER_MARK):
            bounces = 0
            agent_runs = 0
            stage_runs = 0
            reset_at = comment.get('created_at') or ''
            continue
        if body.startswith(_BOUNCE_MARKS):
            bounces += 1
        elif body.startswith(_AGENT_OUTCOME_MARK):
            agent_runs += 1
        elif body.startswith(_STAGE_RUN_MARKS):
            stage_runs += 1

    picks = 0
    if events is not None:
        for event in events:
            if not isinstance(event, dict) or event.get('event') != 'labeled':
                continue
            label = (event.get('label') or {}).get('name')
            if label != 'status:pick':
                continue
            created = event.get('created_at') or ''
            if reset_at and (not created or created <= reset_at):
                continue
            picks += 1

    return {
        'picks': picks,
        'bounces': bounces,
        'agent_runs': agent_runs,
        'stage_runs': stage_runs,
        'reset_at': reset_at,
    }


def circuit_breaker_trip(counts, limits, *, action='enter_pick'):
    """Return trip details if the issue exceeded any automation loop cap, else None.

    Actions:
      - 'enter_pick': promoting or routing an issue into/toward `status:pick`
      - 'claim': claiming or running an agent on an issue already in `status:pick`
      - 'bounce': recording a new bounce/rejection back into triage or reject
    """
    if action not in ('enter_pick', 'claim', 'bounce'):
        raise ValueError(f'unknown circuit breaker action: {action!r}')
    reasons = []
    picks = counts.get('picks', 0)
    bounces = counts.get('bounces', 0)
    agent_runs = counts.get('agent_runs', 0)
    stage_runs = counts.get('stage_runs', 0)

    max_picks = limits['max_pick_cycles']
    max_bounces = limits['max_bounces']
    max_agent_runs = limits['max_agent_runs']
    max_stage_runs = limits['max_stage_runs']

    if (picks > max_picks) if action == 'claim' else (picks >= max_picks):
        reasons.append(f'status:pick entries {picks}/{max_picks}')
    if (bounces >= max_bounces) if action == 'bounce' else (bounces > max_bounces):
        reasons.append(f'bounces/rejections {bounces}/{max_bounces}')
    if agent_runs >= max_agent_runs:
        reasons.append(f'agent runs {agent_runs}/{max_agent_runs}')
    if stage_runs >= max_stage_runs:
        reasons.append(f'stage cycles {stage_runs}/{max_stage_runs}')

    if not reasons:
        return None
    return {
        'action': action,
        'reasons': reasons,
        'counts': dict(counts),
        'limits': dict(limits),
    }


def circuit_breaker_comment(trip, *, context=''):
    """Format the canonical machine-readable circuit-breaker comment."""
    c = trip['counts']
    lim = trip['limits']
    marker = (
        f"{CIRCUIT_BREAKER_MARK} "
        f"picks:{c['picks']}/{lim['max_pick_cycles']} "
        f"bounces:{c['bounces']}/{lim['max_bounces']} "
        f"agent_runs:{c['agent_runs']}/{lim['max_agent_runs']} "
        f"stage_runs:{c['stage_runs']}/{lim['max_stage_runs']} -->"
    )
    summary = '; '.join(trip['reasons'])
    extra = f' ({context})' if context else ''
    return (
        f"{marker}\n"
        f"**Circuit breaker tripped:** automated retries stopped to prevent an unbounded loop ({summary}){extra}.\n\n"
        f"**Next step:** inspect the thread, fix or split the scope, then remove `needs:human` and `status:parked` "
        f"before re-queuing (which starts a fresh circuit-breaker window)."
    )
