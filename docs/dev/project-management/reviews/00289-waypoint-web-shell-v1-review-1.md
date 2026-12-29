---
prd: docs/dev/project-management/prds/wip/00289-waypoint-web-shell-v1.md
review: 1
date: 2026-12-28
head_sha: f9ee2546265846c7c6b2abf2bfef2d59ad3f9c81
codex_thread_id: 01a2be7e-f057-7831-a3bb-f2b3455546bc
reviewers: alice,blake,bob,ui
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
  ui: available
dispatch_rows:
  bob: b0d3d38b
  carl: 81da5ba0
---

# Review: 00289-waypoint-web-shell-v1

Diff range: `50389dab798b4c7dcaa8f1cfed5c99ece3c96549..f9ee2546265846c7c6b2abf2bfef2d59ad3f9c81`

codex_rung_guard: not fired

## Review Summary

Reviewed: 8 completed tasks, full review (cycle 1).

- Alice: native Claude subagent, sonnet, high effort. Consensus lens.
- Blake: native Claude subagent, sonnet, high effort. Blind lens, saw the PRD only.
- Bob: codex CLI, doubt and de-slop lens. His prompt held the context, the product diff and the files that the app relies on as text, because his sandbox cannot read files. The diff he got left out `docs/dev/project-management` and `package-lock.json`.
- Carl: unavailable. The copilot runner exited with code 1: `Model "gemini-3.8-flash" is not available.` The helper allows another model only when the user names one.
- UI: a native Claude subagent, opus, high effort, with Carl's exact prompt, so that the frontend lens did not drop. It is no Gemini review. It looked at the built app in WebKit with a mocked API.
- Eve: not on the roster (doubt reviewer is codex, and no task was implemented by codex).

The script `consolidate_findings.py` made the table. Then two pairs of rows were joined by hand, because each pair names one defect: the login Back control of Blake and UI (R1), and the CI steps of Alice and Bob (R2).

Checks run by the coordinator on the claims below:

- R1: confirmed by reading `api.ts` and the login page. `wantedPage` gives a path of the app only, so it is safe as a link.
- R2: confirmed. The fail-first replay names the same gap: the test of the CI job passes on the code before this PRD.
- R4: a stale answer sends the person to the login page only when a login ends before an older session check does. The loading state shows no control, so a normal use does not get there.
- R14: disproved. A wheel built from a clean export of HEAD holds `index.html`, each file that it names, the manifest and the three icons.

