---
default_model: opus
model_tier_rationale: cross-cutting build wiring (build hook, wheel, CI) and invented rules of the app base (the tap class, the layout test) that PRDs 00290 and 00296 build on
eligibility: test -e docs/dev/project-management/prds/done/00288-waypoint-serve-decisions-v1.md
---

# Waypoint 4 of 11: web app shell and login on an iPhone

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements W1, W2 and S3 for the device side, and the base of W15 and W16; Discovery Log Q14
holds the person's direction). Builds on PRD 00287 (the server and its login routes). The inbox
and the decision page come with PRD 00290.

## Overview

### Problem Statement

The person uses an iPhone. The server of PRD 00287 has a login and no page. This PRD builds the
shell of the web app: the toolchain, the rules that make each page fit a phone, the login page,
the home screen mode, and the tests that measure the layout. The pages with data come after it,
on a base that is already measured.

### Target Users

- The person, on an iPhone in Safari or as a home screen app. A desktop browser is the second case.
- PRDs 00290 and 00296, which add pages to this shell.

### Success Metrics

- `npm test` in `src/tools/waypoint/adapters/web/frontend` passes.
- The layout test `e2e/layout.spec.ts` passes in CI in WebKit at 375 px and 430 px for the login page and the empty first page.
- A control without the class "tap" fails a test (test "control_without_tap_class_fails").

## Functional Decomposition

### Capability: App base

#### Feature: Toolchain and build
- **Description**: A static Svelte app with the toolchain of the postup frontend, built into the wheel.
- **Inputs**: `src/tools/postup/adapters/web/frontend/package.json` as the model (Svelte 5, SvelteKit with the static adapter, Vite, vitest, TypeScript, npm with a lock file; the configuration is in `vite.config.ts`).
- **Outputs**: `npm run build` writes `build/` with `index.html` as the fallback page of each path. The gems build hook builds it; the wheel ships it; the server of PRD 00287 gives it.
- **Behavior**: One more development dependency: `@playwright/test` (unverified library claim). No dependency loads anything from another host at run time: no web font, no remote script, no remote image.

#### Feature: iPhone first
- **Description**: The pages are made for Safari on an iPhone in portrait, 375 to 430 px wide.
- **Inputs**: Each page.
- **Outputs**: One column; no sideways scroll; each control at least 44 px in both directions; input text of 16 px or more; the main action of a page at the bottom, in reach of the thumb; padding for the safe areas of the screen.
- **Behavior**: The viewport meta tag has `viewport-fit=cover`. Sizes use rem units, colors follow `prefers-color-scheme`, and a state is never shown by color alone. Long words and code blocks wrap or scroll inside their own box. The system font stack is used. On a wider screen the same column is centered with a maximum width.

#### Feature: Tap rule
- **Description**: One class makes a control large enough, and a test finds a control without it.
- **Inputs**: Each `.svelte` file below `src/` of the frontend.
- **Outputs**: A list of controls (button, link, input, text area, select) that lack the class "tap".
- **Behavior**: The class sets a minimum width and height of 44 px. The rule is one exported function from a markup text to the list of faults; the test runs it on each file and expects an empty list.

#### Feature: Page security policy
- **Description**: The built page runs only the app's own script.
- **Inputs**: SvelteKit's csp setting in hash mode (unverified library claim), in `vite.config.ts`.
- **Outputs**: A `Content-Security-Policy` meta tag in `build/index.html`: scripts from the app itself only, no inline script without a hash, images and connections from the app's own origin only.
- **Behavior**: Checked on the built file.

#### Feature: Home screen app
- **Description**: The app can be put on the home screen and runs there without browser bars.
- **Inputs**: `static/manifest.webmanifest`, the icons, the Apple meta tags in `src/app.html`.
- **Outputs**: `display: standalone`, the name "Waypoint", theme colors for light and dark, and icons of 192, 512 and 180 px.
- **Behavior**: The icons are plain PNG files made once by `tools/lib/gen_waypoint_icons.py` with the standard library, and committed. Each page except the first has its own Back control (the component `PageHeader`), because this mode has no browser Back.

### Capability: Login

#### Feature: API client
- **Description**: One place for each call to the server.
- **Inputs**: A path, a method and a body.
- **Outputs**: The parsed answer, or an error with its reason. For an action: the envelope's data, or an error with the envelope's error text.
- **Behavior**: Each call sends the cookie (same origin). An answer 401 from a route other than the login leads to the login page and keeps the page that the person wanted. A network failure is an error with the words "No connection."

#### Feature: Login page
- **Description**: The one page without a login.
- **Inputs**: The token, in a password field that a password manager can fill.
- **Outputs**: `POST /api/login`; then the page that the person wanted, else the first page. A wrong token shows "That token is not right."
- **Behavior**: The app's start asks `GET /api/session`; without a login it shows this page. The token is kept in no storage of the page. The first page is a placeholder in this PRD: the header and the words "Nothing needs you."

### Capability: Measured layout

