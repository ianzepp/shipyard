---
name: paper
description: Author, research, draft, adversarially review, polish, and forensically audit technical research papers through a staged, GitHub-tracked, multi-agent workflow. Load one specific subdomain reference per execution step (charter, research-codebase, research-examples, research-prior-art, research-baselines, draft, review-technical, review-community, polish, audit-forensic).
---

# Paper

End-to-end technical paper pipeline built for Shipyard's GitHub-backed
orchestration and tiered model routing (`t3` → `t2`/`t1` → dual `t0` → manual
closeout). **GitHub issues and PRs hold pipeline state; Git holds the
manuscript, verified examples, receipts, and archived reviews.**

Never load every reference file at once. Select **exactly one subdomain** from
the routing table below for the current agent turn or issue, read only that
reference file, and follow its contract strictly.

## Subdomain Routing

| Subdomain | Reference | Mode | Recommended Tier | Produces |
| --- | --- | --- | --- | --- |
| `charter` | [references/charter.md](references/charter.md) | Planning (no prose) | `t0` / interactive | GitHub epic issue + ordered child issues (`sub_issues` + `blocked_by`), pinned snapshot, thesis, non-claims, metric/baseline rules |
| `research-codebase` | [references/research-codebase.md](references/research-codebase.md) | Read-only fan-out | `t3` / `t2` | Grounded Claim-to-Evidence report (`file:line` on `origin/main`, live CLI probes, capability/refusal census) |
| `research-examples` | [references/research-examples.md](references/research-examples.md) | Research / verify | `t3` / `t2` | Runnable example listings + adversarial edge-case probes with verbatim captured outputs |
| `research-prior-art` | [references/research-prior-art.md](references/research-prior-art.md) | Read-only fan-out | `t3` / `t2` | Primary-source verification of neighboring systems, clean BibTeX entries, top 5 community objections |
| `research-baselines` | [references/research-baselines.md](references/research-baselines.md) | Read-only audit | `t2` / `t1` | Benchmark harness fairness audit, timing comparability proof, FLOP/byte roofline check, receipt inventory |
| `draft` | [references/draft.md](references/draft.md) | Write (PR branch) | `t2` / `t1` | Compiling manuscript PR + verified build + green `scripts/paper-lint.py` mechanical pre-review gate |
| `review-technical` | [references/review-technical.md](references/review-technical.md) | Read-only cold read | `t0` (Model A) | Adversarial **Lens A** review (baselines, metrics, math/rooflines, code-vs.-prose fidelity, listing soundness) |
| `review-community` | [references/review-community.md](references/review-community.md) | Read-only cold read | `t0` (Model B) | Adversarial **Lens B** review (overclaims, prior art, cold-read notation, scope honesty, jargon leaks, prose economy) |
| `polish` | [references/polish.md](references/polish.md) | Interactive closeout | Manual (`t1`/`t0`) | Disposition matrix, targeted revisions, cross-section consistency check, visual PDF audit, scrubbed review archive, merge |
| `audit-forensic` | [references/audit-forensic.md](references/audit-forensic.md) | Pre-publication audit / fix PR | `t1` / `t0` | Script-driven receipt-to-prose reconciliation, recorded-vs.-unrecorded provenance audit, companion dataset/demo parity check, and Canonical Verified Fact Sheet |

## Pipeline Flow & Shipyard Mapping

```text
[Manual / t0]   charter             ──► GitHub Epic + ordered child issues (sub_issues + blocked_by)
                                              │
       ┌────────────────┬─────────────────────┼────────────────────┐   (parallel fan-out, t3/t2)
       ▼                ▼                     ▼                    ▼
research-codebase  research-examples   research-prior-art  research-baselines
       └────────────────┴─────────────────────┴────────────────────┘
                                              │   (blocked_by clears automatically)
                                              ▼
                       [t2/t1]   draft        ──► Draft PR + verified build + paper-lint.py
                                              │
                        ┌─────────────────────┴─────────────────────┐  (parallel cold read, 2× t0)
                        ▼                                           ▼
                 review-technical                            review-community
                        └─────────────────────┬─────────────────────┘
                                              ▼
                       [Manual]  polish       ──► Disposition, final voice, visual PDF check, archive, merge
                                              │   (optional / pre-announcement or partner-review gate)
                                              ▼
                       [t1/t0]   audit-forensic ──► Receipt-to-prose audit, companion parity, Verified Fact Sheet
```

