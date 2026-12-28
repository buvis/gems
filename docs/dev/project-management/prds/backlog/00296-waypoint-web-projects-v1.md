---
default_model: opus
model_tier_rationale: invented behavior - the project view of a manager and its flow rules have no source expression, and the interface quality is the deliverable
eligibility: test -e docs/dev/project-management/prds/done/00295-waypoint-serve-projects-v1.md
---

# Waypoint 11 of 11: web app, projects and plans on an iPhone

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements W3, W5, W10 to W13, and the other inbox kinds of W4; Discovery Log Q14 holds the
person's direction). Builds on PRD 00289 (the app shell, its header and its tap rule), PRD 00290
(the inbox, and the rules for a still list and for the flow inside one project) and PRD 00295
(the API).

## Overview

### Problem Statement

After PRD 00290 the person answers decisions on the phone, and sees nothing else: not where a
project stands, not a blocked session, not a wait that only the person can end, not the steps
that a plan runner holds. The person wants the view of a project manager over many projects: what
needs me, and where does each project stand, with no jump between unrelated projects.

### Target Users

The person, on an iPhone in Safari or as a home screen app. A desktop browser is the second case.

### Success Metrics

- `npm test` in `src/tools/waypoint/adapters/web/frontend` passes.
- The layout test passes in CI in WebKit at 375 px and 430 px for the two new pages.
- A project page has no link to another project (test "project_page_links_to_no_other_project").

## Functional Decomposition

### Capability: Navigation

#### Feature: Two tabs
- **Description**: The whole navigation of the app (W3).
- **Inputs**: Each page except the login page.
- **Outputs**: A bar at the bottom, above the safe area: Inbox with its count, and Projects.
- **Behavior**: The tab of the current part is marked by more than color. A page below a tab (a decision, a project) keeps the bar and has its Back control. The bar hides while the keyboard is open.

### Capability: Inbox, all kinds

