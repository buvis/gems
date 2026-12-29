# Read a checkout plan (00292)

## Architecture fit

Waypoint already parses Herdr plans. Reuse that pure library behind command classes. The local user owns the checkout. The CLI reads one local file on demand, reports failures through the result, and never starts a wait check. No persistent state changes.

## Module placement

Under src/tools/waypoint, extend adapters/gitrepo.py and add adapters/planfile.py. Add params/plan.py and commands/plan/{__init__,read}.py. Wire dependencies.py, adapters/cli.py and manifest.toml. Extend the exact command inventory in tests/tools/waypoint/adapters/test_cli_serve.py. Add the four PRD test files, guide and changelog. Change pyproject.toml only if the wheel lacks the spec.

## Interfaces & contracts

- Adapters. Frozen PlanRef(root: Path, branch: str | None, git: bool, file: Path). locate(folder: Path) -> PlanRef | None uses project_root and plan_path. Kind folder gives None. Kind tree and detached Git use next.md. Use fixed branch --show-current via _git (5 seconds, GIT_OPTIONAL_LOCKS=0), empty bytes mean detached, None means failure and raises ValueError naming the root, map every slash to a dash. read_plan(path: Path) -> tuple[str | None, str | None] reads once, returns strict UTF-8 preserving line endings and SHA-256 hex of those same bytes. Only FileNotFoundError gives (None, None). Invalid UTF-8 raises ValueError naming the file.
- Commands. Frozen PlanParams(folder: Path). CommandShow, CommandCheck and CommandView each take (params: PlanParams, locate: Callable[[Path], PlanRef | None], read_plan: Callable[[Path], tuple[str | None, str | None]]). CommandSpec() takes no arguments. All expose execute() -> CommandResult. Map OSError and ValueError to failure with error. Use importlib.resources.files("waypoint").joinpath("spec", "worktree-plan.md").read_bytes().decode("utf-8") for exact spec output.
- Text. show returns output with final LF, content of first parsed step with here or "no open step", then "file: <absolute path>", then "fault: <sentence>" for each lint fault. Success even with faults. The library sets here on the first open step when no marker exists. As observed in Node 26.15.1, check outputs each bare sentence with LF on stdout, fails iff faults, silent on success. Both fail with error "plan: not inside a project checkout" or "plan: no plan at <absolute path> (do not create one unasked)" as applicable. Errors go to stderr with LF. Exit 0 for success, 1 for failure.
- View. metadata["value"] holds file (absolute string or null outside a project), exists (bool), sum (hex or null), steps (outline rows via to_json including details), current (zero-based index in steps of first step with here, else null), faults (list[str] from lint), fixable (repair(text) != text), waits (waits via to_json). Missing or outside yields false flags, null sum and current, empty lists. Empty file exists. Keep this CLI schema additive within v1.
- Wiring. get_plan_locator() and get_plan_reader() return the adapter callables. Lazy Click handlers for show, check and view take --folder defaulting to cwd. view --json emits one compact JSON line, otherwise indent 2. spec has no options. Route this machine protocol through the console adapter streams console.console.file and console.err_console.file, preserving text without Rich rendering or extra LF.

## Data flow

Resolve a folder once per command, read once, then derive each field from that snapshot. Show uses parsed rows for a nested step. View uses the containing outline row. Spec reads only package data.

## Reuse inventory

- adapters/gitrepo.py project_root and _git already handle linked checkouts and inherited Git variables.
- domain/plan/shape.py plan_path, parse, content, outline, waits and to_json supply file names, text and structured data. domain/plan/lint.py supplies lint and repair.
- adapters/cli.py _print_result demonstrates compact UTF-8 JSON. commands/decision/decision.py shows injected callables. No matching plan reader found with read, load, decode, resolve, sha256, sum, render, serialize and resources searches. Use standard library bytes, hashlib and importlib.resources.

## Alternatives considered

Putting everything in Click saves files but duplicates work for the next web adapter. Calling Node needs a separate installation. Use injected Python commands to keep one implementation and the existing parser.

## Risks & edge cases

Local plans must fit in memory like the reference. Never use a repaired copy for the digest. Later edits must compare the original sum. Project listings can call locate independently. Web actions will need their own project authorization and path checks before access.

## Test strategy outline

Use all named PRD tests, literal reference transcripts from Node in a temporary checkout, exact streams and exits, a linked checkout with three plans, non-Git trees, nested rows, inert waits, empty, missing, invalid and CRLF bytes. Compare spec from a wheel installed outside the source tree. Run Waypoint tests, mypy, Ruff and the repository gate.

## Review log
dispatch 1 (claude): cardinal-sin 0, blocker 4, non-blocker 7, question 7

Kiro claude-opus-5.5 high, sess_b4d811f6-48a3-4f42-892e-ce3b117aa7e1. Resolved the clean check conflict by direct observation. Confirmed parse supplies the fallback, specified string faults and distinguished a failed branch query from a detached checkout.

The reviewer noted dynamic paths in literals, transcript provenance, wheel coverage, versioning, JSON errors, locale and memory use. Questions covered package name, CRLF and BOM repairs, JSON newline, unborn branches, nested pointers, folder validation and the extra inventory files.
dispatch 2 (codex): cardinal-sin 0, blocker 1, non-blocker 1, question 1

Native Codex gpt-6.3-astra high, /root/design2. Resolved the output rule by using the existing console streams. The reviewer asked about the nested index and noted that a failed lint result needs stdout.
dispatch 3 (codex): cardinal-sin 0, blocker 0, non-blocker 1, question 2

Native Codex gpt-6.3-astra high, /root/design3 and /root/design3retry. The first pass raised only the prior lint output and nested index points. The engagement retry also noted that project_root falls back to tree or folder on an unavailable Git top level. Keep the existing root rule as required by C1.