- **Parallel research:** Each unblocked `research-*` child issue is dispatched
  immediately (read-only slices via `needs:auditor`, or `status:pick` when
  committing verified examples) and posts its structured Claim-to-Evidence
  report before closing.
- **Automatic unblocking (`draft`):** The `draft` child carries `status:pick`
  with `dependencies/blocked_by` edges from every `research-*` child, so
  `shipyard-status-pick.yml` wakes drafting automatically as soon as all
  research issues close.
- **Explicit draft closeout & dual-model review handoff:** Once the frozen
  draft PR passes the mechanical pre-review gate, `draft` records the PR URL
  and head SHA on `#<draft-issue>`, **closes `#<draft-issue>`** (keeping the
  manuscript PR open with `Refs #<draft-issue>`), annotates both `review-*`
  child issues with the PR URL and head SHA, and labels both review issues
  `needs:human`. *(Do not route Wave 3 through `needs:auditor` or
  `status:pick`: `needs:auditor` checks out `main` rather than an unmerged PR
  SHA and runs a single fixed role, while `status:pick` dispatches
  implementation agents.)* The operator or a multi-model harness then launches
  two independent read-only sessions—checked out to that exact frozen PR head
  SHA—on **two different `t0` model families** (or triggers a repo-owned review
  workflow that checks out the frozen SHA and selects each lens and model
  family). Neither reviewer reads the other's report or drafting chat.
- **Reserved manual boundary:** Once both `t0` reviews are posted and closed,
  the `polish` child (`needs:human`) anchors the interactive closeout session
  for disposition, voice tuning, visual PDF audit, review archival, and merge.
- **Pre-publication forensic gate (`audit-forensic`):** Before external launch,
  arXiv submission, or partner co-marketing (or standalone on any merged paper),
  run `audit-forensic` to reconcile prose claims, rounding, repeat counts,
  recorded-vs.-unrecorded toolchain provenance, and companion dataset/demo
  artifacts against raw receipts, producing a Canonical Verified Fact Sheet.

## Execution Modes (GitHub Orchestration vs. Local Sub-Agents)

| Mode | When | State & Scratch Location |
| --- | --- | --- |
| **GitHub orchestration** | Running via Shipyard epics and automated workflows | Epic + child issues (`sub_issues` + `blocked_by`), PR comments |
| **Local sub-agent run** | Conserving CI/subscription budget, offline drafts, or validating a new paper locally | **External scratch directory outside the git worktree** (e.g., `/tmp/paper-<slug>/` or agent scratch dir) holding `charter.md`, `evidence/*.md`, and `reviews/*.md` |

> **Scratch hygiene rule:** Never place scratch charters, evidence ledgers, or
> un-scrubbed reviews inside the target repository worktree—public-hygiene
> scanners inspect untracked files and will fail on local paths or private
> references inside scratch notes.

## Universal Invariants (Every Subdomain)

1. **Repo and receipts are ground truth:** Never cite behavior, metrics, or
   neighboring-system semantics from memory. Pin an explicit toolchain version
   and `origin/main` commit SHA in the charter and keep all parallel research
   waves on that same snapshot.
2. **Evidence-bound drafting:** `draft` may only assert technical facts,
   numbers, equations, and peer comparisons backed by completed `research-*`
   reports. Missing evidence is logged as a blocker, never guessed.
3. **Public-audience boundary:** Public manuscripts never contain private
   repository paths, internal hostnames, internal CI flags, workspace slang, or
   unglossed compiler struct names. Load any repo-specific paper/hygiene skill
   alongside this skill.
4. **Honest boundaries beat hype:** Never assert invariants stronger than the
   system enforces ("zero ambiguity", "always faster", "beats X at every scale"
   when a table row loses). State unshipped features, hardware limits, and
   threats to validity plainly.
