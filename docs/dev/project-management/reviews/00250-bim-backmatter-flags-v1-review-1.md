---
prd: docs/dev/project-management/prds/wip/00250-bim-backmatter-flags-v1.md
review: 1
date: 2026-12-10
head_sha: 0a33cc198c2ee94bd3bc92c912a97bf7384175c6
codex_thread_id: 01a26213-bfcf-70b2-802c-7616e47227be
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 663fd89f
  carl: 83c434cf
---

# Review: 00250-bim-backmatter-flags-v1

Diff range: `33b7fa6f6e77b4ad3ce5371d631ee945a2c63916..0a33cc198c2ee94bd3bc92c912a97bf7384175c6`

codex_rung_guard: not fired

Engram context pack: ok. Consensus engine: legacy. Doubt reviewer: codex (Bob);
Eve not activated. Carl ran on the copilot backend.

Mechanical test checks: the four `[MECH]` fail-first replay rows were absorbed
into consolidated rows R23, R24, R25 and R26, each of which already named the
same test file and tests; `mech-check` is a co-finder on those four rows. No
tautological-shape row was reported.

Verification-check queue: none written. Bob's single VERIFY item needs the skill
file edited before its pytest run, so it names no single runnable command and is
not queued (rule D3 / queue contract).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟡 | PRD must-have "`bim create -a key=value` fails with exit 1 when the template has no question `key`" is unmet on the TUI dispatch path: `-a` was not added to `_dispatch_create`'s scripted tuple (only `bool(params.backmatter)` was), so the PRD's own Problem-1 command `bim create -t note -a web=https://x` (no `--title`) still exits 0, opens the TUI and drops the key — the TUI rebuilds `extra_answers` from declared widgets only (src/tools/bim/tui/create_note.py:185), so `_question_answers`' new check never runs. Verified by running `create_note` through `CliRunner` with the command and TUI patched: `exit 0`, `CreateNoteApp.called is True`, `CommandCreateNote.called is False`. Mitigation that keeps this at Medium: SKILL.md:78 already orders agents to "Always pass `-t` plus `--title` or `--source`", and `--json` also forces the scripted path, so a skill-following agent does get exit 1. The obvious fix (add `bool(params.extra_answers)` to the tuple) would break the documented `-a` TUI prefill at src/tools/bim/tui/create_note.py:110, so adjudicate rather than patch blind — validating declared-ness where the TUI assembles answers is the alternative. | src/tools/bim/note_write_cli.py:216 | 4 | ALICE, BLAKE |
| R2 | [1/4] | 🟡 | `template.questions()` is called twice in a row in the same function (once to build `declared`, once to loop). Hoist it: `questions = template.questions()`, then `declared = {q.key for q in questions}` and `for q in questions:`. Behavior-preserving; a template whose `questions()` is non-trivial pays twice. | src/tools/bim/commands/create_note/create_note.py:198 | 3 | ALICE |
| R3 | [1/4] | 🟡 | `bim edit --backmatter` (and `-s`) can leave a partial batch and a raw traceback: `CommandEditNote.execute` calls `self.repo.find_by_location(str(path))` inside the per-path loop with no try/except, and `edit_note` does not wrap `cmd.execute()`, so a note the parser rejects (scalar or bare-string backmatter, which the reader elsewhere warns about and skips) aborts the run after earlier paths were already rewritten, printing a Python traceback instead of a `CommandResult` failure. Pre-existing path, but the new flag is explicitly agent-facing and is pinned to accept several paths (`tests/tools/bim/test_edit_note_backmatter.py:88`) | src/tools/bim/commands/edit_note/edit_note.py:35 | general | BLAKE |
| R4 | [1/4] | 🟡 | Repeating `--backmatter web= --backmatter web=https://x` silently drops the invalid first value on create and edit. Validate each occurrence before merging duplicate keys, and test that both commands reject the input without writing. | src/tools/bim/shared/edit_helpers.py:18 | 4 | BOB |
| R5 | [1/4] | 🟡 | Reference-only edits can normalize existing frontmatter, including ID and date fields, according to the build ledger. The test checks only title, tags, and the absence of link keys. Preserve the original frontmatter on reference-only saves and compare the entire block in the regression test. | tests/tools/bim/test_edit_note_backmatter.py:70 | 4 | BOB |
| R6 | [1/4] | 🟡 | Successful create tests patch the command at the CLI boundary, and the real dry-run tests call the command directly. Add CLI tests with a temporary vault that check JSON preview content, absence of writes on dry run, and the saved backmatter on a regular JSON create. | tests/tools/bim/test_create_note_backmatter.py:365 | 4 | BOB |
| R7 | [1/4] | 🟡 | `test_backmatter_replaces_template_key_in_place` puts `web` last, so deleting and reinserting it still passes. Place `web` before a retained entry and assert the resulting order. | tests/lib/zettel/application/test_create_zettel_backmatter.py:98 | 2 | BOB |
| R8 | [1/4] | 🟡 | `_question_answers` calls `template.questions()` twice. Reuse one question sequence for validation and answer assembly. | src/tools/bim/commands/create_note/create_note.py:196 | 3 | BOB |
| R9 | [1/4] | 🟡 | `_Plan.backmatter` defaults to an empty dict that its caller immediately replaces. Make it a required field and pass the validated map when constructing the plan. | src/tools/bim/commands/create_note/create_note.py:89 | 3 | BOB |
| R10 | [1/4] | 🟡 | Two create tests scan for Markdown files in the vault and then scan its parent with `written_notes`, which already includes the vault. Keep the broader check. The CLI forwarding test also compares the same pairs twice. Keep the ordered comparison. | tests/tools/bim/test_create_note_backmatter.py:92 | 3 | BOB |
| R11 | [1/4] | ⚪ | `str(value).strip()` is dead defensiveness: `entries` is typed `dict[str, str]` and every producer is either `split_pairs` (str values) or `CreateNoteParams.backmatter` (pydantic v2 rejects a non-str value rather than coercing it). `value.strip()` says the same thing. This is verbatim PRD contract code, so leaving it is defensible. | src/tools/bim/shared/edit_helpers.py:30 | 1 | ALICE |
| R12 | [1/4] | ⚪ | The backmatter key rule is nowhere in the docs: neither the SKILL.md bullet nor `docs/source/tools/bim.rst:93` says keys must match `[a-z0-9][a-z0-9-]*` (no `_`, no uppercase), so an agent meets `invalid backmatter key 'my_key': use lowercase letters, digits and '-'` blind and has no written rule to recover from. The PRD's verbatim doc text omits it, so this is an addition, not a contract miss. | src/tools/bim/SKILL.md:99 | 5 | ALICE |
| R13 | [1/4] | ⚪ | `bim edit` pins invalid backmatter end-to-end through the CLI (16 parametrised cases asserting exit 1 and a byte-identical file), but `bim create` pins invalid backmatter only at the command layer (`result.success is False`). The CLI exit-1 and `{"error": ...}` rendering for a bad create key is reached only transitively through `_render_create_result`. One CLI case (`--backmatter Web=x --json` → exit 1, `{"error": "invalid backmatter key 'Web': ..."}`) would close the asymmetry. | tests/tools/bim/test_create_note_backmatter.py:118 | 3 | ALICE |
| R14 | [1/4] | ⚪ | Adjudication of the four computed fail-first replay rows (raised as required, all judged false positives, no action): `test_omitted_backmatter_keeps_template_reference`, `test_create_without_backmatter_writes_no_link`, `test_declared_answers_reach_the_template` and `test_answer_with_equals_reaches_params` are deliberate control arms for "callers that pass no backmatter behave exactly as before", so passing at base is their point; `test_backmatter_is_keyword_only` passes at base for an arity reason (base has no 4th parameter at all) but still binds to intent — it fails if `backmatter` is ever made positional; the two `test_cli.py` rows are 00249 review row 1/2 tightenings that pin text 00249 already shipped, and each asserted phrase breaks when its qualifier is removed from SKILL.md:289 and SKILL.md:172; the `test_create_edit_round_trip.py` rows are a pre-existing test adapted to pass each bundled template only its declared answers, with assertions unchanged as the PRD required. | N/A | general | ALICE |
| R15 | [1/4] | ⚪ | `docs/source/tools/bim.rst` gained the two `--backmatter` option lines but never states the new strict failures (`-a` on an undeclared key or a value without `=`, `-s` on a value without `=`), although the Must-have says the Sphinx page describes the new behaviour; the `-a, --answer` line still reads as a permissive option | docs/source/tools/bim.rst:92 | Phase 2 | BLAKE |
| R16 | [1/4] | ⚪ | Duplicate options are resolved silently: `--backmatter web=a --backmatter web=b` (and `-a`/`-s` the same) keeps the last value through plain dict assignment in `split_pairs`, with no error or warning. Unspecified either way, but it is a quiet data-loss shape in an option built for URLs | src/tools/bim/shared/edit_helpers.py:19 | Phase 0 | BLAKE |
| R17 | [1/4] | ⚪ | Backmatter validation lives only in the CLI/command layer, so the serve `patch` action with `target: reference` still writes any key or value straight into `data.reference` (`_`-keys, multi-line values) that `bim create`/`bim edit` now reject. The PRD acknowledges that WebUI edit path, so this is informational asymmetry, not a spec break | src/lib/buvis/pybase/zettel/application/use_cases/update_zettel_use_case.py:36 | general | BLAKE |
| R18 | [1/4] | ⚪ | The serve `create_note` action forwards `args.get("backmatter")` straight into `CreateNoteParams`, so a malformed payload (string or list value) raises a pydantic `ValidationError` inside the handler; `exec_action` has no guard, so it becomes a 500 rather than a `CommandResult` failure. Same pre-existing shape as `extra_answers`/`tags`, and the route is token-guarded | src/tools/bim/commands/serve/_actions.py:82 | Phase 1 | BLAKE |
| R19 | [1/4] | ⚪ | `test_empty_value_replaces_template_value` pins that an empty backmatter value blanks a template-built key at the use-case layer (`- web::`), while the PRD declares removing a backmatter key out of scope and an empty value an error. The CLI/command layer does reject it, so the behaviour is unreachable from `bim`, but the test now documents the opposite rule for the next change | tests/lib/zettel/application/test_create_zettel_backmatter.py:88 | Phase 0 | BLAKE |
| R20 | [1/4] | ⚪ | `CHANGELOG.md` carries one `### Added` bullet beyond the three entries the PRD prescribes (the serve `create_note` action taking a `backmatter` map). Accurate and docs-only, but outside the specified edit | CHANGELOG.md:17 | Phase 2 | BLAKE |
| R21 | [1/4] | ⚪ | Both positional-rejection cases pass against the old API, which lacks the keyword altogether. In each case, first check that the method accepts `backmatter` by name, then check that it rejects the positional form. | tests/lib/zettel/application/test_create_zettel_backmatter.py:180 | 2 | BOB |
| R22 | [1/4] | ⚪ | The skill says values are written as given, while validation strips surrounding whitespace. Document the trimming and update the assertion that pins the current wording. | src/tools/bim/SKILL.md:98 | 5 | BOB |
| R23 | [1/4] | ⚪ | Both tightened PRD 00249 tests pass against base. Remove each inline-link, footnote, and multi-note qualifier from the skill independently and run `pytest tests/tools/bim/test_cli.py -k 'test_skill_forbids_sources_section_in_body or test_skill_says_format_without_output_changes_nothing'`. Confirm the corresponding test fails for each removal. | tests/tools/bim/test_cli.py:32 | 5 | BOB |
| R24 | [1/4] | ⚪ | The omitted-backmatter control passes against base because it checks preservation of existing template references. That behavior is outside the feature change. | tests/lib/zettel/application/test_create_zettel_backmatter.py:172 | 2 | BOB |
| R25 | [1/4] | ⚪ | All nine adjusted round-trip cases pass against base. Filtering the fixture answers keeps the existing round-trip contract in scope while leaving the assertions unchanged, as the PRD requires. | tests/tools/bim/test_create_edit_round_trip.py:35 | 3 | BOB |
| R26 | [1/4] | ⚪ | Six create cases pass against base because they cover existing behavior when backmatter is omitted or supplied answers are valid. These are compatibility controls for behavior outside the feature change. | tests/tools/bim/test_create_note_backmatter.py:82 | general | BOB |