Two VERIFY lines of Bob (R14, R15) are not in the check queue. The coordinator ran the first. The second names no command, and nothing is pushed.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [2/4] | 🟡 | The Back control of the login page loses the page that the person wanted: it is a fixed link to "/", so without a login the person comes back to the same login page and the deep link is gone. Confirmed in WebKit with a mocked API: `/login?next=%2Fnosuch%3Fx%3D1`, one tap on Back, then the address was `/login?next=%2F`. Fix: use `back={wantedPage(page.url)}`; the Back control stays as the PRD asks, and the 401 redirect then keeps the same `next` | src/tools/waypoint/adapters/web/frontend/src/routes/login/+page.svelte:42 | BLAKE, UI |
| R2 | [2/4] | 🟡 | No test pins the two new CI steps that install WebKit and run the layout test. If a step is deleted or its `if:` tool name is mistyped, the layout test stops running and nothing fails. Assert that the waypoint matrix entry selects the WebKit installation and the layout test, after the build and the unit tests | tests/dev/test_hatch_build.py:133 | ALICE, BOB, mech-check |
| R3 | [1/4] | 🟡 | The PRD specifies the helper as checkLayout(page, path), but it requires a third argument, text. PRDs 00290 and 00296 are meant to call this helper, so the recorded interface does not match what is built | src/tools/waypoint/adapters/web/frontend/e2e/layout.ts:17 | BLAKE |
| R4 | [1/4] | 🟡 | A session check started before login can finish afterward and redirect the user back to login. Cancel the outstanding request when entering login and ignore cancelled results before redirecting or updating the phase. Add a delayed-response regression test. | src/tools/waypoint/adapters/web/frontend/src/routes/+layout.svelte:17 | BOB |
| R5 | [1/4] | 🟡 | If both navigation attempts reject after a successful login, the submit handler leaves an unhandled rejection and displays no error. Catch the fallback failure and show a navigation error. Test both rejections. | src/tools/waypoint/adapters/web/frontend/src/routes/login/+page.svelte:28 | BOB |
| R6 | [1/4] | 🟡 | The action client accepts `{success:true}` without metadata and returns undefined as the requested type. Validate the metadata field before returning it and test malformed successful envelopes. | src/tools/waypoint/adapters/web/frontend/src/lib/api.ts:85 | BOB |
| R7 | [1/4] | 🟡 | The tap rule splits classes on JavaScript whitespace, which includes nonbreaking spaces. HTML class tokens use ASCII whitespace. Use an ASCII whitespace separator and test a literal nonbreaking space between class names. | src/tools/waypoint/adapters/web/frontend/src/lib/touch-targets.ts:41 | BOB |
| R8 | [1/4] | 🟡 | The WebKit tests never submit the login form. Add a mocked 401 session, successful login POST and subsequent 200 session in one browser test that verifies the destination and request sequence. | src/tools/waypoint/adapters/web/frontend/e2e/layout.spec.ts:19 | BOB |
| R9 | [1/4] | 🟡 | Removing `.bottom` would leave the layout tests green despite losing the thumb-reachable primary action. Assert the login button's bottom position against the viewport and computed app padding at both widths. | src/tools/waypoint/adapters/web/frontend/e2e/layout.spec.ts:53 | BOB |
| R10 | [1/4] | 🟡 | The mechanical replay confirms both npm failure cases pass against the base. Exercise the wheel hook with failure restricted to the Waypoint frontend directory so omitting Waypoint fails the test. | tests/dev/test_hatch_build.py:94 | BOB, mech-check |
| R11 | [1/4] | 🟡 | The login and layout suites duplicate the response queue and timer helpers. Extract the identical helpers into one frontend test utility and keep page-specific fixtures local. | src/tools/waypoint/adapters/web/frontend/src/routes/login/page.svelte.test.ts:16 | BOB |
| R12 | [1/4] | 🟡 | The icon generator recalculates the fixed tangent coefficients for every sample and rebuilds the same sample offsets for every edge pixel. Compute these constants once beside the geometry settings. | tools/lib/gen_waypoint_icons.py:42 | BOB |
| R13 | [1/4] | ⚪ | The repository and branch line of PageHeader is cut with an ellipsis (nowrap, overflow hidden). The PRD says long words wrap or scroll inside their own box, so on a 375 px screen the end of a long branch name cannot be read | src/tools/waypoint/adapters/web/frontend/src/lib/components/PageHeader.svelte:45 | BLAKE |
| R14 | [1/4] | ⚪ | Wheel inclusion remains unverified. Build the wheel in a clean checkout and inspect it for `waypoint/adapters/web/frontend/build/index.html`, its referenced assets, the manifest and all three icons. | pyproject.toml:111 | BOB |
| R15 | [1/4] | ⚪ | The GitHub workflow has no supplied execution result. Check the `frontend (waypoint)` job for successful WebKit installation and all 18 browser tests on the reviewed revision. | .github/workflows/test.yml:248 | BOB |
| R16 | [1/4] | ⚪ | The first page reports an empty inbox even when decisions wait. PRD 00289 explicitly requires this temporary page, the documentation warns users, and PRD 00290 owns live decision data. | src/tools/waypoint/adapters/web/frontend/src/routes/+page.svelte:10 | BOB |
| R17 | [1/4] | ⚪ | Actual iPhone home-screen installation and standalone login remain untested. The PRD explicitly assigns physical-device verification to the cutover work. | src/tools/waypoint/adapters/web/frontend/static/manifest.webmanifest:6 | BOB |
| R18 | [1/4] | ⚪ | The text "Back" is not in line with the heading: it starts at x=20.1 and the heading at x=16 (measured in WebKit at 375 and 430 px; at double text size the offset is 9.7 px). `.tap` centers the 36 px text in its 44 px minimum width. It is visible in the screenshots, but does no harm to use. Fix: `justify-content: flex-start` in the `a` rule of PageHeader; the tap area stays 44 px | src/tools/waypoint/adapters/web/frontend/src/lib/components/PageHeader.svelte:36 | UI |
| R19 | [1/4] | ⚪ | The error page sets no title, so it keeps the title of the page before it. Confirmed in WebKit: a direct load of `/nosuch` has the title "Waypoint"; after a move to the first page and back in the history, "Page not found" has the title "Inbox - Waypoint". The other two pages set a title. Fix: add a `<svelte:head>` title for both branches | src/tools/waypoint/adapters/web/frontend/src/routes/+error.svelte:6 | UI |
| R20 | [1/4] | ⚪ | The login field jumps when the error comes and goes: the form sits at the bottom, so the error line moves the label and the field up by 40 px, and each new try clears the error and moves them down again until the answer. Measured in WebKit at 375 px: field y=692, then 652 with the error, then 692 during the second try. The "Log in" button does not move. Fix: keep the space of the error line, or keep the old error until the new answer | src/tools/waypoint/adapters/web/frontend/src/routes/login/+page.svelte:61 | UI |
| R21 | [1/4] | ⚪ | `Busy` drops the keyboard focus: `disabled` on the focused button moves the focus to `body`, and it does not come back when the action ends. Confirmed in WebKit with Enter on "Try again" and on "Log in" after a wrong token (active element is BODY during and after the action). It affects a person with a keyboard, not touch, but later pages reuse this component. Fix: use `aria-disabled` with the guard that `start()` already has, or give the focus back in `finally` | src/tools/waypoint/adapters/web/frontend/src/lib/components/Busy.svelte:30 | UI |
| R22 | [1/4] | ⚪ | A second failure with the same text gives a screen reader no new alert: the text of `role="alert"` stays the same during the retry. Confirmed in WebKit with a MutationObserver: 0 changes in the alert after a failed "Try again". A sighted person sees only the short "Working..." on the button. Fix: clear the error text when the retry starts and keep the button on the screen | src/tools/waypoint/adapters/web/frontend/src/routes/+layout.svelte:49 | UI |
| R23 | [1/4] | ⚪ | The session check has no time limit: `fetch` gets no abort signal, so on a network that drops packets the person sees only "Loading...", with no button, until the browser itself gives up. Confirmed in the code and in WebKit with a mock that never answers (only "Loading..." is on the screen; I did not measure how long iOS waits). Fix: `signal: AbortSignal.timeout(...)` in `send`, which already turns a rejected fetch into "No connection." | src/tools/waypoint/adapters/web/frontend/src/lib/api.ts:47 | UI |

## Alice

One finding: R2.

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

Three findings: R1, R3, R13. They are the reason for his failed rules B1, B3 and B7.

B1: fail
B2: pass
B3: fail
B4: pass
B5: pass
B6: pass
B7: fail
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

Fourteen lines in three buckets. FIX: R4, R5, R6, R7, R8, R9, R10, R2, R11, R12. VERIFY: R14, R15. KNOWN: R16, R17.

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

## UI

Seven findings: R1, R18, R19, R20, R21, R22, R23. It confirmed each one in WebKit or by a measurement.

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

## Dispositions

No critical and no high finding: the review converged in this cycle.

- Fix in the tail sweep: R1, R2. Two reviewers raised each of them.
- Discard, disproved by the check above: R14.
- Discard, settled in the design: R3.
- Discard, out of scope by the text of the PRD: R16, R17.
- Discard, one voice of medium or low severity: R4 to R13, R15, R18 to R23. The reasons are in the ledger.

Verdict: 23 findings
Tests: 14435 passed, 0 failed, 22 skipped (reused from last-verification.json at f49b5a8)
