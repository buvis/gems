# Design: Waypoint 4 of 11, web app shell and login on an iPhone

PRD: `docs/dev/project-management/prds/wip/00289-waypoint-web-shell-v1.md`. `FE` below stands for
`src/tools/waypoint/adapters/web/frontend`.

## Architecture fit

- The WebUI is an adapter of the waypoint tool (hexagonal layout: `adapters/web/`). It talks to
  the server of PRDs 00287 and 00288 over HTTP and holds no rule of the domain.
- The server needs no change. `AppState.build_dir` already points to `FE/build`
  (`src/tools/waypoint/adapters/web/_auth.py:30`), `_serve_app_file` gives a file of the build, and
  `index.html` for each other path (`app.py:53`). `index.html` gets `Cache-Control: no-cache`.
- The response header of the server (`_security.py:32`) sets `frame-ancestors`, `base-uri`,
  `form-action` and `object-src`. The meta tag of the build adds the script, image and connection
  rules. A browser applies both.
- The toolchain is the one of postup. Differences: `index.html` is the fallback page (postup:
  `200.html`), nothing is prerendered, and the page has a security policy.

Facts proven with a throwaway build on 2026-12-28 (the three "unverified library claims" of the PRD
are now verified):

- SvelteKit 3.7.0 takes `csp: { mode: 'hash', directives }` as an option of the `sveltekit()` Vite
  plugin and writes `<meta http-equiv="content-security-policy" ...>` with a `sha256-` source for its
  one inline script into the fallback page of adapter-static 4.0.1.
- With `fallback: 'index.html'` and `prerender = false`, the asset paths in `build/index.html` are
  absolute (`/_app/...`), so a deep path loads them.
- `@playwright/test` 1.66.1 lists tests without a browser. Its WebKit 27.2 also runs in the agent
  sandbox when `PLAYWRIGHT_BROWSERS_PATH` is a writable folder, so the layout test can run before
  CI. `vite preview` must get `--host 127.0.0.1`: without it, it listens on another loopback address
  and Playwright waits until its timeout.
- `npm` needs `--cache <writable folder>` in the sandbox.

## Module placement

New files, all below `FE`:

| File | Content |
|---|---|
| `package.json`, `package-lock.json`, `tsconfig.json`, `vite.config.ts` | toolchain |
| `playwright.config.ts`, `e2e/layout.ts`, `e2e/layout.spec.ts` | layout test |
| `static/manifest.webmanifest`, `static/icon-192.png`, `static/icon-512.png`, `static/apple-touch-icon.png` | home screen |
| `src/app.html`, `src/app.css` | page frame, tokens, base rules |
| `src/lib/api.ts`, `src/lib/api.test.ts` | API client |
| `src/lib/touch-targets.ts`, `src/lib/touch-targets.test.ts` | tap rule |
| `src/lib/components/PageHeader.svelte`, `src/lib/components/Busy.svelte` | components |
| `src/routes/+layout.ts`, `src/routes/+layout.svelte`, `src/routes/layout.svelte.test.ts` | session check |
| `src/routes/+page.svelte` | placeholder first page |
| `src/routes/+error.svelte` | unknown path, with a Back control |
| `src/routes/login/+page.svelte`, `src/routes/login/page.svelte.test.ts` | login page |

Two files are not in the PRD's tree. `+error.svelte`: without it, SvelteKit shows its own page for
an unknown path, which has no Back control, and a home screen app has no browser Back.
`layout.svelte.test.ts`: the session check is new behavior and needs a test.

New files outside `FE`: `tools/lib/gen_waypoint_icons.py`, `tests/dev/test_gen_waypoint_icons.py`.

Edits: `hatch_build.py`, `tests/dev/test_hatch_build.py`, `pyproject.toml`, `.gitignore`,
`.github/workflows/test.yml`, `src/tools/waypoint/manifest.toml`, `CHANGELOG.md`,
`docs/source/tools/waypoint.rst`, `docs/dev/architecture/all-interface-architecture.md`,
`AGENTS.md` (the line that says bim is the only tool with a frontend subtree).

