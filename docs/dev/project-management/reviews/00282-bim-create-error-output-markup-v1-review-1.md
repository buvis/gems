---
prd: docs/dev/project-management/prds/wip/00282-bim-create-error-output-markup-v1.md
review: 1
date: 2026-12-27
head_sha: 3e6251172bc76de7c2b4a43790fb117c29376a7f
codex_thread_id: 01a2b7de-07da-75a0-a7b0-b6ce085435f9
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 44c64216
  carl: 988255d5
---

# Review: 00282-bim-create-error-output-markup-v1

Diff range: `59253a8dfeb530e28f294f6db25258b1b6e6b603..3e6251172bc76de7c2b4a43790fb117c29376a7f`

codex_rung_guard: not fired

Carl: unavailable. The runner exited 1 twice (first run and the one retry): copilot reports that the model gemini-3.8-flash is not available.

Bob ran on an inlined prompt: the context, the diff without the project-management files, and two full source files at HEAD.

## Review Summary

Reviewed: 1 completed task (full review, cycle 1)
PRDs checked: 00282-bim-create-error-output-markup-v1

Fail-first replay: both new tests fail against the base. No tautological test shapes. R2 is outside the two sites that the PRD names, but the CHANGELOG line of this PRD claims all `bim create` errors, so the claim is false until R2 is fixed.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | Simplification: the two new tests are identical except for `args` (same chdir, four-path settings mock and asserts). Replace them with one test parametrized over the `--body-file` and `--section` argument lists; behavior is unchanged and there is still one case per site | tests/tools/bim/test_create_note_cli_wiring.py:274 | 1 | ALICE, BOB |
| R2 | [2/3] | 🟡 | Pre-existing and excluded by the task ("Do not touch other console.panic calls"): the unknown-answer panic still reads user text as markup. `bim create -t project -a 'k[/x]=1'` raises `MarkupError` (reproduced with mocked settings in a temp dir). The fix would be `escape(...)` on that message | src/tools/bim/note_write_cli.py:278 | general | ALICE, BLAKE |
| R3 | [1/3] | ⚪ | `escape()` does not stop Rich emoji substitution, so a missing `--body-file` named `n :x: [final].md` prints as `n ❌ [final].md` (probed). This follows the PRD's prescribed `escape` fix and only affects names with `:code:` text. The same applies to the parse-error site at line 194 | src/tools/bim/note_write_cli.py:333 | general | BLAKE |

## Alice

[ALICE] 🟡 Simplification: the two new tests are identical except for `args` (same chdir, four-path settings mock and asserts). Replace them with one test parametrized over the `--body-file` and `--section` argument lists; behavior is unchanged and there is still one case per site | File: tests/tools/bim/test_create_note_cli_wiring.py:274 | Task: 1
[ALICE] ⚪ Pre-existing and excluded by the task ("Do not touch other console.panic calls"): the unknown-answer panic still reads user text as markup. `bim create -t project -a 'k[/x]=1'` raises `MarkupError` (reproduced with mocked settings in a temp dir). The fix would be `escape(...)` on that message | File: src/tools/bim/note_write_cli.py:278 | Task: general

R1: pass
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

[BLAKE] 🟡 A third plain-mode `bim create` error still prints user text as markup: the unknown-`--answer` message puts `key` into `console.panic` without `escape`. Probed: `-t project --answer 'a[/x]=1'` raises an uncaught `MarkupError`, and `--answer 'notes [final]=1'` prints `no question 'notes '`. The PRD named only two other sites, but its stated responsibility is literal error output, and CHANGELOG.md:39 claims `bim create` errors show bracketed text in full | File: src/tools/bim/note_write_cli.py:278 | Task: general
[BLAKE] ⚪ `escape()` does not stop Rich emoji substitution, so a missing `--body-file` named `n :x: [final].md` prints as `n ❌ [final].md` (probed). This follows the PRD's prescribed `escape` fix and only affects names with `:code:` text. The same applies to the parse-error site at line 194 | File: src/tools/bim/note_write_cli.py:333 | Task: general

Checked and holding: both named sites are escaped (src/tools/bim/note_write_cli.py:194 and :333), `--json` still gets the raw message, the CHANGELOG line is under `[Unreleased]` / `### Fixed`, and the two new tests pass (2 passed, 16 deselected). The full suite was not rerun; the test gate reports 12090 passed, 0 failed, 17 skipped. Probes ran with patched settings pointing at a temp dir.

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

[BOB] 🟡 F1: Both regression tests duplicate the settings mock, invocation and assertions. Parameterize the arguments with separate `body-file` and `section` test IDs to preserve independent coverage. | File: tests/tools/bim/test_create_note_cli_wiring.py:274 | Task: 1

FIX:
- F1 — tests/tools/bim/test_create_note_cli_wiring.py:274 — Use `pytest.mark.parametrize` with the two existing argument lists and shared assertions.

VERIFY:
- (none)

KNOWN:
- (none)

R1: pass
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

Verdict: 3 findings
Tests: 12090 passed, 0 failed, 17 skipped (reused from last-verification.json at 03cdac0)
