# Source follow-up scope

Read-only source inspection on 2026-12-20 used git show.

Source 00271 owns former 00267 hold stub (ledger_key 528066ad145b). It remembers only previously skipped unreadable inputs. This leaves input order significant: a valid input before its malformed destination overwrites it before it can be skipped. Integrated task 4 must cover both orders.

Source 00269 describes a wider source-ownership protocol and publication without hard links. This protocol is outside release scope. Task 3 protects verifiable replacement before unlink. The remaining check-to-unlink race and writes through open handles need coordination designed separately. Action: retain source 00269 as owner; document the supported limit in task 5.

Source 00266 review accepts hard-link publication as a compatibility limit. Filesystems that reject hard links must retain the source and report failure. Portable fallback remains with source 00269.

Evidence paths on feature/bim-source-links: docs/dev/project-management/prds/backlog/00271-bim-import-force-keeps-skipped-input-v1.md; docs/dev/project-management/prds/backlog/00269-bim-archive-no-hardlink-and-source-edit-safe-v1.md. Additional evidence at 9aa251ba: docs/dev/project-management/reviews/00266-bim-unwritable-note-stops-batch-v1-review.md.

## Readable self-import (historical disposition, superseded below)

Verified 2026-12-20 in an isolated TemporaryDirectory with a real MarkdownZettelRepository, valid note dated 2024-01-15T10:30:00+00:00 at its own ID.md destination, force=True and remove_original=True. CommandImportNote returned success=True, imported_count=1, while source_exists=False. The unchanged remove-original branch calls path.unlink after atomic_write_text(path_output), so an equal source/destination loses the imported note. Baseline origin/master and pre-task4 code contain the same write-then-unlink sequence; task4 does not introduce it.

Action: create a separate preservation fix with same-resolved-path regression coverage and define whether successful self-import should retain the destination or fail. Do not select or implement that separate scope in this run. This finding is a tracker item here until a dedicated issue or PRD takes ownership.

## Upstream release disposition

Measured 2026-12-20: origin/master5664b73a adds only seven follow-up PRDs after original baseline4e733247; no production/test diff. Outer coordinator owns reconciliation before push. Source feature/bim-source-links observed9648f3fb; this run made no mutation there.

Read with git show origin/master:<backlog-path>:

-00269 owns publication without hard links and full source-edit coordination. This release guards replacement visible before final unlink and leaves unsupported hard-link publication as a safe failure.
-00270 owns pre-read Path.is_file OSError on supported older Python and non-UTF8 legacy migrate-layout notes. These are source-reported gaps, not repaired or independently reproduced here. Action: retain that separate PRD.
-00271 supersedes00267. This release covers unreadable-input destination preservation in BOTH input orders, readable forced replacements, remove-original retention of refused writers, same-basename controls and continuation. That upstream PRD is neither selected nor closed here.
-00272 owns HTTP patch/create argument validation and related route tests. Not selected; source-reported issues, not reproduced here.
-00273 owns malformed BACK MATTER, integer diagnostic labels, scalar-kind pins and corresponding source-doc corrections. Back matter is distinct from this front-matter fix and remains outside scope. No backmatter features or stricter backmatter parser were imported. Action: retain00273.
-00274 owns cache refresh accounting, cache-version invalidation and warm filtered-query warning limits. Not selected or repaired. Source reports those cache behaviors; no independent cache reproductions were run here.

Current supported-Python destination-resolution issue was in release scope, reproduced and fixed separately in task3. See00210-task-3-resolution.md. The unrelated readable self-import bug above remains deferred, with reproduction and proposed next action.

## Import destination loop (historical disposition, superseded below)

The same resolution pattern was checked after the archive compatibility fix. On Python3.12.16, current forced import with a self-link at its output destination raises RuntimeError; source and symlink remain. Replaying exact pre-task4 CommandImportNote from395ae018 in memory under the same runtime also fails, with OSError errno62 (too many symbolic-link levels) in atomic_write target.stat. Thus the user-visible import-write failure predates this release; the new protection changes its exception point, not preservation or batch success. No production code was changed. Initial scratch3.12 imports needed tzlocal and pydantic-settings; added only to uv scratch environments before completed probes.

Action: a separate import-write failure guard should report destination resolution/stat/save errors per note and continue. Preserve unexpected repository exceptions and the current malformed-input protection. Do not select or implement that separate import-write scope in this run.

## Outer-adjudicated release safety correction

The operator explicitly brought the narrow readable self-import and new destination-resolution failure into scope. Tail task 10 supersedes the earlier deferral instructions above. At commit 5bf51c45, batch and interactive imports reject equal resolved source/destination paths before writing or deleting. Destination resolution catches OSError/RuntimeError only around Path.resolve. Unexpected repository RuntimeError still escapes. Fail-first:12 failed,14 passed. Fixed focused tests:26 passed, including both parsers, both batch orders, symlink alias preservation, sibling continuation, distinct readable forced replacement, and interactive same-path preservation. Pat closed both findings. Broader import-write error handling remains separate; no claim to full source-edit coordination is made.

00271 release coverage therefore also includes readable same-path source retention and remove-original protection. Its independent acceptance criteria remain unselected and unclosed. 00269 still owns no-hard-link support and full source-edit coordination; 00270 pre-read stat/legacy migration; 00272 HTTP argument validation; 00273 malformed back matter and diagnostic parity; 00274 cache accounting. Malformed back matter remains separate from the integrated malformed-front-matter fix.
