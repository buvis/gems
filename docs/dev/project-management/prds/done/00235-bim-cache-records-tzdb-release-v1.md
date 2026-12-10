---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: exact Rust field, comparison and test bodies given; additive tests that fail on the old code
---

# bim: rebuild the metadata cache when the timezone data changes

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (design doc `docs/dev/project-management/designs/00165-bim-naive-timezone-v1-design.md`, "## Review log", dispatch 1 non-blocker "The cache header has no tzdb version"). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Overview

### Problem Statement

The Rust metadata cache stores each note's parsed metadata, including default ids derived from offset-free dates read in the configured zone. The cache file records the format byte (6) and the zone name, and is reused when both match:

src/rust/src/scanner.rs:141-153

The offsets come from the IANA data bundled in `chrono-tz` (release `2025b` in the locked 0.10.4). When a new bim release ships newer IANA data with a changed rule for a zone, the zone name still matches, so the old cache is reused. Cached ids and dates then keep the old offsets until each note's mtime changes, while a cold parse gives the new ones. The warm filtered read matches `metadata_eq` against cached metadata, so a filter on `id` can miss a note.

Decision: the cache file records the IANA release, and a cache built with another release loads as empty (a cold rebuild, as for a zone change). The format byte stays 6: format 6 was introduced by PRD 00165 on this unreleased branch (`origin/master` has 5), so no released cache uses it, and a branch-built 6 file without the field fails to decode and is rebuilt.

### Target Users

A BIM user who upgrades buvis-gems to a build with newer `chrono-tz` data.

### Success Metrics

- `cargo test --manifest-path src/rust/Cargo.toml cache_zone_tests` passes, including `cache_saved_with_another_tzdb_release_is_empty` and `cache_file_without_a_tzdb_release_is_empty`. Run it with CARGO_HOME and CARGO_TARGET_DIR under a scratch directory, as the project memory describes for this sandbox.
- `uv run pytest tests/lib/zettel/parity/test_cache_zone.py` passes after the extension is rebuilt.

## Functional Decomposition

### Capability: Metadata cache validity

#### Feature: Record and check the IANA release
- **Description**: The cache body records the chrono-tz constant IANA_TZDB_VERSION next to the zone name, and `load_cache` accepts the body only when both match the running build. chrono-tz 0.10.4 re-exports that constant with no feature flag (crate file src/lib.rs line 165, value 2025b), checked in the local cargo registry.
- **Inputs**: The cache file bytes, the active zone.
- **Outputs**: The cached entries, or an empty cache.
- **Behavior**: `CacheFile` becomes `{ zone: String, tzdb: String, entries: Cache }` and `CacheFileRef<'a>` becomes `{ zone: &'a str, tzdb: &'a str, entries: &'a Cache }`, fields in that order. `save_cache` writes `tzdb: chrono_tz::IANA_TZDB_VERSION`. `load_cache` matches `Ok(file) if file.zone == zone.name() && file.tzdb == chrono_tz::IANA_TZDB_VERSION => file.entries`; every other case returns `Cache::new()`. `CACHE_VERSION` stays `6`.

#### Feature: Changelog
- **Description**: The changelog states the fix.
- **Inputs**: none.
- **Outputs**: `CHANGELOG.md` `[Unreleased]` `### Fixed` line: `- **bim**: rebuild the note metadata cache when a release ships new timezone data, so cached ids of offset-free dates follow the new rules`.
- **Behavior**: One line.

## Structural Decomposition

### Repository Structure

```
src/rust/src/scanner.rs   # Maps to: Record and check the IANA release (code and cache_zone_tests)
CHANGELOG.md              # Maps to: Changelog
```

### Module: scanner cache
- **Maps to capability**: Metadata cache validity
- **Location**: `src/rust/src/scanner.rs`
- **Responsibility**: Save and load the metadata cache.
- **Exports**:
  - `load_cache()`, `save_cache()` - private, unchanged signatures.

New symbols: `cache_saved_with_another_tzdb_release_is_empty`, `cache_file_without_a_tzdb_release_is_empty`, `tzdb`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **scanner cache tests**: new failing Rust tests in `cache_zone_tests`.

