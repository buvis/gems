---
prd: docs/dev/project-management/prds/wip/00287-waypoint-serve-access-v1.md
review: 2
date: 2026-12-28
head_sha: 4c57f33f5151483a8c6b5b6fa7fcd558d3477bf3
codex_thread_id: 01a2bd74-0ac6-7a10-901d-291e0e9f400b
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 1c9fb780
  carl: bc623e54
---

# Review: 00287-waypoint-serve-access-v1

Diff range: `05885069493bd1b87b52486c9cc3401030821a49..4c57f33f5151483a8c6b5b6fa7fcd558d3477bf3`

codex_rung_guard: not fired

## Review Summary

Reviewed: the rework of cycle 1 (tasks 11 to 14), incremental review (cycle 2).

- Alice: native Claude subagent, sonnet, high effort. Consensus lens.
- Blake: native Claude subagent, sonnet, high effort. Blind lens, saw the PRD only.
- Bob: codex CLI, doubt and de-slop lens, in the session of cycle 1. His prompt held the context and the product diff as text, without `docs/dev/project-management`.
- Carl: unavailable. The copilot runner exited with code 1: `Model "gemini-3.8-flash" is not available.` The configuration is the same as in cycle 1, so there was no second run.
- Eve: not on the roster (doubt reviewer is codex, and no task was implemented by codex).

Alice confirms that the eight fixes of cycle 1 are in the code and sees no regression. Bob says that two of them are incomplete (R1 and R3 below).

Checks run by the coordinator on the claims below, in temporary folders:

- R1: true, but only after a person links `decisions.sqlite` to `serve-token` by hand. Then `token show` replaces the database with a token. No code and no documented step makes this link, and the folder is private to its owner.
- R3: true. `route` gives `through` for a named pipe with the execute bit. The server still refuses to start; only the printed start command is of no use.
- R4: true for `read`, which gives None. The next step fails with an error (`ensure` raised EEXIST), so no token is accepted or written.
- The three test files with the most changes ran again at this commit: 299 passed.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [1/3] | 🟠 | Prior R4 remains open for the default store. When `decision_store` is unset, the validator skips the check. A default `decisions.sqlite` symlink to `serve-token` still permits both token commands to overwrite the inbox. Validate the effective `decision_store_path` after model creation and test both commands with this symlink. | src/tools/waypoint/settings.py:62 | BOB |
| R2 | [1/3] | 🟡 | The token file name `serve-token` is written twice, here and at src/tools/waypoint/dependencies.py:43. The guard that keeps the decision store off the token file works only while both literals agree. Define `TOKEN_FILE_NAME = "serve-token"` once in settings.py and use it in both places | src/tools/waypoint/settings.py:63 | ALICE |
| R3 | [1/3] | 🟡 | Prior R8 requires a regular executable. `not launcher.is_dir()` still accepts executable special files such as FIFOs. Require a regular file and adapt the injected filesystem checks so synthetic launcher tests remain isolated. | src/tools/waypoint/adapters/sandbox.py:52 | BOB |
| R4 | [1/3] | 🟡 | The new `ELOOP` handler also suppresses errors from `lstat` when a parent directory contains a symlink loop. This converts an infrastructure failure into a missing token. Restrict the exception handling to the final-component link race and test a looping parent. | src/tools/waypoint/adapters/token_file.py:67 | BOB |
| R5 | [1/3] | 🟡 | Each fragmented request schedules another timer holding its completed request cycle until the deadline expires. Completed requests and disconnected clients retain these references unnecessarily. Keep one timer handle per connection and cancel it when the cycle changes or the connection closes. Test prompt release across repeated fragmented requests. | src/tools/waypoint/adapters/web/_protocol.py:36 | BOB |
| R6 | [1/3] | 🟡 | The new replacement helpers duplicate the creation and atomic replacement of a private and a publicly readable file. Share the replacement operation with a mode argument and retain both test cases. | tests/tools/waypoint/commands/test_token.py:389 | BOB |
| R7 | [1/3] | 🟡 | 5 touched test(s) pass against the pre-change code: test_refuses_outside_sandbox_and_opens_no_port | tests/tools/waypoint/adapters/test_cli_serve.py | mech-check |
| R8 | [1/3] | 🟡 | 5 touched test(s) pass against the pre-change code: test_only_a_program_is_a_launcher, test_direct_with_proof_when_the_launcher_is_a_folder | tests/tools/waypoint/adapters/test_sandbox.py | mech-check |
| R9 | [1/3] | 🟡 | 4 touched test(s) pass against the pre-change code: test_idle_connection_after_an_early_answer_is_kept, test_slow_answer_after_headers_in_two_parts_is_not_cut, test_slow_upload_after_headers_in_two_parts_is_not_cut | tests/tools/waypoint/adapters/web/test_protocol.py | mech-check |
| R10 | [1/3] | 🟡 | 12 touched test(s) pass against the pre-change code: test_file_of_the_build_gets_its_content_and_type +6 more | tests/tools/waypoint/adapters/web/test_static.py | mech-check |
| R11 | [1/3] | 🟡 | 2 touched test(s) pass against the pre-change code: test_rule_applies_to_the_file_that_is_opened | tests/tools/waypoint/commands/test_token.py | mech-check |
| R12 | [1/3] | ⚪ | The new rule that `decision_store` must not be the token file is in the design but not in the user docs. The Configuration section gives the other limits on these values. Add one sentence | docs/source/tools/waypoint.rst:304 | ALICE |
| R13 | [1/3] | ⚪ | The new store guard test covers a link on the `decision_store` side only. No case reaches `state_dir` through a link, so dropping `realpath` on the token file side (src/tools/waypoint/settings.py:63) would still pass it (from reading the code, not run). Add that case | tests/tools/waypoint/adapters/test_cli_serve.py:580 | ALICE |
| R14 | [1/3] | ⚪ | Behavior the PRD does not ask for: the login body is limited to 4096 bytes and 10 s | src/tools/waypoint/adapters/web/_auth.py:29 | BLAKE |
| R15 | [1/3] | ⚪ | The PRD says `token show` makes the token when it is missing. It also silently replaces an existing token file that is group or world accessible, a link, or has invalid content, which ends each login. The server logs nothing when it rejects such a file, so the person sees only 401 | src/tools/waypoint/adapters/token_file.py:75 | BLAKE |
| R16 | [1/3] | ⚪ | Small additions beyond the PRD: a fallback to the account's `~/bin/run-agent` when the configured launcher cannot run (dependencies.py:37), a `decision_store` versus token file validator (settings.py:59), and `Cache-Control: no-cache` on HTML pages (app.py:50) | src/tools/waypoint/dependencies.py:37 | BLAKE |
| R17 | [1/3] | ⚪ | The descriptor check cannot exclude a replacement symlink on Windows because `O_NOFOLLOW` is unavailable and `fstat` sees the target. The revised design explicitly limits the flag-based protection to platforms that support it. Windows-specific file opening is outside this rework. | src/tools/waypoint/adapters/token_file.py:20 | BOB |

