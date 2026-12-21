---
catchup: skip
design: skip
rework_cap: 2
eligibility: test -f docs/dev/project-management/prds/done/00265-bim-malformed-front-matter-note-rewritten-v1.md
default_model: opus
model_tier_rationale: invented predicate - the counting of new, modified and failed notes in refresh_cache has no source expression, and the cache format version changes
---

# Rust scanner cache: an unparseable note is not "new" on every refresh; cache version bump

Source: `docs/dev/project-management/reviews/00265-bim-malformed-front-matter-note-rewritten-v1-review-1.md` (rows R13, R18, R19) and the 00265 design record on warm filtered runs
Scope: worktree feature/bim-source-links

## Problem

A note the parser rejects is never written to the metadata cache (`load_cached_cold` and `refresh_cache` in `src/rust/src/scanner.rs` drop the `Err` before `cache.insert`). Three effects follow.

1. `refresh_cache` counts such a note as `new` on every run, because it is absent from the old cache, and its early return (`n_new == 0 && n_deleted == 0 && n_modified == 0`) never fires. The summary says `1 new, 1 errors` each time and the cache is rewritten each time.
2. The warm path of `load_cached` trusts the cache and parses only cached paths, so a filtered query leaves the unparseable note out with no warning. The cold path and `load_all` do list it. This is by design (warm runs make no stat calls); the docs sentence at `docs/source/tools/bim.rst` near line 110 says bulk reads always list skipped notes, which is not true for warm filtered queries.
3. `CACHE_VERSION` is 6 (`src/rust/src/scanner.rs:115`). A cache written by the build before PRD 00265 holds a note that now fails to parse, as a cached entry with empty metadata. The warm path serves it until its mtime changes.

## Solution

Count a failed note once, as an error, never as new or modified, and skip the cache rewrite when nothing was cached or removed. Bump `CACHE_VERSION` to 7 so the first run after the upgrade rebuilds the cache and lists every unparseable note. Qualify the docs sentence. The warm-run omission stays, documented.

## Requirements

### Must have

- `refresh_cache` on a directory whose only change is an unparseable note, run twice, returns the same summary both times, `1 errors`, and does not rewrite the cache file the second time (file modification time unchanged).
- `refresh_cache` counts `new` and `modified` only for notes that parsed and were cached; a note that fails to parse is counted in `errors` only. A directory with no change and no unparseable note still returns the empty string.
- `CACHE_VERSION` is 7. A cache file written with version 6 is discarded as empty and the next `load_cached` takes the cold path.
- The docs sentence says that a warm filtered query reads the metadata cache and can leave out a note that fails to parse, while `bim` reads with no filter and the first run after a cache rebuild list it.

### Nice to have

- None.

## Implementation

### Module: refresh counting

- **Location**: `src/rust/src/scanner.rs`
- **Responsibility**: count outcomes after parsing and skip no-op cache writes.
- **Exports**: `refresh_cache`, `CACHE_VERSION`

New symbols: none.

Premise: `refresh_cache` computes `n_new` and `n_modified` before parsing and returns early on three zero counts; `CACHE_VERSION` is `const CACHE_VERSION: u8 = 6;`. Re-check with `rg -n "CACHE_VERSION: u8|let n_modified|n_errors" src/rust/src/scanner.rs`. If a fact no longer holds, stop and report.

Edits in `refresh_cache`:

- Keep `n_deleted`, `old_keys`, `new_keys`, `stale_or_new`. Delete the early return and the pre-parse `n_new` and `n_modified` counts.
- After the parse loop, count from the outcomes: for each `Ok((key, entry))`, `if old_cache.contains_key(&key) { n_modified += 1 } else { n_new += 1 }` before inserting (the old cache is moved into `cache` first, so take the membership test from a clone of `old_keys` as owned strings, or count while the old cache is still borrowed, whichever compiles). Each `Err` adds one to `n_errors`.
- If `n_new + n_modified + n_deleted == 0` skip `save_cache` and return `"{n_errors} errors"` when `n_errors > 0`, else `String::new()`.
- Otherwise save the cache and build the summary as today.
- Replace `const CACHE_VERSION: u8 = 6;` by `const CACHE_VERSION: u8 = 7;`. The test helpers at `scanner.rs` that build bytes with `CACHE_VERSION` follow the constant; no test hard-codes 6 (premise: `rg -n "== 6|, 6\b|version.*6" src/rust/src/scanner.rs src/rust/src/scanner_tests.rs` finds nothing about the cache version).

### Module: scanner tests

- **Location**: `src/rust/src/scanner_tests.rs`
- **Responsibility**: pin the counting, the no-op write and the version.
- **Exports**: none

New symbols: `refresh_counts_an_unparseable_note_once`, `refresh_leaves_the_cache_file_alone_when_only_a_note_fails`, `cache_with_old_version_is_discarded`

Write the three tests beside the existing refresh and cache tests in that file, using the same tempdir helpers they use. `refresh_counts_an_unparseable_note_once`: one good note and one note with prose between two `---` lines, first call returns `1 new, 1 errors`, second returns `1 errors`. `refresh_leaves_the_cache_file_alone_when_only_a_note_fails`: after the first call, record the cache file's modified time, sleep until the clock can tell (use the file mtime comparison the existing tests use), second call leaves it equal. `cache_with_old_version_is_discarded`: write a cache file whose first byte is 6, call `load_cache`, expect empty.

### Module: docs and changelog

- **Location**: `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: say what a warm filtered query does and record the fix.
- **Exports**: none

Premise: `rg -n "skipped" docs/source/tools/bim.rst` finds the bulk-read sentence near line 110. Replace it with one that adds the warm-query caveat above, keeping the wrapping style of its neighbours. Add under `### Fixed`: ``- **bim**: the metadata cache refresh counts a note that fails to parse once, as an error, and no longer rewrites the cache each run; the cache is rebuilt once after the upgrade``

### Dependencies

- refresh counting: no dependencies (foundation)
- scanner tests: depends on [refresh counting]
- docs and changelog: no dependencies

## Tasks

### Phase 0: Tests first

- [ ] Write the three Rust tests - `refresh_counts_an_unparseable_note_once` and `refresh_leaves_the_cache_file_alone_when_only_a_note_fails` fail on today's code, `cache_with_old_version_is_discarded` fails until the bump (it writes version 6 literally).

### Phase 1: Core

- [ ] Apply the "refresh counting" edits (depends on: Phase 0) - `cargo test --locked --manifest-path src/rust/Cargo.toml refresh` and `... cache_with_old_version` pass, run with cargo's home and target directories set to scratch paths (unverified library claim) and `~/.cargo/bin` on PATH.
- [ ] Rebuild `_core` with the workflow in project memory and run the Python scanner tests - `uv run pytest -k "scanner or cache" tests/lib/zettel` passes.
- [ ] Apply the docs and changelog edits - `sphinx-build -b html docs/source docs/build/html` exits 0 and `rg -c "metadata cache refresh counts" CHANGELOG.md` prints 1.

## Success Criteria

- The three Rust tests and the Python scanner tests named above pass.
- `uv run mypy src/lib/ src/tools/` exits 0.
- `uv run pytest -m "lib or bim"` passes (the full gate, run once at the end).
