# Plan edits, safe writes and wait checks (00293)

## Architecture fit

Waypoint already has the pure plan library (`domain/plan`: `toggle`, `point`, `add`, `set_wait`, `end_wait`, `repair`, `tidy`, `waits`, `verdict`, `unfit`, `visible`, `unhidden`, `lint`, `current`), the reads of PRD 00292 (`adapters/planfile.read_plan`, `adapters/gitrepo.locate`, `commands/plan/read.py`) and the sandbox route of PRD 00287 (`adapters/sandbox.route`, `dependencies.get_sandbox_route`). This PRD adds three adapters (write, git facts and commit, check runner) and one command module, wired by Click handlers that hold no logic. Layering holds: domain imports nothing from adapters, commands receive adapter callables by injection, the CLI imports lazily, so no plan command imports a web or SQLite module (L3).

The commands never commit and never create a plan. Only the server of PRD 00295 will call `commit_plan`.

## Module placement

Edits to existing files:

- `src/tools/waypoint/adapters/planfile.py`: add `PlanChanged` and `write_plan` beside `read_plan`.
- `src/tools/waypoint/adapters/gitrepo.py`: add `freshness` and `commit_plan`; split the subprocess call of `_git` into `_run` so commit can use its own environment and timeout.
- `src/tools/waypoint/commands/plan/read.py`: `CommandView` takes `freshness` and adds the key `freshness` at the end of the view value.
- `src/tools/waypoint/commands/plan/__init__.py`: export the six edit classes.
- `src/tools/waypoint/params/plan.py`: add `EditParams`.
- `src/tools/waypoint/dependencies.py`: add `get_plan_writer`, `get_plan_freshness`, `get_check_runner`, `get_sandbox_launcher`.
- `src/tools/waypoint/adapters/cli.py`: the six handlers.
- `src/tools/waypoint/spec/worktree-plan.md`, `docs/source/tools/waypoint.rst`, `AGENTS.md`, `CHANGELOG.md`.
- `tools/lib/waypoint_reference_driver.mjs`, `tools/lib/gen_waypoint_plan_fixtures.py`, `tests/tools/waypoint/fixtures/reference/{rules,rule_table}.json`, `tests/tools/waypoint/domain/plan/test_rule_table.py`.

New files: `adapters/checks.py`, `commands/plan/edit.py`, and the test files of the PRD.

## Interfaces & contracts

```python
# adapters/planfile.py
class PlanChanged(Exception):
    """The file is not the text that the caller read. str(exc) == "the plan changed"."""

def write_plan(path: Path, text: str, base_sum: str | None) -> str:
    """Replace the plan only over the text that was read. Return the SHA-256 hex of the bytes written.

    base_sum: sum of the bytes the caller read; None means the caller saw no file.
    Raises PlanChanged when the file's sum is not base_sum, or when a file exists and base_sum is None,
    or when no file exists and base_sum is not None.
    Raises ValueError when the file or the text is not UTF-8 (message "Plan is not valid UTF-8: <path>").
    OSError reaches the caller. No temporary file stays after a failure.
    """
```

Order in `write_plan`: encode `text` strictly, create the folder, write and fsync a temporary file `<name>.<random>.tmp` in the same folder and set its mode (mode of the old file, `0o644` for a new file, from the same open that read it), then read the target, compare the sums and `os.replace` with nothing between the comparison and the replace. The temporary file is removed on any `BaseException`.

```python
# adapters/gitrepo.py
def freshness(plan: PlanRef) -> dict[str, object] | None
    # None when plan.git is False. Else {"behind": int, "dirty": bool, "head": str | None, "stale": bool}.
    # behind: `git rev-list --count <last commit of the file>..HEAD`, 0 when the file has no commit or git fails.
    # dirty: `git status --porcelain -- <file>` prints a line. head: `git rev-parse HEAD`, None when it fails.
    # stale: behind > 0 and not dirty. Every call has GIT_OPTIONAL_LOCKS=0 and no GIT_DIR/GIT_WORK_TREE.

def commit_plan(plan: PlanRef) -> bool
    # False, with no git call, when not (plan.git and plan.branch).
    # False when `git status --porcelain -- <rel>` is empty. status failure -> RuntimeError("git status failed").
    # RuntimeError("the checkout is on another branch now, so the plan is not committed") when
    #   `git branch --show-current` != plan.branch.
    # Else `git add -- <rel>` then `git commit -q --no-verify -m "docs(plan): update worktree plan" -- <rel>`
    #   -> True. A failed step -> RuntimeError(stderr or stdout stripped, else "git commit failed").
    # <rel> is plan.file relative to plan.root. 30 s per call. No GIT_OPTIONAL_LOCKS.
```

```python
# adapters/checks.py
KEEP: str   # the reference's list, one string, source line in a comment
RUN: str    # the reference's script, one constant
def run_check(root: Path, command: str, route: Route, *, timeout: float = WAIT_MS / 1000) -> Verdict
```