## Interfaces & contracts

### C1. Toolchain

`FE/package.json`: `"name": "waypoint-web"`, `"version": "0.0.1"`, `"private": true`,
`"type": "module"`, `"imports": { "#lib/*": "./src/lib/*" }`, `"engines": { "node": ">=22.17" }`.
Scripts: `dev` = `vite dev`, `build` = `svelte-kit sync && vite build`, `preview` = `vite preview`,
`test` = `vitest run`, `test:e2e` = `playwright test`. Only `devDependencies`, exact versions, the
same as postup's (`@sveltejs/adapter-static` 4.0.1, `@sveltejs/kit` 3.7.0,
`@sveltejs/vite-plugin-svelte` 7.4.0, `@testing-library/svelte` 5.4.2, `jsdom` 31.3.0, `svelte`
5.63.0, `typescript` 6.0.3, `vite` 8.4.1, `vitest` 5.1.2) plus `@playwright/test` 1.66.1. No
coverage package.

`FE/vite.config.ts`, plugins `sveltekit({...})` then `svelteTesting()`:

```ts
sveltekit({
	adapter: adapter({ fallback: 'index.html' }),
	csp: {
		mode: 'hash',
		directives: {
			'default-src': ['self'],
			'script-src': ['self'],
			'style-src': ['self', 'unsafe-inline'],
			'img-src': ['self'],
			'connect-src': ['self'],
			'object-src': ['none'],
			'base-uri': ['none']
		}
	}
})
```

`server.proxy` = `{ '/api': { target: 'http://127.0.0.1:8642', changeOrigin: false } }` (the default
port of `waypoint serve`). `changeOrigin: false` is needed: Vite's short form changes the Host header,
and the origin rule of the server then refuses each POST of the dev page. `test` =
`{ environment: 'jsdom', include: ['src/**/*.test.ts'] }`. `defineConfig` comes from `vitest/config`.

`style-src` has `unsafe-inline` because SvelteKit's client makes an element with a `style`
attribute. It opens no script.

`FE/src/routes/+layout.ts`: `export const ssr = false;` and `export const prerender = false;`.

### C2. Page frame: `FE/src/app.html`

In `<head>`: charset; viewport `width=device-width, initial-scale=1, viewport-fit=cover`;
`<title>Waypoint</title>`; `<link rel="manifest" href="%sveltekit.assets%/manifest.webmanifest" />`;
`<link rel="icon" type="image/png" href="%sveltekit.assets%/icon-192.png" />`;
`<link rel="apple-touch-icon" href="%sveltekit.assets%/apple-touch-icon.png" />`;
`mobile-web-app-capable` = `yes`; `apple-mobile-web-app-capable` = `yes`;
`apple-mobile-web-app-title` = `Waypoint`; `apple-mobile-web-app-status-bar-style` = `default`;
two `theme-color` tags: `#f7f8fa` with `media="(prefers-color-scheme: light)"` and `#0f1720` with
`media="(prefers-color-scheme: dark)"`; then `%sveltekit.head%`. In `<body>`:
`<div class="app">%sveltekit.body%</div>`. No inline script and no inline style.

### C3. Style base: `FE/src/app.css`

Custom properties on `:root`, with a second set in `@media (prefers-color-scheme: dark)`, and
`color-scheme: light dark`:

| Token | Light | Dark |
|---|---|---|
| `--bg` | `#f7f8fa` | `#0f1720` |
| `--surface` | `#ffffff` | `#182330` |
| `--text` | `#14202e` | `#e8edf2` |
| `--muted` | `#52606f` | `#a3b0bd` |
| `--line` | `#7b8794` | `#6b7a89` |
| `--accent` | `#0b5c7a` | `#6cc4e0` |
| `--on-accent` | `#ffffff` | `#0c1a22` |
| `--error` | `#a3262a` | `#ff9d97` |

