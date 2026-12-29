---
prd: docs/dev/project-management/prds/wip/00291-waypoint-plan-library-v1.md
review: 1
date: 2026-12-29
head_sha: fb4592a436c1769d23403f214f6efa694e8a3361
reviewers: alice,blake,bob,eve
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: available
dispatch_rows:
  bob: 8f10f0c8
  carl: 5dd3631e
---

# Review of Waypoint plan format

Diff range: `1dcdd316a47b4d65df94289ef3a9eb7b2685ac9a..fb4592a436c1769d23403f214f6efa694e8a3361`

codex_rung_guard: fired (2 codex-implemented task(s)); eve unavailable, doubt lens fell back to claude

All eight tasks were complete. Cycle wp291c1 used the full review and the context pack.
The fixture summary covered 28 exports. The 100 MB data file was excluded from inline diffs.
The reference changed after the build. Regeneration failed at covers, although the 75 Node tests passed.
A group with one open step failed to produce the Herdr warning. I also reproduced R2, R8 and R9 against Node.
The four checkout plans matched on all five readers. Mypy and both Ruff checks passed.
Seven new test files failed collection at the base revision. No base test ran.
Pytest reported 16 skips and one expected failure. The isolated suite disables the cache plugin and warns about cache_dir.

## Alice

Kiro claude-sonnet-5.6 high, attempt 1, sess_dc73f3a9-87fe-4146-9167-c4339004739b.
Confirmed the stale reference and the incorrect stderr assertion.

```text
## Agent Output Format

[ALICE] 🟠 `verdict` differs from the reference. JS applies `?? ""` to the whole ternary, so an exit code with a missing or null `stderr` gives `still waiting (exit 2)`. Python gives `(exit 2: undefined)` or `(exit 2: null)`. Fix: use `record.get("stderr")` and map `None` to `""`. I checked this by reading the current `plan.js` expression, not by running it. | File: src/tools/waypoint/domain/plan/checks.py:154 | Task: 5
[ALICE] 🟠 The test `test_names_a_missing_answer_as_javascript_does` asserts the divergent output `(exit 2: undefined)`, so it locks in the port bug. It should expect `still waiting (exit 2)`, and a null `stderr` case should be added. | File: tests/tools/waypoint/domain/plan/test_check_rules.py:61 | Task: 5
[ALICE] 🟠 The reference has changed and the port has not followed. `gen_waypoint_plan_fixtures.py --check` exits 1 (`Missing reference call for covers`), so task 1's acceptance criterion fails. The current `lint` also appends `parallel:` faults and `plan.js` exports `runnerLines`, `parallel` and `covers`, none of which Python has. The spec copy's source digest differs too. The PRD's risk rule says to regenerate and have the port follow: extend the driver, renew the corpus, port the changes and recopy the spec. | File: src/tools/waypoint/domain/plan/lint.py:186 | Task: 1
[ALICE] 🟠 The committed corpus is 100,948,956 bytes (about 96 MiB), just under GitHub's 100 MiB per-file limit. It bloats history permanently, and `test_corpus.py` loads it at import time on every collection. The reference's long-line stress calls are the likely cause. Cap the recorded call size in the driver (`TestLongLines` already covers that behaviour), regenerate, and squash the large blob out of the branch before merge. | File: tests/tools/waypoint/fixtures/reference/plan_corpus.json | Task: 1
[ALICE] 🟡 The PRD says each uncalled non-async export gets one made-up call. The driver instead relies on a hand-written list of calls, so any new export that the reference suite does not call directly aborts the recording, as `covers` does now. | File: tools/lib/waypoint_reference_driver.mjs:50 | Task: 1
[ALICE] 🟡 `_unmark`, `_unstray`, `_mark` and `_point`/`point` are written twice (`lint.py` and `edit.py`). `STRAY`, `STRAYS` and the marker pattern `_LIST` (identical to `shape.MARKER`) are also redefined across `lint.py`, `edit.py` and `checks.py`. Move the helpers and patterns into `shape.py` (or one marks module) and import them. | File: src/tools/waypoint/domain/plan/lint.py:53 | Task: 3
[ALICE] 🟡 `for j in range(stop, len(rows) if mine else 0)` hides a condition inside the range bound. Use `if mine:` around `range(stop, len(rows))`, or extract a next-open-step helper. | File: src/tools/waypoint/domain/plan/edit.py:118 | Task: 4
[ALICE] 🟡 `record()` is about 59 lines, over the 50-line limit. Split out the module-hook setup and the entry serialisation from the `after` callback. | File: tools/lib/waypoint_reference_driver.mjs:68 | Task: 1
[ALICE] 🟡 test_names_a_python_test_or_the_later_task_in_each_row hedges with `or`: either outcome satisfies it | File: tests/tools/waypoint/domain/plan/test_rule_table.py:69 | Task: general
[ALICE] ⚪ `test_reads_a_very_long_line_in_a_time_that_grows_with_its_length` is 51 lines. | File: tests/tools/waypoint/domain/plan/test_shape_rules.py:301 | Task: 6
[ALICE] ⚪ The function-local `from waypoint.domain.plan.lint import tidy` is unnecessary, because `lint.py` does not import `edit.py`. Move it to the top of the module. | File: src/tools/waypoint/domain/plan/edit.py:158 | Task: 4
[ALICE] ⚪ `OPEN_BOX` matches a ticked box (`[x]`). Rename it to `TICKED_BOX`. | File: src/tools/waypoint/domain/plan/edit.py:29 | Task: 4
[ALICE] ⚪ `unfit` has a redundant `len(command) > CHECK_MAX` test, since the UTF-16 count is never smaller, and it repeats `checks.units`. Keep one `units` helper in `shape.py` and compare that with `CHECK_MAX`. | File: src/tools/waypoint/domain/plan/shape.py:163 | Task: 2
[ALICE] ⚪ `next(PARTS.finditer(line))` is an indirect way to write a match that always succeeds. Use `PARTS.match(line)`, with an assert for the type checker if needed. | File: src/tools/waypoint/domain/plan/shape.py:204 | Task: 2
[ALICE] ⚪ `nudge` also accepts an attribute object, which no caller or the design asks for (the signature there is a dict). Keep only the mapping path. | File: src/tools/waypoint/domain/plan/checks.py:176 | Task: 5
[ALICE] ⚪ The diff includes unrequested formatting changes to `scaffold.py` and `check_tool_wiring.py`. | File: tools/lib/scaffold.py | Task: general

R1: pass
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: fail
R13: pass
```

