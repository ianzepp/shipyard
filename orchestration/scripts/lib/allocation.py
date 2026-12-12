"""Deterministic ready-pool policy shared by fleet adapters."""
import random
import re

RELEASE_BLOCKER_LABELS = {"release-blocker"}
P0_LABELS = {"priority:p0", "remediate:p0"}
P1_LABELS = {"priority:p1", "remediate:p1"}
P2_LABELS = {"priority:p2", "remediate:p2"}
P3_LABELS = {"priority:p3"}


def rank_ready_candidates(candidates: list[tuple[dict, set[str]]]) -> list[tuple[str, dict, set[str]]]:
    """Deterministically rank eligible `status:ready` candidates.

    Order: release-blocker -> p0 -> p1 -> unblocks (desc) -> language:ruled -> p2 -> default -> p3.
    Within each bucket: FIFO by (created_at, issue number).
    """
    ranked: list[tuple[tuple, str, dict, set[str]]] = []
    for iss, lbls in candidates:
        num = int(iss["number"])
        created = iss.get("created_at") or ""
        blocking = int((iss.get("issue_dependencies_summary") or {}).get("blocking") or 0)
        if lbls & RELEASE_BLOCKER_LABELS:
            bucket, prio = "release-blocker", (0, 0, created, num)
        elif lbls & P0_LABELS:
            bucket, prio = "priority:p0", (1, 0, created, num)
        elif lbls & P1_LABELS:
            bucket, prio = "priority:p1", (2, 0, created, num)
        elif blocking > 0:
            bucket, prio = f"unblocks:{blocking}", (3, -blocking, created, num)
        elif "language:ruled" in lbls:
            bucket, prio = "language:ruled", (4, 0, created, num)
        elif lbls & P2_LABELS:
            bucket, prio = "priority:p2", (5, 0, created, num)
        elif lbls & P3_LABELS:
            bucket, prio = "priority:p3", (7, 0, created, num)
        else:
            bucket, prio = "default", (6, 0, created, num)
        ranked.append((prio, bucket, iss, lbls))
    ranked.sort(key=lambda row: row[0])
    return [(bucket, iss, lbls) for _, bucket, iss, lbls in ranked]


def replenishment(candidates, unblocked, watermark, batch, blocked, allowed):
    remaining = min(batch, watermark - unblocked)
    for bucket, issue, labels in rank_ready_candidates(candidates):
        if remaining <= 0:
            break
        if allowed(labels) and not blocked(issue):
            yield bucket, issue, labels
            remaining -= 1


def _interleave_by_repo(items):
    """Round-robin items across repos while keeping each repo's internal order.

    Repos are ordered by their highest-priority (first) item's appearance in `items`,
    so the repo with the freshest item at this priority tier goes first and no repo
    starves behind another repo's backlog at the same priority level.
    """
    if len(items) <= 1:
        return list(items)
    by_repo = {}
    repo_order = []
    for item in items:
        r = item[0]
        if r not in by_repo:
            by_repo[r] = []
            repo_order.append(r)
        by_repo[r].append(item)
    if len(repo_order) <= 1:
        return list(items)
    out = []
    idx = 0
    while True:
        progressed = False
        for r in repo_order:
            bucket = by_repo[r]
            if idx < len(bucket):
                out.append(bucket[idx])
                progressed = True
        if not progressed:
            break
        idx += 1
    return out


def order_candidates(all_eligible, low_priority):
    """Sort eligible candidates across all repos by priority bucket first, interleaving same-tier ties."""
    # Sort newest-first by (created_at, number) so cross-repo freshness isn't skewed by issue numbering.
    eligible = sorted(all_eligible, key=lambda x: (x[6], x[1]), reverse=True)

    b_release = _interleave_by_repo([e for e in eligible if e[3] & RELEASE_BLOCKER_LABELS])
    seen = {(e[0], e[1]) for e in b_release}
    b_p0 = _interleave_by_repo([e for e in eligible if (e[3] & P0_LABELS) and (e[0], e[1]) not in seen])
    seen |= {(e[0], e[1]) for e in b_p0}
    b_p1 = _interleave_by_repo([e for e in eligible if (e[3] & P1_LABELS) and (e[0], e[1]) not in seen])
    seen |= {(e[0], e[1]) for e in b_p1}
    b_low = _interleave_by_repo([e for e in eligible if ((e[3] & low_priority) or (e[3] & P3_LABELS)) and (e[0], e[1]) not in seen])
    seen |= {(e[0], e[1]) for e in b_low}
    unblocks_raw = [e for e in eligible if e[4] > 0 and (e[0], e[1]) not in seen]
    b_unblocks = []
    for blk in sorted({e[4] for e in unblocks_raw}, reverse=True):
        b_unblocks.extend(_interleave_by_repo([e for e in unblocks_raw if e[4] == blk]))
    seen |= {(e[0], e[1]) for e in b_unblocks}
    b_ruled = _interleave_by_repo([e for e in eligible if "language:ruled" in e[3] and (e[0], e[1]) not in seen])
    seen |= {(e[0], e[1]) for e in b_ruled}
    b_p2 = _interleave_by_repo([e for e in eligible if (e[3] & P2_LABELS) and (e[0], e[1]) not in seen])
    seen |= {(e[0], e[1]) for e in b_p2}
    b_recent = [e for e in eligible if (e[0], e[1]) not in seen][:20]
    random.shuffle(b_recent)

    return [
        ("release-blocker", b_release),
        ("priority:p0", b_p0),
        ("priority:p1", b_p1),
        ("unblocks", b_unblocks),
        ("language:ruled", b_ruled),
        ("priority:p2", b_p2),
        ("recent-20-random", b_recent),
        ("priority:p3/emitter", b_low),
    ]


def busy_issues(prs, prefixes):
    """Include explicit issue references and peer branches in the exclusion set."""
    busy = set()
    active = 0
    for pr in prs:
        head = (pr.get("head") or {}).get("ref") or pr.get("headRefName") or ""
        labels = {item["name"] for item in pr.get("labels") or []}
        draft = pr.get("draft", pr.get("isDraft", False))
        for prefix in (*prefixes, "peer"):
            match = re.match(re.escape(prefix) + r"/issue-(\d+)\b", head)
            if match:
                busy.add(int(match[1]))
        if head.startswith(tuple(p + "/" for p in prefixes)) and "status:stuck" not in labels and not draft:
            active += 1
        text = (pr.get("title") or "") + "\n" + (pr.get("body") or "")
        busy.update(map(int, re.findall(r"(?i)(?:fixes|closes|resolves|refs)\s+#(\d+)\b", text)))
    return busy, active


def fleet_targets(repos, only=None):
    """Select explicit implementation targets with a single allocation owner."""
    return [(repo, settings) for repo, settings in repos.items()
            if isinstance(settings, dict) and settings.get('implement') is True
            and settings.get('allocator', 'hub') == 'hub' and (not only or repo == only)]


def occupancy_repos(repos, targets):
    """A narrow write scope must never narrow the shared occupancy read."""
    pool = dict.fromkeys(targets)
    for repo, settings in repos.items():
        if settings.get('reconciler') or settings.get('implement'):
            pool[repo] = None
    return list(pool)
