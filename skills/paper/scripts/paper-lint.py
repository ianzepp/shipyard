#!/usr/bin/env python3
"""Deterministic pre-review manuscript linter for LaTeX technical papers.

Checks LaTeX sources, optional build logs, and BibTeX bibliographies for
mechanical, stylistic, and hygiene defects before dispatching high-tier
peer reviews. Uses Python stdlib only.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys


NUMBER_WORDS: dict[str, int] = {
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "2": 2,
    "3": 3,
    "4": 4,
    "5": 5,
    "6": 6,
    "7": 7,
    "8": 8,
}

OVERCLAIM_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("zero-ambiguity", re.compile(r"\bzero\s+(?:lexical\s+or\s+syntactic\s+)?ambiguity\b", re.IGNORECASE)),
    ("zero-overloading", re.compile(r"\bzero\s+implicit\s+overloading\b", re.IGNORECASE)),
    ("unmeasured-ms", re.compile(r"\bruns?\s+in\s+milliseconds\b", re.IGNORECASE)),
    ("always-faster", re.compile(r"\balways\s+faster\b", re.IGNORECASE)),
    ("at-every-scale", re.compile(r"\bbeats?\s+\S+\s+at\s+every\s+scale\b", re.IGNORECASE)),
]

JOURNAL_VENUES_RE = re.compile(
    r"\b(?:PACMPL|Proc\.\s+ACM\s+Program\.\s+Lang\.|ACM\s+Trans\.|TOG|TOPLAS|TOCS|TODS|IEEE\s+Trans\.|IEEE\s+Micro|JACM|Nature|Science)\b",
    re.IGNORECASE,
)

ACRONYMS_TO_PROTECT = (
    "GPU", "GPUs", "CPU", "CPUs", "CUDA", "LLVM", "PTX", "MLIR", "SIMD", "SIMT",
    "IEEE", "API", "LLM", "LLMs", "VJP", "WASM", "WGSL", "HSACO", "NVLink",
    "FP8", "FP16", "FP32", "FP64", "BF16", "TF32", "HIR", "MIR", "KIR", "AIR",
)

SKIP_PROSE_ENVS = {
    "verbatim", "Verbatim", "lstlisting", "minted", "tikzpicture",
    "tabular", "tabularx", "tabular*", "equation", "equation*", "align", "align*",
    "table", "table*", "figure", "figure*",
}

SHRINK_CMD_RE = re.compile(r"\\(?:adjustbox|resizebox|scalebox)\b")
RIGID_PLACEINS_RE = re.compile(r"\\usepackage\[[^\]]*\bsection\b[^\]]*\]\{placeins\}")


@dataclass(frozen=True)
class Finding:
    severity: str  # "error" | "warning"
    code: str
    path: str
    line: int
    message: str


def strip_tex_comment(line: str) -> str:
    """Remove unescaped `% ...` LaTeX comments from a single line."""
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "%":
            return line[:idx]
    return line


def load_jargon_patterns(path: Path) -> list[tuple[str, re.Pattern[str]]]:
    patterns: list[tuple[str, re.Pattern[str]]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        term = raw.strip()
        if not term or term.startswith("#"):
            continue
        patterns.append((term, re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)")))
    return patterns


def find_code_accent_escapes(line: str) -> list[str]:
    """Return LaTeX accent escapes (e.g. `\\\"`, `\\'`, `\\~`) appearing inside \\code{...} or \\texttt{...}."""
    matches: list[str] = []
    macro_re = re.compile(r"\\(?:code|texttt)\{")
    accent_re = re.compile(r'(?<!\\)\\(["\'`~^])')
    pos = 0
    while True:
        m = macro_re.search(line, pos)
        if not m:
            break
        depth = 1
        idx = m.end()
        while idx < len(line) and depth > 0:
            ch = line[idx]
            if ch == "\\" and idx + 1 < len(line) and line[idx + 1] in "{}":
                idx += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            idx += 1
        body = line[m.end() : idx - 1] if depth == 0 else line[m.end() :]
        for am in accent_re.finditer(body):
            matches.append("\\" + am.group(1))
        pos = idx
    return matches


def check_tex_file(
    tex_path: Path,
    rel_path: str,
    jargon_patterns: list[tuple[str, re.Pattern[str]]],
    max_paragraph_words: int = 250,
    figure_labels: set[str] | None = None,
    shrink_macros: set[str] | None = None,
) -> list[Finding]:
    findings: list[Finding] = []
    lines = tex_path.read_text(encoding="utf-8").splitlines()

    env_stack: list[str] = []
    in_document = False
    has_begin_document = any(r"\begin{document}" in strip_tex_comment(ln) for ln in lines)

    para_words = 0
    para_start_line = 0

    def flush_paragraph() -> None:
        nonlocal para_words, para_start_line
        if para_words > max_paragraph_words:
            findings.append(
                Finding(
                    severity="warning",
                    code="TEX_MEGA_PARAGRAPH",
                    path=rel_path,
                    line=para_start_line,
                    message=f"Prose paragraph has {para_words} words (limit {max_paragraph_words}); split for scannability.",
                )
            )
        para_words = 0
        para_start_line = 0

    # Track list count verification: inspect preceding line(s) before \begin{itemize|enumerate}
    last_prose_text = ""
    last_prose_line = 0
    active_list_claims: list[tuple[int, int, int]] = []  # (claimed_count, start_line, observed_items)

    begin_re = re.compile(r"\\begin\{([^}]+)\}")
    end_re = re.compile(r"\\end\{([^}]+)\}")
    listing_ref_re = re.compile(r"\bListing(?:~|\s+)\\ref\{([^}]+)\}")
    shrink_macro_re = (
        re.compile(r"\\(?:" + "|".join(re.escape(m) for m in sorted(shrink_macros)) + r")(?![A-Za-z@])")
        if shrink_macros
        else None
    )
    claim_re = re.compile(
        r"\b(two|three|four|five|six|seven|eight|[2-8])\s+"
        r"(?:[a-z-]+\s+){0,3}"
        r"(?:choices|constructs|pillars|rules|modes|tiers|layers|classes|kinds|steps|axes|stages|invariants|principles|properties|requirements|reasons|cases|variants|forms|roles|goals|channels|guarantees)\b"
        r"[^.?!]*:\s*$",
        re.IGNORECASE,
    )

    for lineno, raw_line in enumerate(lines, 1):
        code_line = strip_tex_comment(raw_line)
        stripped = code_line.strip()

        if r"\begin{document}" in stripped:
            in_document = True
            flush_paragraph()
            continue
        if r"\end{document}" in stripped:
            in_document = False
            flush_paragraph()
            continue

        body_active = in_document or not has_begin_document

        # Preamble / document-wide layout checks
        if stripped and RIGID_PLACEINS_RE.search(stripped):
            findings.append(
                Finding(
                    severity="warning",
                    code="TEX_RIGID_SECTION_PLACEINS",
                    path=rel_path,
                    line=lineno,
                    message="\\usepackage[section]{placeins} combined with top/bottom floats often traps tables at page bottoms with multi-inch white voids; prefer \\usepackage{flafter} + [htbp] + \\raggedbottom and explicit \\FloatBarrier only before \\appendix/\\bibliography.",
                )
            )

        # Check placeholders (TODO/TBD/FIXME/XXX), accent escapes, ref mismatches, jargon, and overclaims
        if body_active and stripped:
            in_table = any(e in ("table", "table*") for e in env_stack)
            if in_table or r"\begin{tabular" in stripped:
                m_shrink = SHRINK_CMD_RE.search(stripped)
                if not m_shrink and shrink_macro_re is not None:
                    m_shrink = shrink_macro_re.search(stripped)
                if m_shrink:
                    findings.append(
                        Finding(
                            severity="error",
                            code="TEX_TABLE_SHRINK",
                            path=rel_path,
                            line=lineno,
                            message=f"Table uses shrink-to-fit scaling (`{m_shrink.group(0)}`); never photographically shrink tabular fonts. Use unscaled `tabularx`, two-line `\\makecell` headers, or `pdflscape` landscape pages instead.",
                        )
                    )
            m_todo = re.search(r"\b(TODO|TBD|FIXME|XXX)\b", stripped)
            if m_todo:
                findings.append(
                    Finding(
                        severity="error",
                        code="TEX_PLACEHOLDER",
                        path=rel_path,
                        line=lineno,
                        message=f"Unresolved placeholder `{m_todo.group(1)}` in manuscript text.",
                    )
                )

            for esc in find_code_accent_escapes(stripped):
                findings.append(
                    Finding(
                        severity="error",
                        code="TEX_ACCENT_ESCAPE",
                        path=rel_path,
                        line=lineno,
                        message=f"LaTeX accent escape `{esc}` inside \\code/\\texttt renders as a diacritic; use \\textbackslash followed by the literal character.",
                    )
                )

            if figure_labels:
                for m_ref in listing_ref_re.finditer(stripped):
                    lbl = m_ref.group(1)
                    if lbl in figure_labels:
                        findings.append(
                            Finding(
                                severity="error",
                                code="TEX_LISTING_FIGURE_MISMATCH",
                                path=rel_path,
                                line=lineno,
                                message=f"Prose writes `Listing~\\ref{{{lbl}}}` but `\\label{{{lbl}}}` belongs to a `figure` environment (renders as Figure, not Listing).",
                            )
                        )

            # Check custom insider-jargon blocklist
            for term, pat in jargon_patterns:
                if pat.search(stripped):
                    findings.append(
                        Finding(
                            severity="error",
                            code="TEX_JARGON",
                            path=rel_path,
                            line=lineno,
                            message=f"Blocked insider/jargon term `{term}` found in public prose.",
                        )
                    )

            # Check overclaim red-flag phrases
            for label, pat in OVERCLAIM_PATTERNS:
                if pat.search(stripped):
                    findings.append(
                        Finding(
                            severity="warning",
                            code="TEX_OVERCLAIM",
                            path=rel_path,
                            line=lineno,
                            message=f"Potential unhedged overclaim ({label}); verify exact guarantee or narrow phrasing.",
                        )
                    )

        # Environment tracking & list-count check
        begins = begin_re.findall(stripped)
        ends = end_re.findall(stripped)

        if begins:
            flush_paragraph()
            for env in begins:
                env_stack.append(env)
                if env in ("itemize", "enumerate"):
                    m_claim = claim_re.search(last_prose_text)
                    if m_claim and (lineno - last_prose_line) <= 3:
                        claimed = NUMBER_WORDS[m_claim.group(1).lower()]
                        active_list_claims.append((claimed, lineno, 0))
                    else:
                        active_list_claims.append((-1, lineno, 0))

        # Count top-level \item inside the innermost active list
        if active_list_claims and re.match(r"\\item(?:\[|\s|$)", stripped):
            claimed, start_ln, count = active_list_claims[-1]
            active_list_claims[-1] = (claimed, start_ln, count + 1)

        if ends:
            flush_paragraph()
            for env in ends:
                if env in ("itemize", "enumerate") and active_list_claims:
                    claimed, start_ln, count = active_list_claims.pop()
                    if claimed > 0 and count != claimed:
                        findings.append(
                            Finding(
                                severity="warning",
                                code="TEX_LIST_COUNT_MISMATCH",
                                path=rel_path,
                                line=start_ln,
                                message=f"Preceding prose announces {claimed} items, but `{env}` contains {count} \\item entries.",
                            )
                        )
                if env_stack and env_stack[-1] == env:
                    env_stack.pop()

        # Paragraph word counting (body prose outside skipped environments & command-only lines)
        in_skipped_env = any(e in SKIP_PROSE_ENVS for e in env_stack)
        if not body_active or in_skipped_env:
            flush_paragraph()
            continue

        if not stripped:
            flush_paragraph()
            continue

        if (
            stripped.startswith(("\\section", "\\subsection", "\\subsubsection", "\\paragraph", "\\label", "\\caption", "\\item", "\\begin{", "\\end{", "\\needspace", "\\toprule", "\\midrule", "\\bottomrule"))
            or begins
            or ends
        ):
            flush_paragraph()
            if stripped.startswith("\\paragraph"):
                # Keep trailing text for list-count check
                last_prose_text = stripped
                last_prose_line = lineno
            continue

        # Ordinary prose line
        if para_start_line == 0:
            para_start_line = lineno
        plain = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", stripped)
        plain = re.sub(r"[{}~]", " ", plain)
        para_words += len([w for w in plain.split() if re.search(r"[A-Za-z0-9]", w)])
        last_prose_text = (last_prose_text + " " + stripped).strip() if (lineno - last_prose_line) == 1 else stripped
        last_prose_line = lineno

    flush_paragraph()
    return findings


def check_log_file(log_path: Path, rel_path: str) -> list[Finding]:
    findings: list[Finding] = []
    for lineno, line in enumerate(log_path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if "Missing character: There is no" in line:
            findings.append(
                Finding(
                    severity="error",
                    code="LOG_MISSING_GLYPH",
                    path=rel_path,
                    line=lineno,
                    message=line.strip(),
                )
            )
        elif re.search(r"LaTeX Warning: (?:Citation|Reference) .* undefined", line):
            findings.append(
                Finding(
                    severity="error",
                    code="LOG_UNDEFINED_REF",
                    path=rel_path,
                    line=lineno,
                    message=line.strip(),
                )
            )
        elif line.startswith("Overfull \\hbox"):
            findings.append(
                Finding(
                    severity="error",
                    code="LOG_OVERFULL_HBOX",
                    path=rel_path,
                    line=lineno,
                    message=line.strip(),
                )
            )
        elif line.startswith("Overfull \\vbox"):
            findings.append(
                Finding(
                    severity="error",
                    code="LOG_OVERFULL_VBOX",
                    path=rel_path,
                    line=lineno,
                    message=line.strip(),
                )
            )
        elif "Annotation out of page boundary" in line:
            findings.append(
                Finding(
                    severity="error",
                    code="LOG_ANNOTATION_OUT_OF_BOUNDS",
                    path=rel_path,
                    line=lineno,
                    message=line.strip(),
                )
            )
        elif "Package hyperref Warning: Token not allowed in a PDF string" in line:
            findings.append(
                Finding(
                    severity="warning",
                    code="LOG_HYPERREF_PDFSTRING",
                    path=rel_path,
                    line=lineno,
                    message=line.strip(),
                )
            )
    return findings


def collect_shrink_macros(tex_files: list[Path]) -> set[str]:
    """Collect custom LaTeX macro names defined via \\adjustbox, \\resizebox, or \\scalebox."""
    macros: set[str] = set()
    def_re = re.compile(
        r"\\(?:re|provide)?newcommand\*?\{\\([A-Za-z@]+)\}(?:\[\d+\])?(?:\[[^\]]*\])?\{"
    )
    for tex in tex_files:
        text = "\n".join(strip_tex_comment(ln) for ln in tex.read_text(encoding="utf-8").splitlines())
        pos = 0
        while True:
            m = def_re.search(text, pos)
            if not m:
                break
            depth = 1
            idx = m.end()
            while idx < len(text) and depth > 0:
                ch = text[idx]
                if ch == "\\" and idx + 1 < len(text) and text[idx + 1] in "{}":
                    idx += 2
                    continue
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                idx += 1
            body = text[m.end() : idx - 1] if depth == 0 else text[m.end() :]
            if SHRINK_CMD_RE.search(body):
                macros.add(m.group(1))
            pos = idx
    return macros


def collect_figure_labels(tex_files: list[Path]) -> set[str]:
    """Collect \\label{...} names declared inside \\begin{figure} / \\begin{figure*} environments."""
    labels: set[str] = set()
    begin_re = re.compile(r"\\begin\{([^}]+)\}")
    end_re = re.compile(r"\\end\{([^}]+)\}")
    label_re = re.compile(r"\\label\{([^}]+)\}")
    for tex in tex_files:
        in_figure = 0
        for raw_line in tex.read_text(encoding="utf-8").splitlines():
            stripped = strip_tex_comment(raw_line)
            for env in begin_re.findall(stripped):
                if env in ("figure", "figure*"):
                    in_figure += 1
            if in_figure > 0:
                for lbl in label_re.findall(stripped):
                    labels.add(lbl)
            for env in end_re.findall(stripped):
                if env in ("figure", "figure*") and in_figure > 0:
                    in_figure -= 1
    return labels


def is_braced_in_title(title_body: str, start: int, end: int) -> bool:
    """Return True if title_body[start:end] sits inside an inner `{...}` group."""
    depth = 0
    for idx, ch in enumerate(title_body):
        if idx == start:
            return depth > 0
        if ch == "{":
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
    return False


def check_bib_file(bib_path: Path, rel_path: str) -> list[Finding]:
    findings: list[Finding] = []
    lines = bib_path.read_text(encoding="utf-8").splitlines()

    current_type = ""
    current_key = ""
    entry_line = 0
    entry_has_url = False
    entry_has_access_date = False

    entry_re = re.compile(r"^\s*@([a-zA-Z]+)\s*\{\s*([^,\s]+)")
    field_re = re.compile(r"^\s*([a-zA-Z]+)\s*=\s*(.+?)\s*,?\s*$")
    acronym_re = re.compile(r"\b(" + "|".join(re.escape(a) for a in ACRONYMS_TO_PROTECT) + r")\b")
    junior_re = re.compile(r"\b(?:Jr\.?|Sr\.?|III|II)\b")

    def flush_entry() -> None:
        if current_type == "misc" and entry_has_url and not entry_has_access_date:
            findings.append(
                Finding(
                    severity="warning",
                    code="BIB_UNDATED_URL",
                    path=rel_path,
                    line=entry_line,
                    message=f"Entry `{current_key}` is an @misc URL without an access date (`urldate` or `note = {{Accessed YYYY-MM-DD}}`).",
                )
            )

    for lineno, line in enumerate(lines, 1):
        m_entry = entry_re.match(line)
        if m_entry:
            flush_entry()
            current_type = m_entry.group(1).lower()
            current_key = m_entry.group(2)
            entry_line = lineno
            entry_has_url = False
            entry_has_access_date = False
            continue

        m_field = field_re.match(line)
        if not m_field or not current_type:
            continue

        field_name = m_field.group(1).lower()
        raw_val = m_field.group(2).strip()
        if (raw_val.startswith("{") and raw_val.endswith("}")) or (raw_val.startswith('"') and raw_val.endswith('"')):
            val = raw_val[1:-1]
        else:
            val = raw_val

        if field_name in ("booktitle", "journal") and current_type == "inproceedings":
            if JOURNAL_VENUES_RE.search(val):
                findings.append(
                    Finding(
                        severity="error",
                        code="BIB_JOURNAL_AS_INPROCEEDINGS",
                        path=rel_path,
                        line=entry_line,
                        message=f"Entry `{current_key}` uses @inproceedings for journal venue `{val}`; use @article + journal.",
                    )
                )

        if field_name == "author":
            for author_part in re.split(r"\s+and\s+", val):
                # BibTeX requires `Last, Jr., First` (2 commas); `First Last Jr.` sorts under `Jr.`
                if junior_re.search(author_part) and author_part.count(",") < 2:
                    findings.append(
                        Finding(
                            severity="warning",
                            code="BIB_JUNIOR_NAME_SORT",
                            path=rel_path,
                            line=lineno,
                            message=f"Entry `{current_key}` author `{author_part.strip()}` has an un-inverted suffix; write `Surname, Jr., Given` so BibTeX sorts by surname.",
                        )
                    )

        if field_name in ("url", "howpublished") and re.search(r"https?://", val):
            entry_has_url = True

        if field_name == "urldate" and val.strip():
            entry_has_access_date = True
        if field_name == "note" and re.search(r"\b(?:accessed|retrieved|visited)\b|\b20\d{2}-\d{2}-\d{2}\b", val, re.IGNORECASE):
            entry_has_access_date = True

        if field_name == "title":
            for m_acr in acronym_re.finditer(val):
                # Allow an acronym at the very start of the title or already braced
                if m_acr.start() == 0:
                    continue
                if not is_braced_in_title(val, m_acr.start(), m_acr.end()):
                    findings.append(
                        Finding(
                            severity="warning",
                            code="BIB_UNPROTECTED_ACRONYM",
                            path=rel_path,
                            line=lineno,
                            message=f"Entry `{current_key}` title has unprotected acronym `{m_acr.group(1)}`; wrap as `{{{m_acr.group(1)}}}`.",
                        )
                    )
    flush_entry()
    return findings


def lint_paper(
    paper_dir: Path,
    log_path: Path | None = None,
    jargon_file: Path | None = None,
    max_paragraph_words: int = 250,
) -> list[Finding]:
    findings: list[Finding] = []
    jargon_patterns = load_jargon_patterns(jargon_file) if jargon_file else []

    tex_files = [
        tex
        for tex in sorted(paper_dir.rglob("*.tex"))
        if not any(part.startswith(".") for part in tex.relative_to(paper_dir).parts)
    ]
    figure_labels = collect_figure_labels(tex_files)
    shrink_macros = collect_shrink_macros(tex_files)
    for tex in tex_files:
        rel = str(tex.relative_to(paper_dir))
        findings.extend(
            check_tex_file(
                tex,
                rel,
                jargon_patterns,
                max_paragraph_words=max_paragraph_words,
                figure_labels=figure_labels,
                shrink_macros=shrink_macros,
            )
        )

    bib_files = sorted(paper_dir.rglob("*.bib"))
    for bib in bib_files:
        if any(part.startswith(".") for part in bib.relative_to(paper_dir).parts):
            continue
        rel = str(bib.relative_to(paper_dir))
        findings.extend(check_bib_file(bib, rel))

    resolved_log = log_path
    if resolved_log is not None:
        if not resolved_log.is_file():
            raise FileNotFoundError(f"build log not found: {resolved_log}")
    elif (paper_dir / "main.log").is_file():
        resolved_log = paper_dir / "main.log"

    if resolved_log is not None:
        try:
            rel_log = str(resolved_log.resolve().relative_to(paper_dir.resolve()))
        except ValueError:
            rel_log = str(resolved_log)
        findings.extend(check_log_file(resolved_log, rel_log))

    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paper-dir", type=Path, required=True, help="Path to paper directory containing *.tex / *.bib")
    parser.add_argument("--log", type=Path, default=None, help="Optional LaTeX build log path to audit (fails if missing/unreadable)")
    parser.add_argument("--jargon-file", type=Path, default=None, help="Optional newline-separated list of blocked insider terms (fails if missing/unreadable)")
    parser.add_argument("--max-paragraph-words", type=int, default=250, help="Word threshold for mega-paragraph warnings (default: 250)")
    parser.add_argument("--strict", action="store_true", help="Exit nonzero on warnings as well as errors")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit structured JSON output")
    args = parser.parse_args(argv)

    paper_dir = args.paper_dir.resolve()
    if not paper_dir.is_dir():
        print(f"error: paper directory not found: {paper_dir}", file=sys.stderr)
        return 2

    if args.jargon_file is not None and not args.jargon_file.is_file():
        print(f"error: jargon file not found: {args.jargon_file}", file=sys.stderr)
        return 2

    if args.log is not None and not args.log.is_file():
        print(f"error: build log not found: {args.log}", file=sys.stderr)
        return 2

    try:
        findings = lint_paper(
            paper_dir,
            log_path=args.log,
            jargon_file=args.jargon_file,
            max_paragraph_words=args.max_paragraph_words,
        )
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    errors = [f for f in findings if f.severity == "error"]
    warnings = [f for f in findings if f.severity == "warning"]

    if args.as_json:
        print(
            json.dumps(
                {
                    "paper_dir": str(paper_dir),
                    "error_count": len(errors),
                    "warning_count": len(warnings),
                    "findings": [asdict(f) for f in findings],
                },
                indent=2,
            )
        )
    else:
        for f in findings:
            print(f"[{f.severity.upper()}] {f.code} {f.path}:{f.line} — {f.message}")
        print(f"paper-lint: {len(errors)} error(s), {len(warnings)} warning(s)")

    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
