# Assumptions ledger: PRD 00274 (bim scanner cache refresh counts unparseable notes)

## 1: Count an unparseable note once in refresh_cache and bump the cache version to 7

Tess:
- A zero count is left out of the summary (2 good, 0 unparseable gives `2 new`).
- "Unparseable" means one line of plain prose between two `---` lines.
- A cached note that becomes unparseable gives `1 errors` on every later call, with no `deleted` count.
- A regular file passed as the directory gives the same `Not a directory: ` error as a missing path.

Ivan:
- A cached note that becomes unparseable keeps its old cache entry and old mtime, so it is parsed again on every refresh and counts as `modified` once fixed.
- The CHANGELOG line sits after the `bim import --force` entries.

Orchestrator:
- Version-6 pins in existing Rust and Python tests were updated to 7; the PRD said no test hard-coded 6, which was not so.
- The `cache_zone_tests` module moved to `scanner_cache_zone_tests.rs` to keep `scanner.rs` under 800 lines.
