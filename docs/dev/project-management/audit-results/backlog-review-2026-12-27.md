# Backlog review - gems (waypoint chain) - 2026-12-27

Verdict: GO for the chain 00286 to 00296 (0 Blocking open, no reshape open; all eleven READY).

Scope: only the waypoint PRDs, which are one chain from intake 00286. The other PRDs of the
backlog were not reviewed here; `backlog-review-2026-12-10.md` holds their last review. Lenses A
to H ran on the chain. Lens D (grounding) ran as the mechanical gate plus an independent
read-only reviewer that checked repository claims. One limit is accepted and named under
"End state": the layout test in WebKit runs in CI only.

## Map

| # | PRD | template | lines | task lines | subsystems | depends on | verdict |
|---|-----|----------|-------|------------|------------|------------|---------|
| 00286 | waypoint-decisions | standard | 248 | 9 | tool scaffold, decision store, CLI | none | READY |
| 00287 | waypoint-serve-access | standard | 234 | 8 | sandbox rule, login, request rules, serve | 00286 | READY |
| 00288 | waypoint-serve-decisions | standard | 186 | 5 | inbox, decision routes, actions, events | 00287 | READY |
| 00289 | waypoint-web-shell | standard | 229 | 8 | frontend base, login page, build wiring | 00288 | READY |
| 00290 | waypoint-web-inbox | standard | 206 | 7 | inbox page, decision page | 00289 | READY |
| 00291 | waypoint-plan-library | standard | 204 | 8 | plan format library, reference corpus | 00290 (order only) | READY |
| 00292 | waypoint-plan-read | standard | 162 | 4 | locate, read, read-only commands | 00291 | READY |
| 00293 | waypoint-plan-edits | standard | 218 | 8 | safe write, commit, wait checks, edit commands | 00292, 00287 | READY |
| 00294 | waypoint-projects | standard | 226 | 9 | sources, projects, full inbox, CLI | 00293 | READY |
| 00295 | waypoint-serve-projects | standard | 215 | 7 | snapshot, project routes, plan and runner actions | 00294, 00288 | READY |
| 00296 | waypoint-web-projects | standard | 223 | 8 | tab bar, project pages, plan, runner part | 00295, 00290 | READY |

Each PRD waits for the one before it through its `eligibility` line, so the order holds also
when the drain picks by number.

## Findings

All are resolved by the edits below. None was a finding of the user: no edit changes what gets
built for the person, deletes a PRD or waives a Blocking finding.

### Blocking

- [old 00287, 00288, 00289] F sizing: 11, 13 and 12 task lines, and the largest earlier gems
  PRDs had 2 to 6 -> fails as: stall (the planner parks a PRD above 15 planned tasks). Fix:
  split each in two (see Reshapes).
- [00286, 00292, 00294, 00295] C/E one value per name: the root of a project outside Git had two
  rules (the folder itself; the nearest folder with the project tree) -> fails as: wrong-TDD
  lock-in (two project ids for one plan file). Fix: one rule in 00286 (`project_root`: Git top
  level, else the nearest folder with the project tree, else the folder), named by each later
  PRD.
- [00288, 00294] E contract: the inbox item had two shapes (the project on the group; the
  project on the item, and no decision key) -> fails as: wrong-TDD lock-in. Fix: one shape in
  00288 with the project id on the item; 00294 adds one key for each kind.
- [00294, 00295, 00296] G producer/consumer: the web app ends a wait from the inbox, and the
  action needs a step index and a sum that no item carried -> fails as: rework thrash (the web
  tests use a mocked API, so the build passes and the product fails). Fix: the wait item carries
  `{"index", "who", "sum"}`; the inbox item has no Check control, because its waits have the
  check `false`.
- [00294, 00296] G producer/consumer: the web app shows the session of the runner's current
  step, and `active` was not defined. Fix: `active` is defined in 00294 from the runner state's
  keys.
- [00292, 00296] G producer/consumer: the web app shows "Fix" for a fault that a repair removes,
  and no key said so. Fix: the JSON view has `fixable`.
- [00295] C: "one command class for each action" and no class for a runner order. Fix: three
  classes for the eleven actions; `CommandRunnerOrder` is added.
- [00293, 00295] E contract: an unfit check was a normal answer in one PRD and 422 in the other.
  Fix: 200 with `over` false and the text `still waiting (not run: <reason>)`.
- [00286] D grounding: the scaffold command lacked its required description option -> fails as:
  stall. Fix: the option is in the command.
- [00289] B executability: the acceptance looked for the CSP name in upper case, and SvelteKit
  writes lower case -> fails as: rework thrash (a right build fails). Fix: the search ignores
  case.
- [00291] B executability: the filter `-k point` matched the folder and marker "waypoint", so a
  task's acceptance ran the tests of the next task -> fails as: rework thrash. Fix: corpus case
  ids `<function>-<number>` and filters that start with `[`.
- [00287] C order: the web extra came after the first web test -> fails as: stall. Fix: the
  extra and the lock file are a task of Phase 0.
- [00293] B executability: the wait check used a macOS-only folder and a macOS-only test tool,
  and CI also runs Linux -> fails as: rework thrash. Fix: `/var/empty` where it exists, else
  `/`; the test terminal comes from the standard library.