`run_check` order: `unfit(command)` -> `Verdict(False, "still waiting (not run: the check <unfit>)")`; `route.kind == "none"` -> `"... (not run: no sandbox launcher was named)"`; `route.kind == "through"` and the launcher path does not match `/[^=]*` -> `"... (not run: the path of the sandbox launcher cannot be used)"`. The command of a person (`hand`: `ask:` or `false`) is refused by the caller, and `run_check` also refuses it: `"still waiting (not run: a person makes this check)"`. Arguments:

- direct: `["/bin/sh", "-c", RUN, "sh", str(root), command]`, `cwd=root`.
- through: `["/usr/bin/env", "GIT_DIR=/dev/null", str(launcher), "/bin/sh", "-c", RUN, "sh", str(root), command]`, `cwd="/var/empty"` when that folder exists, else `"/"`.
- `Popen(..., stdin=DEVNULL, stdout=PIPE, stderr=PIPE, start_new_session=True)`, `communicate(timeout=timeout)`. On `TimeoutExpired`: `os.killpg(pid, SIGKILL)`, reap, `verdict(TimeoutError("the check ran longer than 30 seconds"), True)`. `OSError` on start: `verdict(exc, True)`. Exit code `rc >= 0`: `verdict({"code": rc, "stderr": <decoded errors="replace">})`; a signal death: `verdict({"code": None})`.

```python
# params/plan.py
@dataclass(frozen=True)
class EditParams:
    folder: Path
    args: tuple[str, ...]      # every word after the command name, as typed
    sum: str | None = None     # --sum
```

```python
# commands/plan/edit.py   each: __init__(params, locate, read_plan, write_plan); execute() -> CommandResult
class CommandFix; CommandDone; CommandPoint; CommandAdd; CommandWait
class CommandWaits  # __init__(params, locate, read_plan, route: Route, launcher: Path, run_check)
USAGE: str  # the reference's USAGE with "plan" replaced by "waypoint"
```

Behavior of the six, as `bin/plan.mjs` (word "plan" in a command line replaced by "waypoint"; `plan:` error prefixes stay):

- `locate` None -> error `plan: not inside a project checkout`; no file -> `plan: no plan at <file> (do not create one unasked)`. Both are errors of the command, never of the writer.
- `find(n)`: `L<k>` is a line, else label `n` (a trailing `.` allowed). Errors: `plan: line <k> is not a step`, `plan: no step <n>`, and for a label that names several steps `plan: <n> names <c> steps, nothing changed. Use a line:\n  L<line>  <label> <text.strip()>` per step.
- A command that makes the same text -> `plan: nothing changed`.
- `--sum`: when set and not equal to the sum read, error `the plan changed` before any edit. The sum passed to `write_plan` is the given sum, else the sum read.
- Success output: the labels that moved (`new labels (correct each "step N" reference): <a> is <b>, ...`, only for `fix` and for `add --before`), then `current(next)` or `no open step`, then `faults:\n<lint lines>` when `lint(next)` finds any. All on stdout, each with one final LF.
- `PlanChanged` -> error `the plan changed`. `ValueError`/`OSError` -> error with the text.
- `done [N]`: today's date (`datetime.date.today().isoformat()`); no N and no open step -> `plan: no open step`. `point N`, `add "text" [--before N]` (refuses `plan: the new step would be finished. Check its text and parent step.`), `wait N "who" --check|--ask`, `wait N --end` exactly by the reference, including all refusals and the `USAGE` for each wrong argument shape. `--check` with a check of a person that has no instructions (`false`, `ask:`) is refused with the reference's words; `--ask` writes `ask: <instructions>`.
- `waits`: for each wait the lines `<label> <unhidden title>`, `  waits for: <who>`, `  check: <ask:... | visible(check) | none>`, `  result: <...>`. Result order: hand check -> `ends by hand (...)` as the reference; no check -> `no check (write one: waypoint wait L<n> "<who or what>" --check "<command>")`; `unfit` -> `not run (the check <unfit>)`; route `none` -> `not run (this shell is outside the agent sandbox, and the sandbox launcher <launcher> is not here: read the command, and run it yourself only if you would run it as your own command)`; else `run_check(...).text`. No wait -> `no step waits`. Route `through` -> stderr line `plan: this shell is outside the agent sandbox: each check runs through <launcher>`. It never writes.

View: `value["freshness"]` is `freshness(plan)` or `None` when there is no plan reference. Clients can use `waypoint view --json` and then `--sum`.

CLI: each handler takes `--folder` (default `.`) and `--sum`; `fix`, `done`, `point`, `add`, `wait` use `context_settings={"ignore_unknown_options": True}` and `nargs=-1` for the words, so `--check` and `--before` reach the command class. `--sum` and `--folder` are Click options; a value that equals one of them is not a word. Handlers print with the existing `_print_plan`.

## Data flow