Rules (later PRDs use these class names):

- `*` has `box-sizing: border-box`. `body` has no margin, `font: 1rem/1.5 system-ui, -apple-system,
  sans-serif`, `overflow-wrap: anywhere`, and `-webkit-text-size-adjust: 100%`.
- `.app`: one flex column, `min-height: 100dvh`, `max-width: 40rem`, centered, padding
  `max(1rem, env(safe-area-inset-<side>))` on each side. `main` inside grows (`flex: 1`) and is a
  flex column itself, with `min-width: 0`.
- `.bottom`: `margin-top: auto`. The main action of a page sits in it.
- `.tap`: `min-width: max(44px, 2.75rem)` and `min-height: max(44px, 2.75rem)`. `a.tap` and
  `button.tap` are also `inline-flex` and centered, because a minimum size has no effect on an
  inline element.
- `input, textarea, select, button`: `font: inherit`, and `font-size: max(16px, 1rem)` (iOS zooms the
  page on a smaller field). A text field is `width: 100%`.
- `pre`: `max-width: 100%`, `overflow-x: auto`. Nothing sets `overflow-x: hidden` on `html`, `body`
  or `.app`: it would hide the fault that the layout test measures.
- `:focus-visible` has an outline in `--accent`. `.main` is the filled button (`--accent`,
  `--on-accent`), full width.
- `.error`: `--error` color. Its text always says what is wrong, so color is never the only sign.
- Sizes in rem. `px` only in the two `max()` floors above, in borders and in outlines.

### C4. API client: `FE/src/lib/api.ts`

```ts
export const LOGIN_PATH = '/login';

export class ApiError extends Error {
	readonly status: number | null; // null: no answer from the server
	constructor(reason: string, status: number | null);
}

export const api: {
	get<T>(path: string): Promise<T>;
	post<T>(path: string, body?: unknown): Promise<T>;
	action<T>(name: string, args: Record<string, unknown>): Promise<T>;
};

/** The page to open after the login: the "next" of the login page's address, or "/". */
export function wantedPage(url: URL): string;
```

`path` is the full path, for example `/api/session`. Rules, in this order:

1. `fetch(path, { method, credentials: 'same-origin' })`; with a body also the header
   `Content-Type: application/json` and `JSON.stringify(body)`.
2. `fetch` rejects, or the body stops before its end: `ApiError('No connection.', null)`.
3. Status 401 and `path` is not `/api/login`: unless `location.pathname` is already `LOGIN_PATH`,
   call `goto` of `$app/navigation` with
   `/login?next=<encodeURIComponent(location.pathname + location.search + location.hash)>` and
   `{ replace: true }` (`replaceState` is the deprecated name in SvelteKit 3), and await it. Then
   throw `ApiError('Log in to go on.', 401)`, so the caller goes on when the login page is open.
4. Another status that is not 2xx: the `error` text of the JSON body when it is a text that is not
   empty, else `The server answered with status <status>.` `ApiError(reason, status)`.
5. Status 204: `undefined`.
6. A 2xx body that is not JSON: `ApiError('The app cannot read the answer of the server.', status)`.

`action(name, args)` posts `args` to `/api/actions/<encodeURIComponent(name)>` and returns the
`metadata` of the envelope. The envelope is the one of PRD 00288 (`_actions.py`, documented in
`waypoint.rst`, "Reply or dismiss over HTTP"): `{success, output, error, info, warnings, metadata}`,
with status 200 for a success and 422 for a failure. The client tests use its documented examples. An
envelope with `success: false` is an `ApiError` with its `error` text,
also when the status is 2xx.

