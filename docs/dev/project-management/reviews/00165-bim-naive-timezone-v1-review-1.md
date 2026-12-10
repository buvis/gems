---
prd: docs/dev/project-management/prds/wip/00165-bim-naive-timezone-v1.md
review: 1
date: 2026-11-29
head_sha: b74e42193793fc4c4bcb33290bfc1a4352b7bc06
codex_thread_id: 01a22772-15b6-7710-8592-b2ce3149315a
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 267a52bb
  carl: a3f3b7bc
---

# Review: 00165-bim-naive-timezone-v1

Diff range: `a4724231802468b7ca3484c5ee0ee55b2f46591d..b74e42193793fc4c4bcb33290bfc1a4352b7bc06`

codex_rung_guard: not fired

## Review Summary

Reviewed: 11 completed tasks
PRDs checked: 00165-bim-naive-timezone-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha`. Pack: ok. Fail-first replay: 28 touched tests ran, 28 failed against base, 0 passed; 10 test files could not be collected at base. Mechanical tautology check: 5 `[MECH]` lines, all in `tests/tools/bim/doc/test_zettel_writer.py` (lines 252, 530, 660, 665, 670); the script merged them into row R4 and `mech-check` is added to its finders. Alice and Bob note these tests predate this PRD.

Verification-check queue: `00165-bim-naive-timezone-v1-checks-1.json` holds the four commands from Bob's VERIFY bucket (parity tests with `-rs`, cargo test, the date-widget Node test, the frontend build).

### Agent Status
- Alice: ✅ Available (legacy consensus engine)
- Blake: ✅ Available
- Bob: ✅ Available (codex, inlined prompt)
- Carl: ✅ Available (backend copilot, model gemini-3.8-flash)
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented

Consolidation note: the script merged the three parity-xfail findings (Alice at line 78, Blake at 73, Bob at 193) into R1, and the five tautology hits into R4.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/4] | 🟠 | Cross-runtime parity gap hidden behind a strict xfail. Front-matter `date: "2026-1-5"` stays a string in Python (strict `[0-9]{2}` regex), so a note without an id fails with "Invalid date format". Rust reads it as 2026-01-04T23:00Z (id 20260104230000) because chrono's `%m`/`%d` accept unpadded fields. Task 7 required both runtimes to leave this value a string, and the design's review log asked for "strict forms". The case is marked `xfail(strict=True)` instead of fixed, and the Rust-vs-Python mismatch ships in the front-matter path this PRD introduced. Fix: in the front-matter branch of `yaml_value_from` (tz = Some), accept the naive forms only when they have the fixed shape (19 chars `dddd-dd-dd dd:dd:ss`, or 10 chars `dddd-dd-dd` plus an optional single `T`). Then remove the xfail so the case asserts parity. | tests/lib/zettel/parity/test_rust_python_parity.py:78 | 7 | ALICE, BLAKE, BOB |
| R2 | [2/4] | 🟠 | Saved midnight values lose the explicit offset the spec requires. `convert_datetimes` writes any value whose configured-zone time is exactly 00:00:00 as a bare date (`2026-12-01`), including values that were aware with an explicit offset. The spec says a saved date has "an explicit offset that reloads to the same instant". A bare date reloads as midnight in whatever zone is configured at that time. After a later zone change, an originally aware value silently moves to a different instant. This is a deliberate deviation (commit d61610f4, docs/source/tools/bim.rst:52-54), but it is not in the PRD. | src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:51 | 6 | BLAKE, BOB |
| R3 | [2/4] | 🟡 | The formatter only converts top-level datetime values. A naive datetime nested in a list or mapping that reaches the formatter in memory goes straight to `yaml.dump` and is written without an offset. The parser localizes nested values on read, so this only affects in-memory naive values. The spec wording is "naive datetimes that reach ... the Markdown formatter". | src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:48 | 6 | BLAKE, BOB |
| R4 | [2/4] | 🟡 | [MECH] `test_body_truncation_when_ocr_text_max_chars_set` hedges with `or` | tests/tools/bim/doc/test_zettel_writer.py:252 | general | BOB, CARL, mech-check |
| R5 | [1/4] | 🟡 | `yaml_value_from` is about 65 lines (src/rust/src/types.rs:100 to 164), over the 50-line limit. The refactor moved the old `From` body into one function and added the `tz` and `truncated` handling. Behaviour-preserving simplification: move the `serde_yml::Value::String` arm (the rfc3339/%z/naive/date/truncated chain) into a helper such as `fn string_to_yaml_value(s: String, tz: Option<Tz>) -> YamlValue`. `yaml_value_from` then only dispatches on the variant. | src/rust/src/types.rs:100 | 5 | ALICE |
| R6 | [1/4] | 🟡 | The fallback parser rebuilds every YAML list and mapping without tracking aliases. Shared values lose their identity and a recursive alias raises `RecursionError`. | src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py:74 | 6 | BOB |
| R7 | [1/4] | 🟡 | An unlocked first read can overwrite a concurrent setter’s Python zone with the old default after Rust has switched. Display also reads the zone twice for naive input and can interpret and display the value in different zones. | src/lib/buvis/pybase/zettel/naive_timezone.py:70 | 4 | BOB |
| R8 | [1/4] | 🟡 | `_load_core_setter` treats every `ImportError` as an absent extension. A broken installed extension silently passes CLI startup, contrary to the task’s missing-module-only contract. | src/lib/buvis/pybase/zettel/naive_timezone.py:28 | 4 | BOB |
| R9 | [1/4] | 🟡 | The CLI calendar-date test calls the use case directly with prebuilt datetimes. It leaves CLI startup, note parsing, table rendering, and CSV or JSON rendering outside the check. | tests/tools/bim/test_query.py:239 | 10 | BOB |
| R10 | [1/4] | 🟡 | An unconditional `_core` import in the CLI test module makes collection fail on a Python-only install, including for help and settings-validation cases that can run without Rust. | tests/tools/bim/test_cli.py:12 | 9 | BOB |
| R11 | [1/4] | 🟡 | `_project` duplicates datetime conversion for field and expression columns. Resolve the value once, convert it in one place, and retain field-only formatting. | src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py:235 | 10 | BOB |
| R12 | [1/4] | 🟡 | date-widget.test.mjs is not wired into frontend package.json test script or CI workflow | src/tools/bim/commands/serve/frontend/src/lib/components/widgets/date-widget.test.mjs:1 | 10 | CARL |
| R13 | [1/4] | 🟡 | _serialize_dict duplicates _serialize_row identically; replace with alias or single helper | src/tools/bim/commands/serve/_routes.py:92 | 10 | CARL |
| R14 | [1/4] | ⚪ | `pytest.importorskip` on the real core would turn the cache-zone tests into silent skips if `_core` is not built. The PRD exit criterion is that the runtime parity and cache tests run without skips. Prefer a hard import (or an explicit `HAS_RUST` assert) so a missing extension fails the gate. The same pattern is in `test_real_core_accepts_valid_zone_and_python_rejects_unknown` at tests/lib/zettel/test_naive_timezone.py:140 (line approximate). | tests/lib/zettel/parity/test_cache_zone.py:15 | 8 | ALICE |
| R15 | [1/4] | ⚪ | The refresh child discards stderr and does not check that `set_naive_timezone` succeeded. If the core rejects the zone or is stale in the child, the child exits and the refresh silently produces no output. The parent reads that as "no changes". The failure is not surfaced. | src/tools/bim/shared/query_presentation.py:209 | 9 | BLAKE |
| R16 | [1/4] | ⚪ | Cache writes use a bare `fs::write` (truncate, then write). The parent query path and the refresh child can write the same cache file concurrently. A torn read falls back to a cold rebuild, so there is no wrong data, but the write is not atomic. This predates the PRD. | src/rust/src/scanner.rs:166 | 8 | BLAKE |
| R17 | [1/4] | ⚪ | I could not run `cargo test naive_timezone`. Offline cargo with a fresh `CARGO_HOME` cannot resolve crates. The Rust unit tests I saw in the diff (types.rs, parser/mod.rs, scanner.rs) look correct, but I did not execute them. | src/rust/src/types.rs:197 | 1 | BLAKE |
| R18 | [1/4] | ⚪ | The supplied gate reports 9,617 Python passes and 18 skips. The PRD also requires zero skips for runtime parity and cache coverage, a Rust test run, the widget test, and a frontend build. | N/A | general | BOB |
| R19 | [1/4] | ⚪ | The existing `extract_reference` function is 52 lines. This PRD leaves its back-matter logic outside scope. | src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py:94 | 6 | BOB |

## Alice

One high (R1), one medium (R5), one low (R14). Checked and found compliant: Rust zone state and overlap/gap handling, Python localizer, scanner zone capture, cache v6 header, CLI startup errors, serve and query display, docs and CHANGELOG. She did not flag the midnight-to-date formatter behavior because the assumptions log and docs record it as deliberate.

R1: pass
R2: pass
R3: fail
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: fail
R13: pass

## Blake

One medium (R2, as medium) and five low (R3, R1 part, R15-R17). He ran `bim` with `Mars/Base` (exits nonzero with `unknown timezone: Mars/Base`) and the parity, naive-timezone, CLI and settings test files: 102 passed, 1 xfailed, 0 skipped.

B1: fail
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

One high (R2) and findings R1 part, R3, R4, R6-R11, R18, R19. VERIFY bucket: release gate coverage (queued in the checks file). KNOWN: the 52-line `extract_reference` and the five `[MECH]` hits, which predate the timezone change.

R1: fail
R2: fail
R3: fail
R4: fail
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: fail
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Two medium findings (R12, R13) plus the five tautology hits (part of R4). Backend copilot, model gemini-3.8-flash. He ran the date-widget Node test, cargo test and the frontend build; the tree stayed clean.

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

Verdict: 19 findings
Tests: 9617 passed, 0 failed, 18 skipped (reused from last-verification.json at 93a685a)
