---
name: paper
description: Author, research, draft, adversarially review, and polish technical research papers through a staged, GitHub-tracked, multi-agent workflow. Load one specific subdomain reference per execution step (charter, research-codebase, research-examples, research-prior-art, research-baselines, draft, review-technical, review-community, polish).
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
  manuscript PR open with `Refs #<draft-issue>`), and annotates both `review-*`
  child issues with the PR URL and head SHA. Because Shipyard's built-in
  `needs:auditor` workflow runs one fixed configured auditor role (taking only
  an issue number, not a model selector) and `status:pick` dispatches
  implementation work, dual-family `t0` independence uses one of two supported
  paths:
  1. **Automated first lens + explicit second family:** Apply `needs:auditor`
     to **one** review issue (using the repo's configured auditor model family)
     and label the **second** review issue `needs:human` so it is run on a
     different `t0` model family (or via a repo-specific workflow that pins a
     second model route).
  2. **Dual operator/harness sub-agents:** Label both review issues
     `needs:human` and launch two independent read-only sessions on two
     distinct `t0` model families against the frozen PR head SHA.
  Neither reviewer reads the other's report or drafting chat.
- **Reserved manual boundary:** Once both `t0` reviews are posted and closed,
  the `polish` child (`needs:human`) anchors the interactive closeout session
  for disposition, voice tuning, visual PDF audit, review archival, and merge.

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

## Deterministic Helper

Run the pre-review manuscript linter before requesting `t0` reviews and again
during camera-ready `polish`:

```bash
python3 <skill-dir>/scripts/paper-lint.py --paper-dir <path/to/paper> [--log <build.log>] [--jargon-file <patterns.txt>]
```

Checks LaTeX/log hazards (`Overfull \hbox`, `Missing character`, undefined
citations/refs), prose defects (claimed bullet counts vs. actual items,
`>250`-word walls of prose, `TODO`/`TBD`/`FIXME` markers, unhedged overclaim
phrases, configurable insider-jargon terms), and BibTeX hygiene (unprotected
acronyms in titles, journal venues misclassified as `@inproceedings`).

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
