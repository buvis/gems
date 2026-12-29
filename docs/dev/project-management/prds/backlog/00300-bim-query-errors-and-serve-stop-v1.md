---
design: skip
eligibility: test -z "$(rg -l _start_cache_refresh src/tools/bim/shared)"
default_model: opus
model_tier_rationale: thread pool and shutdown timing in serve, and one error contract for the command line and HTTP
---

# bim query names a query mistake, and bim serve stays usable

Source: QA run agoge 2026-12-27, findings 7, 21, 26 and 29. The frontmatter check waits for PRD 00297, which removes the cache that parallel web queries would share.

## Problem

One note whose `date` is text stops every query that sorts by `date`, with a stack trace. `bim edit -s date=soon` and the web editor can write such a note. A query file that does not exist, a query file with broken YAML, and an expression such as `1/0` also end in a stack trace on the command line and in HTTP 500 in the web app. In `bim serve` a long query blocks every other request, because it runs on the event loop. Ctrl-C does not stop the server while a browser tab is open, because the event stream never ends.

## Solution

Sort values that do not compare after the values that do. Refuse a `date` that is not a date where bim writes one. Turn each query mistake into one line on the command line and into HTTP 422 on the web. Run web queries in the thread pool, as the sync action does. Give the server a short shutdown limit.

## Requirements

### Must have
- A sort never raises. Values of the kind that is most frequent in the field compare with each other; all others come after them in both orders, in a stable order, and empty values come last, as today.
- `bim edit -s date=<text that is not a date>` and the web patch refuse the value, name it, and leave the note unchanged.
- These mistakes give one line without a stack trace and exit code 1, in `query`, `show`, `edit`, `format`, `archive`, `delete` and `sync`: a missing query file, a query file with broken YAML or a wrong shape, an expression that raises.
- The same mistakes give HTTP 422 with the same text in `exec_query` and `exec_adhoc`.
- While a query runs, `GET /api/health` answers.
- After Ctrl-C the server ends in 5 seconds or less, also with an open event stream.

### Nice to have
- None.

## Implementation

### Module: Query use case
- **Location**: `src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py`
- **Responsibility**: `_make_comparator` orders values that do not compare. An expression that raises becomes a `ValueError` that names the expression and the note.
- **Exports**: `QueryZettelsUseCase`

### Module: Query input on the command line
- **Location**: `src/tools/bim/shared/query_paths.py`, `src/tools/bim/note_read_cli.py`, `src/tools/bim/commands/query/query.py`
- **Responsibility**: One function loads the spec from a name, a path or a string and reports a mistake. `query` and `resolve_query_paths` use it instead of their two copies.
- **Exports**: `load_query_spec`
- New symbols: `load_query_spec`

### Module: Date check
- **Location**: `src/tools/bim/commands/edit_note/edit_note.py`, `src/tools/bim/commands/serve/_actions.py`
- **Responsibility**: Both write paths refuse a `date` that the front matter parser does not read as a date. The check is one function in the shared edit code.
- **Exports**: no change

### Module: Web server
- **Location**: `src/tools/bim/commands/serve/_routes.py`, `src/tools/bim/commands/serve/serve.py`
- **Responsibility**: Run `_run_query` through `run_in_threadpool`, map query mistakes to HTTP 422, and set the graceful shutdown limit of uvicorn to 3 seconds.
- **Exports**: no change

### Module: Tests and changelog
- **Location**: `tests/lib/zettel/query/test_query_zettels.py`, `tests/tools/bim/test_query.py`, `tests/tools/bim/test_edit_note.py`, `tests/tools/bim/test_serve_queries.py`, `tests/tools/bim/test_serve_actions.py`, `tests/tools/bim/test_serve_shutdown.py`, `CHANGELOG.md`
- **Responsibility**: One test for each Must-have line.
- **Exports**: none
- New symbols: `tests/tools/bim/test_serve_shutdown.py`, `test_sort_puts_a_text_date_after_real_dates`, `test_failing_expression_is_a_value_error`, `test_query_mistake_is_one_line`, `test_edit_refuses_a_text_date`, `test_patch_refuses_a_text_date`, `test_query_mistake_is_422`, `test_health_answers_while_a_query_runs`, `test_server_stops_with_an_open_event_stream`

### Dependencies
- Query use case: no dependencies (foundation)
- Query input on the command line: depends on [Query use case]
- Date check: no dependencies (foundation)
- Web server: depends on [Query use case]
- Tests and changelog: depends on [Query input on the command line, Date check, Web server]

## Tasks

### Phase 0: Foundation
- [ ] Sort without an error - `test_sort_puts_a_text_date_after_real_dates` passes for both orders, and it fails on the code before this PRD with `TypeError`
- [ ] Name the expression and the note when an expression raises - `test_failing_expression_is_a_value_error` passes

### Phase 1: Core
- [ ] Load the query spec in one place (depends on: Phase 0) - `test_query_mistake_is_one_line` passes for a missing file, broken YAML, a wrong shape and `1/0`, each through `query` and through `show`
- [ ] Refuse a `date` that is not a date (depends on: Phase 0) - `test_edit_refuses_a_text_date` and `test_patch_refuses_a_text_date` pass, and the file content is unchanged in both
- [ ] Map mistakes to HTTP 422 and run queries in the thread pool (depends on: Phase 0) - `test_query_mistake_is_422` passes, and `test_health_answers_while_a_query_runs` passes with an evaluator that waits on an event
- [ ] Limit the shutdown (depends on: Phase 0) - `test_server_stops_with_an_open_event_stream` starts the server as a process, opens `GET /api/events`, sends SIGINT, and sees the process end in 5 seconds
- [ ] Add the Fixed lines to `CHANGELOG.md` (depends on: the tasks before) - `rg -n 'query mistake' CHANGELOG.md` finds a line

## Success Criteria

- Each named test passes.
- The full test suite, ruff and mypy pass once at the end.
