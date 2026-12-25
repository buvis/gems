---
prd: docs/dev/project-management/prds/wip/00265-bim-malformed-front-matter-note-rewritten-v1.md
review: 1
date: 2026-12-16
head_sha: 65371ef078ab8c52214e384e61898e2515f9d7c6
codex_thread_id: 01a280d2-2163-7fc1-85a8-4ed8b0e7e086
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 127179d3
  carl: 8b27d1af
---

# Review: 00265-bim-malformed-front-matter-note-rewritten-v1

Diff range: `e04decd591d39b622403d71a493813a53b1e47de..65371ef078ab8c52214e384e61898e2515f9d7c6`

codex_rung_guard: not fired

Carl: unavailable (copilot backend: model `gemini-3.8-flash` is not available, exit 1; unchanged config, not retried). Pack: ok. Consolidation by `consolidate_findings.py`. Fail-first replay and tautology checks ran inside `review-stage` (no `[MECH]` lines absorbed beyond the findings below).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | test_accepts_empty_front_matter_block_in_both_parsers has no assertion, so it only shows that nothing raises. Assert the outcome instead, for example that both parsers return empty metadata and that the body text is kept. | tests/lib/zettel/parity/test_rust_python_parity.py:596 | 2 | ALICE, BOB |
| R2 | [1/3] | 🟠 | F1. A valid import can still overwrite a malformed note that the same batch skips if the valid note’s ID resolves to the skipped file and `--force` is set. The branch already tracks this collision in PRD 00267. | src/tools/bim/commands/import_note/import_note.py:55 | 3 | BOB |
| R3 | [1/3] | 🟡 | yaml_to_map labels every integer front matter block "float": a probe with the rebuilt _core gave "got float" for `5`, `-3` and `1`, where PyYAML says "int". `Value::Number(n) if n.is_f64()` matches integers in this serde_yml shim, so the `Value::Number(_) => "int"` arm never runs. Only the prefix is pinned, so nothing breaks. It still departs from the design contract's `int` kind and the Python wording. Test `n.is_i64() || n.is_u64()` first, or reorder the arms. | src/rust/src/parser/front_matter.rs:222 | 1 | ALICE |
| R4 | [1/3] | 🟡 | The "empty in Python's sense" rule has no test. The design lists `0`, `0.0`, `false`, `""` and `[]` as Ok-with-empty-map. It also lists the kinds `int`, `float`, `bool`, `tagged`, `str` and `list`. malformed_tests.rs only covers Null (a blank block and a comment-only block) and checks the "expected a mapping, got " prefix for prose and list blocks. The `as_f64() == 0.0` arm, the falsy arms and the kind names are unpinned, which is how the int/float mislabel above got through. Add Rust cases for each falsy value and each kind, plus one parity row such as `---\n0\n---` (Ok on both) and `---\ntrue\n---` (ValueError on both). | src/rust/src/parser/malformed_tests.rs:600 | 1 | ALICE |
| R5 | [1/3] | 🟡 | F2. The Rust tests cover null and non-empty roots, but leave the new exceptions for `""`, `0`, `0.0`, `false`, and `[]` unpinned. Add a table test that checks each produces an empty map and preserves the body. | src/rust/src/parser/front_matter.rs:203 | 1 | BOB |
| R6 | [1/3] | 🟡 | F4. The lone-note CLI test allows either no exception or `SystemExit` for every command. Assert no exception for `sync` and `SystemExit(1)` for the other commands. | tests/tools/bim/test_bim_cli_handlers_literal.py:188 | 5 | BOB |
| R7 | [1/3] | 🟡 | F5. The edit CLI test accepts either the original exception or an `Abort` chained to it for every case. Assert `Abort` with the original cause for `KeyboardInterrupt` and direct propagation for each other exception. | tests/tools/bim/tui/test_unreadable_note_edit.py:615 | 4 | BOB |
| R8 | [1/3] | 🟡 | F6. The delete command test duplicates the real-repository mixed and lone malformed-note cases in the shared batch tests. Keep the delete-specific count assertion in the shared batch test and remove the duplicate setup. | tests/tools/bim/test_delete_note.py:56 | 3 | BOB |
| R9 | [1/3] | 🟡 | F7. The CLI warning test strips all whitespace and scans the full output again after the line-by-line assertion already checks the warning. Count the exact prefixed line in the existing helper and keep its continuation checks. | tests/tools/bim/test_bim_cli_handlers_literal.py:112 | 5 | BOB |
| R10 | [1/3] | ⚪ | `from_single_document` tests `line.starts_with("---")` as a marker, but `METADATA_RE` ends the capture at the first `\n---`. A `---` line can therefore appear only as the block's very first line, so the check is almost dead. The doc comment says "a `...` or `---` line inside the block", which overstates it. Keep the generic check if you prefer, but say so in the comment. | src/rust/src/parser/front_matter.rs:166 | 1 | ALICE |
| R11 | [1/3] | ⚪ | The CHANGELOG entry says malformed notes were "rewritten by ... delete". `bim delete` removed such a note instead of rewriting it (PRD Problem section). Say "rewritten or deleted". | CHANGELOG.md:40 | 7 | ALICE |
| R12 | [1/3] | ⚪ | Two tests are flagged `or`-hedged by the mechanical check, and both hedges are deliberate. `test_lone_skipped_note_reports_bracketed_loader_text_without_traceback` allows `SystemExit` from click. `test_edit_lets_a_load_error_that_is_not_oserror_or_valueerror_escape` allows `Abort` for `KeyboardInterrupt`. I'm raising them only because the mechanical check does. Splitting the `KeyboardInterrupt` case out of the parametrized test would remove the hedge. | tests/tools/bim/tui/test_unreadable_note_edit.py:615 | 4 | ALICE |
| R13 | [1/3] | ⚪ | Rust cache version was not bumped (`CACHE_VERSION` = 6 at src/rust/src/scanner.rs:115). A malformed note cached by the old build (empty metadata, keyed by mtime) is still served by `load_filtered`/`load_cached` until its mtime changes, with no warning. The filtered query path is read-only and `find_by_location` bypasses the cache, so this is not a data-loss path. | src/rust/src/scanner.rs | general | BLAKE |
| R14 | [1/3] | ⚪ | Small additions beyond the spec's "must have" list, all defensible. `GET` in `bim serve` now answers 422 for a note that fails to load (src/tools/bim/commands/serve/_routes.py:184). The `bim` batch handlers pass `literal=True` to `report_result` so YAML text cannot break Rich markup (src/tools/bim/note_read_cli.py, src/tools/bim/note_write_cli.py). There is a new `ParseError` enum in the Rust parser and a docs paragraph in docs/source/tools/bim.rst. | src/tools/bim/commands/serve/_routes.py | general | BLAKE |
| R15 | [1/3] | ⚪ | Rust now rejects any front matter that is not a mapping, for example prose between two `---` lines (src/rust/src/parser/front_matter.rs:206). The pure-Python parser already did this (helpers.py:206), so the two parsers now agree. The side effect is that notes with two bare horizontal rules around prose are now skipped with a warning by the batch commands, where the Rust path used to load them with empty metadata. This is recorded in CHANGELOG.md and covered by parity tests. | src/rust/src/parser/front_matter.rs | general | BLAKE |
| R16 | [1/3] | ⚪ | I could not run the Rust unit tests. `cargo test --offline` fails with a missing `chrono` crate because the scratch cargo home is empty, so I am relying on the supplied test gate and on reading `src/rust/src/parser/malformed_tests.rs` and `src/rust/src/scanner_tests.rs`. | N/A | general | BLAKE |
| R17 | [1/3] | ⚪ | F8. The changelog says `delete` rewrote notes and implies full parser parity. Describe the former rewrite and delete outcomes separately and limit the parity claim to inputs both YAML engines reject. | CHANGELOG.md:40 | 7 | BOB |
| R18 | [1/3] | ⚪ | F9. The command docs imply bulk reads always list skipped notes. Warm filtered queries can omit an unparseable note without a warning, as the design records. Qualify the bulk-read sentence. | docs/source/tools/bim.rst:110 | 7 | BOB |
| R19 | [1/3] | ⚪ | F10. The plan says a stale cache can serve an old malformed note. The warm load reparses every matching cached path, so a stale match can produce a parse warning and a filtered-out note can be omitted. Correct the follow-up text. | docs/dev/project-management/plans/next-feature-bim-source-links.md:40 | 1 | BOB |

## Alice

Findings R1, R3, R4, R10, R11, R12 (see table). Rubric: R1 fail (new-behavior tests for the falsy-scalar rule and kind names are missing), R2-R13 pass. Alice probed the rebuilt `_core`: both parsers fail identically on valid and invalid blocks; guard widening is complete; sizes within limits. Engine: legacy.

## Blake

Findings R13-R16 (all ⚪). Live reproduction with the real repository: `CommandEditNote` on the PRD's `b.md` returns `success=False` with `b.md: Failed to parse metadata: ...`, bytes unchanged. B1-B19 pass.

## Bob

Findings R1, R2, R5-R9, R17-R19. R2 (🟠) is the forced-import collision that PRD 00267 owns (Bob lists it under KNOWN). Rubric: R1 fail, R2 fail, R9 fail, others pass.

FIX: F2-F10 (see table). VERIFY: (none). KNOWN: F1, owned by PRD 00267.

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Unavailable: copilot backend model `gemini-3.8-flash` not available (exit 1). Not retried: unchanged configuration cannot succeed.

Verdict: 19 findings
Tests: 11409 passed, 0 failed, 17 skipped (suite run this cycle)
