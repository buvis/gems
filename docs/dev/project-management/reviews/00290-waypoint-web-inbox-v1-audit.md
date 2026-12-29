# Decision Audit Log: 00290-waypoint-web-inbox-v1

PRD: `00290-waypoint-web-inbox-v1.md`
Started: 2026-12-29T10:43:27Z
Completed: 2026-12-29T10:43:27Z
Autonomous: 4  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-29T10:43:27Z

**Decision**: Structure of the web inbox (design 00290)

**Choice**: One shared event stream and one inbox store in lib, pages with wiring only (alternative 2)

**Rationale**: Keeps the still list, the marks of handled items and the connection note across pages. Three review dispatches, no open blocker. Accepted: drafts have no backup, a zoomed page with the keyboard open, a refused storage looks like no draft

### [autonomous] 2026-12-29T10:43:27Z

**Decision**: The refused-storage warning of design C4 is missing. `write()` ignores the `false` that `saveDraft` returns, and `DecisionForm` has no place for "This device does not keep your text. Send it before you leave." When the browser refuses or fills `localStorage`, the person gets no sign and loses the text on leaving, although the PRD says the text is kept until a success. Keep the result in page state, show the sentence below the field, and add a page test with a storage that refuses

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-29T10:43:27Z

**Decision**: The decision reader accepts arbitrary JSON as a `Decision`. A successful response containing `{}` reaches `show()`, where the missing state causes `clearDraft()` before rendering fails. Validate the response shape and requested ID before applying it. Reject malformed responses with `unreadable()` and test that the draft survives.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-29T10:43:27Z

**Decision**: Review 2, R1 (codex): a record with only the asked id and a closed state passes the check and removes the draft

**Choice**: discarded, refuted

**Rationale**: CommandShowDecision always sends the full record or an error status, and the asked id with a closed state is the condition at which the design (C11) removes the draft