## Blake

Kiro claude-sonnet-5.6 high, attempt 2, sess_8b5e20a3-094d-4a79-ace6-f450e48d53cc.
The first session read a worktree plan and was excluded. The replacement received the blind prompt in a separate source tree.
Confirmed both failures independently.

```text
[BLAKE] 🟠 `lint` omits the reference's `parallel:` faults. The current Herdr `plan.js` returns `out.concat(parallelFaults(text))` when the text contains `parallel:`, and the port returns only `out`, so output differs on such plans. The reference probably gained this after the corpus was recorded (the corpus hashes are unread), but the port and corpus no longer match it. | File: src/tools/waypoint/domain/plan/lint.py:204 | Task: Phase 1
[BLAKE] 🟠 `verdict` differs from the reference when a numeric exit code has no `stderr`. JavaScript applies `?? ""` and gives `still waiting (exit 2)`. Python gives `still waiting (exit 2: undefined)`, or `: null` for `stderr: None`. The test at tests/tools/waypoint/domain/plan/test_check_rules.py:60 asserts the wrong text as JavaScript's behavior, and it is a hand-written case, not a recorded one. | File: src/tools/waypoint/domain/plan/checks.py:154 | Task: Phase 1
[BLAKE] 🟠 The driver does not give an uncalled export its one made-up call, as the spec requires. It throws `Missing reference call` instead. The current reference exports `covers`, `parallel` and `runnerLines`, which neither its test file nor the driver calls through the wrapper. By code reading, the generator and its `--check` therefore fail against this Herdr home, so the Phase 0 acceptance does not hold. | File: tools/lib/waypoint_reference_driver.mjs:119 | Task: Phase 0
[BLAKE] 🟠 The committed corpus is 96.3 MB, apparently because the reference's very-long-line test (200,000-character inputs and their results) is recorded. It is close to GitHub's 100 MB per-file push limit, stays in git history, and `test_corpus.py` parses all of it at collection time. | File: tests/tools/waypoint/fixtures/reference/plan_corpus.json | Task: Phase 0
[BLAKE] 🟡 `CHECK_MAX` and `WAIT_MS` are not exported by the package, although `__init__.py` is specified to hold the public names and the spec lists both constants as outputs. Callers must import from `checks`. | File: src/tools/waypoint/domain/plan/__init__.py:21 | Task: Phase 1
[BLAKE] 🟡 The required trap entry, a non-BMP character at position 159 of a `verdict` error text, is not in the corpus. The driver drops it because the cut leaves a lone surrogate, and `test_corpus.py` asserts that it is absent. Only a hand-written test covers this cut. | File: tools/lib/waypoint_reference_driver.mjs:106 | Task: Phase 0
[BLAKE] 🟡 The packaged format rules are stale against the current Herdr document. They say "Three optional lines" and lack the `parallel:` line, the "Plan independent sessions" section and its example block. PRD 00292 will print this copy. | File: src/tools/waypoint/spec/worktree-plan.md:195 | Task: Phase 2
[BLAKE] ⚪ `tidy` and `add` call `int()` on step numbers of any length. A marker of more than 4,300 digits raises `ValueError`, where the reference returns text. Numbers above 2^53 also give different digits from JavaScript. | File: src/tools/waypoint/domain/plan/lint.py:241 | Task: Phase 1
[BLAKE] ⚪ `check_compare_waypoint_reference.py` is an extra script that the spec's repository structure and tool list do not include. | File: tools/lib/check_compare_waypoint_reference.py:1 | Task: Phase 2
[BLAKE] ⚪ `tests/tools/waypoint/domain/plan/__init__.py`, listed in the spec's repository structure, is missing. | File: N/A | Task: Phase 1
[BLAKE] ⚪ Not verified: I had no shell, so I ran no pytest, mypy, ruff, generator `--check` or comparison. The corpus exceeds the read limit, so I did not inspect its entries or hashes. `docs/dev/project-management/plans/next-master.md` is absent, so the Phase 2 comparison cannot run in this checkout. | File: N/A | Task: general

B1: fail
B2: pass
B3: fail
B4: pass
B5: pass
B6: fail
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: fail
B16: fail
B17: pass
B18: pass
B19: pass
```