## Alice

[ALICE] 🟡 PRD must-have "`bim create -a key=value` fails with exit 1 when the template has no question `key`" is unmet on the TUI dispatch path: `-a` was not added to `_dispatch_create`'s scripted tuple (only `bool(params.backmatter)` was), so the PRD's own Problem-1 command `bim create -t note -a web=https://x` (no `--title`) still exits 0, opens the TUI and drops the key — the TUI rebuilds `extra_answers` from declared widgets only (src/tools/bim/tui/create_note.py:185), so `_question_answers`' new check never runs. Verified by running `create_note` through `CliRunner` with the command and TUI patched: `exit 0`, `CreateNoteApp.called is True`, `CommandCreateNote.called is False`. Mitigation that keeps this at Medium: SKILL.md:78 already orders agents to "Always pass `-t` plus `--title` or `--source`", and `--json` also forces the scripted path, so a skill-following agent does get exit 1. The obvious fix (add `bool(params.extra_answers)` to the tuple) would break the documented `-a` TUI prefill at src/tools/bim/tui/create_note.py:110, so adjudicate rather than patch blind — validating declared-ness where the TUI assembles answers is the alternative. | File: src/tools/bim/note_write_cli.py:216 | Task: 4
[ALICE] 🟡 `template.questions()` is called twice in a row in the same function (once to build `declared`, once to loop). Hoist it: `questions = template.questions()`, then `declared = {q.key for q in questions}` and `for q in questions:`. Behavior-preserving; a template whose `questions()` is non-trivial pays twice. | File: src/tools/bim/commands/create_note/create_note.py:198 | Task: 3
[ALICE] ⚪ `str(value).strip()` is dead defensiveness: `entries` is typed `dict[str, str]` and every producer is either `split_pairs` (str values) or `CreateNoteParams.backmatter` (pydantic v2 rejects a non-str value rather than coercing it). `value.strip()` says the same thing. This is verbatim PRD contract code, so leaving it is defensible. | File: src/tools/bim/shared/edit_helpers.py:30 | Task: 1
[ALICE] ⚪ The backmatter key rule is nowhere in the docs: neither the SKILL.md bullet nor `docs/source/tools/bim.rst:93` says keys must match `[a-z0-9][a-z0-9-]*` (no `_`, no uppercase), so an agent meets `invalid backmatter key 'my_key': use lowercase letters, digits and '-'` blind and has no written rule to recover from. The PRD's verbatim doc text omits it, so this is an addition, not a contract miss. | File: src/tools/bim/SKILL.md:99 | Task: 5
[ALICE] ⚪ `bim edit` pins invalid backmatter end-to-end through the CLI (16 parametrised cases asserting exit 1 and a byte-identical file), but `bim create` pins invalid backmatter only at the command layer (`result.success is False`). The CLI exit-1 and `{"error": ...}` rendering for a bad create key is reached only transitively through `_render_create_result`. One CLI case (`--backmatter Web=x --json` → exit 1, `{"error": "invalid backmatter key 'Web': ..."}`) would close the asymmetry. | File: tests/tools/bim/test_create_note_backmatter.py:118 | Task: 3
[ALICE] ⚪ Adjudication of the four computed fail-first replay rows (raised as required, all judged false positives, no action): `test_omitted_backmatter_keeps_template_reference`, `test_create_without_backmatter_writes_no_link`, `test_declared_answers_reach_the_template` and `test_answer_with_equals_reaches_params` are deliberate control arms for "callers that pass no backmatter behave exactly as before", so passing at base is their point; `test_backmatter_is_keyword_only` passes at base for an arity reason (base has no 4th parameter at all) but still binds to intent — it fails if `backmatter` is ever made positional; the two `test_cli.py` rows are 00249 review row 1/2 tightenings that pin text 00249 already shipped, and each asserted phrase breaks when its qualifier is removed from SKILL.md:289 and SKILL.md:172; the `test_create_edit_round_trip.py` rows are a pre-existing test adapted to pass each bundled template only its declared answers, with assertions unchanged as the PRD required. | File: N/A | Task: general

