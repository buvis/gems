---
prd: docs/dev/project-management/prds/wip/00286-waypoint-decisions-v1.md
review: 1
date: 2026-12-28
head_sha: 174bc7b884d20748ecac7fd69e425e86d01db8b2
codex_thread_id: 01a2bc59-4b97-74a2-83bb-9c71725ff22b
reviewers: alice, blake, bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 8224921e
  carl: 5d5244db
---

# Review: 00286-waypoint-decisions-v1

Diff range: `0a8562274734420908d29a0a627c5e44b8c1b060..174bc7b884d20748ecac7fd69e425e86d01db8b2`

codex_rung_guard: not fired

pack: ok. Reviewed: 9 completed tasks. Commit 92072f6e in the range belongs to another session (PRD files 00293 to 00296) and was not reviewed.

Carl: failed, one-off runtime failure. The copilot backend answered `Model "gemini-3.8-flash" is not available.` twice (first run and the one retry, exit 1, 0 credits). The runner classifies a permanent rejection by an older wording of that message, so it gave exit 1 and not exit 4. No batch latch was set, and no other model was substituted.

Consolidation ran through `consolidate_findings.py` over Alice, Blake and Bob. Three edits by hand after it:

- Two rows about `pending` and `os.path.exists` at `store.py:104` (Blake, Bob) are one row, R4.
- Blake's remark about a `messages` value that is no list was part of his surrogate finding. It is counted with Bob's row about the same thing, R1.
- A pipe character in the text of R2 is written as "with", because it breaks the table.

Mechanical checks: 213 test functions in 7 files have no tautological shape. The fail-first replay was skipped (pytest exit 3 at the base): the `waypoint` package does not exist at the base commit, so no test can pass there.

Checks run at HEAD by the coordinator: `ruff check` and `ruff format --check` on both folders, `mypy src/tools/waypoint` and `tools/lib/check_tool_wiring.py` are clean. R1, R2, R3, R5, R6 and R15 were reproduced on scratch stores, with the reference script beside waypoint.

## Alice

Backend: `autopilot:alice` subagent (legacy engine). No Critical or High. One Medium and four Low: R7, R2, R3, R15, R16.

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

Blind lens, PRD only. No spec violation. Four Low: R4, R3 (with the remark now in R1), R2, R17.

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

Backend: codex, inlined prompt. Doubt lens plus de-slop.

FIX:
- `reply` and `dismiss` commit before `_to_request` decodes `messages` (R5).
- The isolation fixture removes only uppercase environment names (R6).
- `_to_request` accepts any decoded JSON value (R1).
- `import pwd` prevents test collection on Windows (R8).
- The restore test uses `shutil.copyfile` for the backup (R9).
- No test proves that readers open read-only connections (R10).
- The compatibility test copies `answered["answered"]` into its expected result (R11).
- The first-writer migration test depends on a 150 ms sleep (R12).
- The backup instructions restrict permissions after the write (R13).
- The random unknown-field test repeats the test above it (R14).
- The changelog promises owner-only access for every store (R18).
- The documentation gives the `--` form only for `ask` (R19).

VERIFY:
- The documentation builds without a new warning: `uv run sphinx-build -b html docs/source docs/build/html` (R20, queued).

