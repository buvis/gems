# Discovery: Waypoint, worktree plans and decisions as a gems tool with a web view

## Classification

Depth: comprehensive | Date: 2026-12-27

Source: `idea.md` beside this file.

Why comprehensive: the scope crosses two repositories and three languages, it ports about 2,600
lines that five programs use, and it adds a network server that can change plans and answer
agents.

Words used here. A **worktree plan** is the file
`docs/dev/project-management/plans/next-<branch>.md` of a checkout: a Markdown list of steps
(the taxonomy calls these steps an Itinerary). A **project** is one checkout: a repository with
one branch, in its main folder or in a worktree. A **decision** is a question that an agent puts
to the person and that waits for a reply (the taxonomy calls the signal a Squawk). The **inbox**
is the list of all items that need the person. The **person** is the owner of the machine. The
**agent sandbox** is the macOS Seatbelt profile that `~/bin/run-agent` starts each coding agent
in.

## Problem

The person runs many agent sessions in Git worktrees. Each worktree has a plan, and agents put
their questions into a decision inbox. Only the Herdr desktop app shows both, so the work is
visible and answerable only at the computer. Away from it, the person has a phone list over SSH
(`wicket`) that shows one plan at a time in 51 columns and has no decisions at all. Long
questions are hard to read there, nobody answers them, and the agents wait. Nothing alerts the
phone when a decision waits (Herdr's pager knows agent states only). The person also loses
energy each time the view jumps from one unrelated session to another. The logic lives inside a
Herdr mod in JavaScript, with a byte copy in a second mod and three Node programs that load it
through import hooks, so no other program can use it. If nothing changes, each hour away from
the desk is an hour in which blocked sessions do nothing.

## Requirements

### Must have

The tool is a new gems tool named `waypoint` (see "Discovery Log", Q13). It ships three
interfaces: CLI, REST and WebUI.

**Plan format (library)**

- F1. Reads the text of a worktree plan with the meaning that `mods/tab-notes/plan.js` gives it
  today: list markers, boxes, `DONE <date>`, the `>>>` pointer, details, code fences, tabs,
  labels, and waits (`(waiting for <who>)` with a `Wait check:` line).
- F2. Reports the same format faults in the same sentences (`lint`).
- F3. Makes the same edits and returns the new text: tick and open a step, move the pointer,
  change the text of a line, add a step at the end or before a step, remove, move up and down,
  read and replace the details, set and end a wait, repair a misplaced `>>>`, put labels in
  order, and find a step again in a newer text (`follow`).
- F4. For every function, gives byte-for-byte the output of the JavaScript reference on a
  committed corpus: each example block of `docs/worktree-plan.md` and each input of the
  JavaScript tests. The corpus holds no text from the person's real plans, because gems is a
  public repository.
- F5. A local command compares the two implementations on the real plans of the machine (more
  than 50 plan files on 2026-12-27) and commits nothing.
- F6. The format rules ship inside the package, a command prints them, and their example blocks
  run as tests. The format does not change in this work.

**Checkout**

- C1. Finds the plan of the checkout that holds a folder: the Git top level and branch give
  `next-<branch>.md` (`/` becomes `-`); a detached HEAD gives `next.md`; outside Git, the nearest
  folder above with a `docs/dev/project-management` tree gives `next.md`.
- C2. Says how fresh a plan is: commits since the plan last changed, uncommitted changes of the
  plan, HEAD. It only reads, and it takes no Git lock.
- C3. Writes a plan only over the text that the caller read. A newer file is never replaced.
- C4. A write is atomic and keeps the file mode. A file that is not UTF-8 is refused.
- C5. Can commit the plan file alone (`docs(plan): update worktree plan`, no hooks, never on a
  detached HEAD, never after the checkout changed its branch). The web path does this, as the
  panel does. The commands that agents use do not commit, as today.
- C6. Runs a wait check by today's rules: one line of at most 300 printable ASCII characters,
  `sh -c` in the root of the checkout, a clean environment (the `KEEP` list), no controlling
  terminal, 30 seconds, exit 0 ends the wait. `false` means that only a person ends the wait.
- C7. A check runs in the agent sandbox only: in this process when it is in the sandbox, through
  the launcher when it is not, and never when there is no launcher.

**CLI**

- L1. The commands, arguments, results and exit codes of `bin/plan.mjs`: `show`, `check`, `fix`,
  `done [N]`, `point N`, `add "text" [--before N]`, `wait N "<who>" --check "<command>"`,
  `wait N --end`, `waits`. N is a label or a file line (`L52`). A label that names several steps
  changes nothing.
- L2. One call gives a client all that it needs to draw a plan, as JSON: the steps with their
  details and waits, the faults, the freshness, and a sum of the text. Each edit command accepts
  that sum and refuses the edit when the plan changed since.
- L3. The JSON view of a 200-line plan takes at most 150 ms more than `waypoint --version` on
  the same machine (a gems command starts in 210 ms on the person's Mac, measured 2026-12-27).

**Decisions**

- D1. `ask`, `append`, `read`, `wait`, `pending`, `reply`, `dismiss` with the limits and rules of
  `bin/decision-inbox.mjs`: a title of one line and at most 120 characters, a text of at most
  8,000 characters, no control characters, a wait of 1 to 120 seconds, and a reply or dismissal
  only for the revision that the person saw.
- D2. The JSON answers keep today's field names (`id`, `terminal`, `title`, `messages`,
  `created`, `revision`, `state`, `reply`), so a caller changes its command and nothing else.
- D3. Works on a store that `decision-inbox.mjs` made. That script keeps working on the same
  store afterwards. This holds for the time in which Herdr still uses its own script.
- D4. Each new request also records its project (from the working folder) and the time of its
  answer.
- D5. The place of the store is a setting. The default is the tool's own state folder. Until the
  Herdr cutover, the person's settings name the store that Herdr uses, so that the questions of
  today's agents show.

**Projects and inbox**

- O1. Finds the projects: each repository in the registered list (gita's `repos.csv` by
  default, 44 lines on the person's Mac), each linked worktree of these, each extra folder that
  the settings name, and the folder of each agent session that runs now (its Git top level,
  else the folder itself).
- O2. For each project: repository, branch, whether it has a plan, steps done of all, the
  current step, the waits with who or what, the number of faults, and the freshness.
- O3. For each project, the agent sessions there: program, name, and state (`working`,
  `blocked`, `done`, `idle`), read from herdr-core (`hc ls --json`). Without `hc`, there are no
  sessions and no error.
- O4. For each project, the state of a plan runner, read through a configured status command
  (today `plan-run.mjs status --json`, state version 1). The orders `pause`, `resume`, `accept`,
  `stop` and `stop-session` go through the same command. Without the setting there is no runner
  part. The runner part is one adapter behind one interface, so that the state of OVCAQ PRD
  00071 can replace it.
- O5. One status word for each project, by a fixed rule, first match: `needs you` (it has an
  inbox item), `working` (an agent works or a runner runs), `waiting` (its current step waits
  and nothing works), `idle` (open steps and nothing works), `done` (a plan with no open step),
  `no plan`.
- O6. The inbox: every item that needs the person, over all projects. The kinds are: a decision
  that waits; a runner that waits for the person or holds new steps; an agent session in the
  state `blocked`; a wait that only a person ends. Each item names its kind, its project, a
  title of one line, its step when one is known, and its age when one is known.
- O7. The inbox is grouped by project. Projects are in the order of their oldest decision,
  then projects without a decision by name. Within a project: decisions (oldest first), runner,
  blocked sessions, waits.
- O8. Commands for the projects and for the inbox, each also as JSON.

**Server**

- S1. `waypoint serve` gives the inbox, the projects, one plan, the plan edits, the decisions
  with reply and dismiss, the runner orders, and a stream of change events.
- S2. Every request for data or for a change is authenticated, on every bind address, also from
  127.0.0.1. The files of the app itself hold no data and need no login, so that the login page
  can load.
- S3. A device logs in once with a token. The login survives a restart of the server.
- S4. The token is never in a URL or in a log.
- S5. One command makes a new token and ends all logins.
- S6. Binds to 127.0.0.1 unless told otherwise. Accepts only the host names of loopback and of
  a list in the settings.
- S7. A request that changes something is refused when it comes from another origin.
- S8. No request names a path. A project has an id that the server gave out, and the server
  works only on the plan files of the projects that it found.
- S9. Works with the rights of an agent. On a machine with a sandbox launcher it runs inside the
  agent sandbox, and outside it `serve` does not start and prints the command that starts it
  correctly. It runs a wait check only on a request of the person, by rule C7.
- S10. Edits use the sum of L2 and commit as C5 says.
- S11. Serves the built web app, and a reload of any page of the app works.

**Web app**

The person gave the direction for this part on 2026-12-27 (see `idea.md`, "Addition"): mostly
an iPhone, the view of a project manager over many projects, actionable like an inbox, easy to
find one's place, and no jumps between unrelated sessions.

- W1. A Svelte app made for an iPhone first: Safari at a width of 375 to 430 px in portrait,
  one column, no sideways scroll, touch targets of 44 px or more, the main action of a page in
  reach of the thumb at the bottom, the safe areas of the screen respected, and input text of
  16 px or more. It works wider on a desktop, in light and dark.
- W2. The app can be put on the home screen and then runs without browser bars. Each page has
  its own way back.
- W3. Two tabs at the bottom are the whole navigation: Inbox (with its count) and Projects.
- W4. The first page is the inbox of O6 and O7, under project headings. Each item shows kind,
  title, step and age. An empty inbox says that nothing needs the person.
- W5. A short action is done on the item in the list, with no other page: accept the steps that
  a runner holds, end a wait, check a wait. A decision opens its own page.
- W6. A decision page shows the project and branch, the current step of that project, and the
  question with its follow-ups as formatted text. It has a reply field, Reply and Dismiss. The
  reply field and its button stay visible above the keyboard. A draft stays on the device until
  it is sent. A request that changed meanwhile says so and shows its new text.
- W7. Place: every page names its project and branch at the top, in the same position.
- W8. Flow: after an action on an item, the app shows the next item of the same project. When
  the project has none, it returns to the inbox at the place of that project. The app never
  moves to another project by itself.
- W9. A still list: a list does not change its order or shift under the reader. A live change
  updates an item in its place. A handled item is marked as done and leaves at the next load.
  New items wait behind a bar ("2 new") that the person taps.
- W10. The Projects page lists all projects by repository. Each has one line: the status word of
  O5, the branch, steps done of all, the current step, and its number of inbox items. The order
  is `needs you`, `working`, `waiting`, `idle`, `done`. Projects with no plan and no session are
  folded at the end.
- W11. A project page holds all of one project and no link to another project: its inbox items,
  its plan, its sessions with their state, and its runner.
- W12. The plan shows the steps as the Herdr panel does (box, label, pointer, text, folded
  details, wait line with its command) and offers its actions: tick, open again, make current,
  add, edit text and details, move, delete after a question, check a wait, end a wait, fix a
  misplaced pointer. It lists the format faults.
- W13. The runner part shows the state, what it does now, the steps to accept, its last
  decisions, and its orders. A question that is on the session's own screen (`in_session` in
  the runner state, false when missing) says that it must be answered in that session.
- W14. A page shows a change of a plan, a decision or a session within 5 seconds, without a
  reload and by rule W9. It says when the connection is lost.
- W15. Text from a plan or a decision never runs as code in the page.
- W16. Each action that waits for the server shows that it runs until the answer is there. Each
  failure shows its reason, and a reply that failed keeps its text.

### Nice to have

- A push message to the phone (ntfy) when a new item enters the inbox, with a link to it.
- `waypoint ls` marks the project of the current folder.

### Out of scope

- Running steps, starting a plan runner, starting agent sessions, and a model judge. OVCAQ PRD
  00071 owns plan execution, and Herdr's interim plan runner stays where it is.
- A view of a terminal, and text typed into a terminal. `wicket` does this over SSH.
- The Runway and Ship panels of Herdr.
- Plans and sessions on other machines.
- A terminal UI.
- Access from the public internet, more than one user, and TLS in the tool itself.
- The change of the Herdr programs (panel, pager, `plan.mjs`, `pocket.mjs`, the decision dialog,
  the runner) into clients of this tool, and the service that keeps the server running on the
  person's Mac. Both are intake item 00022 of the Herdr app home.
- Protection against an agent that answers its own question. The store is a file that agents
  can write, today and after this work.

## Constraints

- The gems invariants in `AGENTS.md`: command classes that return `CommandResult`, output through
  the console adapter, `atomic_write` for files, request paths confined, no cross-tool imports,
  lazy imports in CLI handlers, no Click or FastAPI import in `commands/` and `params/`.
- `docs/dev/architecture/all-interface-architecture.md` line 67 says "No new WebUI surfaces
  beyond bim serve". The person's request of 2026-12-27 adds one. The change that adds the web
  app also corrects that line and adds waypoint to the list of interface sets (CLI, API, WebUI).
- An action has one implementation. The API uses an action registry, as `bim serve` does.
- Python 3.11 or later. The store uses the `sqlite3` module of the standard library, because
  the store of today is an SQLite file (D3).
- The frontend uses the toolchain of `src/tools/postup/adapters/web/frontend`: Svelte 5,
  SvelteKit with `adapter-static`, Vite, vitest, npm with a lock file.
- A command that an agent wrote never runs with the rights of the person. This is the rule of
  the Herdr home for wait checks, and it holds for every path of this tool. The server also runs
  Git in repositories that agents write, so the server itself stays in the sandbox (S9).
- gems is a public repository. No text of the person's plans, decisions or repository names goes
  into a fixture, a test or a document.
- The Herdr programs keep working unchanged while this tool is built and after it is installed.
  Both sides read and write the same plan files and the same decision store until the cutover.
- The gems main checkout was in the middle of a merge on 2026-12-27. Work happens in a worktree
  of its own.

## Codebase Context

- **Relevant code (the reference, in `~/.config/herdr-app`)**:
  - `mods/tab-notes/plan.js`: every pure function of F1 to F3, and `locate`, `state`, `probe`,
    `verdict`, `nudge`.
  - `mods/tab-notes/main.js`: `put` (write over the text that was read), `commit`, `commits`,
    `tidy`, the panel.
  - `bin/plan.mjs`: the commands of L1. `bin/sandbox.mjs`: where a check runs (`route`).
  - `bin/decision-inbox.mjs` and `mods/my-agents/DECISIONS.md`: the store and its commands.
  - `bin/pocket.mjs`: the plan as screens for the phone; its `samePlan` is the sum check of L2.
  - `mods/tab-notes/runner.js`, `lib/plan-runner/store.mjs`, `bin/plan-run.mjs`: the runner state
    (`version`, `root`, `status`, `line`, `paused`, `active`, `held`, `steps[].question`, `log`,
    `beat`, and from 2026-12-27 `in_session`) and its orders (`ORDERS` in `plan-run.mjs`).
  - `docs/worktree-plan.md`: the format rules, with example blocks marked `good`, `bad`, `done`,
    `open` and `wait`.
  - `hc ls --json` gives `terminals[]` with `address`, `agent`, `cwd`, `state`, `status`,
    `turn`, `where`, and sometimes `name` and `parent`. It gives no time.
- **Conventions (gems)**:
  - A tool is `src/tools/<name>/` with `cli.py` or `adapters/cli.py`, `settings.py`,
    `manifest.toml`, `commands/`, `params/`. `tools/lib/scaffold.py --multi-interface` makes the
    base.
  - A new tool is registered in `pyproject.toml` (script, `buvis.config_settings` entry point,
    extras `waypoint` and `waypoint-web`, `all`, hatch `packages` and `artifacts`, pytest marker,
    ruff ignores), `hatch_build.py` (`_FRONTENDS`), `tests/dev/test_hatch_build.py` (it pins the
    list of frontends), `.gitignore`, `.github/workflows/test.yml` (frontend matrix),
    `docs/source/tools/`, `README.md`, `AGENTS.md`, `CHANGELOG.md`.
  - Settings subclass `GlobalSettings` and load from `~/.config/buvis/buvis-waypoint.yaml`, then
    `~/.local/.config/buvis/`.
  - Tests are in `tests/tools/waypoint/`, use pytest classes, and need 50% coverage for each tool.
    API tests use Starlette's `TestClient`. No frontend build is needed for `uv run pytest`.
- **Integration points**:
  - `pyproject.toml`, `hatch_build.py`, the CI workflow and the docs, as listed above.
  - `buvis.pybase.filesystem.atomic_write`, `buvis.pybase.result.CommandResult`, the console
    adapter.
  - Outside gems, read only: gita's `~/.config/gita/repos.csv`, `hc`, the runner status command,
    `~/bin/run-agent`.
- **Similar implementations**:
  - `src/tools/bim/commands/serve/`: the working example of a FastAPI app with an action registry
    (`_actions.py`), a remote token (`_security.py`), server-sent events (`_sse.py`) and a Svelte
    client that uses them (`frontend/src/lib/sse.ts`, `api.ts`).
  - `src/tools/postup/adapters/web/`: the newer layout and frontend toolchain.
  - `src/tools/postup/adapters/gitrepo.py`: Git with fixed arguments, `worktree list
    --porcelain`. It cannot be imported from another tool: copy the few lines or move them to
    the library.
  - `tools/lib/gen_zettel_writer_fixtures.py`: a generator of test fixtures that is run by hand.

Faults of the two existing servers that this tool must not copy (found by a probe on
2026-12-27):

- `bim serve` refuses every host name that is not loopback, also with a valid token. A phone
  that comes through a private network name gets 400.
- `postup serve` on another bind address serves every read without a login, and its page gets no
  token.
- `postup` answers 404 to a reload of a page of the app.
- `bim`'s `MarkdownEditor.svelte` puts the output of a Markdown parser into the page unfiltered.

## Approach

- **Chosen**: one gems tool with pure libraries, command classes, and three thin adapters
  (Click, FastAPI, a static Svelte app). The JavaScript files are the reference for the port of
  the plan format: a script runs them once over the corpus of F4 and writes the expected outputs
  as fixtures, and the Python code must match them. The rule tests of the JavaScript suite are
  written again in pytest under the same rule names. The work is eleven PRDs in this order
  (00286 to 00296), each of a size for one autopilot run. The backlog review of 2026-12-27 split
  three of the first eight for size. The first five make the answer path, which is the person's
  first need, and can be released alone:
  1. **Decisions**: the tool scaffold and its registration, the settings, and D1 to D5 with
     the project of a folder (the part of C1 that D4 needs).
  2. **Server and its access rules**: `serve` with S2 to S9 and S11 and a plain placeholder
     page, with no data route yet. Tested with `TestClient`.
  3. **Decisions over HTTP**: the decisions part of S1: the inbox of decisions, one decision,
     its two answers, and the change events.
  4. **Web app shell and login**: the frontend and its build in the wheel, W1, W2, the device
     side of S3, and the measured base of W15 and W16.
  5. **Web app, inbox and decisions**: W4, W6 to W9 and W14 to W16 for decisions.
  6. **Plan format library**: F1 to F6.
  7. **Read-only plan commands**: C1 and the commands that only read (`show`, `check`, the JSON
     view, the rules).
  8. **Plan edits and checks**: C2 to C7 and L1 to L3.
  9. **Projects and inbox**: O1 to O8.
  10. **Server, projects and plans**: the rest of S1, and S10.
  11. **Web app, projects and plans**: W3, W5, W10 to W13, and the other inbox kinds in W4.
- **Why**:
  - The person asked for a CLI in gems and a Svelte web view. gems has the conventions, the
    release path and two frontends of this kind.
  - Decisions first: the person named unanswered questions as the limit. The answer path needs
    no plan parser, so it does not wait for the largest and riskiest part.
  - A fixture corpus from the reference makes "the same logic" a test, not a claim. The parser
    is dense (regular expressions for boxes, pointers, fences and waits), and a port by reading
    alone would differ in rare cases.
  - Read-only plan commands before edits: parity is proven before anything writes a file.
  - Each server part before its app part: the security rules are tested without a browser.
- **Rejected alternatives**:
  - *A Node server in the Herdr home that imports the mod files*: the smallest change, and no
    port. Rejected: it is not a gems tool, the logic stays inside a mod, and the Herdr home has
    no build for a Svelte app.
  - *A Python server that calls `node bin/plan.mjs`*: no parity risk. Rejected: it extracts
    nothing, needs two runtimes, and costs a process start of Node for each click.
  - *A Decisions screen in `wicket`*: about a hundred lines, and it answers questions from the
    phone. Rejected as the answer to this request: the person asked for a web view because long
    questions are hard to read in a 51-column list. It stays possible beside this tool.
  - *Tower or OVCAQ as the home*: the taxonomy gives Tower the instruments that relay operator
    input. Rejected for now: Tower has no code and its PRDs are on hold until OVCAQ PRD 00064;
    OVCAQ's discovery 00001 puts a web dashboard out of scope; worktree plans and the decision
    inbox work today for sessions that OVCAQ does not manage. The person named gems.
  - *The server with the rights of the person*: its token could then be kept from agents.
    Rejected: the server runs Git in repositories that agents write, and the configuration of a
    repository can name programs that Git starts. In the sandbox, the server can do nothing that
    an agent cannot do already (write a plan, write the decision store, send a runner order),
    so its token protects against the network, and the sandbox protects the person's account.
  - *Port the plan runner too*: one language for all. Rejected: OVCAQ PRD 00071 owns plan
    execution, and the Herdr home records the runner as interim with the rule "add no capability
    here that belongs there".
  - *The plan format first, the web app last* (the first order of this document): a usable CLI
    early. Rejected in review: the person could answer from the phone only after six PRDs.
  - *An inbox in one list by age over all projects*: the oldest question first. Rejected by the
    person's direction: it makes the reader jump between unrelated projects.

## Success Criteria

- Each function of the format library gives the fixture output for every corpus entry.
- The rule tests of the JavaScript suite (218 tests in nine files) are the reference:
  - `mods/tab-notes/plan.test.mjs` (74) and `bin/plan.test.mjs` (15): each has a pytest with the
    same rule name.
  - `mods/tab-notes/edit.test.mjs` (39), `save.test.mjs` (19) and `run.test.mjs` (11): each rule
    that is about a plan edit, a write, a commit or a wait check has a pytest with the same rule
    name. A rule that is about the Herdr view is listed as left out, with its reason.
  - `tests/decision-inbox.test.mjs` (2): each has a pytest with the same rule name.
  - `render.test.mjs` (7), `runner.test.mjs` (16) and `bin/pocket.test.mjs` (35) test the Herdr
    view, the runner and the `wicket` screens: no pytest.
- For each command of L1, the output and exit code of `waypoint` equal those of `plan.mjs` on the
  same plan, for the cases of `bin/plan.test.mjs`.
- A store made by `decision-inbox.mjs` is read and answered by `waypoint`, and a store that
  `waypoint` used is read and answered by `decision-inbox.mjs` (a test runs both ways when
  `node` is on the PATH).
- With two projects and one pending decision in each, the inbox shows two groups. After a reply
  in the first project, the app shows the inbox at that project and not the decision of the
  second project, and `wait` returns `answered` with the text.
- While a page is open, a new decision does not move the items on it: it shows behind the bar
  of W9 (a component test).
- At a width of 375 px no page scrolls sideways, and each control is 44 px or more in both
  directions, measured in a browser engine (a test).
- Without a login, every route below `/api` except the login answers 401, also from 127.0.0.1. With a login, a
  request with a host name outside the list answers 400, and a change from another origin 403.
- A plan that holds `<script>` and an image with an `onerror` attribute shows them as text in
  the web app, and the page runs no script from them (a component test).
- An edit with an old sum answers with "the plan changed" and changes no file.
- On a machine with a launcher, `serve` outside the sandbox exits with an error and opens no
  port. A wait check is not run when there is no launcher.
- Each must-have above that is not named in this list has a test that fails when it is unmet.
- `uv run pytest -m waypoint`, `uv run mypy src/tools/waypoint`, the frontend tests and the
  frontend build pass in CI.
- The last check is the person's: a decision answered on the iPhone, and the agent goes on.

## Risks

- **The two implementations differ until the Herdr cutover**: the corpus pins the port, the
  format is frozen for this work, and the cutover has its own intake item so that it is not
  forgotten.
- **The runner state is a format of another repository** (the fault that ended `pidash`, gems
  spec 00071): the tool reads it through one command, accepts `version: 1` only, ignores fields
  that it does not know, and shows "runner state not readable" for anything else. The runner
  part is off without its setting.
- **The decision store has two writers of two languages for a time**: only columns are added,
  each with a default, and the test of D3 runs the old script against the new schema.
- **Script in a page that holds a login**: no raw HTML from a plan or a decision, a filtered
  Markdown output, and a content security policy without inline script. The login is a cookie
  that page scripts cannot read.
- **Agents can read the token of a server that runs in their sandbox**: accepted, see the
  rejected alternative "with the rights of the person". The API gives an agent nothing new.
- **The sandbox refuses a write** (a plan outside the folders that the sandbox may write): the
  edit fails with a clear reason, as on the phone today, and the plan stays readable.
- **An inbox that nobody is told about**: without the push message (nice to have), a decision
  waits until the person opens the app. The count on the Inbox tab and the home screen app make
  a look cheap; the push message is the next step when this is not enough.
- **A home screen app on an iPhone keeps its own login and has no browser Back**: W2 asks for a
  way back on each page, and the person tests the login of S3 in this mode.
- **CLI start time**: lazy imports, and a test of the budget of L3 that is skipped in CI.
- **The path from the phone to the Mac is assumed**: Tailscale is installed on the Mac
  (`/Applications/Tailscale.app`). With `tailscale serve`, requests arrive from 127.0.0.1 with
  the private name as host, which is why loopback is never trusted without a login (S2) and why
  the host list is a setting (S6). An SSH tunnel works with the defaults.

## Open Questions

- Does the phone reach the Mac through Tailscale? This decides one line of the settings at the
  time of the deployment, not the build.
- Does OVCAQ PRD 00071 use this library in place of the parser of its own that its discovery
  00070 (Q6) chose? Both are Python. That is a decision for OVCAQ when it starts 00071.

## Discovery Log

The person asked the agent to decide what it can decide. Each answer below that the person did
not give is marked "decided by the agent" and can be changed by an edit of this file before the
PRDs are built.

### Q1: What triggers this need?

**Answer** (the person, 2026-12-27): a pain that came back. "It wasn't easy to read and answer
all these blockers and then agents were just waiting." The reply path for decisions is new, and
it only works at the computer.

### Q2: What is explicitly out of scope?

**Answer** (decided by the agent): the list in "Out of scope". The person asked for the plans of
all worktrees, oversight of running sessions, and answers to agents. Starting sessions and
running steps belong to OVCAQ PRD 00071 and to Herdr's interim runner. Runway, Ship and the
terminal are other panels and stay with `wicket`.

### Q3: How will you know this works?

**Answer** (decided by the agent): by tests that can fail, listed in "Success Criteria". The
last check is the person's: a decision answered from the phone, and the agent goes on.

### Q4: Which existing components does this touch?

**Answer** (found in the code): in gems, only shared files of registration. In the Herdr home,
nothing until the cutover. The tool reads Herdr's plan files, the decision store, `hc` and the
runner status.

### Q5: Any hard constraints?

**Answer** (found in the code and in the Herdr home's notes): no change of the format, no command
of an agent with the person's rights, Herdr keeps working unchanged, the gems invariants, no
private text in the public repository.

### Q6: When does this need to land?

**Answer** (decided by the agent): next. It blocks nothing, and each hour away from the desk
costs agent time. The order of the PRDs puts the answer path first.

### Q7: Which approach?

**Answer** (decided by the agent): a Python port with a fixture corpus from the JavaScript
reference, see "Approach" with its rejected alternatives.

### Q8: One PRD or several?

**Answer** (decided by the agent): eleven in sequence (eight at first; three were split for size
in the backlog review), see "Approach". The Herdr cutover and the service on the Mac are intake
item 00022 of the Herdr home.

### Q9: What could go wrong?

**Answer**: see "Risks".

### Q10: Which existing patterns to follow?

**Answer** (decided by the agent): `bim serve` for the action registry, the token and the event
stream; `postup` for the layout and the frontend toolchain. Neither for the host rule, the
login, the reload of a page, or Markdown in the page: each has a fault there (see "Codebase
Context").

### Q11: Edge cases

**Answer** (decided by the agent, from the behavior of today):

- Two edits at once (the person in the web app, an agent in the file): the later one is refused
  by the sum and the person sees the new plan. Nothing is merged.
- A plan in a folder outside Git is shown and edited and never committed.
- A worktree that holds copies of the plans of other branches shows only the plan of its own
  branch. Most worktrees on the person's Mac held such copies on 2026-12-27.
- A project whose folder is gone is left out, with no error for the rest.
- A decision whose terminal is gone still shows and can be answered. A decision with no project
  on record (made by the old script) takes the project of its terminal's folder, else the group
  "No project".
- A check that a person cannot read (rule C6) has no button and never runs.
- `hc`, the runner command or the repository list is missing: that part is empty, the rest works.

### Q12: Do recorded decisions pull in different directions?

**Answer** (decided by the agent):

- The all-interface document forbids a new web surface, and the request adds one. The request is
  newer and the person's own, so the document is corrected in the same change.
- The Herdr home says that the plan runner is interim until OVCAQ and takes no new capability.
  This tool adds none to the runner: it reads its state and passes on its existing orders.
- OVCAQ's discovery 00070 says that the format rules stay in the Herdr home. After this work the
  rules ship with waypoint, and the Herdr cutover turns the Herdr document into a pointer. OVCAQ
  PRD 00071 is not built, so nothing there needs a change yet.

### Q13: What is the tool called?

**Answer** (decided by the agent): `waypoint`. A step of a plan is a point on the way of a
worktree, and the tool keeps these points. Other candidates: `navlog` (a pilot's log of legs,
ticked as flown: exact, but an abbreviation), `dispatch` (the flight dispatcher plans, watches
and relays decisions: but gems logs already use the word for autopilot dispatches), `itinerary`
(the taxonomy's own word for the steps: long to type in each agent command, and OVCAQ plans an
`itinerary` command). No program named `waypoint` is installed on the Mac. A rename before the
first release is a change of one folder name and the registration lines.

### Q14: What is the web app like to use?

**Answer** (the person, 2026-12-27, second message): "the webui will be mostly accessed through
iPhone for the form factor"; "closer to how project manager would like to oversee many running
projects"; "very actionable, almost inbox like view"; "easy to orient itself in it. This means
not jumping between unrelated sessions, because this contributes greatly to fatigue".

What the agent made of it (decided by the agent, W1 to W11): the iPhone is the first screen
size; the inbox is the first page and is grouped by project, not sorted by age over all; a
project page holds all of one project; the app never moves to another project by itself; a list
stays still while it is read; two tabs are the whole navigation. The home screen app moved from
"Nice to have" to W2, because an app that is opened many times a day on a phone needs it.

### Review 2026-12-27

- Real plans as committed fixtures: the committed corpus is synthetic (F4), and a local command
  compares on the real plans (F5); the count of plan files is corrected from 20 to more than 50.
  Decided by the reviewer. Why: gems is public (`gh repo view` says `PUBLIC`). Other options:
  only plans of public repositories; a private fixture repository.
- An option let `serve` run outside the sandbox: the option is removed (S9). Decided by the
  reviewer. Why: it broke the constraint that the server never runs Git with the person's
  rights. Other options: keep it with hardened Git settings; keep it and document the risk.
- Session age and "oldest first" over all kinds: no age for a session (O3), and an order by
  kind inside a project (O7). Decided by the reviewer. Why: `hc ls --json` gives no time. Other
  options: record first-seen times in the server; ask herdr-core for a time field.
- A runner order `start`: the orders are those of `ORDERS` in `plan-run.mjs` (O4), and starting
  a runner is out of scope. Decided by the reviewer. Why: the order does not exist, and "Out of
  scope" excludes starting sessions. Other options: add a start path; drop all orders.
- The answer path came last and the web app was one large PRD: eight PRDs, decisions first.
  Decided by the reviewer. Why: Q1 names unanswered questions as the pain. Other options: six
  PRDs with the web app split in two at the end; two discovery documents.
- Projects with a session and no registration were not found: the folder of each running session
  is a source (O1). Decided by the reviewer. Why: on 2026-12-27 sessions ran in `~/.claude` and
  `~/.config/herdr-app`, which are not Git repositories of their own. Other options: registered
  folders only, with a hint; a scan of a root folder.
- A budget of 300 ms on one machine: at most 150 ms over `waypoint --version` (L3). Decided by
  the reviewer. Why: a relative number can be tested on every machine. Other options: move it
  to "Nice to have"; an open question.
- S2 held five needs: split into S2 to S5; C3 and C6 split the same way. Decided by the
  reviewer. Why: one need, one test. Other options: sub-bullets; leave it to the PRD.
- "Follow changes" and "slow" had no number: 5 seconds (W14) and "each action that waits for the
  server" (W16). Decided by the reviewer. Why: Herdr's dialog polls every 8 seconds today, and
  the phone must not be slower. Other options: 2 seconds; an open question.
- The success criteria named two of nine JavaScript test files: each file now has its rule.
  Decided by the reviewer. Why: 69 tests of edits, writes and checks had no criterion. Other
  options: a criterion for each requirement; leave it to the PRDs.
- The decision store had no default: stated in D5, with the setting for the time before the
  cutover. Decided by the reviewer. Why: with a store of its own and no setting, the inbox would
  be empty. Other options: default to Herdr's store; an open question.
- "The pager alerts the phone" as the reason to leave out a push message: the reason is removed,
  the fact is in "Problem" and "Risks", and the push message is a nice-to-have. Decided by the
  reviewer. Why: `mods/pager` has no code for decisions (searched 2026-12-27). Other options:
  make it a must-have; keep it out of scope with the true reason.
- The runner adapter had no seam for its named successor: one adapter behind one interface
  (O4). Decided by the reviewer. Why: OVCAQ PRD 00071 replaces the interim runner. Other
  options: a constraint for the design; nothing until 00071 exists.

### Backlog review 2026-12-27

- Eight PRDs became eleven: the server PRD, the first web PRD and the plan format PRD were each
  split in two. Decided by the reviewer. Why: the planner stalls a PRD above 15 planned tasks,
  and these three had 11 to 13 task lines before expansion. No requirement moved out. The full
  record is `docs/dev/project-management/audit-results/backlog-review-2026-12-27.md`.
- A question of the plan runner is no inbox kind of its own (O6): the runner asks through the
  decision store, so its question is a decision item. The runner item is for held steps and a
  pause. Decided by the reviewer. Why: `lib/plan-runner/engine.mjs` of the Herdr home calls the
  decision inbox for each question (read 2026-12-27).
