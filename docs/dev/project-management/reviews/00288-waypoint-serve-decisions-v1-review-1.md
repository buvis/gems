---
prd: docs/dev/project-management/prds/wip/00288-waypoint-serve-decisions-v1.md
review: 1
date: 2026-12-28
head_sha: a11201e0e005a9e4da9aecd2d4758a4a264969d7
codex_thread_id: 01a2be01-4759-7480-a535-558c5f9f119e
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 513c8c8f
  carl: 184d7a29
---

# Review: 00288-waypoint-serve-decisions-v1

Diff range: `dee161aacb87bb70059032760fb03e6cf18fe43a..a11201e0e005a9e4da9aecd2d4758a4a264969d7`

codex_rung_guard: not fired

## Review Summary

Reviewed: 6 completed tasks, full review (cycle 1).

- Alice: native Claude subagent, sonnet, high effort. Consensus lens.
- Blake: native Claude subagent, sonnet, high effort. Blind lens, saw the PRD only.
- Bob: codex CLI, doubt and de-slop lens. His prompt held the context, the product diff and the present source files as text, because his sandbox cannot read files. The diff he got left out `docs/dev/project-management`.
- Carl: unavailable. The copilot runner exited with code 1: `Model "gemini-3.8-flash" is not available.` There was no second run with the same configuration. This PRD has no pages.
- Eve: not on the roster (doubt reviewer is codex, and no task was implemented by codex).

The script `consolidate_findings.py` made the table. Then its rows were corrected by hand. It had joined findings on different defects in the same file: the two tests of R1 and R2, and the two Git layouts of R3 and R4. Bob's line on the layout of R4 was joined to Alice's.

Checks run by the coordinator on the claims below, all with temporary stores:

- R1, R2: both tests pass on the real code. The first fails when the topics are not sorted and when only one topic is sent. The second fails when the poll goes on after the last client left.
- R3: confirmed. A plain folder below a checkout gave the outer repository and its branch. Only `project_root` records a project in the store, and it gives the top level, so a recorded folder below another checkout is a leftover. One assertion in `test_main_checkout_names_itself_and_its_branch` expects the present behavior and contradicts the PRD.
- R4: the finding is right about the output. `git worktree list` also names the Git folder as the main worktree there.
- R5: confirmed. A reply whose body ended after `rotate` got 200, and the decision was answered.
- R7: confirmed. A reply with `NaN` in an unknown key got 200.
- R8: confirmed. One stored project with a null byte gives 500 for the whole inbox. A real path cannot hold this byte.
- R13: the shared `conftest.py` removes each `BUVIS_WAYPOINT_` variable before a test.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [2/3] | 🟡 | test_slow_client_gets_joined_topics_in_one_sorted_event has no assertion: it only proves the code does not raise (mech-check line; by reading the code, its only checks are the asserts inside the `until` helper, reached through `stream.shows`, so add a direct assert on `stream.body`) | tests/tools/waypoint/adapters/web/test_sse.py:379 | ALICE, BOB, mech-check |
| R2 | [2/3] | 🟡 | test_client_that_leaves_during_its_first_read_is_gone has no assertion: it only proves the code does not raise (mech-check line; by reading the code, its only checks are inside `until`, `until_no_other_task` and `wait_for`, so add a direct assert on the end state) | tests/tools/waypoint/adapters/web/test_sse.py:445 | ALICE, BOB, mech-check |
| R3 | [2/3] | ⚪ | A stored project folder that is no longer a checkout but lies inside another one (for example the leftover folder of a removed nested worktree) gets the outer repository and its branch, while the PRD says `repository` equals `name` and `branch` is null. Confirmed by probe: folder `outer/wts/feature` gave repository `outer`, branch `master`. Comparing `--show-toplevel` with the root would tell the two cases apart | src/tools/waypoint/adapters/gitrepo.py:50 | ALICE, BLAKE |
| R4 | [2/3] | ⚪ | A linked worktree of a `--separate-git-dir` checkout or of a submodule gets the Git folder's name as `repository`, not the main checkout's folder name that the PRD asks for. Confirmed by probe on real repositories: it gave `elsewhere-store` for main checkout `sepmain`, and `modname` for `checkoutdir` | src/tools/waypoint/adapters/gitrepo.py:69 | ALICE, BOB |
| R5 | [1/3] | 🟠 | Token rotation during a slow action body leaves the previously authenticated request able to change a decision. Recheck the login after reading the body and before dispatch. Add a rotation-during-upload regression test. | src/tools/waypoint/adapters/web/_actions.py:82 | BOB |
| R6 | [1/3] | 🟡 | A blocked stream write prevents further login checks indefinitely. The documented 15-second rotation deadline therefore fails for a stalled client. Bound blocked writes or monitor revocation independently. Test rotation while `Stream.pause()` blocks delivery. | src/tools/waypoint/adapters/web/_sse.py:109 | BOB |
| R7 | [1/3] | 🟡 | `json.loads` accepts `NaN` and `Infinity`. An otherwise valid action containing either in an ignored field can change the store despite having an invalid JSON body. Reject nonstandard constants and test both actions for 422 without mutation. | src/tools/waypoint/adapters/web/_actions.py:65 | BOB |
| R8 | [1/3] | 🟡 | A stored project containing an embedded null causes `subprocess.run` to raise `ValueError`, escaping the Git fallback and breaking the entire inbox. Handle invalid folder paths explicitly and test that other groups remain available. | src/tools/waypoint/adapters/gitrepo.py:83 | BOB |
| R9 | [1/3] | 🟡 | Project names containing line feeds are supported by the Git adapter but printed verbatim as CLI headings. One heading can occupy multiple lines. Escape line breaks in text headings and preserve the original JSON value. | src/tools/waypoint/adapters/cli.py:51 | BOB |
| R10 | [1/3] | 🟡 | The PRD's removed-folder scenario ends at the Git adapter test. Add an HTTP test that removes a decision's folder, checks its retained group and null branch, then successfully replies. | tests/tools/waypoint/adapters/web/test_routes.py:40 | BOB |
| R11 | [1/3] | 🟡 | The action and login parsers duplicate JSON decoding, exception handling and object validation. Move the shared object parser into `_security.py` and retain each caller's distinct error response. | src/tools/waypoint/adapters/web/_actions.py:63 | BOB |
| R12 | [1/3] | 🟡 | Both CLI and Git adapter tests duplicate Git identity, configuration isolation and subprocess setup. Share these fixtures and helpers while retaining the distinct repository setup cases. | tests/tools/waypoint/adapters/test_cli_inbox.py:26 | BOB |
| R13 | [1/3] | 🟡 | The CLI comparison overrides only `BUVIS_WAYPOINT_STATE_DIR`. Check isolation by setting `BUVIS_WAYPOINT_DECISION_STORE` to a separate temporary database containing a distinct request, then run `test_inbox_route_equals_command_json` and confirm it reads only the fixture store. | tests/tools/waypoint/adapters/web/test_routes.py:48 | BOB |
| R14 | [1/3] | 🟡 | The existing store uses autocommit and decodes `messages` after `UPDATE ... RETURNING` completes. Malformed stored JSON can therefore produce a failed action envelope after a decision has changed. Transaction handling belongs to the existing PRD 00286 store, which this design explicitly reuses unchanged. | src/tools/waypoint/adapters/store.py:180 | BOB |
| R15 | [1/3] | ⚪ | Text mode of `waypoint inbox` ends in a traceback when a branch name is not UTF-8, because `os.fsdecode` leaves a surrogate in the heading (`--json` escapes it). Confirmed by probe: `describe` gave `caf\udce9`, and `_print_inbox` with `PYTHONIOENCODING=utf-8:strict` raised UnicodeEncodeError. Encode the line with `backslashreplace` or replace the surrogate | src/tools/waypoint/adapters/cli.py:51 | ALICE |
| R16 | [1/3] | ⚪ | The poll reports a failed read with `logging.getLogger(__name__).exception`, but AGENTS.md says no user-facing output through the Python logging module and no stack traces to the user; the design chose this logger, so either record that exception to the rule or report one sentence through the console adapter | src/tools/waypoint/adapters/web/_sse.py:89 | ALICE |

## Alice

Six findings: R1, R2, R3, R4, R15, R16. She confirmed R3, R4 and R15 with probes.

R1: pass
R2: fail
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

One finding: R3, confirmed with a probe. It is the reason for his failed rule B1.

B1: fail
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

Thirteen lines in three buckets. FIX: R5, R6, R7, R8, R9, R10, R1, R2, R11, R12. VERIFY: R13. KNOWN: R14, R4.

R13 is not in the check queue: it names no single command, and the coordinator settled it by reading the shared fixture.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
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

## Dispositions

- Fix in this cycle: R3, R5.
- Discard, disproved by the checks above: R1, R2, R13.
- Discard, settled in the design: R4, R16.
- Discard, one voice of medium or low severity: R6 to R12, R14, R15. R7, R8 and R15 are real, but each needs input that no present writer or client makes.

Verdict: 16 findings
Tests: 14354 passed, 0 failed, 22 skipped (reused from last-verification.json at 9805832)