## Bob

Native OpenAI gpt-6.3-astra high, attempt 1, /root/bob, dispatch 8f10f0c8.
Found the numeric, Unicode and JSON mismatches. The Codex CLI forbids recursion.

```text
[BOB] 🟠 B1 The current reference exports `covers`, `parallel` and `runnerLines`. Recording stops at `Missing reference call for covers`, so `--check` exits 1 and the corpus still covers only 28 functions. | File: tools/lib/waypoint_reference_driver.mjs:119 | Task: 1
[BOB] 🟠 B2 `lint` omits Herdr's parallel group checks. `1. A\n   parallel: x src\n   run: session\n   check: true` returns no fault instead of `line 1: parallel: x needs at least two open steps`. | File: src/tools/waypoint/domain/plan/lint.py:204 | Task: 3
[BOB] 🟠 B3 `verdict({"code": 2})` adds `: undefined` and null stderr adds `: null`. Herdr gives `still waiting (exit 2)` for both. The test at `tests/tools/waypoint/domain/plan/test_check_rules.py:60` enforces the wrong result. | File: src/tools/waypoint/domain/plan/checks.py:154 | Task: 5
[BOB] 🟡 B4 The reference document digest changed. The example tests only read the package copy, so they cannot detect stale rules outside examples. | File: tests/tools/waypoint/test_spec_examples.py:30 | Task: 7
[BOB] 🟡 B5 The generator discards the TAP hook error when Node exits zero without a corpus. The supplied run shows only `Unexpected output from the reference driver` instead of the missing export. | File: tools/lib/gen_waypoint_plan_fixtures.py:47 | Task: 1
[BOB] 🟡 B6 The compare tool uses Python equality, which reports `True` and `1` as equal even in nested rows. This can hide JSON type differences on real plans. | File: tools/lib/compare_waypoint_reference.py:59 | Task: 8
[BOB] 🟡 B7 `BAD_BOX` matches `- [😀] text` as one invalid box symbol. Herdr's regular expression without Unicode mode sees two UTF-16 units and gives no fault. | File: src/tools/waypoint/domain/plan/lint.py:13 | Task: 3
[BOB] 🟡 B8 `tidy` and `add` use Python integers for unbounded list numbers. `9007199254740993. x` renumbers differently from JavaScript, and 4,301 digits can raise `ValueError` under Python's default limit. | File: src/tools/waypoint/domain/plan/lint.py:241 | Task: 3
[BOB] 🟡 B9 The mechanical check flags `value == LATER or value.startswith(...)`. The test permits a pure rule to become deferred without pinning which rules qualify. | File: tests/tools/waypoint/domain/plan/test_rule_table.py:69 | Task: 6
[BOB] 🟡 B10 `lint.py` duplicates the marker pattern, pointer cleanup and `point` from `edit.py`. The two implementations can diverge when the format changes. | File: src/tools/waypoint/domain/plan/lint.py:53 | Task: 3
[BOB] 🟡 B11 The long-line test spans 51 lines according to the supplied mechanical facts and combines the time budget with separate result assertions. | File: tests/tools/waypoint/domain/plan/test_shape_rules.py:301 | Task: 6
[BOB] 🟡 B12 The package omits `CHECK_MAX` and `WAIT_MS` from its public API. The export test rejects either constant even though the PRD lists both outputs. | File: src/tools/waypoint/domain/plan/__init__.py:21 | Task: 5
[BOB] ⚪ B13 The generated corpus spans 1,027 lines, above the 800-line file guideline. | File: tests/tools/waypoint/fixtures/reference/plan_corpus.json:1 | Task: 1

R1: fail
R2: fail
R3: pass
R4: fail
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: fail
R13: fail

FIX:
- B1 — tools/lib/waypoint_reference_driver.mjs:119 — Add synthetic calls for the three new exports, port them, update replay and coverage expectations, regenerate the corpus and run `--check`.
- B2 — src/tools/waypoint/domain/plan/lint.py:204 — Append the reference's parallel faults in order. Record valid, singleton, overlapping, interrupted, fenced, waiting and mispointed groups.
- B3 — src/tools/waypoint/domain/plan/checks.py:154 — Convert missing and null stderr to an empty string before stringification. Record both cases and correct the contradictory test.
- B4 — tests/tools/waypoint/test_spec_examples.py:30 — Inspect the updated source for real plan data, refresh the copy under its source comment and compare the remaining bytes with the corpus header digest.
- B5 — tools/lib/gen_waypoint_plan_fixtures.py:47 — Forward the captured TAP diagnostics on malformed output and include the failing hook in a developer check.
- B6 — tools/lib/compare_waypoint_reference.py:59 — Compare canonical JSON with sorted keys. Add a developer check that replaces a nested boolean with its integer equivalent.
- B7 — src/tools/waypoint/domain/plan/lint.py:13 — Restrict the single-symbol branch to one UTF-16 unit and record both BMP and supplementary symbols.
- B8 — src/tools/waypoint/domain/plan/lint.py:241 — Share JavaScript number conversion and formatting with `edit.py:178`. Record markers beyond the safe integer range and Python's decimal conversion limit.
- B9 — tests/tools/waypoint/domain/plan/test_rule_table.py:69 — Assert the exact deferred name set and require each remaining value to name a real Python test.
- B10 — src/tools/waypoint/domain/plan/lint.py:53 — Reuse `shape.MARKER` and one implementation of pointer removal, stray cleanup and placement. Keep imports acyclic.
- B11 — tests/tools/waypoint/domain/plan/test_shape_rules.py:301 — Move the untimed result assertions into separate focused tests. Keep the timing cases and mapped docstring.
- B12 — src/tools/waypoint/domain/plan/__init__.py:21 — Re-export both constants, assert their values through the package and compare only function names in the function coverage test.

VERIFY:
- (none)

KNOWN:
- B13 — The PRD requires one generated JSON corpus containing every distinct reference call. The source file size guideline does not justify splitting or dropping generated data.

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

## Eve

Kiro claude-opus-5.5 high, substitute attempt 1, sess_0abbad28-332f-434c-92fc-a8e38bfb25f5.
Fable was absent from the model list and the other Anthropic routes were out of quota.
The substitute used Bob's exact prompt. Only the reviewer label changed for consolidation.
Confirmed the diagnostic and package export gaps. The verification command joined several commands. I ran each separately.

```text
[BOB] 🟠 The port no longer matches the current Herdr reference. `gen_waypoint_plan_fixtures.py --check` exits 1 because the driver throws "Missing reference call for covers", and the plan.js and document digests differ from the recorded ones. The current plan.js has three new synchronous exports (`runnerLines`, `parallel`, `covers`). Its `lint` also appends `parallelFaults` when the text contains "parallel:". The driver never calls the new exports, the Python `lint` has no parallel faults, `PURE_EXPORTS` is still fixed at 28, and the packaged spec copy is stale. This fails the Phase 0 acceptance check and the "corpus_covers_each_pure_export" success metric. | File: tools/lib/waypoint_reference_driver.mjs | Task: 1
[BOB] 🟠 `verdict` with a missing or null `stderr` gives "exit 2: undefined" or "exit 2: null". The current reference evaluates `String((… ? result.stderr : …) ?? "")`, which gives "still waiting (exit 2)". `test_names_a_missing_answer_as_javascript_does` pins the wrong result. | File: src/tools/waypoint/domain/plan/checks.py | Task: 5
[BOB] 🟡 The generator hides why the driver failed. The throw in the `after` hook left the Node exit code at 0, and the TAP stderr was filtered out. The user saw only "Unexpected output from the reference driver" and not "Missing reference call for covers". | File: tools/lib/gen_waypoint_plan_fixtures.py | Task: 1
[BOB] 🟡 [MECH] `test_names_a_python_test_or_the_later_task_in_each_row` uses an either-or `or` assertion. It adds nothing that `test_each_ported_row_names_a_real_test` and the later-row count test do not already check. | File: tests/tools/waypoint/domain/plan/test_rule_table.py | Task: 6
[BOB] 🟡 `CHECK_MAX` and `WAIT_MS` are not exported from `waypoint.domain.plan`, but the PRD names them as outputs of the module. The tests import them from `.checks`. `Row`, `Wait` and `OutlineRow` are not exported either, while `Move` and `Verdict` are. | File: src/tools/waypoint/domain/plan/__init__.py | Task: 5
[BOB] 🟡 The pointer helpers are duplicated. `_unmark`, `_unstray`, `_mark` and `STRAYS` exist in both lint.py and edit.py. `lint._point` repeats `edit.point`. `lint._LIST` repeats `shape.MARKER`, and `STRAY` is defined in both lint.py and checks.py. The local import of `tidy` in `add` is also unnecessary, because lint.py never imports edit.py. | File: src/tools/waypoint/domain/plan/lint.py | Task: 3
[BOB] 🟡 `verdict(result: Any)` and `nudge(plan: Any)` do not use the types in the contract (`dict | str | BaseException | None`, `dict[str, object]`). `nudge` also has a `getattr` path for objects that the contract does not ask for and nothing calls. | File: src/tools/waypoint/domain/plan/checks.py | Task: 5
[BOB] 🟡 The diff reformats `check_tool_wiring.py` and `scaffold.py` (quote style and joined lines). No PRD task asks for these changes. | File: tools/lib/scaffold.py | Task: general
[BOB] 🟡 `next(PARTS.finditer(line))` can be the simpler `PARTS.match(line)`. The pattern always matches at position 0. | File: src/tools/waypoint/domain/plan/shape.py | Task: 2
[BOB] ⚪ `test_reads_a_very_long_line_in_a_time_that_grows_with_its_length` is 51 lines, above the 50-line limit. | File: tests/tools/waypoint/domain/plan/test_shape_rules.py | Task: 6
[BOB] ⚪ The compare tool tests equality with Python `==`, so `True == 1` and `1 == 1.0` count as equal. A type difference would show as "equal". | File: tools/lib/compare_waypoint_reference.py | Task: 8
[BOB] ⚪ The docs say the plan readers "copy plan.js byte for byte". The library is a port that gives the same output; it is not a copy. | File: docs/source/tools/waypoint.rst | Task: 8
[BOB] ⚪ Cannot statically verify: the Phase 2 exit criteria `uv run mypy src/tools/waypoint`, `ruff check` and `ruff format --check` | File: N/A | Task: general
[BOB] ⚪ The driver keeps `args` and `result` by reference until the `after` hook runs. A later change to those objects would be recorded instead of the value at call time. | File: tools/lib/waypoint_reference_driver.mjs | Task: 1

