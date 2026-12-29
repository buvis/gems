# Decision Audit Log: 00274-bim-scanner-cache-refresh-counts-unparseable-v1

PRD: `00274-bim-scanner-cache-refresh-counts-unparseable-v1.md`
Started: 2026-12-27T13:11:28Z
Completed: 2026-12-27T13:11:28Z
Autonomous: 6  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-27T13:11:28Z

**Decision**: The docs say "the first run after a cache rebuild" lists an unparseable note. The run that rebuilds the cache lists it (`load_cached_cold`, or `load_all` with no filter). The first filtered query after a rebuild is warm and can leave it out. The text copies the PRD wording, which is loose. "``bim`` reads with no filter" also reads as subject and verb. Suggested: "..., while a ``bim`` read with no filter, and the run that rebuilds the cache, list it."

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-27T13:11:28Z

**Decision**: The new refresh tests are flaky under plain `cargo test`, which CI runs at .github/workflows/test.yml:106. 2 of my 7 full runs failed, on two different tests: `refresh_counts_a_cached_note_that_becomes_unparseable_as_an_error_only` got "2 new, 1 errors" instead of "1 errors", and `refresh_leaves_the_cache_file_alone_when_only_a_note_fails` found the cache rewritten. Likely cause: the `naive_timezone_tests` in src/rust/src/types.rs change the process-global zone in parallel, so `load_cache` drops the cache between two refreshes. `refresh_saves_parsed_titles_for_readers_in_the_naive_zone` (src/rust/src/scanner_cache_zone_tests.rs:227) is exposed the same way. The PRD's `refresh` filter excludes the zone tests, so it does not show this. Fix: make `TEST_LOCK` (src/rust/src/types.rs:219) a crate-visible test lock and hold it for the whole body of each test that refreshes and then reuses the cache

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-27T13:11:28Z

**Decision**: R9: verification record omits the type check

**Choice**: routed to verification

**Rationale**: queued check: uv run --no-sync mypy src/lib/ src/tools/

### [autonomous] 2026-12-27T13:11:28Z

**Decision**: R10: verification record omits the documentation build

**Choice**: routed to verification

**Rationale**: queued check: uv run --no-sync sphinx-build -b html docs/source docs/build/html

### [autonomous] 2026-12-27T13:11:28Z

**Decision**: R3: type check at HEAD not confirmed

**Choice**: routed to verification

**Rationale**: queued check, exit 0: uv run --no-sync mypy src/lib/ src/tools/

### [autonomous] 2026-12-27T13:11:28Z

**Decision**: R4: documentation build with the revised wording not confirmed

**Choice**: routed to verification

**Rationale**: queued check, exit 0: uv run --no-sync sphinx-build -b html docs/source docs/build/html
