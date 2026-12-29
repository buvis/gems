---
design: skip
eligibility: test -f src/rust/src/scanner_cache_zone_tests.rs
default_model: opus
model_tier_rationale: a stale result can delete a wrong note, and one change crosses the Rust scanner, the binding and two Python layers
---

# bim query reads the notes, not a metadata cache

Priority: high. Run it by name, before the next release.

Source: QA run agoge 2026-12-27, findings 1, 4 and 30.

## Problem

A filtered `bim query` answers from one metadata cache file for all folders and all extensions. The cache does not record which folder it was built from. The warm path filters the cached entries and reads no folder at all. So a filtered query on folder B can return notes of folder A, and `bim archive -q` or `bim delete -q` can then move or delete notes of a folder that the query did not name. The same design gives two smaller errors: a new note is missing until a background refresh ran, and a query that finds nothing does not start the refresh, so the note stays missing. `bim serve` never starts the refresh. Release 0.21.0 has these errors.

## Solution

Remove the metadata cache. Each filtered query walks the named folder and reads the notes, as an unfiltered query does today. On a vault of about 2,500 notes the plain filtered scan takes 18 ms, and the cached query with its refresh takes 20 ms. On 10,000 synthetic notes the plain scan takes 188 ms, and the refresh and the warm read take 124 ms. The cache saves no time that a user can see, and its removal ends the whole class of stale results.

Rejected: keep the cache and record the folder and the extensions in its header. That fixes the wrong folder only. New notes stay missing until a refresh, and `bim serve` still needs a refresh of its own.

## Requirements

### Must have
- A filtered query returns only notes below the folder that the query names, also directly after a query on a different folder.
- `bim delete -q` and `bim archive -q` never touch a note outside the folder of the query.
- A note that was added after a query is in the next result, also when the first result was empty, and also in `bim serve`.
- A filtered query lists each note that does not parse, as an unfiltered query does.
- bim writes and reads no `zettel_cache.bin`. An old file stays on disk and has no effect.
- A folder that is a symbolic link inside the vault gives the same notes in a filtered and in an unfiltered query.

### Nice to have
- None.

## Implementation

### Module: Rust scanner
- **Location**: `src/rust/src/scanner.rs`, `src/rust/src/scanner_tests.rs`, `src/rust/src/scanner_cache_zone_tests.rs`, `src/rust/src/pybridge.rs`, `src/rust/src/lib.rs`, `src/rust/src/types.rs`, `src/rust/Cargo.toml`, `src/rust/Cargo.lock`, `src/lib/buvis/pybase/zettel/_core.pyi`
- **Responsibility**: Read notes from the named folder only. Delete `load_cached`, `load_cached_cold`, `load_cache`, `save_cache`, `refresh_cache`, `CacheEntry`, `CacheFile`, `CacheFileRef`, `CACHE_VERSION`, the `cache_path` argument of `load_filtered`, and the file `src/rust/src/scanner_cache_zone_tests.rs`. Remove `rmp-serde` and each `serde` derive or feature that nothing else uses; the build proves it.
- **Exports**: `load_filtered(directory, extensions, metadata_eq)`

### Module: Note repository
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/persistence/markdown_zettel_repository/markdown_zettel_repository.py`
- **Responsibility**: `find_all` calls `load_filtered` without a cache path. Delete `_default_cache_path`.
- **Exports**: no change

### Module: bim query output
- **Location**: `src/tools/bim/dependencies.py`, `src/tools/bim/shared/query_presentation.py`, `src/tools/bim/note_read_cli.py`
- **Responsibility**: Delete `get_cache_path`, `_start_cache_refresh`, `_finish_refresh`, `_results_match` and the parameters of `present_query_result` that only the refresh used. The messages `Up to date` and the refreshed table go away with them.
- **Exports**: `present_query_result`

### Module: Tests and documents
- **Location**: `tests/lib/zettel/parity/test_cache_zone.py`, `tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_reader.py`, `tests/tools/bim/test_cli.py`, `tests/tools/bim/test_query_glue_date_range.py`, `tests/tools/bim/test_query.py`, `tests/tools/bim/test_serve_queries.py`, `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: Delete the cache tests, add the regression tests, and remove the cache text from the page and from the upgrade notes of the unreleased version.
- **Exports**: none
- New symbols: `test_filtered_query_returns_only_notes_of_the_named_folder`, `test_delete_by_query_keeps_notes_of_another_folder`, `test_note_added_after_an_empty_result_is_found`, `test_web_query_sees_a_new_note`, `test_filtered_query_lists_a_note_that_does_not_parse`

### Dependencies
- Rust scanner: no dependencies (foundation)
- Note repository: depends on [Rust scanner]
- bim query output: depends on [Note repository]
- Tests and documents: depends on [bim query output]

## Tasks

### Phase 0: Foundation
- [ ] Add the failing regression tests `test_filtered_query_returns_only_notes_of_the_named_folder`, `test_delete_by_query_keeps_notes_of_another_folder`, `test_note_added_after_an_empty_result_is_found` in `tests/tools/bim/test_query.py`, and `test_web_query_sees_a_new_note` in `tests/tools/bim/test_serve_queries.py`. Give each test its own `XDG_CACHE_HOME` and run a query on folder A first - each test fails on the code before this PRD for the reason that its name states
- [ ] Remove the cache from the Rust scanner, the binding and the type stub, and rebuild `_core` - `cargo test` in `src/rust` passes, and `rg -c 'load_cached|refresh_cache|rmp_serde' src/rust/src` finds nothing

### Phase 1: Core
- [ ] Read without a cache in `find_all`, and remove the refresh from the query output (depends on: Phase 0) - the four regression tests pass, and `rg -c 'zettel_cache|_finish_refresh|get_cache_path' src` finds nothing
- [ ] Delete the cache tests and add `test_filtered_query_lists_a_note_that_does_not_parse` in `tests/tools/bim/test_query.py` (depends on: the task before) - the test passes. Premise: `tests/lib/zettel/parity/test_cache_zone.py` tests only the cache; read it again before you delete it, and move a test of other behavior to `tests/lib/zettel/parity/test_rust_python_parity.py`
- [ ] Update `docs/source/tools/bim.rst` (refresh check, warm filtered query) and `CHANGELOG.md` (Fixed line for the wrong folder, upgrade note on the cache rebuild, Fixed lines on the cache of the unreleased version) - `rg -c 'metadata cache' docs/source/tools/bim.rst` finds nothing

## Success Criteria

- The five named tests pass with the Rust parser and, where the test uses the repository, with the pure-Python parser.
- `rg -c 'zettel_cache' src` finds nothing.
- The full test suite, ruff and mypy pass once at the end.
