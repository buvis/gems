# Triage of the QA run agoge 2026-12-27 and of the batch 202612270031

Date: 2026-12-28. Branch: `bugfix/backlog-small-fixes`. The QA report is `audit-results/agoge-2026-12-27.md` (not in git; step 10 of the plan copies it to the main checkout).

Result for the 45 findings: 11 fixed on this branch, 24 in a PRD (20 in the new PRDs 00297 to 00304, 4 in PRDs that exist), 10 dropped.

Before the next release: 00297, 00298, 00299 and 00305. Each of them loses, moves or hides notes.

## Findings of the QA run

| # | Severity | Finding | Disposition | Detail |
|---|---|---|---|---|
| 1 | critical | Query on one folder acts on notes of another folder | PRD 00297 | Priority high, before the next release. In 0.21.0 too. |
| 2 | critical | A save drops text above the first heading and a first heading that is not an H1 | PRD 00298 | Priority high. Waits for pull request 384 (PRD 00263), which changes the same parser. |
| 3 | high | Batch import is quadratic | PRD 00285 | Measured again after the undo of 00271: this branch adds nothing. `master` has the cost, and 00285 changes that function. Step 6 adds the requirement. |
| 4 | high | Filtered queries go stale | PRD 00297 | The PRD removes the cache. |
| 5 | high | Doc rule commands rewrite the PDF | PRD 00301 | - |
| 6 | high | Rule test misses text of the PDF | PRD 00301 | - |
| 7 | high | One text `date` stops each query sorted by date | PRD 00300 | - |
| 8 | high | A save changes `1.10` to `1.1` and `00123` to `123` | Dropped | No note of the vault in use has such a value. A fix changes the value types in both parsers and the results of filters. Reopen at the first real value. |
| 9 | high | `bim query` JSON does not parse | PRD 00302 | - |
| 10 | high | Two parallel ingests overwrite one PDF | Dropped | Doc pipeline, see below. |
| 11 | high | A failed step after the Jira creation loses the link | PRD 00303 | - |
| 12 | medium | Answer `n` to `bim delete` prints a traceback | Fixed | 61b34315 |
| 13 | medium | Parent link breaks when the title ends in `]` | Dropped | No parent link of the vault in use ends in `]`. |
| 14 | medium | A note with a title and source links gets its heading twice | PRD 00263 | Fixed on its branch (pull request 384). |
| 15 | medium | `# ` in a line or a code block is read as a heading | PRD 00298 | - |
| 16 | medium | A permission error stops `import` and `format` in the middle of a batch | PRD 00285 | 00285 names `import`. Step 6 adds `format`. |
| 17 | medium | Brackets in a title vanish in the query table | PRD 00304 | - |
| 18 | medium | Brackets in file names crash other messages | PRD 00304 | Includes `ConsoleAdapter.validate_path` (`muc`, `vuc`) and `readerctl/cli.py:104` from step 3. |
| 19 | medium | `[/...]` in a sysup command stops the run | PRD 00304 | - |
| 20 | medium | Documented filter examples fail | Fixed | 8c75a30c, with a test that parses each documented query. |
| 21 | medium | A query mistake gives a traceback or HTTP 500 | PRD 00300 | - |
| 22 | medium | Incomplete Jira defaults crash `bim sync` | Fixed | 30b153ad |
| 23 | medium | The Jira error can print the token | Fixed | 30b153ad |
| 24 | medium | A damaged `state.db` ends in a traceback | Dropped | Doc pipeline, see below. |
| 25 | medium | A failed final move leaves a note with a dead link | Dropped | Doc pipeline, see below. |
| 26 | medium | `bim serve` does not stop while a page is open | PRD 00300 | - |
| 27 | medium | `bim sync` is silent for 84 to 89 seconds when Jira is down | PRD 00303 | - |
| 28 | medium | `bim sync` waits without a limit | PRD 00303 | - |
| 29 | medium | One web query blocks all requests | PRD 00300 | - |
| 30 | medium | One broken note makes each query run twice | PRD 00297 | The refresh goes away with the cache. |
| 31 | medium | The recovery guide says that nothing changed | Fixed | 8c75a30c |
| 32 | low | One broken PDF stops the rules backtest | PRD 00301 | - |
| 33 | low | `migrate-layout` is silent about an existing target | Dropped | The code reports the target as skipped. One-time command. |
| 34 | low | `triage --approve` with an unknown proposal exits 0 | Dropped | Doc pipeline, no script calls it. |
| 35 | low | A folder without access is reported as "doesn't exist" | Fixed | 948826f3 |
| 36 | low | Web actions report success for a different request | Dropped | The web app does not send such a request. |
| 37 | low | `migrate-layout` needs hard links, the docs say otherwise | Fixed | The text is corrected in 8c75a30c. The limit stays. |
| 38 | low | An edit in the last moments of `bim archive` can be lost | PRD 00269 | On hold with its constraints (undo in step 2). |
| 39 | low | Three documented commands do not exist | Fixed | 8c75a30c |
| 40 | low | README counts 16 tools, 18 are installed | Dropped | No effect on use. |
| 41 | low | The bundled skill has three false statements | Fixed | 8c75a30c |
| 42 | low | `bim sync` uses the zone of the computer | PRD 00303 | - |
| 43 | low | The downgrade note leaves out sysup settings | Fixed | 8c75a30c |
| 44 | low | The changelog is wrong about a numeric back matter key | Fixed | 8c75a30c |
| 45 | low | Changelog versions and tags differ for 0.12.5 and 0.17.1 | Dropped | History. No effect on use. |