R1: pass
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: fail
R11: pass
R12: fail
R13: pass

FIX:
- Reference drift: the driver lacks calls for the new exports and the port lacks parallel lint — tools/lib/waypoint_reference_driver.mjs:49 — In `exerciseExamples`, add synthetic calls of `covers`, `runnerLines` and `parallel`. Port `runnerLines`, `parallel`, `covers` and `parallelFaults` (the `text.includes("parallel:")` branch of `lint`, src/tools/waypoint/domain/plan/lint.py:204). Change `PURE_EXPORTS` and the count 28 to the new set, run the generator again, and copy the current `docs/worktree-plan.md` to the spec again. The PRD risk section already says "the port follows the tests" when the reference changes.
- Missing or null stderr shows as "undefined" or "null" — src/tools/waypoint/domain/plan/checks.py:154 — Use `stderr = record.get("stderr"); raw = "" if stderr is None else js_string(stderr)`. Change tests/tools/waypoint/domain/plan/test_check_rules.py:61 to expect "still waiting (exit 2)".
- Driver failure cause is hidden — tools/lib/gen_waypoint_plan_fixtures.py:48 — Write `result.stderr` before the "Unexpected output" exit. In the driver's `after` hook (tools/lib/waypoint_reference_driver.mjs:119), catch the error, print it to stderr and set `process.exitCode = 1`.
- Either-or row test — tests/tools/waypoint/domain/plan/test_rule_table.py:69 — Delete the test, or split the rows: later rows must equal LATER exactly, and ported rows must fullmatch `^tests/tools/waypoint/\S+\.py::Test\w+::test_\w+$`.
- Constants and records not exported from the package — src/tools/waypoint/domain/plan/__init__.py:3 — Export `CHECK_MAX`, `WAIT_MS`, `Row`, `Wait` and `OutlineRow`. Exclude constants and classes in `test_has_a_public_function_for_each_pure_export_and_no_other_function`.
- Duplicated pointer helpers and an unneeded local import — src/tools/waypoint/domain/plan/edit.py:56 — Move `_unmark`, `_unstray`, `_mark`, `STRAYS`, `STRAY` and the core of `point` into shape.py. Use them from lint.py, edit.py and checks.py, and drop `lint._LIST` for `shape.MARKER`. Move the `tidy` import at edit.py:158 to the top of the module.
- `Any` types and the `getattr` path — src/tools/waypoint/domain/plan/checks.py:176 — Annotate both functions with the contract types and remove the `getattr` branches from `nudge`.
- Unrelated reformat — tools/lib/scaffold.py:22 — Revert all changes in tools/lib/scaffold.py and tools/lib/check_tool_wiring.py.
- `finditer` for a match at position 0 — src/tools/waypoint/domain/plan/shape.py:204 — Replace it with `PARTS.match(line).groups("")`, with a mypy-safe narrowing.
- 51-line test — tests/tools/waypoint/domain/plan/test_shape_rules.py:301 — Move the `lines` input list to a module constant.
- Comparison that ignores type — tools/lib/compare_waypoint_reference.py:59 — Compare `json.dumps(mine[name], sort_keys=True)` with `json.dumps(theirs[name], sort_keys=True)`.
- Inaccurate "byte for byte" wording — docs/source/tools/waypoint.rst:724 — Write "give the same output as `mods/tab-notes/plan.js`".
VERIFY:
- Phase 2 exit criteria — run `uv run mypy src/tools/waypoint && uv run ruff check src/tools/waypoint tests/tools/waypoint tools/lib/gen_waypoint_plan_fixtures.py tools/lib/compare_waypoint_reference.py && uv run ruff format --check` on the same paths.
KNOWN:
- Args and results kept by reference until the hook runs — the design review (dispatches 1 and 3) raised this and accepted it, `TestReplay` checks on the Python side that arguments do not change, and no case of it has been seen.

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

