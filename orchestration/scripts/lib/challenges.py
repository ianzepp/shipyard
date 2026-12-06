"""Parsing and validation for PR-review challenge artifacts and open-PR judge rulings."""
from __future__ import annotations

import base64
import json
import re

CHALLENGE_MARKER = re.compile(
    r"<!--\s*agent-challenge\s+pr:(\d+)\s+sha:([0-9a-f]+)\b([^>]*)-->", re.I)
VERDICT_MARKER = re.compile(r"<!--\s*judge-verdict\b([^>]*)-->", re.I)
SHA_FIELD = re.compile(r"\bsha:([0-9a-f]+)\b", re.I)
FINDING_VERDICT = re.compile(
    r"<!--\s*judge-finding:\s*(\d+)\s+(OVERRULE REVIEWER|UPHOLD REVIEWER)\s*-->", re.I)
UNCHALLENGED = re.compile(r"<!--\s*judge-unchallenged:\s*([^>]*)-->", re.I)
OUTCOME = re.compile(r"<!--\s*judge-outcome:\s*([^\s>]+)\s*-->", re.I)
FINDINGS_MARKER = re.compile(r"<!--\s*agent-challenge-findings:\s*([A-Za-z0-9+/=]+)\s*-->", re.I)
_HEADING = re.compile(r"(?im)^\s*(?:[-*]\s*)?(?:finding|challenge)\s*:\s*")
_EVIDENCE = re.compile(r"(?im)^\s*(?:[-*]\s*)?evidence\s*:\s*")


def _normalise(raw) -> list[dict] | None:
    if isinstance(raw, dict):
        items = raw.get("findings") or raw.get("challenges")
    elif isinstance(raw, list):
        items = raw
    else:
        items = None
    if not isinstance(items, list) or not items:
        return None
    findings = []
    for item in items:
        if not isinstance(item, dict):
            return None
        finding = str(item.get("finding") or item.get("title") or "").strip()
        evidence = str(item.get("evidence") or "").strip()
        if not finding or not evidence:
            return None
        findings.append({
            "finding": finding,
            "evidence": evidence,
            "basis": str(item.get("basis") or item.get("reason") or "out of scope").strip(),
        })
    return findings


def parse_challenge(text: str) -> list[dict] | None:
    """Return validated challenged findings, from JSON or a small plain-text format."""
    if not text or not text.strip():
        return None
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    findings = _normalise(parsed) if parsed is not None else None
    if findings:
        return findings
    chunks = _HEADING.split(text)
    if len(chunks) < 2:
        return None
    findings = []
    for chunk in chunks[1:]:
        parts = _EVIDENCE.split(chunk, maxsplit=1)
        if len(parts) != 2:
            return None
        finding, evidence = parts[0].strip(), parts[1].strip()
        if not finding or not evidence:
            return None
        findings.append({"finding": finding, "evidence": evidence, "basis": "challenged"})
    return findings or None


def _safe(text: str) -> str:
    return text.replace("<!--", "&lt;!--")


def challenge_markdown(findings: list[dict]) -> str:
    lines = ["## Challenged pr-review findings", ""]
    for index, item in enumerate(findings, 1):
        lines += [
            f"### Finding {index}: {_safe(item['finding'])}",
            "",
            f"**Basis:** {_safe(item['basis'])}",
            "",
            f"**Evidence:** {_safe(item['evidence'])}",
            "",
        ]
    payload = base64.b64encode(json.dumps(findings, sort_keys=True).encode()).decode()
    return "\n".join(lines).rstrip() + f"\n\n<!-- agent-challenge-findings: {payload} -->\n"


def parse_challenge_comment(body: str) -> dict | None:
    match = CHALLENGE_MARKER.search(body or "")
    if not match:
        return None
    extra = match.group(3) or ""
    round_match = re.search(r"\bround:(\d+)\b", extra, re.I)
    findings = None
    encoded = FINDINGS_MARKER.search(body or "")
    if encoded:
        try:
            findings = _normalise(json.loads(base64.b64decode(encoded.group(1)).decode()))
        except (ValueError, TypeError):
            findings = None
    if not round_match or int(round_match.group(1)) < 2 or not findings:
        return None
    return {"pr": int(match.group(1)), "sha": match.group(2).lower(),
            "round": int(round_match.group(1)), "findings": findings}


def judge_verdict_sha(body: str) -> str | None:
    if not (body or "").strip().startswith("<!-- judge-verdict"):
        return None
    match = VERDICT_MARKER.search(body)
    if not match:
        return None
    sha = SHA_FIELD.search(match.group(1) or "")
    return sha.group(1).lower() if sha else None


def same_head(challenge_sha: str, head_sha: str) -> bool:
    challenge_sha, head_sha = (challenge_sha or "").lower(), (head_sha or "").lower()
    if not challenge_sha or not head_sha:
        return False
    return challenge_sha == head_sha or (len(challenge_sha) >= 7 and head_sha.startswith(challenge_sha))


def parse_open_challenge_outcome(ruling: str, challenged: int) -> str:
    """Fail closed: an overrule needs every challenged finding overruled and no unchallenged blocker."""
    matches = OUTCOME.findall(ruling or "")
    outcome = matches[-1].lower() if matches else "needs-human"
    if outcome not in ("overrule", "uphold", "needs-human"):
        return "needs-human"
    if outcome == "needs-human":
        return outcome
    directives = FINDING_VERDICT.findall(ruling or "")
    numbers = [int(number) for number, _ in directives]
    if challenged < 1 or sorted(numbers) != list(range(1, challenged + 1)):
        return "needs-human"
    verdicts = {int(number): verdict.upper() for number, verdict in directives}
    unchallenged = UNCHALLENGED.findall(ruling or "")
    if len(unchallenged) != 1 or not unchallenged[0].strip():
        return "needs-human"
    remaining = unchallenged[0].strip().lower() != "none"
    upheld = any(verdict == "UPHOLD REVIEWER" for verdict in verdicts.values())
    if outcome == "uphold":
        return "uphold" if upheld or remaining else "needs-human"
    return "overrule" if not upheld and not remaining else "needs-human"
