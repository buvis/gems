---
prd: docs/dev/project-management/prds/wip/00274-bim-scanner-cache-refresh-counts-unparseable-v1.md
review: 1
date: 2026-12-27
head_sha: 3c2dd23b0fa44efbc35682b45f6331ea03ff63a9
codex_thread_id: 01a2b78b-85c9-7903-9f1b-9ebf0ad2f347
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 6fe01d77
  carl: ae6ebc94
---

# Review: 00274-bim-scanner-cache-refresh-counts-unparseable-v1

Diff range: `46fb1c4413925963c64f3050dbf0a1c047f86b97..3c2dd23b0fa44efbc35682b45f6331ea03ff63a9`

codex_rung_guard: not fired

Carl: unavailable. The runner exited 1 twice (first run and the one retry): copilot reports that the model gemini-3.8-flash is not available.

Bob ran on an inlined prompt: the context, the diff without the project-management files, and src/rust/src/scanner.rs at HEAD.

## Review Summary

Reviewed: 1 completed task (full review, cycle 1)
PRDs checked: 00274-bim-scanner-cache-refresh-counts-unparseable-v1

Checked in this session: five full `cargo test` runs at HEAD. Four passed (137 tests). One failed in `refresh_leaves_the_cache_file_alone_when_only_a_note_fails` ("the cache file must not be rewritten"). This confirms R2. The cause is a test race, not the production code: `naive_timezone_tests` set the process-global zone while a refresh test runs.

Fail-first replay: skipped by the tool (it covers Python tests only, and it collected 1 skipped test). No tautological test shapes. The consolidation script gave two rows for the length of `refresh_cache`; they are merged by hand into R7.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟡 | The docs say "the first run after a cache rebuild" lists an unparseable note. The run that rebuilds the cache lists it (`load_cached_cold`, or `load_all` with no filter). The first filtered query after a rebuild is warm and can leave it out. The text copies the PRD wording, which is loose. "``bim`` reads with no filter" also reads as subject and verb. Suggested: "..., while a ``bim`` read with no filter, and the run that rebuilds the cache, list it." | docs/source/tools/bim.rst:144 | 1 | ALICE, BLAKE, BOB |
| R2 | [1/3] | 🟠 | The new refresh tests are flaky under plain `cargo test`, which CI runs at .github/workflows/test.yml:106. 2 of my 7 full runs failed, on two different tests: `refresh_counts_a_cached_note_that_becomes_unparseable_as_an_error_only` got "2 new, 1 errors" instead of "1 errors", and `refresh_leaves_the_cache_file_alone_when_only_a_note_fails` found the cache rewritten. Likely cause: the `naive_timezone_tests` in src/rust/src/types.rs change the process-global zone in parallel, so `load_cache` drops the cache between two refreshes. `refresh_saves_parsed_titles_for_readers_in_the_naive_zone` (src/rust/src/scanner_cache_zone_tests.rs:227) is exposed the same way. The PRD's `refresh` filter excludes the zone tests, so it does not show this. Fix: make `TEST_LOCK` (src/rust/src/types.rs:219) a crate-visible test lock and hold it for the whole body of each test that refreshes and then reuses the cache | src/rust/src/scanner_tests.rs:147 | 1 | ALICE |
| R3 | [1/3] | 🟡 | The version-6 rejection test duplicates the header table and manually serializes another cache body. Use `save_cache`, change the first byte to 6, and exercise `load_cached` to assert that the cold scan reports a malformed note and writes version 7. | src/rust/src/scanner_cache_zone_tests.rs:203 | 1 | BOB |
| R4 | [1/3] | 🟡 | The extension and invalid-directory tests exercise unchanged behavior and pass against the previous implementation. Keep these separate from the regression tests for this PRD. | src/rust/src/scanner_tests.rs:225 | 1 | BOB |
| R5 | [1/3] | 🟡 | The title persistence test exercises only successful parses and passes against the previous implementation. Include a malformed note and assert the refresh summaries alongside the persisted titles. | src/rust/src/scanner_cache_zone_tests.rs:227 | 1 | BOB |
| R6 | [1/3] | 🟡 | `save_cache` silently discards directory creation, serialization and write failures. This predates the change, and the PRD explicitly preserves the existing save behavior. | src/rust/src/scanner.rs:159 | general | BOB |
| R7 | [2/3] | ⚪ | `refresh_cache` is about 93 lines, over the 50-line limit. This predates the diff, which makes it slightly shorter, so no rework is needed for this PRD | src/rust/src/scanner.rs:286 | 1 | ALICE, BOB |
| R8 | [1/3] | ⚪ | cache_with_old_version_is_discarded is in scanner_cache_zone_tests.rs, not in scanner_tests.rs as the PRD's test module section says. It runs and passes there, and load_cache is private to scanner, so there is no behaviour impact | src/rust/src/scanner_cache_zone_tests.rs:204 | general | BLAKE |
| R9 | [1/3] | ⚪ | The supplied verification record omits the required type check. Run `uv run mypy src/lib/ src/tools/` and confirm exit 0. | N/A | 1 | BOB |
| R10 | [1/3] | ⚪ | The supplied verification record omits the documentation build. Run `sphinx-build -b html docs/source docs/build/html` and confirm exit 0. | docs/source/tools/bim.rst:143 | 1 | BOB |