Handler -> `EditParams` -> command class: `locate(folder)` -> `read_plan(file)` gives text and sum -> pure library edit -> `write_plan(file, next, sum)` -> output text. `waits` reads once and runs checks one after another, each through `run_check`, which starts one process in its own session. `view --json` adds `freshness(plan)`. The server (PRD 00295) calls `write_plan` with the sum its client drew and then `commit_plan`.

## Reuse inventory

- `adapters/planfile.read_plan`, `adapters/gitrepo._git`, `project_root`, `locate`, `PlanRef`; `adapters/sandbox.Route`, `route`, `dependencies.get_sandbox_route`; `settings.sandbox_launcher`.
- `domain/plan`: all edits, `verdict`, `unfit`, `visible`, `unhidden`, `waits`, `current`, `lint`, `repair`, `tidy`; `WAIT_MS`.
- `buvis.pybase.filesystem.atomic_write` was considered for `write_plan`: it replaces without comparing, and doing the comparison before it leaves the write and fsync inside the race window. `write_plan` keeps its tempfile, fsync, mode and `os.replace` steps, and compares last.
- Searches: `rg "atomic|tempfile|killpg|start_new_session|Popen" src` found `atomic_write` only for the write, and no process-group helper (the same terms with `kill`, `spawn`, `session`). Control searches with a term known to exist returned hits.

## Alternatives considered

1. Smallest diff: call `atomic_write_text` after a sum check. Rejected: the window between check and replace includes a tempfile write and fsync.
2. Run the reference `plan.mjs` from Python. Rejected: needs Node and the Herdr home.
3. Chosen: three small adapters and injected command classes. The extra size over option 1 is `write_plan` (about 40 lines), which buys the short race window of the Herdr panel.

## Risks & edge cases

- A write between comparison and replace is not locked (agents do not hold locks); the window is as short as the Herdr panel's.
- The reference refuses saves while a saved parallel group of the plan runner owns the plan. Waypoint has no runner store before PRD 00294, so this PRD does not port that refusal; the two reference rules that state it are listed as left out, with the runner as the reason. PRD 00294 must decide whether `done` and the other edits refuse while a runner owns a group.
- A check kills its process group after 30 s; a detached grandchild that left the group survives (as in the reference).
- A `commit_plan` on a detached HEAD returns False and runs no git call.
- Next changes: the web server calls `write_plan` and `commit_plan` per action (the signatures already carry the sum); a delete-step action needs `remove` plus a write, and still must not delete the file.

## Test strategy outline

Named tests as the PRD lists them in `test_planfile.py`, `test_gitrepo_plan.py`, `test_checks.py`, `commands/test_plan_edit.py`, `adapters/test_cli_plan_edit.py` (reference test names as docstrings), `test_cli_start_time.py` (skipped when `CI` is set) and `test_rule_table.py` (rule rows: pytest or `left out: <reason>`; no row `later`). Checks use a stand-in launcher script and a pty helper for the terminal test. Gate: `uv run pytest -m waypoint`, mypy, ruff check and format.

## Review log
dispatch 1 (claude, review-readonly sub-agent): cardinal-sin 0, blocker 2, non-blocker 11, question 2
dispatch 2 (codex, native, yolo inside the outer sandbox): cardinal-sin 4, blocker 3, non-blocker 1

Resolved in the design (decided here, one line each):
- Runner ownership (both reviewers): the edit commands refuse while a Herdr runner state file holds a `batch`, as `plan.mjs` does. New `adapters/runner_guard.py` `owning_group(root) -> str | None` reads `$XDG_STATE_HOME/herdr-plan-runner/<slug>/state.json` with `slug = re.sub(r"[^A-Za-z0-9]+", "-", root)`. Text: `plan: the runner owns parallel group <name>. Check plan-run.mjs status before editing.` The two reference rules that state it get a pytest. The risk note above is withdrawn.
- Unbounded check output (both): stdout goes to the null device; stderr is drained by a reader thread that keeps the first 64 KiB. After the limit the group is killed, and the wait for the child ends after 2 s without waiting for pipe EOF.
- New plan file: published with `os.link` of the temporary file, so a file that appeared meanwhile gives `PlanChanged`. Two writers that start from the same sum stay a documented window (no lock file: agents do not take one). A symlinked plan is replaced by a plain file, as `atomic_write` does.
- Commit: `git -c core.hooksPath=/dev/null commit --no-verify`, so no hook runs (prepare-commit-msg and post-commit included). `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE` are cleared in every call. The window between the branch check and the commit stays as in the reference.
- `freshness` returns null when `rev-list` fails for a file that has a commit.
- `done` uses the UTC date, as the reference. `L<k>` needs ASCII digits and 1 <= k <= lines.
- Dropped (gate 3, no real harm): a restore path for edits (plans live in Git, and the reference has none), a version policy for `view --json` (additive within v1, as PRD 00292 says), Click's handling of a bare `--` and `--help` in a step text.
- The 00295 server must derive the folder from its own project list and call `commit_plan` and `run_check` only for plans it located itself: recorded for PRD 00295.