`wantedPage(url)`: resolve `next` against `url.origin`. Give `pathname + search + hash` when `next`
starts with `/`, the result has the same origin, its pathname without slashes at the end is not
`LOGIN_PATH` and its pathname does not start with `//`. Give `/` in each other case, also when `next` is missing or is no valid
address. This stops a link that sends the person to another site after the login (`//host`, `/\host`,
`https://host`, `javascript:`). The last condition is for `/.//host`, `/x/..//host` and
`/%2e//host`: they resolve to the own origin with the pathname `//host`, and that text names another
site when it is resolved again.

### C5. Tap rule: `FE/src/lib/touch-targets.ts`

```ts
/** The controls of a Svelte markup text that lack the class "tap", one line each. */
export function tapFaults(markup: string): string[];
```

- Parses with `parse(markup, { modern: true })` of `svelte/compiler` and walks the whole tree, so a
  control in a block (`{#if}`, `{#each}`, `{#snippet}`) or in a component's children is found, and
  a control in a comment or in a script text is not.
- Controls: the elements `button`, `a`, `input`, `textarea`, `select`. An `input` with the fixed text
  `type="hidden"` and no spread after it is no control (a spread after it can replace the type).
- A control passes when the word `tap` stands in the fixed text of its `class` attribute, also beside
  an expression (`class="tap {kind}"`). `class:tap={x}`, `class={x}`, `class="tap{x}"` and a control
  with only a spread (`<select {...x}>`) are faults: the class can be missing when the page runs. A
  spread after the class (`<button class="tap" {...x}>`) is a fault too, because it can replace the
  class. A spread before the class is good. `class:tap={x}` is a fault also beside a fixed `tap`,
  because it removes the class when `x` is false.
- `<svelte:element>` counts as a control, because its element is not known before the page runs.
- A fault is `line <n>: <button> has no class "tap"`, with the line of the element and its name.

The module is for tests only: no page imports it, so the compiler is not in the build.

The test "each_svelte_file_of_the_app_passes" reads each file with `import.meta.glob` of
`/src/**/*.svelte` (`query: '?raw'`, `import: 'default'`, `eager: true`), expects at least one file,
and compares a map from the file name to its faults with an empty map, so a failure names the file.

### C6. Components

`FE/src/lib/components/PageHeader.svelte`:

```ts
interface Props {
	title: string;
	/** The page of the Back control. Without it there is no Back control. */
	back?: string;
	/** The repository and the branch of the page. */
	place?: { repository: string; branch: string | null } | null;
}
```

A `<header>` with, from top to bottom: a row with the Back link (`<a class="tap" href={back}>Back</a>`,
only with `back`) and the place line (`<p class="place">`, "repository (branch)", or the repository
alone without a branch); then `<h1>{title}</h1>`. The row keeps its height when it is empty, so the
title and the place line have the same position on each page. The place line is one line
that ends with an ellipsis when it is too long, with the full text in the DOM.

`FE/src/lib/components/Busy.svelte`:

```ts
interface Props {
	/** The action. The button is off until its promise settles. */
	run: () => Promise<void>;
	/** 'submit' for the button of a form: the form's submit handler calls start(). Default: 'button'. */
	type?: 'button' | 'submit';
	children: Snippet;
}
export async function start(): Promise<void>;
```

- `<button class="tap main" {type} disabled={running} aria-busy={running}>`. While the action runs,
  the text is "Working..." in place of the children.
- `start()` returns at once while an action runs. It sets `running` before it calls `run`, and resets
  it in `finally`. A click calls `start()` for type `button` only.
- `run` handles its own errors. `start()` hides none.

### C7. Session check: `FE/src/routes/+layout.svelte`

- Imports `app.css`. Renders one `<main>`.
- The path is `page.url.pathname` of `$app/state`. On `LOGIN_PATH` the layout shows the page at once
  and asks nothing.