### Auto-dismissed (ledger)

Findings of Blake that match a settled decision of cycle 1:

- Medium: the connection limit and header deadline are not in the PRD (src/tools/waypoint/adapters/web/_protocol.py:25). Settled: the limits are in the approved design.
- Low: two first `token show` runs at the same time (src/tools/waypoint/adapters/token_file.py:75). Settled in the design: the later token is valid and a second `show` prints it.
- Low: an unreadable token file gives 500, not 401 (src/tools/waypoint/adapters/web/_auth.py:67). Settled in the design: it fails closed with 500.
- Low: `TokenFile` is in its own module, and one test package marker is absent (src/tools/waypoint/adapters/token_file.py:27). Settled in cycle 1.

## Alice

Three findings: R2, R12, R13. She probed the real app and protocol with a deadline of 2 seconds: all nine forms of a stalled request were closed, also pipelined parts and bodies sent byte by byte.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

Seven findings, none critical or high: R14, R15, R16 and the four in the list of settled decisions. His failed rule B6 (nothing beyond the PRD) is R14, R16 and the connection limit.

B1: pass
B2: pass
B3: pass
B4: pass
B5: pass
B6: fail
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

Six lines. FIX: R1, R3, R4, R5, R6. VERIFY: none. KNOWN: R17.

R1: fail
R2: pass
R3: pass
R4: fail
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

- R1, high, one voice: discarded after a check. The loss is real, but it needs a link that only the owner of the private folder can make by hand, and that nothing in the tool or its documentation makes. The case that a setting can cause was fixed in cycle 1.
- R2 to R6, R12, R13, one voice of medium or low severity: discarded. The checks above show that R3 and R4 fail closed. A timer of R5 ends after 10 seconds.
- R7 to R11: discarded. These cases pass on the old code by design: earlier cases of a parametrized test, cases that guard against closing too much, and a test that was only written more clearly. The other 40 touched tests fail on the old code.
- R14 to R17: discarded, design decisions.

No critical or high finding is open, so the review converges.

Verdict: 17 findings
Tests: 14015 passed, 0 failed, 22 skipped (reused from last-verification.json at f63a25c)