KNOWN:
- An inaccessible parent folder can make `pending` report an empty inbox; the approved contract requires this check (R4).

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [2/3] | 🟡 | `_to_request` accepts any decoded JSON value. An object in `messages` violates the list contract and lets `append` increment the revision without adding text. Validate the message list and its elements before accepting changes. | src/tools/waypoint/adapters/store.py:194 | BLAKE, BOB |
| R2 | [2/3] | ⚪ | When the store path is a symlink to a file that does not exist yet, the reference `ask` creates the target and succeeds, but waypoint fails with "unable to open database file" (probed on both). `O_CREAT` with `O_EXCL` raises `FileExistsError` on the link, which is suppressed, and `mode=rw` then finds no file. Create the file at `os.path.realpath(self._path)`. | src/tools/waypoint/adapters/store.py:145 | ALICE, BLAKE |
| R3 | [2/3] | ⚪ | A stored `messages` value with a lone surrogate escape (`["\ud800"]`, only possible from a hand edit or a third writer) makes `read` print a raw `UnicodeEncodeError` traceback, because the encode is outside every handler (probed). `line.encode("utf-8", "backslashreplace")` prints the JSON escape, as the reference does. | src/tools/waypoint/adapters/cli.py:27 | ALICE, BLAKE |
| R4 | [2/3] | ⚪ | `pending` prints `[]` and exits 0, with empty stderr, when the store exists but cannot be read (reproduced with `chmod 000` on its folder). `os.path.exists` hides the permission error, so the person sees "no questions". The reference's `existsSync` does the same. | src/tools/waypoint/adapters/store.py:104 | BLAKE, BOB |
| R5 | [1/3] | 🟠 | `reply` and `dismiss` commit before `_to_request` decodes `messages`. Malformed JSON causes an error after the request has already closed. Roll back failed decoding and extend the damaged-message tests to both commands. | src/tools/waypoint/adapters/store.py:175 | BOB |
| R6 | [1/3] | 🟠 | The isolation fixture removes only uppercase environment names, but settings are case-insensitive. An inherited `buvis_waypoint_decision_store` can direct CLI tests to the real store. Match prefixes with `name.upper()` and test mixed-case overrides. | tests/tools/waypoint/conftest.py:21 | BOB |
| R7 | [1/3] | 🟡 | The 5 second git limit (a PRD requirement) has no test. Nothing under tests/tools/waypoint asserts `timeout=5` or covers `TimeoutExpired`, so deleting the limit keeps the suite green. Add a test that checks the `timeout` passed to `subprocess.run` and that `TimeoutExpired` gives the outside-git answer. | src/tools/waypoint/adapters/gitrepo.py:49 | ALICE |
| R8 | [1/3] | 🟡 | Unconditional `import pwd` prevents test collection on Windows. Localize the import and mark Unix account tests as POSIX-only. Use native absolute paths in portable settings tests. | tests/tools/waypoint/test_settings.py:4 | BOB |
| R9 | [1/3] | 🟡 | The restore test uses `shutil.copyfile` for backup despite the design requiring `sqlite3.Connection.backup`. Exercise the SQLite backup API so the test covers the documented backup method. | tests/tools/waypoint/adapters/test_store.py:422 | BOB |
| R10 | [1/3] | 🟡 | Unchanged database bytes do not prove that readers open read-only connections. Extend `watched_connections` to assert `mode=ro` and `uri=True` for `read` and `pending`. | tests/tools/waypoint/adapters/test_store.py:735 | BOB |
| R11 | [1/3] | 🟡 | The compatibility test copies `answered["answered"]` into its expected result. A missing timestamp represented by null passes. Assert an integer timestamp at least as large as `created`. | tests/tools/waypoint/adapters/test_store_reference.py:153 | BOB |
| R12 | [1/3] | 🟡 | The first-writer migration test assumes both writers inspected the old schema within 150 ms. Synchronize their first schema inspections with a bounded barrier so removing the locked recheck reliably fails the test. | tests/tools/waypoint/adapters/test_store.py:379 | BOB |
| R13 | [1/3] | 🟡 | The backup instructions restrict permissions only after writing private decisions. Create a new backup under `umask 077` in a private directory. | docs/source/tools/waypoint.rst:224 | BOB |
| R14 | [1/3] | 🟡 | The random unknown-field test repeats the parametrized test immediately above it. Add a fixed unrelated field to that table and remove the duplicate test and `uuid4` import. | tests/tools/waypoint/test_settings.py:199 | BOB |
| R15 | [1/3] | ⚪ | A text that starts with `--help=` (for example `--help= me decide: A or B?`) exits 2 with "Option '--help' does not take a value"; the reference stores it (probed on both). The docs say only a text that is exactly `--help`, `--` or `--update` needs the `--` form. Add "or starts with `--help=`" there and at line 47. | docs/source/tools/waypoint.rst:265 | ALICE |
| R16 | [1/3] | ⚪ | Task 1 asked for one `CHANGELOG.md` line for the new tool; `[Unreleased]` has five `**waypoint**` entries. Fold them into the first entry, plus at most the note about sharing the Herdr store. | CHANGELOG.md:28 | ALICE |
| R17 | [1/3] | ⚪ | A text argument equal to `--update` (title, question, follow-up or reply without a preceding `--`) starts a forced buvis-gems upgrade instead of storing the text or refusing it (read from the code, not run). `--help` as the text exits 0 with usage on stdout and stores nothing (reproduced). The tool page documents both, but the spec expects one documented difference from the reference. | src/lib/buvis/pybase/configuration/click_integration.py:307 | BLAKE |
| R18 | [1/3] | ⚪ | The changelog promises owner-only access for every store, although existing permissions are deliberately preserved. Limit that claim to newly created stores. | CHANGELOG.md:33 | BOB |
| R19 | [1/3] | ⚪ | The documentation gives the required `--` form only for `ask`. Add the corresponding `append -- ID TEXT` and `reply -- ID REVISION TEXT` forms. | docs/source/tools/waypoint.rst:265 | BOB |
| R20 | [1/3] | ⚪ | Check the documentation acceptance criterion with `uv run sphinx-build -b html docs/source docs/build/html` and compare warnings with the base revision. | docs/source/tools/waypoint.rst:1 | BOB |

Verdict: 20 findings
Tests: 12688 passed, 0 failed, 17 skipped (reused from last-verification.json at db60b7f)