Doc pipeline (10, 24, 25): the lane showed these with stand-ins only. `bim doc ingest` has filed no document on the machine in use, and nothing starts it by itself or in parallel. Reopen them when a watcher or a scheduled ingest is built.

## Deferred items of the batch

| Item | Disposition | Detail |
|---|---|---|
| 00164: escape bytes in `confirm` and `status` | Fixed | 61b34315 |
| 00167: `dot setup --debug` prints a remote URL with its token | Fixed | bd07b46b. It masks logs and command output. |
| 00251: stall, premise false | Dropped | Step 5 deletes the PRD. |
| 00268: brackets in `bim create` errors | Fixed | PRD 00282 on this branch. |
| 00269: stall in the design rework | PRD 00269 | The code is undone (step 2). The PRD is on hold with the open blockers as constraints. |
| 00269: rollback deletes the copy when the state is unknown (critical) | PRD 00299 | The undone code is gone. The older form of the error is on `master`, and 00299 fixes it. |
| 00269: vanished claim bypasses `_check_removed` (medium) | PRD 00269 | Constraint for the new design. |
| 00269: rescue of an unverified handle (high) | PRD 00269 | Constraint for the new design. |

## Other items

| Item | Disposition | Detail |
|---|---|---|
| Step 2: `bim archive` deletes the only copy when the removal takes effect and then raises `EIO` (critical) | PRD 00299 | Priority high. On `master` since pull request 374, not in 0.21.0. |
| New: notes whose back matter has no list dash (`key:: value`) are refused (high) | PRD 00305 | Found on a real vault during this triage. Release 0.21.0 lists these notes, and a save deletes the fields. `master` refuses the notes, so a release would hide them from each query. |
| Review of 00270: an impossible date stops `migrate-layout --apply` | Dropped | One-time command of the doc pipeline. |
| Review of 00270: the doc audit fails on a folder without access | Dropped | Doc pipeline, not in use. |
| Recon: `~nosuchuser` and `%00` in a web path give HTTP 500 | Dropped | The request fails and nothing is read or written. |

## Not covered

- The security lane of the QA run stopped before it gave a result. This triage has no security result for the product.
- The browser lane did not run, because no frontend has `@playwright/test`.

## Decisions

- Decided: PRD 00297 removes the metadata cache. Why: on a vault of about 2,500 notes a query without the cache is as fast as with it (18 ms and 20 ms), and the cache causes findings 1, 4 and 30. Undo: change the PRD to a cache that records its folder and extensions.
- Decided: do not run the restore commands of the QA report. Why: they move `master` and the dot branches back, and other sessions made those commits. Undo: the commands stay in the report.
