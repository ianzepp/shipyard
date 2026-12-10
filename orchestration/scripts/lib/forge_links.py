"""Extract same-repository issue references from REST pull request material."""
import re
import subprocess

_OPEN_BACKTICK_FENCE = re.compile(r"^[ \t]*((?:>[ \t]*|(?:[-*+]|\d{1,9}[.)])[ \t]+)*)(`{3,})([^`]*)$")
_OPEN_TILDE_FENCE = re.compile(r"^[ \t]*((?:>[ \t]*|(?:[-*+]|\d{1,9}[.)])[ \t]+)*)(~{3,})(.*)$")
_QUOTE_PREFIX = re.compile(r"^[ \t]*((?:>[ \t]*)*)")
_NOT_FOUND_RE = re.compile(r"\A(?:HTTP (?:404|410):|gh:[\s\S]*\(HTTP (?:404|410)\)\s*\Z)")


def _quote_depth(prefix):
    return prefix.count(">")


def _strip_fenced_blocks(text):
    out = []
    fence_char = None
    fence_len = 0
    fence_quotes = 0
    for line in text.splitlines():
        if fence_char is not None:
            q_match = _QUOTE_PREFIX.match(line)
            line_quotes = _quote_depth(q_match.group(1)) if q_match else 0
            if fence_quotes > 0 and line_quotes < fence_quotes:
                # Left the blockquote containing the fence; close fence and re-process line.
                fence_char = None
                out.append("")
            else:
                if line_quotes == fence_quotes:
                    rest = line[q_match.end():] if q_match else line
                    stripped = rest.strip(" \t")
                    if stripped and len(stripped) >= fence_len and set(stripped) == {fence_char}:
                        fence_char = None
                        out.append("")
                continue
        m = _OPEN_BACKTICK_FENCE.match(line) or _OPEN_TILDE_FENCE.match(line)
        if m:
            fence_quotes = _quote_depth(m.group(1))
            fence_char = m.group(2)[0]
            fence_len = len(m.group(2))
            out.append("")
            continue
        out.append(line)
    return "\n".join(out)


def _strip_inline_code(paragraph):
    out = []
    i = 0
    length = len(paragraph)
    unmatched = set()
    while i < length:
        if paragraph[i] != "`":
            out.append(paragraph[i])
            i += 1
            continue
        bs = 0
        p = i - 1
        while p >= 0 and paragraph[p] == "\\":
            bs += 1
            p -= 1
        if bs % 2 == 1:
            out.append("`")
            i += 1
            continue
        j = i
        while j < length and paragraph[j] == "`":
            j += 1
        ticks = j - i
        close_at = -1
        if ticks not in unmatched:
            k = j
            while k < length:
                if paragraph[k] == "`":
                    m = k
                    while m < length and paragraph[m] == "`":
                        m += 1
                    if m - k == ticks:
                        close_at = m
                        break
                    k = m
                else:
                    k += 1
            if close_at == -1:
                unmatched.add(ticks)
        if close_at != -1:
            out.append(" ")
            i = close_at
        else:
            out.append(paragraph[i:j])
            i = j
    return "".join(out)


def strip_markdown_code(text):
    """Remove fenced code blocks and inline code spans while preserving prose."""
    if not text:
        return ""
    without_fences = _strip_fenced_blocks(text)
    parts = re.split(r"(\n[ \t]*\n)", without_fences)
    return "".join(part if idx % 2 == 1 else _strip_inline_code(part) for idx, part in enumerate(parts))


def is_not_found_error(stderr):
    """Return True only when gh/shipyard api explicitly reports HTTP 404 or 410."""
    return bool(_NOT_FOUND_RE.search(stderr or ""))


def filter_existing_issues(repo, numbers, cli=None, runner=subprocess.run):
    """Return (existing, missing) issue numbers; raise RuntimeError on non-404/410 API errors."""
    if not numbers:
        return [], []
    if cli is None:
        import gh_tokens
        cli = gh_tokens.shipyard_cli()
    existing, missing = [], []
    for num in numbers:
        last_err = ""
        found = False
        not_found = False
        for _attempt in (1, 2):
            try:
                proc = runner(
                    [cli, "api", f"repos/{repo}/issues/{num}"],
                    capture_output=True, text=True, timeout=60,
                )
            except subprocess.TimeoutExpired as exc:
                last_err = str(exc)
                continue
            if proc.returncode == 0:
                found = True
                break
            last_err = (proc.stderr or proc.stdout or "").strip()
            if is_not_found_error(proc.stderr or ""):
                not_found = True
                break
        if found:
            existing.append(num)
        elif not_found:
            missing.append(num)
        else:
            raise RuntimeError(f"could not verify #{num}: {last_err[-300:]}")
    return existing, missing


def issue_numbers(pr, timeline, repo):
    text = strip_markdown_code(pr.get("title") or "") + "\n" + strip_markdown_code(pr.get("body") or "")
    # Bare references must not be part of other-repo#123 or a word.
    nums = {int(n) for n in re.findall(r"(?<![\w/.-])#(\d+)\b", text)}
    owner, name = repo.split("/", 1)
    qualified = re.compile(r"(?<![\w/.-])" + re.escape(repo) + r"#(\d+)\b", re.I)
    urls = re.compile(r"/" + re.escape(owner) + r"/" + re.escape(name) + r"/issues/(\d+)\b", re.I)
    nums.update(int(n) for n in qualified.findall(text))
    nums.update(int(n) for n in urls.findall(text))
    for event in timeline:
        issue = (event.get("source") or {}).get("issue") or event.get("subject") or {}
        url = (issue.get("repository_url") or "").lower()
        if issue.get("number") and not issue.get("pull_request") and url.endswith("/repos/" + repo.lower()):
            nums.add(issue["number"])
        elif str(issue.get("type") or "").lower() == "issue":
            match = re.search(r"/repos/" + re.escape(repo) + r"/issues/(\d+)$", issue.get("url") or "", re.I)
            if match:
                nums.add(int(match.group(1)))
    nums.discard(pr.get("number"))
    return sorted(nums)