## Carl

The Gemini launcher refused a nested call with exit 3. Copilot was out of quota and there was no native Gemini CLI.

## Review evidence

The sections above retain the original findings and rubric results. The table combines duplicate reports.
The ledger gives each discard reason. The coordinator independently confirmed the invalid-box difference.

### Task 9 review

Attempt 1 used native Codex gpt-6.3-astra at high effort in four fresh contexts.
The dispatch log records Tess /root/tess9 (f88684f1), Devon /root/devon9 (e6b8a468),
Ivan /root/ivan9 (3b5ceaf9) and cleanup /root/deslop9 (9ba026a5).
Tess also saw the Herdr format guide before reading the prompt. She read no implementation.
Commit 508d2ca7 reproduced 42 failures with 1,086 passes. Three incorrect implementations failed
on path prefixes, missing runner declarations and group names. The old fixture also failed each run.
Commit 6871d8ff passed 1,176 tests and all 75 Herdr tests. The generator reproduced the bytes.
The reflow check flagged 20 hunks in the generated plan_corpus.json. The five readers now use
the expanded runner example. All other inputs remain. There are 47 extra cases.
The three other rule files passed 79 tests after two timing failures. The same test passed alone.
With the same inputs, the 100,000-row read took 2.066 s before and 1.802 s after.
The 400,000-row lint took 2.530 s before and 2.348 s after. The limit stayed at 3 s.
All 20 comparisons on four local plans matched. Ruff, mypy, style and split checks passed.

