---
default_model: opus
model_tier_rationale: equivalence obligation - the store and each command must behave as the JavaScript reference does
---

# Waypoint 1 of 11: decisions

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements D1 to D5). This is the first of eleven PRDs (00286 to 00296). It builds no server and
no plan logic.

## Overview

### Problem Statement

Agents put questions to the person into a decision inbox, and wait for the reply. The inbox is a
Node script inside the Herdr app home (`bin/decision-inbox.mjs`), so only Herdr can show and
answer the questions. A web view for the phone (PRDs 00287 to 00290) needs the same store and
the same rules in gems, with no change for Herdr.

### Target Users

- Coding agents, which call `ask`, `append`, `read` and `wait`.
- The person, whose clients call `pending`, `reply` and `dismiss`.
- PRD 00288, which serves the store over HTTP.

### Success Metrics

- `uv run pytest -m waypoint tests/tools/waypoint` passes.
- The two-way test `test_store_reference.py` passes on a machine with Node 22.5 or later.
- `uv run waypoint decision pending` prints `[]` for a store that does not exist.

## Functional Decomposition

### Capability: Tool base

The new gems tool waypoint, with a CLI only for now.

#### Feature: Scaffold and registration
- **Description**: The tool exists, is installed as the command "waypoint", and is wired as each gems tool is.
- **Inputs**: `tools/lib/scaffold.py --name waypoint --description "Worktree plans and agent decisions" --multi-interface`.
- **Outputs**: The tool folder, the test folder, and the lines in `pyproject.toml` (script, `buvis.config_settings` entry point, hatch package, pytest marker "waypoint").
- **Behavior**: `waypoint --help` and `waypoint --version` exit 0. `manifest.toml` says `cli = true` and no other interface. `tools/lib/check_tool_wiring.py` passes.

#### Feature: Settings
- **Description**: The places of the tool's files are settings.
- **Inputs**: `~/.config/buvis/buvis-waypoint.yaml`, then `~/.local/.config/buvis/buvis-waypoint.yaml`, then the environment, as for each gems tool.
- **Outputs**: `state_dir` (default `$XDG_STATE_HOME/waypoint`, and `~/.local/state/waypoint` without that variable) and `decision_store` (default `<state_dir>/decisions.sqlite`).
- **Behavior**: `~` is expanded. A relative path is refused with a message that names the setting.

### Capability: Decision store

One SQLite file that this tool and the reference script both use.

#### Feature: Schema and compatibility
- **Description**: Opens a store that the reference made, and makes a store that the reference can use.
- **Inputs**: The path of the store.
- **Outputs**: A table `requests` with the reference's columns (`id TEXT PRIMARY KEY`, `terminal TEXT`, `title TEXT NOT NULL`, `messages TEXT NOT NULL`, `created INTEGER NOT NULL`, `revision INTEGER NOT NULL DEFAULT 1`, `state TEXT NOT NULL DEFAULT 'pending'`, `reply TEXT`) and two more: `project TEXT` and `answered INTEGER`.
- **Behavior**: `ask` makes the folder (mode 0700), the file (mode 0600) and the table when they are missing. Each writing command adds a missing new column with `ALTER TABLE`. A reading command works on a store without the new columns and reports them as null. Each connection sets SQLite's busy timeout to 5000 ms. Reading commands open the file read-only.

#### Feature: Text rules
- **Description**: The limits of the reference for each text.
- **Inputs**: A title, a question, a follow-up, a reply.
- **Outputs**: The trimmed text, or an error with the reference's sentence.
- **Behavior**: Trim the characters that JavaScript's `trim()` removes (its WhiteSpace and LineTerminator sets, as one constant) and no others. Refuse an empty text, a text longer than the limit counted in UTF-16 code units (title 120, others 8000), and a text with a character in `\x00-\x08`, `\x0b-\x1f` or `\x7f`: `<Label> must contain 1 to <limit> characters of plain text.` Refuse a title with a line feed: `Title must fit on one line.`

