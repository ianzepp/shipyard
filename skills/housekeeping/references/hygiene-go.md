# Go Hygiene Ratchet

Install at `internal/hygiene_test.go` (or a package `*_test.go` picked up by
`go test ./...`) when no hygiene ratchet exists.

## Requirements

- Scan production `.go` files only (exclude `*_test.go` and `vendor/`).
- Enforce test boundary (`func Test` forbidden outside `*_test.go`).
- Encode each smell as a monotonic budget constant (initialize to current
  production count; only lower, never raise).
- Print `file:line` hits when a budget is exceeded.
- **Required baselines:** ` any`, `log.Printf` / `log.Println` / `log.Fatal` /
  `log.Panic`.
- **Optional extras:** `panic(`, `_ =` / `var _ =` meaningful discards,
  `context.Background()` outside wiring.

## Starter Template

```go
package hygiene_test

import (
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const (
	maxAny      = 0
	maxLogCalls = 0
)

type sourceFile struct {
	path  string
	lines []string
}

func collectGoFiles(t *testing.T, dir string) []sourceFile {
	t.Helper()
	var files []sourceFile
	err := filepath.WalkDir(dir, func(path string, d fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		if d.IsDir() {
			if d.Name() == "vendor" || d.Name() == ".git" {
				return filepath.SkipDir
			}
			return nil
		}
		if !strings.HasSuffix(path, ".go") || strings.HasSuffix(path, "_test.go") {
			return nil
		}
		data, readErr := os.ReadFile(path)
		if readErr != nil {
			return readErr
		}
		files = append(files, sourceFile{path: path, lines: strings.Split(string(data), "\n")})
		return nil
	})
	if err != nil {
		t.Fatalf("walk %s: %v", dir, err)
	}
	return files
}

func findHits(files []sourceFile, patterns ...string) []string {
	var hits []string
	for _, f := range files {
		for idx, line := range f.lines {
			for _, p := range patterns {
				if strings.Contains(line, p) {
					hits = append(hits, fmt.Sprintf("%s:%d: %s", f.path, idx+1, strings.TrimSpace(line)))
					break
				}
			}
		}
	}
	return hits
}

func TestHygiene_TestBoundary(t *testing.T) {
	if hits := findHits(collectGoFiles(t, "."), "func Test"); len(hits) > 0 {
		t.Fatalf("test boundary violated (%d hits):\n%s", len(hits), strings.Join(hits, "\n"))
	}
}

func TestHygiene_AnyBudget(t *testing.T) {
	if hits := findHits(collectGoFiles(t, "."), " any"); len(hits) > maxAny {
		t.Fatalf("`any` budget exceeded (%d/%d):\n%s", len(hits), maxAny, strings.Join(hits, "\n"))
	}
}

func TestHygiene_LogCallBudget(t *testing.T) {
	hits := findHits(collectGoFiles(t, "."), "log.Printf", "log.Println", "log.Fatal", "log.Panic")
	if len(hits) > maxLogCalls {
		t.Fatalf("log call budget exceeded (%d/%d):\n%s", len(hits), maxLogCalls, strings.Join(hits, "\n"))
	}
}
```

Run `go test -run TestHygiene ./...` first, then the relevant package tests.