### Core Layer (Phase 1)
- **scanner cache**: Depends on [scanner cache tests]

### Integration Layer (Phase 2)
- **CHANGELOG.md**: Depends on [scanner cache]

## Implementation Phases

### Phase 0: Foundation
**Goal**: Tests state the rule.

**Tasks**:
- [ ] In `mod cache_zone_tests` of `src/rust/src/scanner.rs`, add `cache_saved_with_another_tzdb_release_is_empty`: build `let cache = two_entry_cache();`, encode `CacheFileRef { zone: "Europe/Prague", tzdb: "1970a", entries: &cache }` with `rmp_serde::to_vec`, write `[CACHE_VERSION]` followed by it to `temp_cache_path()`, and load it in Prague; then `save_cache(&path, &cache, chrono_tz::Europe::Prague)` and load again; read the saved bytes; remove the file. Assert the first load is empty, `assert_two_entries` on the second, and that the saved bytes contain `chrono_tz::IANA_TZDB_VERSION.as_bytes()`. Add `cache_file_without_a_tzdb_release_is_empty`: write `[CACHE_VERSION]` followed by `rmp_serde::to_vec(&("Europe/Prague", &cache))` (the two-field layout this branch wrote before), load in Prague, assert empty. (no deps) - Acceptance: the first test does not compile before Phase 1 (no `tzdb` field), which counts as failing.

**Exit Criteria**: Two new tests exist.

### Phase 1: Core
**Goal**: The cache checks the IANA release.

**Tasks**:
- [ ] In `src/rust/src/scanner.rs`, apply the struct, `save_cache` and `load_cache` changes from the feature "Record and check the IANA release", and change the `CacheFile` doc comment to `/// Cache file body: the naive zone and IANA release the entries were parsed with, then the entries.` (depends on: Phase 0) - Acceptance: `cargo test --manifest-path src/rust/Cargo.toml cache_zone_tests` passes (scratch CARGO_HOME and CARGO_TARGET_DIR), and `rg -n "const CACHE_VERSION: u8 = 6;" src/rust/src/scanner.rs` prints one line.
- [ ] Rebuild and ad hoc sign the extension (project memory "Rust _core rebuild workflow"), then run the Python cache tests. (depends on: Phase 1 task 1) - Acceptance: `uv run pytest tests/lib/zettel/parity/test_cache_zone.py` passes with 0 skipped.

**Exit Criteria**: A cache from another IANA release is rebuilt cold.

### Phase 2: Integration
**Goal**: Record the fix.

**Tasks**:
- [ ] Add the CHANGELOG line from the "Changelog" feature under `[Unreleased]` `### Fixed`. (depends on: Phase 1) - Acceptance: `rg -n "ships new timezone data" CHANGELOG.md` prints one line.

**Exit Criteria**: `cargo test --manifest-path src/rust/Cargo.toml` and `uv run pytest tests/lib/zettel` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: cache saved and loaded by the same build → Expected: entries reused.
- **Edge case**: valid format-6 body with the same zone but another release (`1970a`) → Expected: empty cache, cold rebuild.
- **Error case**: format-6 file in the branch's earlier two-field layout → Expected: decode fails, empty cache.

## Risks

- **One cold rebuild per `chrono-tz` data bump**: the same cost as a zone change, and only on releases that change the bundled data.
- **`cargo test` does not run in CI** (`.github/workflows/test.yml` runs only pytest). The Python cache tests run in CI against the built extension and keep the zone and version checks covered there; the IANA check is covered by the Rust tests only, until PRD draft `00222-rust-unit-tests-in-ci-v1` lands.
- **Cache rule shared by all 00165 follow-ups**: none bumps `CACHE_VERSION`, because format 6 has not shipped. This PRD changes the file body, so every cache a dev build of this branch wrote before it is rebuilt once. Run it after the follow-ups that change parsed values (`00229-zettel-date-text-parity-v1`, `00232-zettel-date-only-origin-v1`, `00228-rust-filename-unicode-digits-v1`, `00227-rust-front-matter-trailing-empty-key-v1`), so that flush also covers their changes.
