# Decision Audit Log: 00289-waypoint-web-shell-v1

PRD: `00289-waypoint-web-shell-v1.md`
Started: 2026-12-28T21:26:29Z
Completed: 2026-12-28T21:26:29Z
Autonomous: 5  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-28T21:26:29Z

**Decision**: Design of the web app shell

**Choice**: One redirect rule in api.ts, the session check in the layout component with three states, the tap rule on the Svelte syntax tree, the layout measured in WebKit. Additions to the PRD tree: +error.svelte with a Back control, layout.svelte.test.ts, a third parameter of checkLayout.

**Rationale**: 3 design review dispatches (claude, codex, codex) found 9 blockers, all fixed in the design. The last two fixes (C5) had no further dispatch. Open non-blocker: a late 401 of a running session check can show the login page once more.

### [autonomous] 2026-12-28T21:26:29Z

**Decision**: The Back control of the login page loses the page that the person wanted: it is a fixed link to "/", so without a login the person comes back to the same login page and the deep link is gone. Confirmed in WebKit with a mocked API: `/login?next=%2Fnosuch%3Fx%3D1`, one tap on Back, then the address was `/login?next=%2F`. Fix: use `back={wantedPage(page.url)}`; the Back control stays as the PRD asks, and the 401 redirect then keeps the same `next`

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T21:26:29Z

**Decision**: No test pins the two new CI steps that install WebKit and run the layout test. If a step is deleted or its `if:` tool name is mistyped, the layout test stops running and nothing fails. Assert that the waypoint matrix entry selects the WebKit installation and the layout test, after the build and the unit tests

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T21:26:29Z

**Decision**: Review cycle 1: 23 findings, none critical or high

**Choice**: converged; R1 (login Back control keeps the wanted page) and R2 (a test pins the WebKit steps of the CI) go to the tail sweep, 21 rows discarded with their reasons in the ledger

**Rationale**: two reviewers raised each swept row; the others are single-voice medium or low, settled in the design, out of scope, or disproved by a wheel build

### [autonomous] 2026-12-28T21:26:29Z

**Decision**: The frontend reviewer (Gemini) cannot run: its pinned model is gone from copilot

**Choice**: a native Claude agent ran the same frontend prompt with a look at the built app in WebKit; the review file names it UI and marks Carl unavailable

**Rationale**: this PRD is mostly pages, so the lens must not drop; the helper allows another Gemini model only when the user names one
