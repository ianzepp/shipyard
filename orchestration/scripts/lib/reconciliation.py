"""Shared reconciliation decisions. Workflow and fleet adapters own side effects."""


def decision(results, *, conflict=False, hardware=False, rounds=1, limit=3):
    if hardware:
        return 'hold'
    if conflict:
        return 'conflict'
    if not results or any(value is None for value in results.values()):
        return 'wait'
    if all(value == 'success' for value in results.values()):
        return 'merge'
    return 'bounce' if rounds >= limit else 'fix'


def run_key(check):
    app = check.get('app') or {}
    suite = check.get('check_suite') or {}
    return check.get('name', ''), app.get('id') or app.get('slug'), suite.get('id')


def latest_runs(checks):
    latest = {}
    for check in checks:
        key = run_key(check)
        if key not in latest or (check.get('id') or 0) > (latest[key].get('id') or 0):
            latest[key] = check
    return list(latest.values())


def check_results(checks, statuses, required_checks):
    # IDs are monotonic within each endpoint, even when a queued check has no
    # started_at. Keep check runs and commit statuses separate until matching.
    latest = {}
    for kind, entries in (('check', checks), ('status', statuses)):
        for entry in entries:
            name = entry.get('name' if kind == 'check' else 'context', '')
            key = (kind, name, run_key(entry)[1:] if kind == 'check' else None)
            ident = entry.get('id') or 0
            if key not in latest or ident > latest[key][0]:
                if kind == 'check':
                    value = None if entry.get('status') != 'completed' else entry.get('conclusion') or 'failure'
                else:
                    state = entry.get('state')
                    value = None if state in ('pending', None) else state
                latest[key] = (ident, value)
    results = {}
    for required in required_checks:
        matches = [v[1] for (_, name, _), v in latest.items()
                   if name == required or name.endswith(' / ' + required)]
        if not matches or None in matches:
            results[required] = None
        elif all(value == 'success' for value in matches):
            results[required] = 'success'
        else:
            results[required] = 'failure'
    return results


def _status_to_check(req_name, st):
    """Adapt a GitHub commit status dict into the check-run shape used by decide_pr()."""
    state = (st.get("state") or "").lower()
    if state == "pending":
        status, conclusion = "in_progress", None
    elif state in ("success", "failure", "error"):
        status, conclusion = "completed", state
    else:
        status, conclusion = "completed", state or "neutral"
    return {
        "name": req_name,
        "raw_name": st.get("context") or req_name,
        "status": status,
        "conclusion": conclusion,
        "details_url": st.get("target_url") or "",
        "_source": "status",
        "_description": st.get("description") or "",
    }


def resolve_checks(check_runs, statuses, req, check_workflows=None):
    """Resolve required check names against Check Runs (exact match, `<r> / <r>`, or unique
    `<caller> / <r>` for reusable workflows). Falls back to Commit Statuses ONLY when
    `check_workflows[r] == "status"` so stale external statuses never mask missing Actions runs.
    Returned entries are keyed by canonical `r` with `name = r` so downstream `pr-review`,
    `judge`, and `ci_feedback` behave identically across direct and reusable workflows."""
    runs = latest_runs(check_runs or ())
    raw_statuses = {}
    for s in (statuses or ()):
        ctx = s.get("context")
        if ctx and ctx not in raw_statuses:
            raw_statuses[ctx] = s

    wfs = check_workflows or {}

    def _is_actions_run(c):
        app = c.get("app")
        return not app or app.get("slug") == "github-actions"

    resolved = {}
    for r in req:
        wf = wfs.get(r)
        matched = None
        if wf != "status":
            candidates = [c for c in runs if (not wf or _is_actions_run(c))
                          and (c["name"] == r or c["name"].endswith(" / " + r))]
            if len(candidates) == 1:
                matched = candidates[0]
                if matched.get("conclusion") and matched.get("status") != "completed":
                    matched = dict(matched, status="completed")
        if matched is not None:
            resolved[r] = dict(matched, name=r, raw_name=matched["name"], _source="check_run")
        elif wf == "status" and r in raw_statuses:
            resolved[r] = _status_to_check(r, raw_statuses[r])
    return resolved


def plan_missing_recovery(missing, check_workflows):
    """Return `(unmapped, need_reopen, dispatch_wfs)` for missing required checks.
    When `need_reopen` is True, closing and reopening the PR fires `pull_request:reopened`,
    which re-triggers both `pull_request` review workflows and PR-listening CI workflows."""
    unmapped = sorted(m for m in missing if not (check_workflows or {}).get(m))
    need_reopen = any((check_workflows or {}).get(m) == "pull_request" for m in missing)
    dispatch_wfs = sorted({
        check_workflows[m] for m in missing
        if (check_workflows or {}).get(m) and check_workflows[m] not in ("pull_request", "status")
    })
    return unmapped, need_reopen, dispatch_wfs