Verification I ran myself (not reused): `gate_runner.py` over all eight test files in the diff — `PASS 231 FAIL 0 SKIP 0 EXIT 0`; `.venv/bin/mypy src/tools/bim/ src/lib/.../create_zettel_use_case.py` — "Success: no issues found in 117 source files"; `.venv/bin/sphinx-build -b html -q docs/source` — no output, no new warning; `rg -c "Backmatter: on" src/tools/bim/SKILL.md` exits 1 and 00249 is in `prds/done/`, so the task-5 premise held; file sizes 492/47/154/384/387/198/117/223 lines, all under 800.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

**Findings**

[BLAKE] 🟡 `bim edit --backmatter` (and `-s`) can leave a partial batch and a raw traceback: `CommandEditNote.execute` calls `self.repo.find_by_location(str(path))` inside the per-path loop with no try/except, and `edit_note` does not wrap `cmd.execute()`, so a note the parser rejects (scalar or bare-string backmatter, which the reader elsewhere warns about and skips) aborts the run after earlier paths were already rewritten, printing a Python traceback instead of a `CommandResult` failure. Pre-existing path, but the new flag is explicitly agent-facing and is pinned to accept several paths (`tests/tools/bim/test_edit_note_backmatter.py:88`) | File: src/tools/bim/commands/edit_note/edit_note.py:35 | Task: general
[BLAKE] ⚪ The Must-have "`bim create -a key=value` fails with exit 1 when the template has no question `key`" holds only on the scripted path. `-a` alone is not in the scripted tuple, so `bim create -t note -a web=URL` (no `--title`, the exact command in the PRD's Problem 1) still goes interactive, and the TUI collects only declared question keys, dropping the undeclared answer silently. The new check lives in `_question_answers`, which that path never reaches | File: src/tools/bim/note_write_cli.py:207 | Task: Phase 1
[BLAKE] ⚪ `docs/source/tools/bim.rst` gained the two `--backmatter` option lines but never states the new strict failures (`-a` on an undeclared key or a value without `=`, `-s` on a value without `=`), although the Must-have says the Sphinx page describes the new behaviour; the `-a, --answer` line still reads as a permissive option | File: docs/source/tools/bim.rst:92 | Task: Phase 2
[BLAKE] ⚪ Duplicate options are resolved silently: `--backmatter web=a --backmatter web=b` (and `-a`/`-s` the same) keeps the last value through plain dict assignment in `split_pairs`, with no error or warning. Unspecified either way, but it is a quiet data-loss shape in an option built for URLs | File: src/tools/bim/shared/edit_helpers.py:19 | Task: Phase 0
[BLAKE] ⚪ Backmatter validation lives only in the CLI/command layer, so the serve `patch` action with `target: reference` still writes any key or value straight into `data.reference` (`_`-keys, multi-line values) that `bim create`/`bim edit` now reject. The PRD acknowledges that WebUI edit path, so this is informational asymmetry, not a spec break | File: src/lib/buvis/pybase/zettel/application/use_cases/update_zettel_use_case.py:36 | Task: general
[BLAKE] ⚪ The serve `create_note` action forwards `args.get("backmatter")` straight into `CreateNoteParams`, so a malformed payload (string or list value) raises a pydantic `ValidationError` inside the handler; `exec_action` has no guard, so it becomes a 500 rather than a `CommandResult` failure. Same pre-existing shape as `extra_answers`/`tags`, and the route is token-guarded | File: src/tools/bim/commands/serve/_actions.py:82 | Task: Phase 1
[BLAKE] ⚪ `test_empty_value_replaces_template_value` pins that an empty backmatter value blanks a template-built key at the use-case layer (`- web::`), while the PRD declares removing a backmatter key out of scope and an empty value an error. The CLI/command layer does reject it, so the behaviour is unreachable from `bim`, but the test now documents the opposite rule for the next change | File: tests/lib/zettel/application/test_create_zettel_backmatter.py:88 | Task: Phase 0
[BLAKE] ⚪ `CHANGELOG.md` carries one `### Added` bullet beyond the three entries the PRD prescribes (the serve `create_note` action taking a `backmatter` map). Accurate and docs-only, but outside the specified edit | File: CHANGELOG.md:17 | Task: Phase 2

**Verification I ran**

- `tests/tools/bim/test_create_note_backmatter.py`, `test_edit_note_backmatter.py`, `test_edit_helpers.py`, `tests/lib/zettel/application/test_create_zettel_backmatter.py`: 160 passed.
- `tests/tools/bim/test_cli.py`, `test_create_edit_round_trip.py`, `test_edit_note.py`, `test_serve_actions.py`: 71 passed.
- `mypy` on the four touched source files: clean. `ruff check` on the touched trees: clean.
- `rg "Backmatter: on .note."` on `src/tools/bim/SKILL.md`: no hit (proved with a control hit on the same file), so the 00249 bullet is gone as Phase 2 requires; 00249 is in `prds/done/`.

Everything in the Must-have list is present and wired end to end: `split_pairs`/`check_backmatter` with the exact messages (src/tools/bim/shared/edit_helpers.py:12), the `backmatter` keyword on `prepare`/`execute`/`_build` (src/lib/buvis/pybase/zettel/application/use_cases/create_zettel_use_case.py:37), `CreateNoteParams.backmatter` (src/tools/bim/params/create_note.py:19), the undeclared-answer error (src/tools/bim/commands/create_note/create_note.py:198), validation before any write including the article archive (src/tools/bim/commands/create_note/create_note.py:90), the two `--backmatter` options with the combine guard (src/tools/bim/note_write_cli.py:89, src/tools/bim/note_write_cli.py:409), `bool(params.backmatter)` in the scripted tuple (src/tools/bim/note_write_cli.py:216), the serve forward (src/tools/bim/commands/serve/_actions.py:82), and the SKILL/rst/CHANGELOG text. No new dependency (stdlib `re` only), no extra flag, no backmatter field added to the TUI or WebUI create forms.

**Per-rule verdicts**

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

FIX:
[BOB] 🟡 Repeating `--backmatter web= --backmatter web=https://x` silently drops the invalid first value on create and edit. Validate each occurrence before merging duplicate keys, and test that both commands reject the input without writing. | File: src/tools/bim/shared/edit_helpers.py:18 | Task: 4
[BOB] 🟡 Reference-only edits can normalize existing frontmatter, including ID and date fields, according to the build ledger. The test checks only title, tags, and the absence of link keys. Preserve the original frontmatter on reference-only saves and compare the entire block in the regression test. | File: tests/tools/bim/test_edit_note_backmatter.py:70 | Task: 4
[BOB] 🟡 Successful create tests patch the command at the CLI boundary, and the real dry-run tests call the command directly. Add CLI tests with a temporary vault that check JSON preview content, absence of writes on dry run, and the saved backmatter on a regular JSON create. | File: tests/tools/bim/test_create_note_backmatter.py:365 | Task: 4
[BOB] 🟡 `test_backmatter_replaces_template_key_in_place` puts `web` last, so deleting and reinserting it still passes. Place `web` before a retained entry and assert the resulting order. | File: tests/lib/zettel/application/test_create_zettel_backmatter.py:98 | Task: 2
[BOB] 🟡 `_question_answers` calls `template.questions()` twice. Reuse one question sequence for validation and answer assembly. | File: src/tools/bim/commands/create_note/create_note.py:196 | Task: 3
[BOB] 🟡 `_Plan.backmatter` defaults to an empty dict that its caller immediately replaces. Make it a required field and pass the validated map when constructing the plan. | File: src/tools/bim/commands/create_note/create_note.py:89 | Task: 3
[BOB] 🟡 Two create tests scan for Markdown files in the vault and then scan its parent with `written_notes`, which already includes the vault. Keep the broader check. The CLI forwarding test also compares the same pairs twice. Keep the ordered comparison. | File: tests/tools/bim/test_create_note_backmatter.py:92 | Task: 3
[BOB] ⚪ Both positional-rejection cases pass against the old API, which lacks the keyword altogether. In each case, first check that the method accepts `backmatter` by name, then check that it rejects the positional form. | File: tests/lib/zettel/application/test_create_zettel_backmatter.py:180 | Task: 2
[BOB] ⚪ The skill says values are written as given, while validation strips surrounding whitespace. Document the trimming and update the assertion that pins the current wording. | File: src/tools/bim/SKILL.md:98 | Task: 5

VERIFY:
[BOB] ⚪ Both tightened PRD 00249 tests pass against base. Remove each inline-link, footnote, and multi-note qualifier from the skill independently and run `pytest tests/tools/bim/test_cli.py -k 'test_skill_forbids_sources_section_in_body or test_skill_says_format_without_output_changes_nothing'`. Confirm the corresponding test fails for each removal. | File: tests/tools/bim/test_cli.py:32 | Task: 5

KNOWN:
[BOB] ⚪ The omitted-backmatter control passes against base because it checks preservation of existing template references. That behavior is outside the feature change. | File: tests/lib/zettel/application/test_create_zettel_backmatter.py:172 | Task: 2
[BOB] ⚪ All nine adjusted round-trip cases pass against base. Filtering the fixture answers keeps the existing round-trip contract in scope while leaving the assertions unchanged, as the PRD requires. | File: tests/tools/bim/test_create_edit_round_trip.py:35 | Task: 3
[BOB] ⚪ Six create cases pass against base because they cover existing behavior when backmatter is omitted or supplied answers are valid. These are compatibility controls for behavior outside the feature change. | File: tests/tools/bim/test_create_note_backmatter.py:82 | Task: general

R1: fail  
R2: fail  
R3: pass  
R4: pass  
R6: pass  
R7: fail  
R8: pass  
R9: fail  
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

[CARL] ✅ No issues found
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

Verdict: 26 findings
Tests: 9968 passed, 0 failed, 17 skipped (reused from last-verification.json at 9d3dc55)