- On each other path the layout has one of three states:

  | State | Shows | Leaves it |
  |---|---|---|
  | `checking` (start) | `<p role="status">Loading...</p>` | the answer of `GET /api/session` |
  | `in` | the page | the path becomes `LOGIN_PATH`: the state goes back to `checking` |
  | `failed`, with a text | the text with `role="alert"`, and `<Busy run={check}>Try again</Busy>` in `.bottom` | a tap on "Try again", or a change of the path |

- `check()`: `api.get('/api/session')`. Success: `in`. `ApiError` with status 401: `checking` (the
  client has opened the login page). Another error: `failed` with its text. `check()` does not change
  the state before the answer is there, so "Try again" stays on the screen and shows "Working...".
- An effect runs when the path changes. On `LOGIN_PATH` it sets `checking`, so a login that ended
  while the app was open is checked again after the next login. On another path it starts `check()`
  when the state is not `in`; so a move between two pages makes no new check. The path is its only dependency: the state is read and `check()` is called inside
  `untrack`. Without that, a failure would start the effect again, and the app would send requests
  without an end while the server is down.
- The effect starts no second check while one runs (a plain variable, not `$state`).

### C8. Pages

- `+page.svelte`: title "Inbox - Waypoint" (`<svelte:head>`), `<PageHeader title="Inbox" />`,
  `<p>Nothing needs you.</p>`.
- `+error.svelte`: `<PageHeader title="Page not found" back="/" />` and "This address has no page."
  for status 404; else `<PageHeader title="Something went wrong" back="/" />` and
  `page.error.message`.
- `login/+page.svelte`: title "Log in - Waypoint", `<PageHeader title="Log in" back="/" />` (a person
  who has a login and opens `/login` gets home with it; without a login it leads back to this page),
  then in `.bottom`
  a `<form method="post">`:
  - `<label for="token">Token</label>`, and `<input id="token" class="tap" type="password"
    name="password" autocomplete="current-password" autocapitalize="none" spellcheck="false"
    enterkeyhint="go">` bound to component state.
  - the error text: `<p id="login-error" class="error" role="alert">`, tied to the field with
    `aria-describedby`, and `aria-invalid` on the field after a wrong token.
  - `<Busy type="submit" run={logIn} bind:this={button}>Log in</Busy>`. The form's submit handler
    calls `preventDefault()` and `button.start()`, so a tap, the Go key and a password manager take
    one path.
  - `logIn`: clears the error; `api.post('/api/login', { token: token.trim() })`; empties the field;
    `await goto(wantedPage(new URL(location.href)), { replace: true })`. When that `goto` rejects (it
    does for an address that is no page of the app), `await goto('/', { replace: true })`: the person
    is logged in and must not stay on the login page. `ApiError` of the login with status 401: "That
    token is not right." and the field keeps its text. Another `ApiError`: its text.
  - `method="post"` matters: if the handler ever fails to run, the browser must not put the token
    in the address (rule S4 of the discovery).
  - The token goes to no storage, address, cookie or console.

### C9. Home screen

`FE/static/manifest.webmanifest`: `name` and `short_name` "Waypoint", `id` "/", `start_url` "/",
`scope` "/", `display` "standalone", `background_color` and `theme_color` "#f7f8fa", `icons`: the
192 and 512 files with `type` "image/png" and `purpose` "any maskable". The dark theme color comes
from the `theme-color` tag of the page: the manifest has one color only.

`tools/lib/gen_waypoint_icons.py`, standard library only:

```python
ICONS = {"icon-192.png": 192, "icon-512.png": 512, "apple-touch-icon.png": 180}

def draw_icon(size: int) -> bytes: ...           # one PNG file
def find_changed(folder: Path) -> list[str]: ... # names of missing or different icons
def main(arguments: list[str]) -> int: ...       # writes the icons; with --check writes nothing, 1 when one differs
```

- 8-bit RGB without alpha (iOS paints a transparent icon black), a full background of `#0b5c7a`, and
  a white waypoint mark (a map pin with a round hole) inside the middle 80 percent, with smooth edges
  by supersampling.