- [00293] C: "change nothing else" against an acceptance that five bare mentions of the old
  command would fail. Fix: the task names both forms.
- [old 00288, 00293] B unattended: a check by the person stood under Success Metrics. Fix: moved
  to Risks as "not verified by this PRD"; the first run on the phone is intake item 00022 of the
  Herdr home.

### Non-blocking

- [00287, 00288, 00295 and the web PRDs] web tests could pass by skip without the extra. Fix:
  each test command names the extra (`uv run --extra waypoint-web pytest ...`).
- [00286] the reference test could pass by skip without Node. Fix: with WAYPOINT_REFERENCE=1 a
  missing Node is a failure, and the acceptance sets it.
- [00286] the two tests of the reference's own test file had no carrier. Fix: two pytest cases
  with the reference's names as docstrings.
- [00287] no test for logout and none for the token commands at the CLI. Fix: test names added.
- [00288] the status of a reply to an unknown id was open. Fix: 422 with `Request not found.`;
  404 only for an unknown action name.
- [00294] `waypoint ls` listed the project of the working folder, and no source made it one.
  Fix: the CLI adds it; a server does not.
- [00296] no event read on the Projects page. Fix: the topic `projects` reads the list again,
  with a test.
- [all Python PRDs] exit criteria lacked `ruff format --check`, which CI runs. Fix: added.
- [00291] the lint of all of `tools/lib` could fail on files that the PRD does not own. Fix: the
  two files of the PRD are named.
- [00287] the token feature named `atomic_write`; the function is `atomic_write_text`. Fix:
  corrected.
- [00292] a path pattern read as a citation. Fix: reworded.

### Questions

None open. One reading was written in as a fact from the code: a question of the plan runner is
a request in the decision store, so it is a decision item and no kind of its own (00294).

## Reshapes

- Old 00287 (server core) -> 00287 `waypoint-serve-access` and 00288 `waypoint-serve-decisions`.
- Old 00288 (web inbox) -> 00289 `waypoint-web-shell` and 00290 `waypoint-web-inbox`.
- Old 00289 (plan format) -> 00291 `waypoint-plan-library` and 00292 `waypoint-plan-read`.
- Old 00290 to 00293 -> 00293 to 00296, names kept.
- No PRD went to `hold/`: the eight first files were never pushed, so the split replaced them
  before the first publication. Each requirement id of the discovery document has a carrier
  (checked by the independent reviewer on the eight, and the split moved whole features).

## Gaps

- The cutover of the Herdr home (run the server as a service, then retire the JavaScript
  copies) is not in this backlog on purpose: it is intake item 00022 of the Herdr home.
- Nothing in gems removes the reference copies under `tests/tools/waypoint/fixtures/reference`
  after the cutover. They are fixtures, not a second implementation; no PRD is needed now.

## End state after this batch

gems has one more tool, waypoint, with three interfaces: a CLI that agents use for plans and
decisions, a server that runs only in the agent sandbox, and a Svelte app made for an iPhone.
After PRD 00290 the person can answer agents from the phone; after 00296 the person sees each
project, its plan and its runner. One pattern per problem: one project-root rule, one inbox
shape, one action registry. Still lacking after the batch: the layout rules (44 px controls, no
sideways scroll) are measured in WebKit in CI only, and no test has a real device; the plan
format then exists in gems and in the Herdr home until the cutover.

## Frontmatter tuning

| PRD | suggestion | why |
|-----|------------|-----|
| all eleven | keep `default_model: opus` | each has an escalator of the model-tier gate (equivalence, invented contract, security boundary or destructive path) |
| all eleven | no `lane` | each names production paths |
| 00292 | none | 4 task lines, still its own PRD: it is the seam between the library and the commands that write |

## Decisions applied

Each choice is the reviewer's. The other options are named so that a choice can be reversed.

- Sizing: split three PRDs, eleven in the chain. Why: the stall at 15 planned tasks. Others: keep
  eight with `plan_expansion: allow`; split only the largest.
- Project root: one rule in the first PRD. Why: the Herdr home is such a tree outside Git, and
  the reference's `locate` has this rule. Others: the folder itself everywhere; a setting.
- Inbox item: the project id on the item and one key for each kind. Why: the smallest shape that
  each action can use. Others: a nested project object on each item; a second route for the
  action data.
- Wait in the inbox: End wait only. Why: its waits have the check `false`. Others: all waits in
  the inbox with Check; no wait kind.
- Runner item: held steps and a pause. Why: the runner's question is in the decision store.
  Others: a question kind that copies the decision; no runner kind.
- Unfit check: 200 with "not run". Why: it is what the check function gives. Other: 422.
- Web tests name the extra. Why: a loud failure in place of a skip, with the repository's
  `importorskip` pattern kept. Others: no `importorskip` in these tests; a CI-only rule.
- Layout test in WebKit: CI only, the build lists the tests. Why: the build has no browser, and
  a browser download in an unattended run can wait for an approval. Others: install the browser
  in the build; drop the test.
- Person's checks: out of Success Metrics. Why: an unattended build cannot do them. Other: hold
  the two web PRDs for an attended run.
