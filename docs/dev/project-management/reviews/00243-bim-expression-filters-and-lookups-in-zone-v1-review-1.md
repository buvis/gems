---
prd: docs/dev/project-management/prds/wip/00243-bim-expression-filters-and-lookups-in-zone-v1.md
review: 1
date: 2026-11-30
head_sha: c4ea8049f3d02d9279acd0d90e8470b0ca9a6fe2
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: d68b9202
  carl: 32add056
---

# Review: 00243-bim-expression-filters-and-lookups-in-zone-v1

Diff range: `d132b17c085fa2b091f57f60af5264c30f352263..c4ea8049f3d02d9279acd0d90e8470b0ca9a6fe2`

codex_rung_guard: not fired

## Review Summary

Reviewed: 2 completed tasks
PRDs checked: 00243-bim-expression-filters-and-lookups-in-zone-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00243-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 21 test functions in 1 file, no `[MECH]` hit. Fail-first replay: 17 touched tests ran at base `d132b17c085f`, 12 failed, 5 passed, 0 files not collectable. The one replay `[MECH]` line (5 tests pass at base) is absorbed into R1 (finder `mech-check`). Four of the five are the regression guards the PRD and the design ask for ("keep working", "keep their current results"): the two operator-filter runs (Prague and Chicago), `test_query_lookup_stays_usable_as_a_list_of_notes` and `test_query_lookup_match_reads_any_note_property`. The fifth, `test_query_documented_age_expression_returns_days`, is R1. No carry-forward (cycle 1, no earlier checks file). No settled-decisions ledger (cycle 1). Consolidation: `consolidate_findings.py` (script, not model-side). The script merged two citation pairs after suffix stripping (R1 and R2). Bob's fifth line (lookup-note `.data` and `get_data()` dates stay UTC) has no row of its own: the script folded it into a same-file Bob row. Its topic is the same as R5, and backlog PRD 00245 owns it.

Mechanical facts: `_matches` 27 lines (line 116); `_expand` 17 lines (line 208); `_project` 21 lines (line 227); `_ZonedZettel.__getattr__` 4 lines (line 258); `_ZonedZettel.__setattr__` 3 lines (line 263).

Coordinator checks at HEAD `c4ea8049` (all with the scratch `CARGO_HOME`, `BUVIS_SKIP_FRONTEND=1` and `BUVIS_DEV_MODE=1`):
- `uv run mypy src/lib/ src/tools/`: `Success: no issues found in 596 source files`.
- `uv run ruff check src/ tests/`: `All checks passed!`.
- `uv run ruff format --check src/ tests/`: `1202 files already formatted`.
- `docs/dev/tmp/check_00243_view_copy.py` (run with the project venv): `copy.copy` and `copy.deepcopy` of a view both raise `AttributeError: _ZonedZettel is read-only`; `_show_in_zone` returns a view unchanged, so a view reaches a row; with the `__setattr__` override removed, `__slots__` still refuses `view.title = "x"`.
- `rg -ln "import copy|deepcopy|copy\.copy" src/lib/buvis/pybase/zettel src/tools/bim`: only `src/tools/bim/tui/edit_note.py`, which is not on the query path. Nothing copies a view today.
- `rg -n "isinstance\([a-z_]+, Zettel\)" src/`: only the new branch in `_show_in_zone`. No consumer of row values tests for `Zettel`.

Row checks:
- R1: true as stated. The test holds a copy of the docs expression, so a revert of the docs line would not fail it. Two voices (Alice, Bob) plus the replay check.
- R2: true as stated (check script above). Only the row value's type and `repr` change; `_serialize_value` returns it as it did for a raw `Zettel`. Two voices (Blake, Bob).
- R3 and R4: both name the untested read-only guard of `_ZonedZettel`. The script kept them apart because they cite different files (the test file and the source file). The copy claim in R4 is true, but the design's "no recursion on copy" note is about infinite recursion in `__getattr__`, not about copy support, and nothing copies a view. Each row has one voice.
- R5: true. The design scopes the view to Zettel properties, the docs state the `.data` and `get_data()` limit, and backlog PRD 00245 owns it. One voice.
- R6: true in part. Methods such as `replace_data()` and the shared `.data` object can still change the stored note through a view, so "read-only" means attribute assignment only. One voice.