- `find_changed` compares the chunks, with the image data decompressed. The compressed bytes can
  differ between zlib versions, and that is no change of the icon.

### C10. Layout test

`FE/e2e/layout.ts`:

```ts
export interface Layout {
	/** The number of pixels by which the document is wider than the screen. 0 or less is good. */
	sideways: number;
	/** The visible elements with the class "tap" that are smaller than 44 by 44 px. */
	small: string[];
}
/** Open a page, wait until it shows the text, and measure it. */
export async function checkLayout(page: Page, path: string, text: string): Promise<Layout>;
```

- The third parameter is an addition to the PRD's `checkLayout(page, path)`: without it, the test
  would also accept the "Loading..." text or an error page.
- `sideways` = `document.documentElement.scrollWidth` minus the width of `page.viewportSize()`. Not
  `clientWidth`: a phone engine can widen the layout to fit the content, and the difference would
  then be 0.
- `small` skips an element that is not visible (`checkVisibility()`).

`FE/e2e/layout.spec.ts`: a list `CASES` with one entry for each page, `{ name, path, text, api }`,
where `api` maps a path of the API to its mock answer (`{ status, json }`). Each other API path gets
404. PRDs 00290 and 00296 add entries. For each case two tests: `<name>: no sideways scroll` and
`<name>: each control is 44 px or more`. The cases: `login page` (`/login`, session 401) and `first
page` (`/`, session 200, text "Nothing needs you."). One more test, `a wide element and a small
control are found`, measures a page of its own with both faults, so a measurement that can find
nothing does not pass. And one for the built file: `the page policy allows only the app's own script`
reads the meta tag in the file `build/index.html`, expects `script-src 'self'` with only `sha256-`
sources beside it, `img-src 'self'` and `connect-src 'self'`; then it opens the login page and expects
that a script that the test adds to the page as inline text does not run.

`FE/playwright.config.ts`: `testDir: 'e2e'`, `forbidOnly: !!process.env.CI`, projects `375 by 812`
and `430 by 932`, each with `browserName: 'webkit'`, `isMobile: true`, `hasTouch: true`,
`deviceScaleFactor: 3` and its viewport; `use.baseURL` `http://127.0.0.1:4173`; `webServer.command`
`npx vite preview --host 127.0.0.1 --port 4173 --strictPort` (it serves the build, so a build comes
first) and `webServer.url` `http://127.0.0.1:4173/`.

### C11. Build wiring

- `hatch_build.py`: a third entry of `_FRONTENDS`,
  `(("src", "tools", "waypoint", "adapters", "web", "frontend"), None)`; the docstring and the comment
  name it.
- `tests/dev/test_hatch_build.py`: `WAYPOINT_FRONTEND`, the expected list
  `[BIM_FRONTEND, POSTUP_FRONTEND, WAYPOINT_FRONTEND]`, and a test that each entry's output folder
  (`static/`, or `build/` when there is none) is in the hatch `artifacts` of `pyproject.toml`.
- `pyproject.toml` artifacts: `"src/tools/waypoint/adapters/web/frontend/build/**"`.
- `.gitignore`: `node_modules/`, `build/`, `.svelte-kit/`, `test-results/`, `playwright-report/` below
  `FE`.
- `.github/workflows/test.yml`, job `frontend`: the matrix entry `tool: waypoint` with its directory,
  and after "Test frontend" two steps with `if: matrix.tool == 'waypoint'`: `npx playwright install
  --with-deps webkit` and `npm run test:e2e`.
- `src/tools/waypoint/manifest.toml`: `web = true`.

### C12. Documents

- `all-interface-architecture.md`: line 10 gets "waypoint: CLI+API+WebUI", and "postup:
  CLI+TUI+API+WebUI", because the new non-goal names postup as a WebUI and the line says "everything else:
  CLI". The non-goal "No new WebUI
  surfaces beyond bim serve" is replaced by the text of the PRD's module "documents".
