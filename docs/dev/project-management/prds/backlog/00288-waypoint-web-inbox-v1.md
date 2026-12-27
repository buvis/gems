---
default_model: opus
model_tier_rationale: invented behavior - the still-list rule and the flow rule have no source expression, and the interface quality is the deliverable
eligibility: test -e docs/dev/project-management/prds/done/00287-waypoint-serve-core-v1.md
---

# Waypoint 3 of 8: web app, inbox and decisions on an iPhone

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements W1, W2, W4, W6 to W9, W14 to W16, for decisions; Discovery Log Q14 holds the
person's direction). Builds on PRD 00287. After this PRD the person can answer agents from the
phone. Projects and plans come with PRD 00293.

## Overview

### Problem Statement

The person answers agents' questions only at the computer. Away from it the questions wait. The
person uses an iPhone, wants a view that is actionable like an inbox, and gets tired when a view
jumps between unrelated sessions. PRD 00287 serves the decisions over HTTP. This PRD is the app
that the phone shows.

### Target Users

The person, on an iPhone in Safari or as a home screen app, many short visits a day. A desktop
browser is the second case.

### Success Metrics

- `npm test` in `src/tools/waypoint/adapters/web/frontend` passes.
- The layout test `e2e/layout.spec.ts` passes in CI in WebKit at 375 px and 430 px.
- After a reply, the app shows the next decision of the same project or the inbox at that project, never a decision of another project (test "after_reply_stays_in_project").
- The person's check, not part of the unattended run: a decision answered on the iPhone, and the agent goes on.

## Functional Decomposition

### Capability: App base

#### Feature: Toolchain and build
- **Description**: A static Svelte app with the toolchain of the postup frontend, built into the wheel.
- **Inputs**: `src/tools/postup/adapters/web/frontend/package.json` as the model (Svelte 5, SvelteKit with the static adapter, Vite, vitest, TypeScript, npm with a lock file; the configuration is in `vite.config.ts`).
- **Outputs**: `npm run build` writes `build/` with `index.html` as the fallback page of each path. The gems build hook builds it; the wheel ships it.
- **Behavior**: Two more development dependencies: `markdown-it` (unverified library claim) and `@playwright/test` (unverified library claim). No dependency loads anything from another host at run time: no web font, no remote script, no remote image.

#### Feature: iPhone first
- **Description**: The pages are made for Safari on an iPhone in portrait, 375 to 430 px wide.
- **Inputs**: Each page.
- **Outputs**: One column; no sideways scroll; each control at least 44 px in both directions; input text of 16 px or more; the main action of a page at the bottom, in reach of the thumb; padding for the safe areas of the screen.
- **Behavior**: The viewport meta tag has `viewport-fit=cover`. Sizes use rem units, colors follow `prefers-color-scheme`, and a state is never shown by color alone. Long words and code blocks wrap or scroll inside their own box. The system font stack is used. On a wider screen the same column is centered with a maximum width.

#### Feature: Home screen app
- **Description**: The app can be put on the home screen and runs there without browser bars.
- **Inputs**: `static/manifest.webmanifest`, the icons, the Apple meta tags in `src/app.html`.
- **Outputs**: `display: standalone`, a name, theme colors for light and dark, and icons of 192, 512 and 180 px.
- **Behavior**: The icons are plain PNG files made once by `tools/lib/gen_waypoint_icons.py` with the standard library, and committed. Each page except the inbox has its own Back control, because this mode has no browser Back.

#### Feature: Login page
- **Description**: The one page without a login.
- **Inputs**: The token, in a password field that a password manager can fill.
- **Outputs**: `POST /api/login`; then the inbox. A wrong token shows "That token is not right."
- **Behavior**: Each API answer 401 leads here. The token is kept in no storage of the page.

### Capability: Inbox

#### Feature: Inbox page
- **Description**: The first page: what needs the person, under project headings.
- **Inputs**: `GET /api/inbox`.
- **Outputs**: For each group a heading with repository and branch; for each item its kind, title and age ("12 min", "3 h", "2 d"). An empty inbox says "Nothing needs you."
- **Behavior**: A heading stays at the top of the screen while its items scroll. The page title shows the count.

#### Feature: A still list
- **Description**: The list does not move under the reader.
- **Inputs**: The list on the screen, and a newer list from the server.
- **Outputs**: The list on the screen in its old order, with: an item that is gone marked as done and without action; an item with a new revision updated in its place; items that are new counted in a bar ("2 new") and not inserted.
- **Behavior**: A tap on the bar replaces the list with the newer one. A fresh visit of the page shows the newer list. This rule is one pure function.

#### Feature: Live changes
- **Description**: The app follows the server.
- **Inputs**: `GET /api/events`.
- **Outputs**: On `change`, the app reads the inbox again and applies the still-list rule, within 5 seconds of the change. While the connection is lost, each page says "No connection. Trying again."
- **Behavior**: The connection is opened again by itself. When it is back, the app reads again.

