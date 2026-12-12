"""Shared cadence decisions for the clock CLI and fleet scheduler."""
from datetime import datetime

ACTIVE = frozenset({'queued', 'in_progress', 'waiting', 'pending', 'requested'})


def history(runs, ref):
    if not isinstance(runs, list):
        raise ValueError('expected workflow_runs array')
    latest = None
    for run in runs:
        if run['status'] in ACTIVE:
            return True, None
        if run.get('head_branch') != ref.removeprefix('refs/heads/') or run.get('conclusion') == 'skipped':
            continue
        created = datetime.fromisoformat(run['created_at'].replace('Z', '+00:00'))
        if latest is None or created > latest:
            latest = created
    return False, latest


def due(active, latest, now, interval, force=False):
    """Allow 30 seconds of dispatch jitter. Even force must respect active runs."""
    return not active and (force or latest is None or (now - latest).total_seconds() + 30 >= interval)


def dispatch_due(cfg, now, force, read_history, dispatch, report, *, propagate=()):
    """One scheduler for repo and fleet callers. Isolate malformed jobs."""
    if __package__:
        from . import config
    else:
        import config
    workflows = cfg.get('workflows', {})
    if not isinstance(workflows, dict):
        raise ValueError('workflows must be a table')
    dispatched = 0
    for name, settings in sorted(workflows.items()):
        try:
            entries = config.scheduled_workflows(cfg={'workflows': {name: settings}})
            if not entries:
                continue
            entry = entries[0]
            active, latest = history(read_history(name), entry['ref'])
            if due(active, latest, now, entry['interval_s'], force):
                dispatch(entry, latest)
                dispatched += 1
        except propagate:
            raise
        except (RuntimeError, ValueError, KeyError, TypeError, OSError) as exc:
            report(name, exc)
    return dispatched
