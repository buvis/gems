---
prd: docs/dev/project-management/prds/wip/00165-bim-naive-timezone-v1.md
review: 2
date: 2026-11-29
head_sha: eb7cb1ca33fafcb3969e05519ca57e765a7581bf
codex_thread_id: 01a22772-15b6-7710-8592-b2ce3149315a
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: e03380bb
  carl: 1a34a241
---

# Review: 00165-bim-naive-timezone-v1

Diff range: `b74e42193793fc4c4bcb33290bfc1a4352b7bc06..eb7cb1ca33fafcb3969e05519ca57e765a7581bf`

codex_rung_guard: not fired

## Review Summary

Reviewed: 13 completed tasks (incremental: rework tasks 12 and 13 since cycle 1)
PRDs checked: 00165-bim-naive-timezone-v1.md
Scope: incremental review (cycle 2), `review-stage --since b74e4219`. Bob resumed codex thread 01a22772. Pack: ok. Fail-first replay: one `[MECH]` line (two nested-formatter tests pass against the pre-change formatter), absorbed into R5. Tautology check: no new hits.

Verification-check queue: none this cycle (Bob's VERIFY bucket is empty). Cycle-1 checks (`checks-1.json`) all exited 0, so nothing carries forward.

Consolidation note (model-side adjustment of the script table, stated so it does not read as script output):
- The script merged Alice's "no Rust unit test pins `has_shape`" (types.rs:129, low) with Blake's "Python and Rust disagree on naive forms outside the three specified ones" (types.rs:139, medium) on citation suffix stripping. They are different defects, so they are split here into R1 (Blake) and R7 (Alice).
- The script kept Bob's and Alice's `convert_datetimes` key-lookup findings apart (helpers.py:48 vs :52). They describe one defect, so they are merged into R6 (two voices).

Gate-side verification: the lead ran both parsers on the same notes against the rebuilt extension. Unquoted `2026-1-5 08:00:00` and `2026-11-17T08:37:39` are Prague datetimes in Python and plain strings in Rust; quoted `"2026-1-5"` is a string in both; `2026-11-17 08:37:39` agrees (same instant). R1 is confirmed. Before task 12, Rust read the unquoted unpadded datetime leniently and agreed with Python; the `T` form disagreed before this PRD too.

### Agent Status
- Alice: ✅ Available (legacy consensus engine)
- Blake: ✅ Available
- Bob: ✅ Available (codex, inlined prompt, resumed thread)
- Carl: ✅ Available (backend copilot, model gemini-3.8-flash)
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/4] | 🟡 | Python and Rust disagree on naive timestamp forms outside the three specified ones. PyYAML turns `2026-11-17T08:37:39`, `2026-1-5 08:00:00`, `2026-11-17 8:37:39` and `...39.5` into naive datetimes, and `localize_front_matter` then reads them in the configured zone. Rust (`has_shape` in `string_to_yaml_value`) leaves them as plain strings. The three listed forms and both DST edges do agree, and the parity tests cover only those, so the gap sits outside the stated success metric. Notes using the ISO `T` form can still get different default IDs per runtime. | src/rust/src/types.rs:139 | general | BLAKE |
| R2 | [1/4] | 🟠 | The rework extends the midnight offset loss to nested datetimes. A nested `2026-11-30T23:00:00Z` previously kept its instant on save. It now becomes bare `2026-12-01` under Prague and reloads as `06:00Z` under Chicago, seven hours later. | src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:82 | 13 | BOB |
| R3 | [1/4] | 🟡 | Nested datetimes now lose fractional seconds on save. The previous YAML path preserved them, while the new path applies the top-level `.replace(microsecond=0)` rule to nested values. The new aware-datetime test uses only whole seconds. | src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:65 | 13 | BOB |
| R4 | [1/4] | 🟡 | The unpadded parity case now runs in both runtimes, but its assertions only require agreement. Both parsers could coerce the input to the same datetime and the case would pass. Assert that both return the original string. | tests/lib/zettel/parity/test_rust_python_parity.py:201 | 12 | BOB |
| R5 | [1/4] | 🟡 | [MECH] `test_nested_aware_datetimes_keep_their_instant` and `test_formatting_nested_datetimes_leaves_the_input_metadata_unchanged` both pass against the pre-change formatter. Their assertions protect existing behavior and leave the new serialization path unpinned. | tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py:475 | general | BOB, mech-check |
| R6 | [2/4] | 🟡 | `convert_datetimes` first collects datetime keys and then searches that list for every metadata entry. Check the value type in the conversion loop and append each datetime key as it is converted. | src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:48 | 13 | BOB, ALICE |
| R7 | [1/4] | ⚪ | No Rust unit test pins the new fixed-shape gate (`has_shape`, front matter only). Only the Python parity case `unpadded-string` covers it, so a plain `cargo test` would not catch a regression. A small test in `src/rust/src/types.rs` would close that: `from_front_matter` of "2026-1-5" stays a String, and the back-matter `From` still parses unpadded dates as before. | src/rust/src/types.rs:129 | 12 | ALICE |
| R8 | [1/4] | ⚪ | The CHANGELOG entry sits under Fixed and says ids, saved dates and query output "keep the intended instant". It does not say that generated IDs for offset-free dates change. The PRD asks the entry to mention changed generated IDs, offset-bearing saves and local query display. The docs section "Dates and ids" covers the semantics. | CHANGELOG.md:20 | general | BLAKE |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ `save_cache` writes the cache with a bare `fs::write`, not an atomic replace. The parent query and the refresh child can write the same cache path at once. A torn file fails to decode and falls back to a cold read, so this loses no data. The zone header sits in the same file as the entries, so a mixed-zone file cannot occur. The non-atomic write predates this PRD. | File: src/rust/src/scanner.rs:155 — single-voice
- [BLAKE] ⚪ `_datetime_text` writes saved offsets with `astimezone()`, which uses the host zone and not the configured zone. The instant is preserved and the date-only check uses the configured zone, so this complies. A note saved under a different host zone gets a different offset text. | File: src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:65 — PRD explicit-offset rule conflicts with pinned date-only round trips; deferred for owner decision and follow-up PRD

## Alice

Two low findings (R6 part, R7). Cycle-1 R1 and R3 verified resolved, no regression; R2 and R4 settled and not made worse. Ran `pytest tests/lib/zettel/parity tests/lib/zettel/infrastructure/formatting -rs`: 71 passed, 0 skipped. Did not run `cargo test`.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

One medium (R1) and three low (R8, plus two auto-dismissed by the ledger). Narrow runs: parity, naive-timezone, bim CLI and settings tests: 103 passed, 0 skipped; `node --test date-widget.test.mjs`: 2 passed. Did not run `cargo test`. The vite version diff against master comes from master moving ahead, not from this branch.

B1: pass
B2: pass
B3: pass
B4: pass
B5: pass
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

One high (R2) and four medium (R3-R6). FIX bucket lists the same five; VERIFY and KNOWN are empty.

R1: fail
R2: fail
R3: pass
R4: fail
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

No issues found. Backend copilot, model gemini-3.8-flash. Ran `cargo test`, the parity tests, the formatter tests, the date-widget Node test and the frontend build.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

Verdict: 8 findings
Tests: 9624 passed, 0 failed, 17 skipped (reused from last-verification.json at a199c9f)