### Capability: Decision

#### Feature: Decision page
- **Description**: One question with all that the person needs to answer it.
- **Inputs**: `GET /api/decisions/<id>`.
- **Outputs**: At the top, in the same position on each page of the app, repository and branch. Then the title, the age, the question and each follow-up as formatted text. At the bottom a reply field with Reply and Dismiss.
- **Behavior**: The reply field and its buttons stay above the keyboard (the page follows the browser's visual viewport). Dismiss asks "Dismiss this question? The agent gets no answer." before it acts. A decision that is no longer pending shows its state and no field.

#### Feature: Reply
- **Description**: The answer reaches the agent, and a failure loses nothing.
- **Inputs**: The text; the revision that the page shows.
- **Outputs**: `POST /api/actions/decision_reply`. On success, the flow below. On 422 because the request changed: the page reads the decision again, shows "The agent added to its question. Read it, then send again." and keeps the text. On each other failure: the reason, and the text stays.
- **Behavior**: The text is kept on the device (`localStorage`, one key for each decision) from the first key press until a success. Each action shows that it runs until the answer is there, and its button cannot be pressed twice.

#### Feature: Flow inside one project
- **Description**: After an action the person stays in the same project.
- **Inputs**: The project of the handled item; the list that the inbox last showed.
- **Outputs**: The next pending decision of the same project, or, when there is none, the inbox scrolled to the heading of that project.
- **Behavior**: The app never opens an item of another project by itself. Back from a decision returns to the inbox at the scroll position that the person left.

#### Feature: Safe text
- **Description**: Text that an agent wrote never runs as code.
- **Inputs**: A question, a follow-up, a title.
- **Outputs**: Markdown as HTML with raw HTML shown as text; links only for `http` and `https`, opened in a new tab with `rel="noopener noreferrer"`; an image shown as its link text.
- **Behavior**: The Markdown library runs with its HTML option off. The built `index.html` carries a content security policy from SvelteKit's csp setting in hash mode (unverified library claim): scripts from the app itself only, no inline script without a hash, images and connections from the app's own origin only.

## Structural Decomposition

### Repository Structure

```
hatch_build.py                                   # third frontend
tests/dev/test_hatch_build.py                    # the pinned list of frontends
pyproject.toml                                   # artifacts: the build folder
.gitignore                                       # node_modules, build, .svelte-kit of the frontend
.github/workflows/test.yml                       # frontend matrix entry, and the layout test
CHANGELOG.md
docs/source/tools/waypoint.rst
docs/dev/architecture/all-interface-architecture.md
tools/lib/gen_waypoint_icons.py
src/tools/waypoint/manifest.toml                 # web = true
src/tools/waypoint/adapters/web/frontend/
├── package.json
├── package-lock.json
├── tsconfig.json
├── vite.config.ts
├── playwright.config.ts
├── e2e/layout.spec.ts
├── static/manifest.webmanifest
├── static/icon-192.png
├── static/icon-512.png
├── static/apple-touch-icon.png
└── src/
    ├── app.html
    ├── app.css
    ├── lib/api.ts                               # Maps to: Login page, Reply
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
    ├── lib/touch-targets.test.ts
    ├── lib/components/PageHeader.svelte
    ├── lib/components/InboxGroup.svelte
    ├── lib/components/InboxItem.svelte
    ├── lib/components/NewBar.svelte
    ├── lib/components/Busy.svelte
    ├── lib/components/ConnectionNote.svelte
    └── routes/
        ├── +layout.ts
        ├── +layout.svelte
        ├── +page.svelte                         # Maps to: Inbox page
        ├── page.svelte.test.ts
        ├── login/+page.svelte
        ├── login/page.svelte.test.ts
        ├── decision/[id]/+page.ts
        ├── decision/[id]/+page.svelte           # Maps to: Decision page
        └── decision/[id]/page.svelte.test.ts
```

### Module: lib
- **Location**: `src/tools/waypoint/adapters/web/frontend/src/lib/api.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/events.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/inbox.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/drafts.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/markdown.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/age.ts`
- **Maps to capability**: Inbox, Decision
- **Responsibility**: All logic of the app, as pure functions and small stores, with no markup.
- **Exports**:
  - `reconcile(shown, live)` - the still-list rule: the list to show and the number of new items
  - `nextInProject(shown, handledId)` - the next pending item of the same project, or null
  - `renderMarkdown(text)` - safe HTML
  - `api` - typed calls; checks the HTTP state and the envelope's `success`; a 401 leads to the login page
  - `connect(onChange)` - the event stream with its connection state
- **New symbols**: `reconcile`, `nextInProject`, `renderMarkdown`, `connect`

### Module: routes and components
- **Location**: `src/tools/waypoint/adapters/web/frontend/src/routes/+layout.ts`, `src/tools/waypoint/adapters/web/frontend/src/routes/+layout.svelte`, `src/tools/waypoint/adapters/web/frontend/src/routes/+page.svelte`, `src/tools/waypoint/adapters/web/frontend/src/routes/login/+page.svelte`, `src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.ts`, `src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte`, and the six files in `src/tools/waypoint/adapters/web/frontend/src/lib/components/` that the tree names
- **Maps to capability**: App base, Inbox, Decision
- **Responsibility**: Markup and wiring. A page calls the functions of `lib` and holds no rule of its own.
- **Exports**:
  - Each control is a button, a link, an input or a text area with the class `tap` (44 px minimum), so that one test can check all of them.
- **New symbols**: `tap`, `PageHeader`, `InboxGroup`, `InboxItem`, `NewBar`, `Busy`, `ConnectionNote`

### Module: build wiring
- **Location**: `hatch_build.py`, `tests/dev/test_hatch_build.py`, `pyproject.toml`, `.gitignore`, `.github/workflows/test.yml`, `src/tools/waypoint/manifest.toml`, `tools/lib/gen_waypoint_icons.py`
- **Maps to capability**: App base
- **Responsibility**: The frontend is built, tested and shipped as the two existing frontends are.
- **Exports**:
  - The entry for this frontend in `_FRONTENDS`, served in place as postup's is (no copy to a static folder).

### Module: documents
- **Location**: `docs/dev/architecture/all-interface-architecture.md`, `docs/source/tools/waypoint.rst`, `CHANGELOG.md`
- **Maps to capability**: App base
- **Responsibility**: The recorded rules agree with what is built.
- **Exports**:
  - In the architecture document: waypoint in the list of interface sets (CLI, API, WebUI), and the non-goal "No new WebUI surfaces beyond bim serve" replaced by: "WebUI surfaces are bim serve, postup serve and waypoint serve (waypoint: the person's request of 2026-12-27, intake 00286). A further one needs its own recorded decision. bim's WebUI auth remains the 00042 local-token model; waypoint has its own login (PRD 00287)."

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **toolchain**: the package, the configuration, an empty app that builds
- **lib pure functions**: `inbox.ts`, `markdown.ts`, `drafts.ts`, `age.ts`

### Core Layer (Phase 1)
- **lib api and events**: Depends on [toolchain]
- **components**: Depends on [toolchain]
- **routes**: Depends on [lib, components]

### Integration Layer (Phase 2)
- **build wiring**: Depends on [routes]
- **layout test**: Depends on [routes]
- **documents**: Depends on [build wiring]

## Implementation Phases

### Phase 0: Foundation
**Goal**: An app that builds, and the rules as tested pure functions.

**Tasks**:
- [ ] Make the frontend package from the postup model with an empty inbox page, `src/app.html` with the viewport and Apple meta tags, and `src/app.css` with the `tap` class and the safe-area padding (no deps) - Acceptance: `npm ci` and `npm run build` in the frontend folder exit 0, and `build/index.html` exists.
- [ ] Write `lib/inbox.ts` (no deps) - Acceptance: `npx vitest run src/lib/inbox.test.ts` passes, with tests named "keeps_order_when_new_item_arrives", "marks_gone_item_done_in_place", "updates_revision_in_place", "counts_new_items_without_inserting", "next_in_project_skips_other_projects", "next_in_project_is_null_when_project_is_empty".
- [ ] Write `lib/markdown.ts`, `lib/drafts.ts` and `lib/age.ts` (no deps) - Acceptance: `npx vitest run src/lib/markdown.test.ts src/lib/drafts.test.ts src/lib/age.test.ts` passes, with tests named "script_tag_is_shown_as_text", "onerror_image_is_shown_as_link_text", "javascript_link_is_not_a_link", "draft_survives_reload", "draft_is_removed_after_success".

**Exit Criteria**: The build and the three test commands pass.

### Phase 1: Core
**Goal**: The three pages work against a mocked API.

**Tasks**:
- [ ] Write `lib/api.ts` and `lib/events.ts` (depends on: Phase 0) - Acceptance: `npx vitest run src/lib/api.test.ts src/lib/events.test.ts` passes, with tests named "unauthorized_leads_to_login", "failed_envelope_is_an_error_with_its_reason", "reconnects_after_loss", "reports_lost_connection".
- [ ] Write the login page and the layout with the session check and `ConnectionNote` (depends on: the task above) - Acceptance: `npx vitest run src/routes/login/page.svelte.test.ts` passes, with tests named "wrong_token_shows_message", "token_is_not_stored".
- [ ] Write the inbox page with `InboxGroup`, `InboxItem`, `NewBar` and `PageHeader` (depends on: the first task of this phase) - Acceptance: `npx vitest run src/routes/page.svelte.test.ts` passes, with tests named "groups_items_under_project_headings", "empty_inbox_says_nothing_needs_you", "new_decision_waits_behind_bar", "change_event_reads_inbox_again".
- [ ] Write the decision page with reply, dismiss, drafts, the changed-request case and the flow (depends on: the task above) - Acceptance: `npx vitest run "src/routes/decision/[id]/page.svelte.test.ts"` passes, with tests named "after_reply_stays_in_project", "after_last_item_returns_to_inbox_at_project", "changed_request_keeps_text_and_says_so", "failed_reply_keeps_text_and_shows_reason", "dismiss_asks_first", "busy_button_cannot_be_pressed_twice", "header_names_repository_and_branch".
- [ ] Write `lib/touch-targets.test.ts`: it reads each `.svelte` file of the app and fails on a control without the `tap` class (depends on: the two tasks above) - Acceptance: `npx vitest run src/lib/touch-targets.test.ts` passes, and fails when the class is removed from one button (checked once by hand of the implementer, then restored).

**Exit Criteria**: `npm test` in the frontend folder passes.

### Phase 2: Integration
**Goal**: The app ships in the wheel, and its layout is measured in WebKit.

**Tasks**:
- [ ] Add the frontend to `_FRONTENDS` in `hatch_build.py`, to `tests/dev/test_hatch_build.py`, to the hatch artifacts in `pyproject.toml`, to `.gitignore` and to the frontend matrix of `.github/workflows/test.yml`; set `web = true` in `manifest.toml` (depends on: Phase 1) - Acceptance: `uv run pytest tests/dev/test_hatch_build.py` passes, and `uv run pytest tests/tools/waypoint/adapters/web/test_static.py` still passes with the build present.
- [ ] Write `static/manifest.webmanifest`, write `tools/lib/gen_waypoint_icons.py`, run it once and commit the three icons (depends on: Phase 1) - Acceptance: `uv run python tools/lib/gen_waypoint_icons.py --check` exits 0 (the committed icons equal its output), and `build/manifest.webmanifest` exists after a build.
- [ ] Set SvelteKit's csp setting to hash mode in `vite.config.ts` (depends on: Phase 1) - Acceptance: `rg -c "Content-Security-Policy" build/index.html` in the frontend folder prints 1 after a build, and `rg -c "unsafe-inline" build/index.html` finds no script rule with it.
- [ ] Write `playwright.config.ts` and `e2e/layout.spec.ts` (WebKit; 375 by 812 and 430 by 932; the login page, an inbox with long titles, an empty inbox, a decision with a long word and a code block; the API answered by route mocks), add the script `test:e2e` to `package.json`, and add a CI step that installs WebKit and runs it (depends on: Phase 1) - Acceptance: `npx playwright test --list` in the frontend folder exits 0 and lists a sideways-scroll test and a control-size test for each page and width. The run itself needs a browser and happens in CI.
- [ ] Change `docs/dev/architecture/all-interface-architecture.md` as the Module "documents" says, document the app and the home screen step in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: the first task of this phase) - Acceptance: `rg -c "No new WebUI surfaces beyond bim serve" docs/dev/architecture/all-interface-architecture.md` finds nothing, and `rg -n "waypoint" docs/dev/architecture/all-interface-architecture.md` finds two lines or more.