#### Feature: Commands
- **Description**: The seven commands of the reference, with its results and errors.
- **Inputs**: `ask <title> <question>`, `append <id> <follow-up>`, `read <id>`, `wait <id> [seconds]`, `pending`, `reply <id> <revision> <text>`, `dismiss <id> <revision>`.
- **Outputs**: One JSON value. `ask`: `{"id", "state": "pending"}`. `pending`: a list, oldest first (`created`, then row order). The others: one request with `id`, `terminal`, `title`, `messages` (a list), `created`, `revision`, `state`, `reply`, `project`, `answered`.
- **Behavior**:
  - `ask`: a new UUID, `terminal` from the environment variable HC_TERMINAL_ID (null without it), `created` in milliseconds, `project` from "Project of a folder".
  - `append`: adds the text to `messages` and raises `revision` by one, only while `pending`; else `Request is no longer pending.`
  - `wait`: seconds default 30, an integer from 1 to 120, else `Wait must be 1 to 120 seconds.` Reads every 500 ms and returns the request when it is no longer `pending` or when the time is over.
  - `reply` and `dismiss`: change the state to `answered` (with the text) or `dismissed` (reply null) and set `answered` to the time in milliseconds, only when the revision is the given one and the state is `pending`; else `The request changed. Review the latest version before trying again.` A revision that is no whole number of 1 or more: `Invalid request revision.`
  - An unknown id: `Request not found.` A store that does not exist: `pending` gives `[]`, `ask` makes it, each other command says `Request not found.`

#### Feature: Project of a folder
- **Description**: The project that holds the working folder of `ask`. Each later PRD of this chain uses this one rule for the root of a project.
- **Inputs**: A folder.
- **Outputs**: The real path of the project root, and which of the three cases gave it. The first that fits: the Git top level; the nearest folder at or above the folder that holds a `docs/dev/project-management` folder (the case of a tree that is part of a bare repository); the folder itself.
- **Behavior**: One `git rev-parse --show-toplevel` with fixed arguments, `GIT_OPTIONAL_LOCKS=0` and a limit of 5 seconds. A failure or a missing `git` is the case "in no Git work tree". The search above goes to the root of the file system, as the reference's `locate` does (`mods/tab-notes/plan.js` of the Herdr home).

### Capability: CLI

#### Feature: `waypoint decision`
- **Description**: The command group that agents and clients call.
- **Inputs**: The seven commands above as `waypoint decision <command>`.
- **Outputs**: On success, one line of JSON on stdout and exit 0. On an error of the store or of a rule, the sentence on stderr and exit 1.
- **Behavior**: Each command builds a frozen params object and runs a command class that returns `CommandResult`. A wrong number of arguments exits 2 with Click's usage text (the reference exits 1): the documentation names this one difference.

## Structural Decomposition

### Repository Structure

```
pyproject.toml                                   # script, entry point, package, marker
CHANGELOG.md                                     # Added: waypoint decision commands
README.md                                        # tool list
AGENTS.md                                        # tool list
docs/source/tools.rst                            # tool index
docs/source/tools/waypoint.rst                   # tool page
src/tools/waypoint/
├── __init__.py
├── __main__.py
├── manifest.toml
├── settings.py                                  # Maps to: Settings
├── dependencies.py                              # composition root
├── domain/
│   ├── __init__.py
│   └── decisions.py                             # Maps to: Text rules
├── adapters/
│   ├── __init__.py
│   ├── cli.py                                   # Maps to: waypoint decision
│   ├── store.py                                 # Maps to: Schema, Commands
│   └── gitrepo.py                               # Maps to: Project of a folder
├── params/
│   ├── __init__.py
│   └── decision.py
└── commands/
    ├── __init__.py
    └── decision/
        ├── __init__.py
        └── decision.py                          # the seven command classes
tests/tools/waypoint/
├── conftest.py
├── test_settings.py
├── domain/test_decisions.py
├── adapters/test_store.py
├── adapters/test_store_reference.py
├── adapters/test_gitrepo.py
├── adapters/test_cli_decision.py
├── commands/test_decision.py
└── fixtures/reference/decision-inbox.mjs        # byte copy of the reference, test fixture only
```