5. **Serialize live benchmark timing:** Parallelize read-only code audits,
   prior-art research, drafting, and reviews freely—never run live wall-clock
   benchmark sweeps concurrently on the same host.
6. **Pre-review mechanical gate is mandatory:** Never dispatch `t0` reviewers
   until the draft passes the repo's verified build, hygiene check, and
   `scripts/paper-lint.py`.

## Deterministic Helpers

Run the pre-review manuscript linter before requesting `t0` reviews and again
during camera-ready `polish` and `audit-forensic`:

```bash
python3 <skill-dir>/scripts/paper-lint.py --paper-dir <path/to/paper> [--log <build.log>] [--jargon-file <patterns.txt>]
```

Checks LaTeX/log hazards (`Overfull \hbox`, `Overfull \vbox`, out-of-bounds
PDF annotations, `Missing character`, undefined citations/refs, `hyperref`
PDF-string warnings), layout anti-patterns (`\adjustbox`/`\resizebox`/`\scalebox`
and shrink-wrapper macros inside tables, `\usepackage[section]{placeins}`
float traps), prose defects (LaTeX accent escapes inside `\code`/`\texttt`,
`Listing~\ref` pointing to `\begin{figure}`, claimed bullet counts vs. actual
items, `>250`-word walls of prose, `TODO`/`TBD`/`FIXME` markers, unhedged
overclaim phrases, configurable insider-jargon terms), and BibTeX hygiene
(unprotected acronyms in titles, journal venues misclassified as
`@inproceedings`, un-inverted `Jr.`/`Sr.` author names, undated `@misc` URLs).

Before `audit-forensic` (or `research-baselines`), dump a deterministic
ground-truth hardware, toolchain, repeat-count, and error ledger directly from
the raw JSON receipts:

```bash
python3 <skill-dir>/scripts/receipt-provenance-dump.py --receipts <runs-dir-or-json>... [--mirror-dir <demos-dir>] [--default-reps 3] [--format markdown|json]
```

Extracts exact hardware SKUs and SI/IEC capacities (`MiB` → `GiB`/`TiB` and
`GB`/`TB`), marks recorded vs. `<UNRECORDED>` compiler/framework/wheel/container
versions, flags non-default repeat counts and non-`ok` status/error strings
verbatim, and checks SHA-256 parity against mirrored receipts.

## Directing Sub-Agents

Give each sub-agent a single-line subdomain instruction plus the exact GitHub
issue/PR and pinned commit SHA:

```text
Load `$paper` and follow `references/<subdomain>.md` only.
Target: <repo>#<issue-or-pr> · Pinned ref: <sha> · Toolchain: <version>.
```

## Anti-Rationalization

| Rationalization | Rebuttal |
| --- | --- |
| "Skip `charter`; the outline is obvious." | Unregistered metrics and unfair baselines waste whole drafts and GPU runs. Lock RQs and fairness rules first. |
| "Let the drafter research as it writes." | Mixed research/drafting blends memory with repo truth and skips adversarial edge-case testing. |
| "Send the raw draft straight to `t0` reviewers." | Burning frontier review budget on missing glyphs, jargon leaks, and bullet-count bugs crowds out deep technical critique. |
| "Use the same prompt on both `t0` reviewers." | Distinct lenses (`review-technical` vs. `review-community`) on two model families catch non-overlapping failure modes. |
| "Auto-apply every review suggestion." | Reviewers can conflict or push out-of-scope work. Reconcile explicitly via a disposition matrix during `polish`. |
| "Zero `Overfull \hbox` means the PDF looks fine." | `\adjustbox`/`\resizebox` silences `Overfull \hbox` by crushing tables to unreadable 3.5–6 pt micro-text, and `[tb]` + `[section]{placeins}` leaves multi-inch white voids. Always render and inspect the PNG pages. |
| "Passing `verify-receipts.py` guarantees prose and dataset cards are clean." | Table/plot verifiers do not catch prose rung swaps, rounding errors, unrecorded wheel tags, repeat-count misstatements, or companion dataset/demo drift. Run `audit-forensic` before external release. |