**Exit Criteria**: `npm test` and `npm run build` in the frontend folder pass, and `uv run pytest -m waypoint` and `uv run pytest tests/dev/test_hatch_build.py` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: two projects with one decision each; the person opens the first and replies → Expected: the inbox shows at the first project's heading, the first item is marked as done, and the decision of the second project is not opened.
- **Edge case**: a new decision arrives while the person reads the inbox → Expected: no item moves; the bar says "1 new"; a tap shows the new list.
- **Edge case**: the agent appends to its question while the person types → Expected: the send is refused once, the page shows the new text and the notice, and the typed text is still in the field.
- **Edge case**: a title of 120 characters without a space, and a question with a code line of 300 characters → Expected: no sideways scroll of the page at 375 px.
- **Error case**: the server is not reachable when the person sends → Expected: the reason is shown, the text stays in the field and on the device, and the note about the connection shows.
- **Error case**: a question that holds a script tag and an image with an error handler → Expected: both are shown as text, and no script runs.

## Risks

- **The keyboard of iOS covers the reply field**: the page follows the visual viewport; this cannot be tested without a device, so it is the first thing in the person's check.
- **A home screen app keeps a login of its own**: the person logs in once more there; the cookie lasts 400 days.
- **The layout test needs a browser that a developer machine may not have**: it runs in CI; locally the rule test of the `tap` class and the unit tests stand in.
- **A Markdown library with a fault**: raw HTML is off, the content security policy blocks inline script, and the tests hold the two known attack forms.