Pat used Kiro claude-sonnet-5.6 high, attempt 1, sess_36f0d0d1-dd4f-438c-8c06-4abe866ee593
(b6e06ac0). Pat confirmed the new exports and rules, shared pointer handling, numeric labels
and UTF-16 box handling. No critical, high or medium finding remained for this patch.
Of five low findings, the two extra rejection cases matched in a separate check of 896 synthetic
inputs. The other four concerned group lookup, number formatting, the rule table and import placement.
They need no change. The suggested rule table form triggers the mechanical assertion check.

### Tasks 10 to 12 review

Each task used the full pipeline on attempt 1. Tess, Devon and Ivan ran in separate
native Codex gpt-6.3-astra sessions at high effort. Tess received the adversarial
results in her own session. Pat used tool-free Kiro claude-sonnet-5.6 at high effort.
The dispatch IDs below refer to the Autopilot dispatch log.

| Task | Tess | Devon | Tess follow-up | Ivan | Pat | Kiro session |
| --- | --- | --- | --- | --- | --- | --- |
| 10 | /root/tess10 ea1ae7b5 | /root/devon10 72f03455 | 18c2b965 | /root/ivan10 75105f29 | 27c556f5 | sess_0e0cf4c6-70cd-434b-89ec-8b8dc189b0e9 |
| 11 | /root/tess11 5a8fb099 | /root/devon11 eb2cb13d | 38a53412 | /root/ivan11 a6a8d9ad | 41470a4b | sess_4bfdab74-b894-4ae1-9e36-de65a25c6f85 |
| 12 | /root/tess12 28391432 | /root/devon12 83c501c9 | cf7c2fb3 | /root/ivan12 eb7648ee | 05b11757 | sess_689465a6-811c-4846-8593-77f03d5c8dcc |

