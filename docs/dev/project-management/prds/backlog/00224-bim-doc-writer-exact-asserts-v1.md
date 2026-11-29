---
design: skip
default_model: sonnet
model_tier_rationale: test-only edits with every new assertion given verbatim; the risk is weakening existing tests, so each rewrite is pinned by an rg -c premise
---

# bim doc writer tests assert one exact outcome

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (review 1 finding R4, deferred as out of scope and pre-existing, `docs/dev/project-management/reviews/00165-bim-naive-timezone-v1-review-1.md`; mechanical tautology check lines 252, 530, 660, 665, 670). Pre-existing and not about time zones, so it runs from master and does not gate that branch. Line numbers were measured on feature/bim-naive-timezone, where an added import shifts them down by one; on master subtract one.

## Problem

Several tests in `tests/tools/bim/doc/test_zettel_writer.py` accept more than one outcome, so a change of the writer's output passes unseen. The writer has one real outcome for each (measured 2026-11-29 on HEAD a199c9fc with the real `build_zettel_body` and `ZettelWriter.write`):

| Line | Test | Hedge | Real outcome |
|------|------|-------|--------------|
| 252 | `test_body_truncation_when_ocr_text_max_chars_set` | ellipsis or `[truncated]` | `> ` + 50 `x` + `…` (`zettel_writer.py` line 222 appends `"…"`) |
| 426 | `test_yaml_leading_zero_doc_number_stays_quoted_string` | either quote character | `doc-number: '007'` |
| 439-441 | `test_yaml_sha256_starting_with_digits_emits_as_string` | bare or quoted (comment), asserts only a substring | `file-sha256: '1234567890` + 54 `0` + `'` |
| 514 | `test_yaml_emits_ingested_at_with_offset` | strips either quote | `ingested-at: 2026-05-04 14:30:22+02:00` |
| 529-530 | `test_write_doc_number_none_serialises_as_null_or_omitted` | key may be absent; `null` or `~` | `doc-number: null` |
| 652 | `test_variant_serialisation_v1_invariants` | strips either quote | `ingested-at: 2026-05-04 14:30:22+02:00` |
| 660, 665, 670 | `test_variant_serialisation_v1_invariants` | `null` or `~` | `doc-number: null`, `doc-amount: null`, `doc-language: null` |
| 663 | `test_variant_serialisation_v1_invariants` | `4218` or `4218.0` | `doc-amount: 4218.0` |

The byte-for-byte fixture check in `test_variant_serialisation_v1_invariants` already pins these outputs, so the exact assertions match what the writer produces today.

## Solution

Replace each hedge with the one measured outcome. Rename the test whose name states the hedge. Leave every other assertion and the fixtures as they are. No production code changes, so no CHANGELOG entry (test-only).

## Requirements

### Must have
- Every assertion in the table asserts one exact line or substring.
- `uv run pytest tests/tools/bim/doc/test_zettel_writer.py` passes.
- `rg -n " or \"doc-" tests/tools/bim/doc/test_zettel_writer.py` and `rg -n "strip\(\"'" tests/tools/bim/doc/test_zettel_writer.py` find nothing.

### Nice to have
- None.

## Implementation

### Module: bim doc writer tests
- **Location**: `tests/tools/bim/doc/test_zettel_writer.py`
- **Responsibility**: Pin the writer's body truncation and YAML output exactly.
- **Exports**: `test_write_doc_number_none_serialises_as_null` (renamed from `test_write_doc_number_none_serialises_as_null_or_omitted`)
- New symbols: `test_write_doc_number_none_serialises_as_null`

### Dependencies
- bim doc writer tests: No dependencies (foundation)

## Tasks

### Phase 0: Foundation
- [ ] Rewrite the hedged assertions. Premise: in `tests/tools/bim/doc/test_zettel_writer.py`, `rg -c " or \"doc-"` prints 4, `rg -c "\(\"…\" in body\) or"` prints 1, and `rg -c "strip\(\"'"` prints 2; if any count differs, stop and report, do not force. Make these edits and nothing else:
  - `test_body_truncation_when_ocr_text_max_chars_set`: replace `assert ("…" in body) or ("[truncated]" in body)` with `assert "> " + "x" * 50 + "…\n" in body` and `assert "[truncated]" not in body`.
  - `test_yaml_leading_zero_doc_number_stays_quoted_string`: replace the `re.search(r"doc-number:\s*['\"]007['\"]", block)` assertion with `assert "doc-number: '007'\n" in block, block`.
  - `test_yaml_sha256_starting_with_digits_emits_as_string`: replace the two-line "Either bare ... or quoted" comment with `# PyYAML quotes a hex string made only of digits, so it stays a string.` and `assert digit_sha in block` with `assert f"file-sha256: '{digit_sha}'\n" in block, block`.
  - `test_yaml_emits_ingested_at_with_offset`: replace `value = match.group(1).strip().strip("'\"")` with `value = match.group(1).strip()` and add `assert value == "2026-05-04 14:30:22+02:00"` after it; keep the `fromisoformat` assertions.
  - Rename `test_write_doc_number_none_serialises_as_null_or_omitted` to `test_write_doc_number_none_serialises_as_null` and replace its `if "doc-number:" in block:` block with `assert "doc-number: null\n" in block, block`.
  - `test_variant_serialisation_v1_invariants`: in the `ingested-at` parse, drop `.strip("'\"")`; replace the three `null` or `~` assertions with `assert "doc-number: null\n" in block`, `assert "doc-amount: null\n" in block` and `assert "doc-language: null\n" in block`; replace the `4218(\.0)?` regex assertion with `assert "doc-amount: 4218.0\n" in block, block`.
  (no deps) - Acceptance: `uv run pytest tests/tools/bim/doc/test_zettel_writer.py` passes; `rg -c " or \"doc-" tests/tools/bim/doc/test_zettel_writer.py` and `rg -c "strip\(\"'" tests/tools/bim/doc/test_zettel_writer.py` print nothing (exit 1); `rg -c "test_write_doc_number_none_serialises_as_null_or_omitted" tests` prints nothing.

### Phase 1: Core
- [ ] Prove each new assertion binds. For each rewritten test, temporarily change the asserted literal in the test (for example `"…\n"` to `"[truncated]\n"`, `null` to `~`, `4218.0` to `4218`), run that test, see it fail, and restore the literal. Do not commit the temporary change. (depends on: Phase 0) - Acceptance: `git diff --stat tests/tools/bim/doc/test_zettel_writer.py` shows only the Phase 0 edits, and `uv run pytest tests/tools/bim/doc` passes.

## Success Criteria

- `uv run pytest tests/tools/bim/doc/test_zettel_writer.py` passes with every hedge in the table replaced.
- The full gate (`uv run pytest`, `uv run mypy src/lib/ src/tools/`, ruff) passes, with skips reported.