### Module: settings
- **Location**: `src/tools/waypoint/settings.py`
- **Maps to capability**: Tool base
- **Responsibility**: The settings class of the tool.
- **Exports**:
  - `WaypointSettings` - `state_dir`, `decision_store`
- **New symbols**: `WaypointSettings`, `state_dir`, `decision_store`

### Module: domain.decisions
- **Location**: `src/tools/waypoint/domain/decisions.py`
- **Maps to capability**: Decision store
- **Responsibility**: Pure rules: text limits, the request record, the error type.
- **Exports**:
  - `require_text(value, label, limit)` - the trimmed text or `DecisionError`
  - `Request` - the record, with `to_dict()`
  - `DecisionError` - an error whose text is the reference's sentence
- **New symbols**: `require_text`, `Request`, `DecisionError`, `JS_TRIM`

### Module: adapters.store
- **Location**: `src/tools/waypoint/adapters/store.py`
- **Maps to capability**: Decision store
- **Responsibility**: The only code that touches the SQLite file.
- **Exports**:
  - `DecisionStore` - `ask`, `append`, `read`, `pending`, `reply`, `dismiss`
- **New symbols**: `DecisionStore`

### Module: adapters.gitrepo
- **Location**: `src/tools/waypoint/adapters/gitrepo.py`
- **Maps to capability**: Decision store
- **Responsibility**: Git with fixed arguments.
- **Exports**:
  - `project_root(folder)` - a `Root` with the path and the case (git, tree or folder)
- **New symbols**: `project_root`, `Root`

### Module: commands.decision
- **Location**: `src/tools/waypoint/commands/decision/decision.py`, `src/tools/waypoint/params/decision.py`, `src/tools/waypoint/dependencies.py`
- **Maps to capability**: Decision store
- **Responsibility**: One command class for each command; ports come from `dependencies.py`.
- **Exports**:
  - `CommandAsk`, `CommandAppend`, `CommandRead`, `CommandWait`, `CommandPending`, `CommandReply`, `CommandDismiss`
- **New symbols**: `CommandAsk`, `CommandAppend`, `CommandRead`, `CommandWait`, `CommandPending`, `CommandReply`, `CommandDismiss`, `get_decision_store`

### Module: adapters.cli
- **Location**: `src/tools/waypoint/adapters/cli.py`
- **Maps to capability**: CLI
- **Responsibility**: Click commands; no logic.
- **Exports**:
  - `cli` - the entry point `waypoint.adapters.cli:cli`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **scaffold**: the tool folder and its registration
- **settings**: the paths
- **domain.decisions**: the text rules and the record

### Core Layer (Phase 1)
- **adapters.store**: Depends on [domain.decisions]
- **adapters.gitrepo**: Depends on []
- **commands.decision**: Depends on [adapters.store, adapters.gitrepo, settings]

### Integration Layer (Phase 2)
- **adapters.cli**: Depends on [commands.decision]
- **reference test**: Depends on [adapters.cli]

## Implementation Phases

### Phase 0: Foundation
**Goal**: The tool exists and its rules are pure code.

