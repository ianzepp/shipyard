# Paper Subdomain: `research-prior-art`

**Mode:** Strictly read-only research (web / primary-source verification).  
**Recommended tier:** `t3` / `t2` (parallelizable fan-out).  
**Goal:** Ground every comparison to neighboring languages, compilers, formats,
and academic literature in primary sources, produce clean BibTeX entries, and
identify the top community objections the paper must preempt.

## Why This Subdomain Is Separate

Drafters writing peer comparisons from memory routinely introduce subtle errors
that immediately trigger skeptical reviewers—such as misstating C/CUDA integer
promotion rules on `u8` vs. `u32`/`u64`, calling a mutating-IR AD tool
"functional stateless AD", mischaracterizing a shading language's primary paper
contribution, conflating IEEE vs. OCP FP8 encodings, or citing a journal article
as `@inproceedings`.

## Hard Rules

1. **Primary sources and current revisions only:** Verify every claim about an
   external language, compiler, runtime, standard, style guide, or paper
   against its actual specification, paper text, or current official
   documentation—never from memory. Check whether living guidelines (such as
   style guides or evolving language specs) reversed an older rule before
   citing them in the present tense, and verify that each cited source actually
   supports the *specific* technical claim attached to it.
2. **Never strawman a peer:** State each neighboring system's real design goal,
   strengths, and trade-offs accurately. If a peer solves part of the problem
   well, say so plainly.
3. **Include obvious lineage reviewers will raise:** Surface historical and
   contemporary precedents (even cautionary tales) so reviewers never feel the
   paper ignored established work.
4. **BibTeX hygiene:**
   - Protect case-sensitive acronyms and proper nouns in titles with braces
     (`{GPU}`, `{LLVM}`, `{IEEE}`, `{CUDA}`, `{Rust}`).
   - Use accurate entry types: `@article` + `journal` for journal venues
     (`PACMPL`, `ACM Trans. Graph.`, `TOPLAS`, `IEEE Micro`, etc.),
     `@inproceedings` + `booktitle` for conference proceedings, `@book` for
     books, `@techreport` / `@manual` for dated specifications/standards, and
     `@misc` for living web docs (always include an access date such as
     `note = {Accessed YYYY-MM-DD}` and keep one URL per entry).
   - Format author name suffixes so BibTeX sorts by surname, not suffix
     (`Steele, Jr., Guy L.` rather than `Guy L. Steele Jr.`).
   - Verify exact author names, years, issue numbers, titles, and DOIs/URLs;
     never fabricate a citation key or venue.

## Procedure

1. Read the parent epic (`charter`) and extract every peer system, standard,
   algorithm, or comparative claim in scope.
2. For each neighboring system or standard:
   - Verify the exact technical claim against primary docs or the original
     paper.
   - Record a crisp, fair 1–2 sentence comparison row (what it optimizes for vs.
     how this paper's system differs).
3. Identify **5 obvious skeptic / PC-committee objections** ("Isn't this just
   X?", "Why didn't you compare against Y?", "Doesn't Z fail in case W?") with
   honest, grounded responses.
4. Produce verified BibTeX entries ready to drop into `references.bib`.

## Required Output Format

```markdown
# Evidence Report: Prior Art & Citations

## Verified Neighboring-System Claims
| Peer / Standard | Claim to Make in Paper | Primary Source Verified | Exact Nuance / Pitfall to Avoid |
| --- | --- | --- | --- |
| ... | ... | URL / Paper / Spec | e.g., C promotes `u8` to `int`; use `u32`/`u64` |

## Lineage & Precedents Reviewers Will Expect
- ...

## Top 5 Community Objections to Preempt
1. **"<objection>"** — <honest, non-defensive framing or explicit non-claim>

## Verified BibTeX Entries
```bibtex
@article{...}
```
```

## Done When

- [ ] Every external system and standard comparison is verified against primary
      sources.
- [ ] All BibTeX entries have verified venues (`@article` vs. `@inproceedings`),
      protected acronyms, and verified author/year metadata.
- [ ] Top 5 expected community objections are documented with honest responses.