- `waypoint.rst`: the sentences that say there is no page and no login page go. New: what the app is
  today (login and an empty first page, no decisions yet), how to log in on a phone, how to put it on
  the home screen (Safari, Share, Add to Home Screen; log in once more there), what a build without
  the pages shows, and how to work on the frontend.
- `CHANGELOG.md`, `[Unreleased]`, Added: one line for `**waypoint**`.

## Data flow

1. Start on any path: the server gives `index.html`, the app starts, the layout asks
   `GET /api/session` with the cookie. 200: the page shows.
2. 401: the client opens `/login?next=<path>` in place of the current history entry. The person sends
   the token, the server answers 204 with the cookie (`HttpOnly`, so no script reads it), the app
   opens `wantedPage`, and the layout runs its check, which now succeeds.
3. Wrong token: 401 from `/api/login`, which the client does not redirect. The page shows the
   message.
4. The login ends while the app is open (`waypoint token rotate`): the next call gets 401 and step 2
   runs with the current page as `next`.
5. The server is not reachable: "No connection." with "Try again" in the layout, or the text on the
   login page.

## Reuse inventory

- `src/tools/postup/adapters/web/frontend/` (`package.json`, `vite.config.ts`, `tsconfig.json`): the
  model of the toolchain; copy and change as C1 says.
- `src/tools/bim/commands/serve/frontend/src/lib/api.ts`: a client with an envelope type. Not reused:
  it sends the token of `bim serve` in a header, and tools do not import each other.
- `hatch_build.py` `_build_one_frontend`: already builds in place when the static folder is `None`.
- `src/tools/waypoint/adapters/web/app.py`, `_auth.py`: serve the build and the login routes with no
  change.
- `tests/tools/waypoint/adapters/web/test_static.py`: covers the way a build is served.
- `tests/dev/test_hatch_build.py`: extend.
- PNG writer: nothing found, greps tried: `IHDR`, `zlib.crc32`, `struct.pack`, `png` in `tools`,
  `src`, `tests`. Pillow is only in the `morph` extra, and the PRD asks for the standard library.
- Tap rule: nothing found, greps tried: `44px`, `touch`, `min-height`, `svelte/compiler` in the two
  frontends.

## Alternatives considered

1. **Smallest diff: the check in `+layout.ts`, a regular expression for the tap rule, no tests of the
   layout.** Rejected. A redirect in `load` works, but the client must also handle 401 for calls
   after the start, so there would be two redirect rules. A regular expression fails on `>` in
   `onclick={() => ...}`.
2. **Chosen: one redirect rule in `api.ts`, the check in the layout component, the tap rule on the
   syntax tree, measured in WebKit.** The extra size (about 40 lines) buys one place for the redirect
   and a rule that has no false results on real Svelte markup. The Svelte parser is already
   installed.
3. **Token in `localStorage` and a header, as bim.** Rejected by the PRD and by S3 and S4 of the
   discovery: page scripts must not read the login.

`Busy` with an exported `start()` and not a `busy` flag that each page sets: with a flag, each page
must write its own guard against a second press before the next render, and the PRD wants that rule in
the component.

## Risks & edge cases

- **Rollback**: the change adds no data and no state on the server. An installation goes back with the
  previous version of the package. A checkout goes back with `git revert` and the removal of `FE/build`
  (it is not in Git, so a revert leaves it); the server then shows its placeholder page.
- **Owner and observability**: the person runs `waypoint serve` alone. A failure is visible in the
  app (a text for each error) and in the log of the server. The app adds no log.
- **A cookie that the browser does not keep** (HTTP on another host name): the login succeeds, the
  check gets 401, and the login page comes back. It asks only after a tap, so there is no loop.
- **Two calls get 401 at once**: both open the same address. No harm.
- **The keyboard covers the login button**: the Go key of the keyboard submits. The visual viewport
  rule comes with PRD 00290.
