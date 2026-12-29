# Waypoint plan format, PRD 00291

## Architecture fit

The plan module is an internal adapter contract in buvis-gems. Its version follows the package. Update signatures, records, consumers and parity tests in the same change if the reference changes.

Waypoint needs the same meaning for a plan in every adapter. Keep the port in the domain, with no clock, process, file access or dependency on Node. Only maintainers use the reference tools. Leave CLI and disk operations to 00292 and 00293.

## Module placement

- Add `tools/lib/{gen_waypoint_plan_fixtures.py,waypoint_reference_driver.mjs,compare_waypoint_reference.py}`.
- Add `src/tools/waypoint/domain/plan/{__init__,shape,lint,edit,checks}.py` and `src/tools/waypoint/spec/worktree-plan.md`.
- Under `tests/tools/waypoint`, add `fixtures/reference/{plan_corpus,rules,rule_table}.json`, `domain/plan/{__init__,test_corpus,test_rule_table,test_shape_rules,test_lint_rules,test_edit_rules,test_check_rules}.py` and `test_spec_examples.py`.
- Edit `docs/source/tools/waypoint.rst` for maintainers. The port exposes no new user command.

## Interfaces & contracts

Export these functions from `waypoint.domain.plan`. All text, root, body, fresh, base, who, command, date and details arguments are str. Line indices i and shifts by are int, zero based. Keep LF splits, including trailing empty rows.

- shape.py provides parse(text) -> list[Row], current(text) -> str | None, outline(text) -> list[OutlineRow], content(text, i) -> str, details(text, i) -> str, waits(text) -> list[Wait], plan_path(root, branch: str | None) -> str. Put shared character, fence, wait, indent and block helpers here or with their first consumer. Put the length and fitness primitive here if needed by waits before checks.py exists. Keep imports acyclic.
- lint.py provides lint(text) -> list[str], repair(text) -> str, tidy(text) -> str. Preserve the reference order and punctuation.
- edit.py provides toggle(text, i, date), point(text, i), retitle(text, i, body), add(text, body, before: int | None = None), redetail(text, i, body), remove(text, i), shift(text, i, by), set_wait(text, i, who, command), end_wait(text, i), all returning str. moved(text, i, by) -> Move. follow(base, i, fresh) -> int, -1 if lost. Guard negative indices.
- checks.py provides unfit(command) -> str | None, visible(command) -> str, unhidden(text) -> str, literal(text) -> str, unpointed(details) -> str, verdict(result: dict[str, object] | str | BaseException | None, threw: bool = False) -> Verdict, nudge(plan: dict[str, object], problems: Sequence[str] = (), stale: bool = True, unsaved: bool = False) -> str. CHECK_MAX = 300, WAIT_MS = 30000.
- Each record is a dataclass with to_json() -> dict[str, object]. Row has only blank=true on blank lines. Other rows have indent and kids (int), marker, text and prefix (str), head, step, box, here, current, own, done and code (bool). Optional keys label, waits and check are strings, checks is a list of indices on steps, orphan appears only when true. OutlineRow adds line and, only on steps, details and wait (null or wait fields). Wait has line, label, who, check, at, hand, ask, unfit and title. Omit line and label in the nested wait. at is -1 without a check, hand is bool, check, ask and unfit may be null. Move has text and line. Verdict has over and text. Keep false, empty and explicit null values.
- `gen_waypoint_plan_fixtures.py --herdr-home DIR [--check]` writes compact JSON atomically or compares bytes and exits 1 on drift. plan_corpus.json has header with Node version, three SHA-256 digests by reference path and sorted pure export names, and entries of {fn,args,result} with JS names. rules.json lists test names. rule_table.json maps each name to a Python test or "later: 00293".
- `compare_waypoint_reference.py --herdr-home DIR FILE...` reads UTF-8 bytes, sends text to a separate driver mode on stdin and compares parse, lint, current, outline and waits. Report file, function and equal/different only. Return 1 on any difference. No fixture, test module or check execution in this mode.

## Data flow