#### Feature: Items with their action in the list
- **Description**: A short action needs no other page (W5).
- **Inputs**: The inbox of PRD 00295 with the kinds `decision`, `runner`, `session` and `wait`.
- **Outputs**:
  - `runner` with held steps: the steps as text, and Accept (the action "runner_order" with the order `accept`). A paused runner: the reason, and Resume (the order `resume`). The item's key `runner` of PRD 00294 holds both.
  - `wait`: the step, who it waits for, the instructions (`ask` of the item's key `wait`; when null: "No instructions in the plan. Look yourself: is the wait over?"), and the two answers Succeeded and Not yet. Succeeded sends the action "wait_end" with the index and the sum of the item's key `wait`. Not yet sends nothing: the item shows "Still waiting (you said: not yet)" with the time and keeps its place. Decided by the user 2026-12-27: a manual check is a check like a command, and a person follows its instructions and says if it succeeded. A check that can run is on the project page.
  - `session`: the program, the session's name and "blocked", the words "Answer it in that session.", and a link to its project page. No action: the terminal is not part of this app.
  - `decision`: as PRD 00290.
- **Behavior**: After an action the item is marked as done in its place, by the still-list rule of PRD 00290. The flow rule of PRD 00290 holds for each kind. Each action shows that it runs, and a failure shows its reason on the item. On `the plan changed` for Succeeded, the app reads the inbox again and says "The plan changed. Try again."

### Capability: Projects

#### Feature: Projects page
- **Description**: Where each project stands, one line each (W10).
- **Inputs**: `GET /api/projects`.
- **Outputs**: Repository headings. For each project one line: the status word, the branch, steps done of all (`3/7`), the current step, and its number of inbox items.
- **Behavior**: The order is the server's. Projects with the status `no plan` and no session are folded under "No plan" at the end of their repository. On the event `change` with the topic `projects` the page reads the list again. The still-list rule holds here too: a status changes in its place, and the order changes at the next visit. The status word is text with a color, never a color alone.

#### Feature: Project page
- **Description**: All of one project on one page (W11).
- **Inputs**: `GET /api/projects/<id>`.
- **Outputs**: From the top: repository and branch in the header of PRD 00289; the status word; this project's inbox items with their actions; the plan; the sessions (program, name, status); the runner part.
- **Behavior**: The page holds no link to another project. A change event for this project reads it again; an open editor keeps its text.

### Capability: Plan

#### Feature: Steps
- **Description**: The plan as the Herdr panel shows it (W12).
- **Inputs**: The view of the project.
- **Outputs**: For each step: its box (a ticked step is dimmed), its label, a mark on the current step, its text, and a control that opens its details. A step that waits shows "waiting for <who>", its check as text, the control End wait and, when the wait can be checked (its key "can_check" of PRD 00295), the control Check, which shows what the check says. For a check that a person makes (its key "hand"), the step shows the instructions in place of the check, and the control Check in place of End wait: it opens the answers Succeeded and Not yet, which act as in the inbox. The faults of the plan are listed above the steps; when `fixable` of the view is true, the control "Fix" (the action "plan_fix") is there.
- **Behavior**: The page opens scrolled to the current step. Details are closed at first, except those of the current step.

#### Feature: Step actions
- **Description**: The edits of the panel, made for a thumb.
- **Inputs**: A tap on the box; a tap on the step.
- **Outputs**: The box ticks or opens the step (the action "plan_toggle"). The step opens a sheet from the bottom with: Make current, Edit, Add a step before, Move up, Move down, Delete. A control "Add step" is below the last step.
- **Behavior**: Delete asks "Delete this step and its details?" first. Edit shows the text in one field and the details in a second one. Each action sends the sum of the view. On `the plan changed`: the page reads the plan again, says "The plan changed. Your edit was not saved.", and an open editor keeps its text so that the person can send it again. A warning of the server (`Plan saved, but not committed: ...`) is shown and does not look like a failure.

### Capability: Runner

#### Feature: Runner part
- **Description**: What the plan runner of the project does, and its orders (W13).
- **Inputs**: The `runner` of the project.
- **Outputs**: Its state in words (`status` and `line` of the runner view of PRD 00294), the step that it works on from `active` (label, title, agent, model, effort, and why; absent when `active` is null), the pause reason when it is paused, one line for each locked route ("Locked: <route> until <time>", with the provider's notice as text), the steps that it holds with Accept, its last five log entries, and the orders Pause or Resume, Stop, and Stop session.
- **Behavior**: A locked route is an agent that stopped at a usage limit; the server gives only the locks whose reset is still to come, and the time is shown in the phone's time zone. Stop and Stop session ask first. The part is absent when the project has no runner, and says "The runner state cannot be read." for the error value. No control starts a runner.

### Capability: Decision page, more context

#### Feature: Current step on a decision
- **Description**: The person sees what the project works on while they answer (W6).
- **Inputs**: `current` of the decision's project.
- **Outputs**: One line below the header: the label and text of the current step, with a link to the project page of the same project.
- **Behavior**: Absent when the project has no plan.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md
docs/source/tools/waypoint.rst
src/tools/waypoint/adapters/web/frontend/
├── e2e/layout.spec.ts                           # two more pages
└── src/
    ├── lib/api.ts                               # project calls and plan actions
    ├── lib/api.test.ts
    ├── lib/inbox.ts                             # kinds
    ├── lib/inbox.test.ts
    ├── lib/projects.ts                          # Maps to: Projects page
    ├── lib/projects.test.ts
    ├── lib/plan.ts                              # Maps to: Step actions
    ├── lib/plan.test.ts
    ├── lib/touch-targets.test.ts
    ├── lib/components/TabBar.svelte             # Maps to: Two tabs
    ├── lib/components/InboxItem.svelte          # Maps to: Items with their action in the list
    ├── lib/components/StatusWord.svelte
    ├── lib/components/ProjectLine.svelte
    ├── lib/components/PlanStep.svelte           # Maps to: Steps
    ├── lib/components/StepSheet.svelte
    ├── lib/components/StepEditor.svelte
    ├── lib/components/WaitLine.svelte
    ├── lib/components/RunnerPanel.svelte        # Maps to: Runner part
    ├── lib/components/SessionList.svelte
    └── routes/
        ├── +layout.svelte                       # the tab bar
        ├── +page.svelte                         # inbox kinds
        ├── page.svelte.test.ts
        ├── decision/[id]/+page.svelte           # current step
        ├── decision/[id]/page.svelte.test.ts
        ├── projects/+page.svelte
        ├── projects/page.svelte.test.ts
        ├── project/[id]/+page.ts
        ├── project/[id]/+page.svelte            # Maps to: Project page
        └── project/[id]/page.svelte.test.ts
```

### Module: lib
- **Location**: `src/tools/waypoint/adapters/web/frontend/src/lib/api.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/inbox.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/projects.ts`, `src/tools/waypoint/adapters/web/frontend/src/lib/plan.ts`
- **Maps to capability**: Inbox, Projects, Plan
- **Responsibility**: All logic, as pure functions and small stores.
- **Exports**:
  - `foldProjects(projects)` - the repository groups with the folded part
  - `reconcileProjects(shown, live)` - the still-list rule for the project list
  - `planAction(project, sum, name, args)` - sends an action; gives the new view, or the changed-plan case, or the failure
  - `stepsDone(plan)` - the text `3/7` from `done` and `total` of a project's plan facts in the list
- **New symbols**: `foldProjects`, `reconcileProjects`, `planAction`, `stepsDone`

### Module: components and routes
- **Location**: the ten component files and the routes that the tree names, each below `src/tools/waypoint/adapters/web/frontend/src/`
- **Maps to capability**: Navigation, Inbox, Projects, Plan, Runner
- **Responsibility**: Markup and wiring. A page calls the functions of the lib module and holds no rule of its own. Each control has the class "tap" of PRD 00289.
- **Exports**:
  - `TabBar`, `StatusWord`, `ProjectLine`, `PlanStep`, `StepSheet`, `StepEditor`, `WaitLine`, `RunnerPanel`, `SessionList`
- **New symbols**: `TabBar`, `StatusWord`, `ProjectLine`, `PlanStep`, `StepSheet`, `StepEditor`, `WaitLine`, `RunnerPanel`, `SessionList`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **lib**: the calls and the pure rules

### Core Layer (Phase 1)
- **components**: Depends on [lib]
- **inbox page and tab bar**: Depends on [components]

### Integration Layer (Phase 2)
- **projects page and project page**: Depends on [components, lib]
- **layout test and documents**: Depends on [the pages]

## Implementation Phases

### Phase 0: Foundation
**Goal**: The rules of the new pages as tested functions.

**Tasks**:
- [ ] Write `lib/projects.ts` and `lib/plan.ts`, and extend `lib/api.ts` and `lib/inbox.ts` (no deps) - Acceptance: `npx vitest run src/lib/projects.test.ts src/lib/plan.test.ts src/lib/inbox.test.ts src/lib/api.test.ts` in the frontend folder passes, with tests named "folds_projects_without_plan_and_session", "status_changes_in_place_and_order_stays", "changed_plan_is_its_own_case", "commit_warning_is_not_a_failure", "next_in_project_counts_each_kind".

**Exit Criteria**: The test command above passes.

### Phase 1: Core
**Goal**: The inbox shows and handles each kind, and the tab bar is there.

**Tasks**:
- [ ] Write `TabBar` and put it into `+layout.svelte` (depends on: Phase 0) - Acceptance: `npx vitest run src/routes/page.svelte.test.ts` passes, with tests named "tab_bar_shows_inbox_count", "login_page_has_no_tab_bar".
- [ ] Extend the inbox item component and the inbox page with the kinds `runner`, `session` and `wait` and their actions (depends on: the task above) - Acceptance: `npx vitest run src/routes/page.svelte.test.ts` passes, with tests named "accept_marks_runner_item_done_in_place", "paused_runner_has_resume", "succeeded_sends_index_and_sum_of_the_item", "changed_plan_on_succeeded_reads_inbox_again", "succeeded_stays_in_project", "not_yet_sends_nothing_and_says_still_waiting", "wait_item_shows_its_instructions", "blocked_session_has_no_action_and_links_to_its_project_only", "failed_action_shows_reason_on_item".
- [ ] Show the current step on the decision page (depends on: Phase 0) - Acceptance: `npx vitest run "src/routes/decision/[id]/page.svelte.test.ts"` passes, with tests named "shows_current_step_of_its_project", "no_plan_shows_no_step_line".

**Exit Criteria**: `npx vitest run src/routes` passes for the two pages above.

### Phase 2: Integration
**Goal**: The two project pages, measured on a phone width.

**Tasks**:
- [ ] Write `StatusWord`, `ProjectLine` and the Projects page (depends on: Phase 1) - Acceptance: `npx vitest run src/routes/projects/page.svelte.test.ts` passes, with tests named "one_line_for_each_project_under_repository", "status_is_text_not_color_alone", "change_event_reads_projects_again", "new_status_does_not_reorder_the_list".
- [ ] Write `PlanStep`, `WaitLine`, `StepSheet`, `StepEditor`, `SessionList`, `RunnerPanel` and the project page (depends on: Phase 1) - Acceptance: `npx vitest run "src/routes/project/[id]/page.svelte.test.ts"` passes, with tests named "project_page_links_to_no_other_project", "opens_at_current_step", "box_tap_sends_toggle_with_sum", "changed_plan_keeps_editor_text_and_says_so", "delete_asks_first", "stop_asks_first", "locked_route_shows_its_reset_time", "runner_part_shows_the_active_step", "unfit_check_has_no_check_control", "check_of_a_person_shows_instructions_and_takes_the_answer", "check_shows_what_the_check_says", "fix_control_only_when_fixable", "no_control_starts_a_runner", "event_for_this_project_reads_again_and_keeps_editor", "plan_text_with_script_is_shown_as_text".
- [ ] Add the Projects page and a project page (a plan of 12 steps with details, a wait, a runner with held steps, long step texts) to `e2e/layout.spec.ts`, and keep `lib/touch-targets.test.ts` passing for the new files (depends on: the two tasks above) - Acceptance: `npx vitest run src/lib/touch-targets.test.ts` passes, and `npx playwright test --list` lists the two new pages at both widths. The run itself happens in CI.
- [ ] Document the pages in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: the first two tasks of this phase) - Acceptance: `rg -n -i "step sheet" docs/source/tools/waypoint.rst` finds a line.

**Exit Criteria**: `npm test` and `npm run build` in the frontend folder pass, and `uv run --extra waypoint-web pytest -m waypoint` and `uv run pytest tests/dev/test_hatch_build.py` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: the inbox holds a runner item with two held steps; the person taps Accept → Expected: the action is sent, the item is marked as done in its place, and no other item moves.
- **Happy path**: on a project page the person ticks the current step → Expected: the action carries the sum, the step is ticked, the pointer is on the next step, and the page stays on this project.
- **Edge case**: an agent changes the plan while the person edits a step → Expected: the save is refused once, the page shows the new plan and the notice, and the typed text is still in the editor.
- **Edge case**: the status of three projects changes while the person reads the Projects page → Expected: the three words change in place, and no line moves.
- **Error case**: the check of a wait cannot run (no sandbox route) → Expected: the step on the project page shows the server's text (`still waiting (not run: ...)`), and the wait is unchanged.
- **Error case**: a step text that holds a script tag → Expected: it is shown as text.

## Risks

- **Too many controls for a phone**: one sheet for the step actions, short actions in the list, and the layout test at 375 px.
- **A tap by mistake changes a plan**: a tick is one tap and can be undone by a second tap; Delete, Stop and Stop session ask first.
- **The runner part shows a format of another program**: the server gives a small normalized view (PRD 00294), and the page shows the error value in words.
- **The app grows past what one person can check by eye**: the rules are functions with tests; the pages hold no rule.
- **The check on a real iPhone is outside this PRD**: no test here has a device; the Herdr home intake item for the cutover holds the person's run on the phone (accept the held steps of a runner, tick a step).