- **A long press of a password manager into the form**: takes the submit path, see C8.
- **`svelte/compiler` in jsdom**: when the parser needs Node, the test file sets
  `// @vitest-environment node`.
- **Next change, PRD 00290**: reads data on pages. A page must read after it is mounted and not in a
  `load` function: during a move to another page `location` still has the old address, and a 401
  would keep the wrong page. It also wants Back to return to the old scroll position. `PageHeader`
  gives a plain link, and 00290 can add the behavior there without a change of the props.
- **Next change, PRD 00296**: plan actions need the `warnings` of the envelope. `action` returns
  `metadata` only. 00296 can add a second function or a wider result; no page depends on it before.
- **Next change, tabs at the bottom** (00296): `.app` is a flex column, so a bar can follow `main`.

## Test strategy outline

- `api.test.ts`: the four tests that the PRD names, plus the reason without a JSON body, an answer
  that is not JSON, 204, the action data, no redirect when the login page is already open, and
  `wantedPage` with addresses of other sites. `fetch` and `$app/navigation` are mocked.
- `touch-targets.test.ts`: the three tests that the PRD names, plus controls in blocks and snippets,
  each form that can lose the class, a spread before and after the class, a hidden input and a control
  in a comment.
- `login/page.svelte.test.ts`: the four tests that the PRD names, plus the submit with the Enter path
  (`requestSubmit`), a network failure, and a wanted page that `goto` rejects. "token_is_not_stored" looks at `localStorage`,
  `sessionStorage`, `document.cookie` and `location.href` after a login.
- `layout.svelte.test.ts`: the page is hidden until the check succeeds; no check on the login page;
  a check after the login; the error with "Try again"; a failed check sends no second request by
  itself; the button stays and shows "Working..." during a retry; a login that ends while the app is
  open is checked again after the next login.
- `e2e/layout.spec.ts` in WebKit, in CI and once in the sandbox.
- `tests/dev`: the frontend list, the artifacts, the icons (sizes, `--check`, a changed icon is
  found).
- With a build present: `tests/tools/waypoint` passes, and a real `waypoint serve` in a scratch state
  folder gives `index.html` with the policy and logs in.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 4, non-blocker 7, question 1

- Blockers of dispatch 1, all fixed: a login that ends on an address without a page (C8), `/.//host` as the
  wanted page (C4), the Host header of the dev proxy (C1), a request loop of the session check (C7).
- Non-blockers fixed in the same edit: the deprecated `replaceState`, `webServer.url`, a test of the page
  policy, `svelte:element` and spread in the tap rule, postup in the
  architecture document. Question: `goto` is awaited (C4 rule 3).
- Non-blocker, not taken: a text for a login whose cookie the browser does not keep. No setup of today gives
  this case: the server sets `Secure` only for HTTPS, and a proxy without `X-Forwarded-Proto` gets 403 before.

dispatch 2 (codex): cardinal-sin 0, blocker 3, non-blocker 2, question 2

- Blockers of dispatch 2, all fixed: a spread after the class (C5), a login that ends while the app is open
  (C7), the missing Back control of the login page (C8, now as the PRD says).
- Non-blockers fixed in the same edit: the policy test reads `build/index.html` itself, and the rollback
  names the build folder. Questions answered in the text: the default type of `Busy`, the envelope of 00288.

dispatch 3 (codex): cardinal-sin 0, blocker 2, non-blocker 2, question 0

- Dispatch 3 confirmed each blocker of dispatch 1 and 2 as closed. Its two new blockers are fixed in C5 with
  the rule that it proposed (a spread after `type="hidden"`, `class:tap` beside a fixed class). No open
  blocker. No fourth dispatch looked at these two sentences.
- Non-blocker fixed: `/login/` as the wanted page (C4).
- Non-blocker, open: a session check that is still running when the person goes back to the login page and logs
  in within that time can end with a late 401, which shows the login page once more. The person logs in again;
  nothing is lost.