1. Check Node >=22.15 and read the three trusted reference files. Load plan.js with registerHooks and a herdr stand-in forwarding to the test harness. A second hook redirects the test import to wrapped exports. Preserve real node:test execution and collect names at registration. Run under a temporary TMPDIR outside any checkout. Keep reporter output separate from machine data and require a successful test process.
2. Collect calls of non-async exports. Reject non-JSON values including promises, undefined, Error objects and lossy nested values. Do not synthesize probe, which returns a Promise. Delay serialization until after timed assertions. Run all five read operations on every marked example and each synthetic text trap. Cover uncalled exports (including moved) with valid synthetic arguments. Deduplicate and sort deterministically. Commit before the port.
3. Also record repair, tidy and edits on short trap inputs. Use a small composite plan to exercise negative and past-end indices, blanks, headings, details, fences and real steps. Use the reference results for each operation, including unchanged text for missing edit targets and -1 for a lost step.
4. Replay each entry through the public Python API. Translate planPath, setWait and endWait to snake case. Ignore extra JS map callback arguments only where the reference ignores them. Compare type-sensitive JSON values with dataclass conversion.
5. Copy the inspected synthetic document under a single source comment. Add independent rule and example tests. Compare checkout plans locally in memory.

## Reuse inventory

- Herdr `bin/plan.mjs` and `tests/harness.mjs` show how to load the mod. Use Node's built-in synchronous hooks and dynamic import. No npm dependency.
- `src/tools/waypoint/domain/decisions.py` shows UTF-16 encoding. Use surrogatepass in both directions here to preserve half a pair at a cut. Replacing invalid units changes verdict.
- `src/lib/buvis/pybase/filesystem/atomic_write.py` supplies atomic_write_bytes for generated fixtures. Follow the developer tool layout of `tools/lib/gen_zettel_writer_fixtures.py`.
- No matching parser or recorder found in src and tools/lib. Searches included parse_plan, read_plan, plan_path, render_plan, worktree-plan, registerHooks, record_calls, generate_fixtures and plan_corpus.

## Alternatives considered

Calling Node on demand has the smallest diff but requires Herdr on each machine. A Markdown parser loses malformed lines and exact pointer spelling. A direct Python port tested against recorded calls keeps the package independent and makes drift visible.

## Risks & edge cases

Use explicit JS whitespace, ASCII digits and word boundaries. Test NBSP, FEFF, U+001C through U+001F, CR, tabs from columns 0 through 5, non-ASCII digits, a split pair at the 160-unit verdict cut and commands of 300 and 301 units. Avoid quadratic scans on the reference stress cases. Measure compact corpus size before commit. Fail on missing reference files or unsuccessful tests. Never read a local plan during generation. The read adapter needs indices and exact CRs, the edit adapter needs unchanged text on invalid targets, and the dashboard needs nested wait data. Keep those shapes intact.

## Test strategy outline

Require repeat generation with --check and a nonempty entries list. Select the four PRD groups by reference name and replay the entire corpus. Check all 28 pure exports, each of 75 reference names and the docstring of each mapped test. Defer process and Herdr-specific integration rows to 00293. Test pure parts of mixed cases now. Exercise good, bad, done, open and wait blocks separately. Run local comparison on all four checkout plans, Waypoint pytest, mypy, Ruff lint and format, and the repository suite.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 9, question 5

Claude CLI claude-opus-5-6 high, session c37a873f-485d-41a2-a352-a2f392f44ffe. Expanded the recorded calls for edits and invalid indices.

Non-blocking observations cover regex differences, version drift, volatile paths, object mutation before serialization, dropped arguments, mixed rules, spec drift, timing of regeneration and corpus size. Questions cover ownership of the table, digest inputs, import direction, record defaults and map arguments.

dispatch 2 (codex): cardinal-sin 1, blocker 0, non-blocker 2, question 1

Isolated Codex gpt-6.3-astra high, session 0192026e-e77c-7702-a480-113dd2a04522. Clarified package versioning and joint migration. Non-blocking observations concern missing calls and mutation of inputs. The reviewer asked which example markers count.

dispatch 3 (codex): cardinal-sin 0, blocker 0, non-blocker 3, question 1

Isolated Codex gpt-6.3-astra high, session 0192026f-6bed-7eb1-9e76-9d8da9c5e661. Both blockers closed. The reviewer flagged mutable inputs and synthetic calls masking recorder defects, confirmed the revised contract and asked about markers.