Verification-check queue: nothing queued this cycle, so no checks file (Bob's VERIFY bucket is empty; Eve did not run).

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a CLI controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt. The only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00243-c1-20261130.md`, built by `docs/dev/tmp/build_bob_prompt_00243.py`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal. The backend would have been copilot (`mise which copilot` resolves); no backend or model was selected. Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`d68b9202` bob, `32add056` carl) were ended with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | ⚪ | `test_query_documented_age_expression_returns_days` passes on the pre-change code and does not read the docs line it protects. Reverting the docs example to naive `datetime.datetime.now()` would not fail it. The PRD asks for this named test, so this is only a note. Optionally, load the expression from `docs/source/bim-query-examples.md`. | tests/tools/bim/test_query.py:502 | 2 | ALICE, BOB, mech-check |
| R2 | [2/3] | ⚪ | A column expression that returns a lookup note itself (for example `expr: "other[0]"`) now puts a `_ZonedZettel` wrapper in the row, where it used to put the `Zettel`. The wrapper fails `isinstance(x, Zettel)` and has its own `repr`. `_show_in_zone` does not unwrap its own wrapper on the way out, and no test covers this. Dates read through the wrapper are correct, and `.data` and `get_data()` stay raw as documented. | src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py:250 | general | BLAKE, BOB |
| R3 | [1/3] | 🟡 | `_ZonedZettel` has no direct test for its new contract. Nothing checks that assigning an attribute raises `AttributeError`, that an unknown attribute still raises through `__getattr__`, or that `repr` returns `_ZonedZettel(...)`. The docs added in this diff also claim `.data` and `get_data()` stay raw (UTC), and no test pins that claim. A small test would fix both gaps. It would also flag the change when PRD 00245 flips the `.data` behaviour on purpose. | tests/tools/bim/test_query.py:447 | 1 | ALICE |
| R4 | [1/3] | 🟡 | The read-only contract of `_ZonedZettel` has no test. No test assigns through a view, and removing `__setattr__` would fail nothing. The override also adds little: `__slots__ = ("_zettel",)` already blocks assignment to any other name, so the override only stops reassignment of `_zettel`. It also makes `copy.copy`/`copy.deepcopy` of a view raise, because `copy._reconstruct` restores slot state with `setattr`. The design note says copying should be safe ("no recursion on copy"), so this goes against its intent. | src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py | 1 | BOB |
| R5 | [1/3] | ⚪ | A method called on a lookup note (for example `other[0].get_data()` or any other method) returns raw UTC values, because `__getattr__` only converts what attribute reads return, not what method calls return. The PRD only requires property reads like `.date`, and the docs state the `.data` and `get_data()` limit. A custom note method that returns a datetime would still show UTC. | src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py:258 | general | BLAKE |
| R6 | [1/3] | ⚪ | The docs contradict themselves. Line 555 still says the lookup is a `list[Zettel]` variable, and line 664 still says "lists of full Zettel objects". The next sentence then says that inside expressions they are read-only views, but lookups only exist inside expressions. "Read-only" also overstates it: `replace_data()`, `migrate()`, `ensure_consistency()` and the shared `.data` ZettelData still change the stored note through the view. | docs/source/bim-query-examples.md | 2 | BOB |

## Alice

Two findings (R3, R1). Notes: she confirmed the replay's 12 base failures with her own Prague and Chicago day arithmetic, found `ruff check` and `mypy` clean on the changed files, and noted that a view in an output row only changes the default `repr`, because `_serialize_value` returns it unchanged as it did for a raw `Zettel`. She failed R1 of the consensus rubric on the untested view contract.

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

Two low findings (R2, R5). He checked every Must have item: the `expr` filter (line 133), the `expand.filter` (line 221) and the lookup `match` (line 343) run on zoned variables; lookup notes are wrapped through the `Zettel` branch (line 279); operator filters and sorting are unchanged; the docs example and the CHANGELOG line are as specified. His narrow run of `tests/tools/bim/test_query.py` gave 28 passed.

B1: pass
B2: pass
B3: pass
B4: pass
B5: pass
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Claude fallback (see Agent Status). One medium and four low lines (R4, R6, R1, R2, and the folded `.data` line). FIX: the untested read-only guard with the copy side effect (R4), and the docs wording (R6). VERIFY: none. KNOWN: the 5 tests that pass at base (4 regression guards the PRD requires; the docs-example test is R1), the view in result rows (R2: no documented query returns a whole note, and the old output was an opaque `repr` too), and the lookup-note `.data` and `get_data()` dates (out of scope by design, owned by backlog PRD 00245).

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Not run: `gemini-run.sh` exit 3 (nested-dispatch guard, `CODEX_SESSION_ID` set). No backend or model was selected.

Verdict: 6 findings
Tests: 9972 passed, 0 failed, 17 skipped (reused from last-verification.json at f2e139f)
