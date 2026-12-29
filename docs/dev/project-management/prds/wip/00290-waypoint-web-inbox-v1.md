---
default_model: opus
model_tier_rationale: invented behavior - the still-list rule and the flow rule have no source expression, and the interface quality is the deliverable
eligibility: test -e docs/dev/project-management/prds/done/00289-waypoint-web-shell-v1.md
---

# Waypoint 5 of 11: web app, inbox and decisions

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements W4, W6 to W9, W14 to W16, for decisions; Discovery Log Q14 holds the person's
direction). Builds on PRD 00288 (the decisions API) and PRD 00289 (the app shell, the login, the
tap rule, the layout test). After this PRD the person can answer agents from the phone. Projects
and plans come with PRD 00296.

## Overview

### Problem Statement

The person answers agents' questions only at the computer. Away from it the questions wait. The
person wants a view that is actionable like an inbox, and gets tired when a view jumps between
unrelated sessions. PRD 00288 serves the decisions over HTTP, and PRD 00289 built an app with a
login and no data. This PRD adds the two pages that the person uses: the inbox and one decision.

### Target Users

The person, on an iPhone in Safari or as a home screen app, many short visits a day. A desktop
browser is the second case.

### Success Metrics

- `npm test` in `src/tools/waypoint/adapters/web/frontend` passes.
- After a reply, the app shows the next decision of the same project or the inbox at that project, never a decision of another project (test "after_reply_stays_in_project").
- A new decision does not move the items on the screen (test "new_decision_waits_behind_bar").

## Functional Decomposition

### Capability: Inbox

#### Feature: Inbox page
- **Description**: The first page: what needs the person, under project headings.
- **Inputs**: `GET /api/inbox`.
- **Outputs**: For each group a heading with repository and branch (the group `none`: "No project"); for each item its kind, title and age ("12 min", "3 h", "2 d"). An empty inbox says "Nothing needs you."
- **Behavior**: A heading stays at the top of the screen while its items scroll. The page title shows the count. A tap on an item opens its decision.

#### Feature: A still list
- **Description**: The list does not move under the reader.
- **Inputs**: The list on the screen, and a newer list from the server.
- **Outputs**: The list on the screen in its old order, with: an item that is gone marked as done and without action; an item with a new revision updated in its place; items that are new counted in a bar ("2 new") and not inserted.
- **Behavior**: A tap on the bar replaces the list with the newer one. A fresh visit of the page shows the newer list. This rule is one pure function.

#### Feature: Live changes
- **Description**: The app follows the server.
- **Inputs**: `GET /api/events`.
- **Outputs**: On `change` with the topic `inbox`, the app reads the inbox again and applies the still-list rule, within 5 seconds of the change. While the connection is lost, each page says "No connection. Trying again."
- **Behavior**: The connection is opened again by itself, with a wait that grows from 1 to 15 seconds. When it is back, the app reads again.

### Capability: Decision

