# 00154 bim tiromex maintenance v1: build report

Branch: `feature/merge-klyreon-to-bim`. Build gate done 2026-12-17. All 14 tasks `completed`.

## Verification

- Full suite (`autopilot verify`, cycle 1, HEAD 46114630): PASS 13442, FAIL 0, SKIP 18, EXIT 0.
- `mypy src/lib/ src/tools/`: no issues in 649 files.
- Sphinx build (scratchpad output): exit 0, no warnings.
- Pre-commit (ruff, ruff-format, mypy, tool-wiring) passed on every task commit.

## Notes for the review gate

- Style gate: `note_read_cli.py::query` is 88 lines (87 before task 13, over the 50-line limit; pre-existing).
- Task 6: two acceptance items were unreachable (spec contradiction); two tests dropped.
- Task 12: the contract's serve wiring chain (`ServeParams`/`serve.py`) conflicts with its Details ("create_app loads BimSettings itself"). The Details were followed.
- Task 14 corrected existing doc text that the new code made wrong (`last_maintain` writer, overdue-warning scope, `--max-sources` range 1-100).
- `feat` commits for tasks 10, 11, 12, 13 carry no CHANGELOG entry; task 14 added one entry under Added and one under Changed.
- Behavior changes to review: `bim tx ingest --max-sources` capped at 100; `bim tx status` prune line now reads `prune candidates: N before backlink check (deletion enabled|report-only)`.

## Deferred follow-ups (LOW, not applied)

- Cron entry (`shared/schedule/cron.py`) redirects only `tx maintain` output to the log; `tx ingest` output is not logged on Linux, while launchd logs both. Consider `{ ingest; maintain; } >> log 2>&1`. Contract-pinned today; the design doc has the same line.
- Linux `status()` ignores the crontab read error.
- The schedule manifest persists after a failed crontab write (by design).
- Task 2: O(N^2) rescans; `supporters` duplicates `inbound`; `KeyError` for a non-concept path; a misleading comment.
- Tasks 1, 4, 5, 6, 7, 8, 9: 1, 2, 2, 4, 1, 4, 3 LOW findings respectively (readability and small duplication).
- Task 11: arg-check loop readability; repeated isinstance narrowing.
- Task 13: none open.
- A dry run of `bim tx maintain` prints `candidate:` lines, not a separate would-prune list; a real run re-checks each candidate.
- Skipped: the full catchup at `autopilot enter`.
