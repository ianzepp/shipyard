# TypeScript Hygiene Ratchet

Install under the source tree (e.g. `src/hygiene_test.ts` or
`src/hygiene.spec.ts`) using the repo's test runner (`node:test`, Bun, Vitest,
or Jest). Works identically for JS-first `.js` codebases.

## Requirements

- Scan production `.ts`/`.tsx` files under `src/` (exclude `*_test.ts`,
  `*.test.ts`, `*.spec.ts`, and `.tsx` equivalents).
- Enforce test boundary (no `describe(`, `it(`, or `test(` blocks in production
  files).
- Encode each smell as a monotonic budget constant (initialize to current
  production count; only lower, never raise).
- Print `file:line` hits when a budget is exceeded.
- **Required baselines:** `: any`, `as unknown as`, `@ts-`, statement-form
  `void ` dispatches (not return types), `JSON.parse`, `console.`.
- **Optional extras:** non-null `!`, `as any`, uncleaned frontend `setTimeout(`.

## Starter Template

```ts
import * as fs from "node:fs";
import * as path from "node:path";
import assert from "node:assert/strict";
import test from "node:test";

const MAX_ANY_TYPE = 0;
const MAX_AS_UNKNOWN_AS = 0;
const MAX_TS_SUPPRESS = 0;
const MAX_VOID_DISPATCH = 0;
const MAX_JSON_PARSE = 0;
const MAX_CONSOLE = 0;

interface SourceFile {
  filePath: string;
  lines: string[];
}

function collectSourceFiles(dir: string): SourceFile[] {
  const results: SourceFile[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...collectSourceFiles(fullPath));
      continue;
    }
    if (!/\.(tsx?)$/.test(entry.name)) continue;
    if (/(?:_test|\.(?:test|spec))\.tsx?$/.test(entry.name)) continue;
    results.push({ filePath: fullPath, lines: fs.readFileSync(fullPath, "utf8").split("\n") });
  }
  return results;
}

function findHits(files: SourceFile[], matcher: (line: string) => boolean): string[] {
  const hits: string[] = [];
  for (const file of files) {
    file.lines.forEach((line, idx) => {
      if (matcher(line)) hits.push(`${file.filePath}:${idx + 1}: ${line.trim()}`);
    });
  }
  return hits;
}

function assertBudget(files: SourceFile[], label: string, max: number, matcher: (line: string) => boolean) {
  const hits = findHits(files, matcher);
  assert.ok(hits.length <= max, `${label} budget exceeded (${hits.length}/${max}):\n${hits.join("\n")}`);
}

const files = collectSourceFiles(path.resolve("src"));

test("test boundary", () => {
  assertBudget(files, "inline tests", 0, (l) => /\b(describe|it|test)\s*\(/.test(l));
});

test("banned pattern budgets", () => {
  assertBudget(files, ": any", MAX_ANY_TYPE, (l) => l.includes(": any"));
  assertBudget(files, "as unknown as", MAX_AS_UNKNOWN_AS, (l) => l.includes("as unknown as"));
  assertBudget(files, "@ts-", MAX_TS_SUPPRESS, (l) => l.includes("@ts-"));
  assertBudget(files, "void dispatch", MAX_VOID_DISPATCH, (l) => /^\s*void\s+/.test(l));
  assertBudget(files, "JSON.parse", MAX_JSON_PARSE, (l) => l.includes("JSON.parse"));
  assertBudget(files, "console.", MAX_CONSOLE, (l) => l.includes("console."));
});
```

Run the repo's standard test command immediately after adding the file.