**Tasks**:
- [ ] Run the scaffold for the tool, set `manifest.toml` to CLI only, and keep the generated example command out (no deps) - Acceptance: `uv run waypoint --version` exits 0 and `uv run python tools/lib/check_tool_wiring.py` exits 0.
- [ ] Write `WaypointSettings` with `state_dir` and `decision_store` (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/test_settings.py` passes, with a test named "refuses_relative_store_path".
- [ ] Write `domain/decisions.py` (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/domain/test_decisions.py` passes, with tests named "counts_length_in_utf16_units", "keeps_file_separator_that_js_trim_keeps", "refuses_control_characters", "refuses_title_with_line_feed".

**Exit Criteria**: The three test files above pass.

### Phase 1: Core
**Goal**: The store and the command classes work without a CLI.

**Tasks**:
- [ ] Write `DecisionStore` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_store.py` passes, with tests named "ask_creates_private_store", "adds_new_columns_to_reference_store", "reads_store_without_new_columns", "refuses_reply_for_old_revision", "refuses_append_after_answer", "pending_is_oldest_first".
- [ ] Write `project_root` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_gitrepo.py` passes, with tests named "gives_worktree_root", "gives_folder_with_project_tree_above_outside_git", "two_folders_below_one_tree_give_one_root", "gives_folder_itself_without_git_and_tree", "missing_git_is_the_case_outside_git".
- [ ] Write the seven command classes, their params and `get_decision_store` (depends on: the two tasks above) - Acceptance: `uv run pytest tests/tools/waypoint/commands/test_decision.py` passes, with tests named "wait_returns_when_answered", "wait_returns_pending_at_deadline", "ask_records_project_and_terminal".

**Exit Criteria**: A request can be asked, appended to, answered and read through the command classes.

### Phase 2: Integration
**Goal**: Agents and Herdr can use the same store through either program.

**Tasks**:
- [ ] Wire `waypoint decision` in `adapters/cli.py` (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_cli_decision.py` passes, with tests named "prints_one_json_line", "rule_error_exits_1_on_stderr", "pending_without_store_prints_empty_list".
- [ ] Copy the reference script to `tests/tools/waypoint/fixtures/reference/decision-inbox.mjs` under one comment line that names its source, and write `test_store_reference.py` (depends on: the task above). Premise: `~/.config/herdr-app/bin/decision-inbox.mjs` exists and is the reference. Check it when the task starts; when it is missing, skip this task and report it, and write no stand-in. The test sets `XDG_STATE_HOME` to a temporary folder and points `decision_store` at `<tmp>/herdr-app/decisions.sqlite`. Without `node` of version 22.5 or later the tests are skipped, but with the environment variable WAYPOINT_REFERENCE=1 they fail in that case, so that this task cannot pass by a skip. The two tests of the Herdr home's `tests/decision-inbox.test.mjs` ("an agent retrieves its reply by ID after the user acts", "a follow-up keeps the thread and prevents resolving a stale view") each get a pytest in this file that runs the same steps on waypoint, with the reference's test name as its docstring - Acceptance: `WAYPOINT_REFERENCE=1 uv run pytest tests/tools/waypoint/adapters/test_store_reference.py` passes, with tests named "waypoint_answers_request_of_reference", "reference_answers_request_of_waypoint", "reference_reads_store_after_waypoint_added_columns", "agent_retrieves_its_reply_by_id", "follow_up_prevents_resolving_a_stale_view".
- [ ] Write `docs/source/tools/waypoint.rst`, add the tool to `docs/source/tools.rst`, `README.md` and `AGENTS.md`, and add the `CHANGELOG.md` entry (depends on: the first task of this phase) - Acceptance: `rg -n "waypoint" docs/source/tools.rst README.md AGENTS.md CHANGELOG.md` finds each file.

**Exit Criteria**: `uv run pytest -m waypoint`, `uv run mypy src/tools/waypoint`, `uv run ruff check src/tools/waypoint tests/tools/waypoint` and `uv run ruff format --check src/tools/waypoint tests/tools/waypoint` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: `ask`, then `reply` with revision 1 → Expected: `wait` returns the state `answered` with the reply, and `answered` holds a time.
- **Edge case**: `append` between the person's read and the reply → Expected: the reply with the old revision is refused with the reference's sentence, and the request is unchanged.
- **Edge case**: a store that the reference made → Expected: `pending` reads it read-only without a change of the file; the first writing command adds the two columns; the reference still reads and answers it.
- **Error case**: a title of 121 characters, a text with `\x07`, a wait of 0 seconds → Expected: the reference's sentence on stderr, exit 1, no row written.

## Risks

- **A difference in a rare text rule** (trim set, length unit): the rules are one pure module with a test for each difference between JavaScript and Python.
- **Two writers on one file**: both use SQLite's own locking with the same busy timeout; each change is one statement with its condition in the `WHERE` clause.
- **The reference changes in the Herdr home**: the fixture is a copy with its source in a comment; the two-way test fails loudly when a new copy no longer fits.