Task 10. Two tests failed before c1b1b90e, then all 50 passed. Eight mutations led to
checks for thrown results, exit codes, output, boolean verdicts and integer limits.
Pat confirmed the wait text, public constants and documented input types.

Task 11. The standalone comparison check reported a false match and exited 1 before
9006ea78. It printed `ok` and exited 0 after the change. Eight mutations led to checks
for field types, row order, both sides of the comparison and complete output. The
mechanical pytest scanner found no tests in this standalone script. Manual review
and the developer check covered it. Pat confirmed the fix. The only other comment
suggested a broader name for the test helper. We kept the name.

Task 12. Five failed and four passed before a9b68a28. All nine passed after it.
Eight mutations led to checks for delayed, non-ASCII and changing errors, independent
exit codes and incomplete or extra output with failed hooks. Pat confirmed closure.
We kept the nonzero exit assertion and checked the missing-output branch separately.
With no TAP failure line the generator still forwarded the diagnostic. With an
indented failure line it returned 1. In a separate synthetic run with Node 26.15.1
the actual driver produced no stdout, reported zero failures and exited 0 after a
hook failed. The generator returned 1 and reported the missing export by name.

Final checks found lint failures in both developer checks. Ivan used native Codex
gpt-6.3-astra high on attempt 2. Task 11 used /root/repair11 (eaad9a3b) and task 12
used /root/repair12 (4279e1a7). The fixes in d9b7966b and 0363e695 preserved the
checks. The comparison printed `ok`. Run the other check explicitly with
`uv run pytest -q tests/dev/check_gen_waypoint_plan_fixtures.py` (9 passed).
Ruff lint and format passed on all 77 files. Mypy passed on all 640 source files.
All 20 comparisons of the four local plans matched. The reference check passed
all 75 tests with identical fixture bytes.

| Task | style_gate | split_hygiene |
| --- | --- | --- |
| 10 | clean | clean |
| 11 | clean | skipped:no-tests (standalone script) |
| 12 | clean | clean |