## Alice

[ALICE] 🟠 The new refresh tests are flaky under plain `cargo test`, which CI runs at .github/workflows/test.yml:106. 2 of 7 full runs failed, on two different tests. Full text in R2 | File: src/rust/src/scanner_tests.rs:147 | Task: 1
[ALICE] 🟡 The docs say "the first run after a cache rebuild" lists an unparseable note. Full text in R1 | File: docs/source/tools/bim.rst:144 | Task: 1
[ALICE] ⚪ `refresh_cache` is about 93 lines, over the 50-line limit. This predates the diff, which makes it slightly shorter, so no rework is needed for this PRD | File: src/rust/src/scanner.rs:286 | Task: 1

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
R12: fail
R13: pass

## Blake

[BLAKE] ⚪ The new docs sentence "the first run after a cache rebuild list it" is wrong for one rebuild path (the PRD dictates this wording). If the first command after the upgrade is an unfiltered query, it lists the note through load_all, then the background refresh_cache writes the v7 cache without it, so the first filtered run after that rebuild is warm and omits it. Only a filtered run that does the cold rebuild itself lists it. Traced in code, not probed | File: docs/source/tools/bim.rst:145 | Task: general
[BLAKE] ⚪ cache_with_old_version_is_discarded is in scanner_cache_zone_tests.rs, not in scanner_tests.rs as the PRD's test module section says. It runs and passes there, and load_cache is private to scanner, so there is no behaviour impact | File: src/rust/src/scanner_cache_zone_tests.rs:204 | Task: general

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

FIX:
- [BOB] 🟡 The first filtered query after a successful rebuild is already warm and can omit malformed notes. Change the wording to say that the query which rebuilds the cache lists skipped local notes. | File: docs/source/tools/bim.rst:143 | Task: 1
- [BOB] 🟡 The version-6 rejection test duplicates the header table and manually serializes another cache body. Use `save_cache`, change the first byte to 6, and exercise `load_cached` to assert that the cold scan reports a malformed note and writes version 7. | File: src/rust/src/scanner_cache_zone_tests.rs:203 | Task: 1
- [BOB] 🟡 The extension and invalid-directory tests exercise unchanged behavior and pass against the previous implementation. Keep these separate from the regression tests for this PRD. | File: src/rust/src/scanner_tests.rs:225 | Task: 1
- [BOB] 🟡 The title persistence test exercises only successful parses and passes against the previous implementation. Include a malformed note and assert the refresh summaries alongside the persisted titles. | File: src/rust/src/scanner_cache_zone_tests.rs:227 | Task: 1

VERIFY:
- [BOB] ⚪ The supplied verification record omits the required type check. Run `uv run mypy src/lib/ src/tools/` and confirm exit 0. | File: N/A | Task: 1
- [BOB] ⚪ The supplied verification record omits the documentation build. Run `sphinx-build -b html docs/source docs/build/html` and confirm exit 0. | File: docs/source/tools/bim.rst:143 | Task: 1

KNOWN:
- [BOB] 🟡 `save_cache` silently discards directory creation, serialization and write failures. This predates the change, and the PRD explicitly preserves the existing save behavior. | File: src/rust/src/scanner.rs:159 | Task: general
- [BOB] ⚪ `refresh_cache` exceeds the 50-line limit. The function already exceeded it before this change, and the PRD specifies no new implementation symbols. | File: src/rust/src/scanner.rs:286 | Task: 1

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: fail
R11: pass
R12: fail
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 10 findings
Tests: 12085 passed, 0 failed, 17 skipped (reused from last-verification.json at 4ee7a16)