#### Feature: Layout test in WebKit
- **Description**: The rules of "iPhone first" are measured in the engine of Safari.
- **Inputs**: `e2e/layout.spec.ts` with a helper that later PRDs call for their pages; the API is answered by route mocks.
- **Outputs**: For each page and each of the sizes 375 by 812 and 430 by 932: no sideways scroll of the document, and each element with the class "tap" at least 44 px wide and high.
- **Behavior**: The run needs a WebKit browser; it happens in CI. A developer machine without the browser can list the tests.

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
├── e2e/layout.ts                                # the helper for each page
├── static/manifest.webmanifest
├── static/icon-192.png
├── static/icon-512.png
├── static/apple-touch-icon.png
└── src/
    ├── app.html
    ├── app.css
    ├── lib/api.ts                               # Maps to: API client
    ├── lib/api.test.ts
    ├── lib/touch-targets.ts                     # Maps to: Tap rule
    ├── lib/touch-targets.test.ts
    ├── lib/components/PageHeader.svelte
    ├── lib/components/Busy.svelte
    └── routes/
        ├── +layout.ts
        ├── +layout.svelte
        ├── +page.svelte                         # the placeholder first page
        ├── login/+page.svelte                   # Maps to: Login page
        └── login/page.svelte.test.ts
```

### Module: lib
- **Location**: `src/tools/waypoint/adapters/web/frontend/src/lib/api.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/touch-targets.ts`
- **Maps to capability**: Login, App base
- **Responsibility**: Logic with no markup.
- **Exports**:
  - `api` - `get(path)`, `post(path, body)`, `action(name, args)`
  - `tapFaults(markup)` - the controls without the class
- **New symbols**: `tapFaults`

### Module: routes and components
- **Location**: `src/tools/waypoint/adapters/web/frontend/src/app.html`, `src/tools/waypoint/adapters/web/frontend/src/app.css`, `src/tools/waypoint/adapters/web/frontend/src/routes/+layout.ts`, `src/tools/waypoint/adapters/web/frontend/src/routes/+layout.svelte`, `src/tools/waypoint/adapters/web/frontend/src/routes/+page.svelte`, `src/tools/waypoint/adapters/web/frontend/src/routes/login/+page.svelte`, `src/tools/waypoint/adapters/web/frontend/src/lib/components/PageHeader.svelte`, `src/tools/waypoint/adapters/web/frontend/src/lib/components/Busy.svelte`
- **Maps to capability**: App base, Login
- **Responsibility**: Markup and wiring. A page calls the functions of the lib module and holds no rule of its own.
- **Exports**:
  - `PageHeader` - the header of each page: a Back control (absent on the first page), and a line for repository and branch that later pages fill, always in the same position
  - `Busy` - a button that shows that its action runs and cannot be pressed twice
- **New symbols**: `PageHeader`, `Busy`

### Module: build wiring
- **Location**: `hatch_build.py`, `tests/dev/test_hatch_build.py`, `pyproject.toml`, `.gitignore`, `.github/workflows/test.yml`, `src/tools/waypoint/manifest.toml`, `tools/lib/gen_waypoint_icons.py`, `src/tools/waypoint/adapters/web/frontend/package.json`, `src/tools/waypoint/adapters/web/frontend/package-lock.json`, `src/tools/waypoint/adapters/web/frontend/tsconfig.json`, `src/tools/waypoint/adapters/web/frontend/vite.config.ts`, `src/tools/waypoint/adapters/web/frontend/playwright.config.ts`, `src/tools/waypoint/adapters/web/frontend/e2e/layout.spec.ts`, `src/tools/waypoint/adapters/web/frontend/e2e/layout.ts`, `src/tools/waypoint/adapters/web/frontend/static/manifest.webmanifest`
- **Maps to capability**: App base, Measured layout
- **Responsibility**: The frontend is built, tested and shipped as the two existing frontends are.
- **Exports**:
  - The entry for this frontend in `_FRONTENDS`, served in place as postup's is (no copy to a static folder).
  - `checkLayout(page, path)` in `e2e/layout.ts` - the two measurements for one page
- **New symbols**: `checkLayout`

### Module: documents
- **Location**: `docs/dev/architecture/all-interface-architecture.md`, `docs/source/tools/waypoint.rst`, `CHANGELOG.md`
- **Maps to capability**: App base
- **Responsibility**: The recorded rules agree with what is built.
- **Exports**:
  - In the architecture document: waypoint in the list of interface sets (CLI, API, WebUI), and the non-goal "No new WebUI surfaces beyond bim serve" replaced by: "WebUI surfaces are bim serve, postup serve and waypoint serve (waypoint: the person's request of 2026-12-27, intake 00286). A further one needs its own recorded decision. bim's WebUI auth remains the 00042 local-token model; waypoint has its own login (PRD 00287)."

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **toolchain**: the package, the configuration, an app that builds

### Core Layer (Phase 1)
- **lib**: Depends on [toolchain]
- **routes and components**: Depends on [lib]

### Integration Layer (Phase 2)
- **build wiring**: Depends on [routes and components]
- **layout test**: Depends on [routes and components]
- **documents**: Depends on [build wiring]

## Implementation Phases

### Phase 0: Foundation
**Goal**: An app that builds, with the base rules in its style sheet.

**Tasks**:
- [ ] Make the frontend package from the postup model with the placeholder first page, `src/app.html` with the viewport and Apple meta tags, `src/app.css` with the "tap" class and the safe-area padding, and the csp setting in hash mode in `vite.config.ts` (no deps) - Acceptance: in the frontend folder, `npm ci` and `npm run build` exit 0, `build/index.html` exists, `rg -c -i "content-security-policy" build/index.html` prints 1 (SvelteKit writes the name in lower case), and `rg -c "viewport-fit=cover" build/index.html` prints 1.

**Exit Criteria**: The build passes.

### Phase 1: Core
**Goal**: A person can log in, and the tap rule is a test.

**Tasks**:
- [ ] Write `lib/api.ts` (depends on: Phase 0) - Acceptance: `npx vitest run src/lib/api.test.ts` passes, with tests named "unauthorized_leads_to_login", "login_route_401_does_not_redirect", "failed_envelope_is_an_error_with_its_reason", "network_failure_says_no_connection".
- [ ] Write `PageHeader`, `Busy`, the layout with the session check, and the login page (depends on: the task above) - Acceptance: `npx vitest run src/routes/login/page.svelte.test.ts` passes, with tests named "wrong_token_shows_message", "token_is_not_stored", "after_login_opens_wanted_page", "busy_button_cannot_be_pressed_twice".
- [ ] Write `lib/touch-targets.ts` and its test (depends on: the task above) - Acceptance: `npx vitest run src/lib/touch-targets.test.ts` passes, with tests named "control_without_tap_class_fails", "control_with_tap_class_passes", "each_svelte_file_of_the_app_passes".

**Exit Criteria**: `npm test` in the frontend folder passes.

### Phase 2: Integration
**Goal**: The app ships in the wheel, and its layout is measured in WebKit.

**Tasks**:
- [ ] Add the frontend to `_FRONTENDS` in `hatch_build.py`, to `tests/dev/test_hatch_build.py`, to the hatch artifacts in `pyproject.toml`, to `.gitignore` and to the frontend matrix of `.github/workflows/test.yml`; set `web = true` in `manifest.toml` (depends on: Phase 1) - Acceptance: `uv run pytest tests/dev/test_hatch_build.py` passes, and `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_static.py` still passes with the build present.
- [ ] Write `static/manifest.webmanifest`, write `tools/lib/gen_waypoint_icons.py`, run it once and commit the three icons (depends on: Phase 1) - Acceptance: `uv run python tools/lib/gen_waypoint_icons.py --check` exits 0 (the committed icons equal its output), and `build/manifest.webmanifest` exists after a build.
- [ ] Write `playwright.config.ts`, `e2e/layout.ts` and `e2e/layout.spec.ts` (WebKit; 375 by 812 and 430 by 932; the login page and the placeholder first page; the API answered by route mocks), add the script `test:e2e` to `package.json`, and add a CI step that installs WebKit and runs it (depends on: Phase 1) - Acceptance: `npx playwright test --list` in the frontend folder exits 0 and lists a sideways-scroll test and a control-size test for each of the two pages at each width, and `rg -n "test:e2e" .github/workflows/test.yml` finds a line. The run itself needs a browser and happens in CI.
- [ ] Change `docs/dev/architecture/all-interface-architecture.md` as the Module "documents" says, document the app, the login and the home screen step in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: the first task of this phase) - Acceptance: `rg -c "No new WebUI surfaces beyond bim serve" docs/dev/architecture/all-interface-architecture.md` finds nothing, and `rg -n "waypoint" docs/dev/architecture/all-interface-architecture.md` finds two lines or more.

**Exit Criteria**: `npm test` and `npm run build` in the frontend folder pass, and `uv run --extra waypoint-web pytest -m waypoint` and `uv run pytest tests/dev/test_hatch_build.py` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: the person opens the app without a login, types the token → Expected: the login page, then the first page; the token is in no storage.
- **Edge case**: the person opens a deep link without a login → Expected: the login page, then that page.
- **Edge case**: the login page at 375 px with the keyboard's field of 16 px → Expected: no sideways scroll, each control 44 px or more.
- **Error case**: a wrong token → Expected: "That token is not right.", the field stays, and no redirect loop.
- **Error case**: a new control without the class "tap" in a page → Expected: the unit test fails and names the file.

## Risks

- **The layout test needs a browser that a developer machine may not have**: it runs in CI; locally the tap rule test and the unit tests stand in.
- **A home screen app keeps a login of its own**: the person logs in once more there; the cookie lasts 400 days.
- **The check on a real iPhone is outside this PRD**: no test here has a device; the Herdr home intake item for the cutover holds the person's first run on the phone.
- **The build hook slows each wheel build**: the same cost as each of the two existing frontends.