See [assumptions for this PRD](../meta/assumptions.md#assumptions-ledger-prd-00291-waypoint-plan-format).
The first full run at a9b68a28 had one failure. Lint took 3.023 s for 400,000 rows
against a limit of 3 s. The test passed alone. A separate measurement took 2.361 s.
The Waypoint run passed 3,800 tests with 12,088 deselected. The limit did not change.
At 0363e695 Autopilot recorded 15,871 passes, zero failures and 17 skips
(16 skipped and one expected failure). The suite helper disables the cache plugin
and pytest warned about the unused `cache_dir` setting.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [4/4] | 🟠 | Herdr now exports runnerLines, parallel and covers. The driver fails on covers, the 28-function replay and packaged rules are stale, and lint omits parallel faults. Record synthetic calls, renew the corpus and spec, and match the three functions and lint in Python. | src/tools/waypoint/domain/plan/lint.py:204 | Alice, Blake, Bob, Eve |
| R2 | [4/4] | 🟠 | For a nonzero exit, missing or null stderr must give only the exit code. The test on line 61 pins the wrong text. Correct it and cover both cases. | src/tools/waypoint/domain/plan/checks.py:154 | Alice, Blake, Bob, Eve |
| R3 | [2/4] | 🟠 | The 100,948,956-byte fixture loads during collection. Cap recorded calls and rewrite history. | tests/tools/waypoint/fixtures/reference/plan_corpus.json | Alice, Blake |
| R4 | [3/4] | 🟡 | The marker patterns and pointer operations diverge across edit, lint, shape and checks. Share identical logic without changing public behavior. | src/tools/waypoint/domain/plan/lint.py:53 | Alice, Bob, Eve |
| R5 | [3/4] | 🟡 | CHECK_MAX and WAIT_MS are absent from the public package. Export both and keep the function checks distinct from constants. | src/tools/waypoint/domain/plan/__init__.py:21 | Blake, Bob, Eve |
| R6 | [2/4] | 🟡 | The generator hides TAP hook failures when Node returns zero without fixture data. Show the failing hook and preserve failure status. | tools/lib/gen_waypoint_plan_fixtures.py:47 | Bob, Eve |
| R7 | [2/4] | 🟡 | The local comparison treats a nested boolean and integer as equal. Compare JSON types too and cover this in the developer check. | tools/lib/compare_waypoint_reference.py:59 | Bob, Eve |
| R8 | [2/4] | 🟡 | tidy and add disagree with JavaScript above the safe integer range and raise on 4,301 digits. Preserve JS numeric rounding and text. | src/tools/waypoint/domain/plan/lint.py:241 | Blake, Bob |
| R9 | [1/4] | 🟡 | The invalid-box check treats an emoji as a single UTF-16 unit. The reference reports no fault for - [😀] text. | src/tools/waypoint/domain/plan/lint.py:13 | Bob, coordinator |
| R10 | [2/4] | 🟡 | Use the documented verdict and nudge input types. Remove the unused object fallback for nudge. | src/tools/waypoint/domain/plan/checks.py:176 | Alice, Eve |
| R11 | [2/4] | 🟡 | Task 8 reformatted unrelated scaffold and tool wiring code. | tools/lib/scaffold.py | Alice, Eve |
| R12 | [2/4] | 🟡 | Replace next on finditer with match. | src/tools/waypoint/domain/plan/shape.py:204 | Alice, Eve |
| R13 | [3/4] | 🟡 | The rule-table assertion accepts two possible outcomes and does not pin the names of all deferred rules. | tests/tools/waypoint/domain/plan/test_rule_table.py:69 | Alice, Bob, Eve, mech-check |
| R14 | [3/4] | 🟡 | Split the 51-line stress test. | tests/tools/waypoint/domain/plan/test_shape_rules.py:301 | Alice, Bob, Eve |
| R15 | [1/4] | 🟡 | The 159-unit split does not survive in the portable corpus. | tools/lib/waypoint_reference_driver.mjs:106 | Blake |
| R16 | [1/4] | 🟡 | Split the recording hook for length. | tools/lib/waypoint_reference_driver.mjs:68 | Alice |
| R17 | [1/4] | 🟡 | Simplify the range bound in toggle. | src/tools/waypoint/domain/plan/edit.py:118 | Alice |
| R18 | [1/4] | ⚪ | Rename OPEN_BOX and move the local tidy import. | src/tools/waypoint/domain/plan/edit.py:29 | Alice |
| R19 | [1/4] | ⚪ | Remove the length shortcut in unfit. | src/tools/waypoint/domain/plan/shape.py:163 | Alice |
| R20 | [2/4] | ⚪ | The isolated reviewers could not run all checks. | N/A | Blake, Eve |
| R21 | [1/4] | ⚪ | The separate comparison check is extra. | tools/lib/check_compare_waypoint_reference.py | Blake |
| R22 | [1/4] | ⚪ | The listed package marker is missing. | tests/tools/waypoint/domain/plan/__init__.py | Blake |
| R23 | [1/4] | ⚪ | The generated data exceeds 800 lines. | tests/tools/waypoint/fixtures/reference/plan_corpus.json | Bob |
| R24 | [1/4] | ⚪ | The guide calls output parity a byte-for-byte copy. | docs/source/tools/waypoint.rst:724 | Eve |
| R25 | [1/4] | ⚪ | References held until serialization could change. | tools/lib/waypoint_reference_driver.mjs:82 | Eve |

Verdict: 25 findings
Tests: 15781 passed, 0 failed, 17 skipped (suite run this cycle)