#### Feature: Decision page
- **Description**: One question with all that the person needs to answer it.
- **Inputs**: `GET /api/decisions/<id>`.
- **Outputs**: In the header of PRD 00289, repository and branch. Then the title, the age, the question and each follow-up as formatted text. At the bottom a reply field with Reply and Dismiss.
- **Behavior**: The reply field and its buttons stay above the keyboard (the page follows the browser's visual viewport). Dismiss asks "Dismiss this question? The agent gets no answer." before it acts. A decision that is no longer pending shows its state and no field.

#### Feature: Reply
- **Description**: The answer reaches the agent, and a failure loses nothing.
- **Inputs**: The text; the revision that the page shows.
- **Outputs**: `POST /api/actions/decision_reply`. On success, the flow below. On 422 because the request changed: the page reads the decision again, shows "The agent added to its question. Read it, then send again." and keeps the text. On each other failure: the reason, and the text stays.
- **Behavior**: The text is kept on the device (`localStorage`, one key for each decision) from the first key press until a success. Each action shows that it runs until the answer is there, and its button cannot be pressed twice. The changed-request case is the 422 whose envelope error is the sentence `The request changed. Review the latest version before trying again.` of PRD 00286.

#### Feature: Flow inside one project
- **Description**: After an action the person stays in the same project.
- **Inputs**: The project of the handled item; the list that the inbox last showed.
- **Outputs**: The next pending decision of the same project, or, when there is none, the inbox scrolled to the heading of that project.
- **Behavior**: The app never opens an item of another project by itself. Back from a decision returns to the inbox at the scroll position that the person left.

#### Feature: Safe text
- **Description**: Text that an agent wrote never runs as code.
- **Inputs**: A question, a follow-up, a title.
- **Outputs**: Markdown as HTML with raw HTML shown as text; links only for `http` and `https`, opened in a new tab with `rel="noopener noreferrer"`; an image shown as its link text.
- **Behavior**: One more dependency: `markdown-it` (unverified library claim), run with its HTML option off. A title is plain text, never Markdown.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md
docs/source/tools/waypoint.rst
src/tools/waypoint/adapters/web/frontend/
├── package.json                                 # markdown-it
├── package-lock.json
├── e2e/layout.spec.ts                           # the two new pages
└── src/
    ├── lib/api.ts                               # inbox, decision and action calls
    ├── lib/api.test.ts
    ├── lib/events.ts                            # Maps to: Live changes
    ├── lib/events.test.ts
    ├── lib/inbox.ts                             # Maps to: A still list, Flow inside one project
    ├── lib/inbox.test.ts
    ├── lib/drafts.ts
    ├── lib/drafts.test.ts
    ├── lib/markdown.ts                          # Maps to: Safe text
    ├── lib/markdown.test.ts
    ├── lib/age.ts
    ├── lib/age.test.ts
    ├── lib/components/InboxGroup.svelte
    ├── lib/components/InboxItem.svelte
    ├── lib/components/NewBar.svelte
    ├── lib/components/ConnectionNote.svelte
    └── routes/
        ├── +layout.svelte                       # the connection note
        ├── +page.svelte                         # Maps to: Inbox page
        ├── page.svelte.test.ts
        ├── decision/[id]/+page.ts
        ├── decision/[id]/+page.svelte           # Maps to: Decision page, Reply
        └── decision/[id]/page.svelte.test.ts
```

### Module: lib
- **Location**: `src/tools/waypoint/adapters/web/frontend/src/lib/api.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/events.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/inbox.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/drafts.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/markdown.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/age.ts`
- **Maps to capability**: Inbox, Decision
- **Responsibility**: All logic of the two pages, as pure functions and small stores, with no markup.
- **Exports**:
  - `reconcile(shown, live)` - the still-list rule: the list to show and the number of new items
  - `nextInProject(shown, handledId)` - the next pending item of the same project, or null
  - `renderMarkdown(text)` - safe HTML
  - `connect(onChange)` - the event stream with its connection state
  - `saveDraft(id, text)`, `loadDraft(id)`, `clearDraft(id)` - the kept reply text
  - `age(created, now)` - the short age text
- **New symbols**: `reconcile`, `nextInProject`, `renderMarkdown`, `connect`, `saveDraft`, `loadDraft`, `clearDraft`

### Module: routes and components
- **Location**: `src/tools/waypoint/adapters/web/frontend/src/routes/+layout.svelte`, `src/tools/waypoint/adapters/web/frontend/src/routes/+page.svelte`, `src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.ts`, `src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte`, `src/tools/waypoint/adapters/web/frontend/src/lib/components/InboxGroup.svelte`, `src/tools/waypoint/adapters/web/frontend/src/lib/components/InboxItem.svelte`, `src/tools/waypoint/adapters/web/frontend/src/lib/components/NewBar.svelte`, `src/tools/waypoint/adapters/web/frontend/src/lib/components/ConnectionNote.svelte`
- **Maps to capability**: Inbox, Decision
- **Responsibility**: Markup and wiring. A page calls the functions of the lib module and holds no rule of its own. Each control has the class "tap" of PRD 00289.
- **Exports**:
  - `InboxGroup`, `InboxItem`, `NewBar`, `ConnectionNote`
- **New symbols**: `InboxGroup`, `InboxItem`, `NewBar`, `ConnectionNote`

### Module: layout test and documents
- **Location**: `src/tools/waypoint/adapters/web/frontend/e2e/layout.spec.ts`, `src/tools/waypoint/adapters/web/frontend/package.json`, `src/tools/waypoint/adapters/web/frontend/package-lock.json`, `docs/source/tools/waypoint.rst`, `CHANGELOG.md`
- **Maps to capability**: Inbox, Decision
- **Responsibility**: The two pages are measured as the shell's pages are, and the documents say what the app does.
- **Exports**:
  - Four more page cases in the layout test.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **lib pure functions**: `inbox.ts`, `markdown.ts`, `drafts.ts`, `age.ts`

### Core Layer (Phase 1)
- **lib api and events**: Depends on [the client of PRD 00289]
- **routes and components**: Depends on [lib]

### Integration Layer (Phase 2)
- **layout test and documents**: Depends on [routes and components]

## Implementation Phases

### Phase 0: Foundation
**Goal**: The rules as tested pure functions.

**Tasks**:
- [ ] Write `lib/inbox.ts` (no deps) - Acceptance: `npx vitest run src/lib/inbox.test.ts` in the frontend folder passes, with tests named "keeps_order_when_new_item_arrives", "marks_gone_item_done_in_place", "updates_revision_in_place", "counts_new_items_without_inserting", "next_in_project_skips_other_projects", "next_in_project_is_null_when_project_is_empty".
- [ ] Add `markdown-it` to the package, and write `lib/markdown.ts`, `lib/drafts.ts` and `lib/age.ts` (no deps) - Acceptance: `npx vitest run src/lib/markdown.test.ts src/lib/drafts.test.ts src/lib/age.test.ts` passes, with tests named "script_tag_is_shown_as_text", "onerror_image_is_shown_as_link_text", "javascript_link_is_not_a_link", "draft_survives_reload", "draft_is_removed_after_success", "age_uses_minutes_hours_days".

**Exit Criteria**: The two test commands pass.

### Phase 1: Core
**Goal**: The two pages work against a mocked API.

**Tasks**:
- [ ] Extend `lib/api.ts` with the inbox, decision and action calls, write `lib/events.ts`, and put `ConnectionNote` into the layout (depends on: Phase 0) - Acceptance: `npx vitest run src/lib/api.test.ts src/lib/events.test.ts` passes, with tests named "changed_request_is_its_own_error", "reconnects_after_loss", "reports_lost_connection", "reads_again_when_connection_is_back".
- [ ] Write the inbox page with `InboxGroup`, `InboxItem` and `NewBar` in place of the placeholder page (depends on: the task above) - Acceptance: `npx vitest run src/routes/page.svelte.test.ts` passes, with tests named "groups_items_under_project_headings", "empty_inbox_says_nothing_needs_you", "new_decision_waits_behind_bar", "change_event_reads_inbox_again", "lost_connection_shows_note".
- [ ] Write the decision page with reply, dismiss, drafts, the changed-request case and the flow (depends on: the task above) - Acceptance: `npx vitest run "src/routes/decision/[id]/page.svelte.test.ts"` passes, with tests named "after_reply_stays_in_project", "after_last_item_returns_to_inbox_at_project", "changed_request_keeps_text_and_says_so", "failed_reply_keeps_text_and_shows_reason", "dismiss_asks_first", "answered_decision_has_no_field", "header_names_repository_and_branch", "question_with_script_tag_runs_no_script".

**Exit Criteria**: `npm test` in the frontend folder passes, with the tap rule test of PRD 00289 still passing.

### Phase 2: Integration
**Goal**: The two pages are measured, and the documents are current.

**Tasks**:
- [ ] Add to `e2e/layout.spec.ts`: an inbox with a title of 120 characters without a space, an empty inbox, a decision with a long word and a code line of 300 characters, and a decision that is answered (depends on: Phase 1) - Acceptance: `npx playwright test --list` in the frontend folder exits 0 and lists a sideways-scroll test and a control-size test for each of the four cases at each width. The run itself needs a browser and happens in CI.
- [ ] Document the inbox, the decision page and what the app keeps on the device in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: Phase 1) - Acceptance: `rg -n -i "inbox" docs/source/tools/waypoint.rst CHANGELOG.md` finds both files.

**Exit Criteria**: `npm test` and `npm run build` in the frontend folder pass, and `uv run --extra waypoint-web pytest -m waypoint` and `uv run pytest tests/dev/test_hatch_build.py` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: two projects with one decision each; the person opens the first and replies → Expected: the inbox shows at the first project's heading, the first item is marked as done, and the decision of the second project is not opened.
- **Edge case**: a new decision arrives while the person reads the inbox → Expected: no item moves; the bar says "1 new"; a tap shows the new list.
- **Edge case**: the agent appends to its question while the person types → Expected: the send is refused once, the page shows the new text and the notice, and the typed text is still in the field.
- **Edge case**: a title of 120 characters without a space, and a question with a code line of 300 characters → Expected: no sideways scroll of the page at 375 px.
- **Error case**: the server is not reachable when the person sends → Expected: the reason is shown, the text stays in the field and on the device, and the note about the connection shows.
- **Error case**: a question that holds a script tag and an image with an error handler → Expected: both are shown as text, and no script runs.

## Risks

- **The keyboard of iOS covers the reply field**: the page follows the visual viewport; no test here has a device, so this is the first point of the person's first run on the phone (the Herdr home intake item for the cutover holds that run).
- **A Markdown library with a fault**: raw HTML is off, the page security policy of PRD 00289 blocks inline script, and the tests hold the two known attack forms.
- **A draft stays on the device after the decision is gone**: a draft is removed when its decision is seen as not pending.
