# Decision Audit Log: 00250-bim-backmatter-flags-v1

PRD: `00250-bim-backmatter-flags-v1.md`
Started: 2026-12-10T22:56:43Z
Completed: 2026-12-10T22:56:43Z
Autonomous: 27  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: PRD must-have "`bim create -a key=value` fails with exit 1 when the template has no question `key`" is unmet on the TUI dispatch path: `-a` was not added to `_dispatch_create`'s scripted tuple (only `bool(params.backmatter)` was), so the PRD's own Problem-1 command `bim create -t note -a web=https://x` (no `--title`) still exits 0, opens the TUI and drops the key — the TUI rebuilds `extra_answers` from declared widgets only (src/tools/bim/tui/create_note.py:185), so `_question_answers`' new check never runs. Verified by running `create_note` through `CliRunner` with the command and TUI patched: `exit 0`, `CreateNoteApp.called is True`, `CommandCreateNote.called is False`. Mitigation that keeps this at Medium: SKILL.md:78 already orders agents to "Always pass `-t` plus `--title` or `--source`", and `--json` also forces the scripted path, so a skill-following agent does get exit 1. The obvious fix (add `bool(params.extra_answers)` to the tuple) would break the documented `-a` TUI prefill at src/tools/bim/tui/create_note.py:110, so adjudicate rather than patch blind — validating declared-ness where the TUI assembles answers is the alternative.

**Choice**: swept (tail sweep fix task)

**Rationale**: R1 [2/4] medium: actionable, two voices; swept in cycle 1 tail sweep after convergence

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: `template.questions()` is called twice in a row in the same function (once to build `declared`, once to loop). Hoist it: `questions = template.questions()`, then `declared = {q.key for q in questions}` and `for q in questions:`. Behavior-preserving; a template whose `questions()` is non-trivial pays twice.

**Choice**: discarded

**Rationale**: R2 [1/4] medium: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: `bim edit --backmatter` (and `-s`) can leave a partial batch and a raw traceback: `CommandEditNote.execute` calls `self.repo.find_by_location(str(path))` inside the per-path loop with no try/except, and `edit_note` does not wrap `cmd.execute()`, so a note the parser rejects (scalar or bare-string backmatter, which the reader elsewhere warns about and skips) aborts the run after earlier paths were already rewritten, printing a Python traceback instead of a `CommandResult` failure. Pre-existing path, but the new flag is explicitly agent-facing and is pinned to accept several paths (`tests/tools/bim/test_edit_note_backmatter.py:88`)

**Choice**: discarded

**Rationale**: R3 [1/4] medium: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: Repeating `--backmatter web= --backmatter web=https://x` silently drops the invalid first value on create and edit. Validate each occurrence before merging duplicate keys, and test that both commands reject the input without writing.

**Choice**: discarded

**Rationale**: R4 [1/4] medium: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: Reference-only edits can normalize existing frontmatter, including ID and date fields, according to the build ledger. The test checks only title, tags, and the absence of link keys. Preserve the original frontmatter on reference-only saves and compare the entire block in the regression test.

**Choice**: discarded

**Rationale**: R5 [1/4] medium: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: Successful create tests patch the command at the CLI boundary, and the real dry-run tests call the command directly. Add CLI tests with a temporary vault that check JSON preview content, absence of writes on dry run, and the saved backmatter on a regular JSON create.

**Choice**: discarded

**Rationale**: R6 [1/4] medium: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: `test_backmatter_replaces_template_key_in_place` puts `web` last, so deleting and reinserting it still passes. Place `web` before a retained entry and assert the resulting order.

**Choice**: discarded

**Rationale**: R7 [1/4] medium: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: `_question_answers` calls `template.questions()` twice. Reuse one question sequence for validation and answer assembly.

**Choice**: discarded

**Rationale**: R8 [1/4] medium: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: `_Plan.backmatter` defaults to an empty dict that its caller immediately replaces. Make it a required field and pass the validated map when constructing the plan.

**Choice**: discarded

**Rationale**: R9 [1/4] medium: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: Two create tests scan for Markdown files in the vault and then scan its parent with `written_notes`, which already includes the vault. Keep the broader check. The CLI forwarding test also compares the same pairs twice. Keep the ordered comparison.

**Choice**: discarded

**Rationale**: R10 [1/4] medium: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: `str(value).strip()` is dead defensiveness: `entries` is typed `dict[str, str]` and every producer is either `split_pairs` (str values) or `CreateNoteParams.backmatter` (pydantic v2 rejects a non-str value rather than coercing it). `value.strip()` says the same thing. This is verbatim PRD contract code, so leaving it is defensible.

**Choice**: discarded

**Rationale**: R11 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: The backmatter key rule is nowhere in the docs: neither the SKILL.md bullet nor `docs/source/tools/bim.rst:93` says keys must match `[a-z0-9][a-z0-9-]*` (no `_`, no uppercase), so an agent meets `invalid backmatter key 'my_key': use lowercase letters, digits and '-'` blind and has no written rule to recover from. The PRD's verbatim doc text omits it, so this is an addition, not a contract miss.

**Choice**: discarded

**Rationale**: R12 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: `bim edit` pins invalid backmatter end-to-end through the CLI (16 parametrised cases asserting exit 1 and a byte-identical file), but `bim create` pins invalid backmatter only at the command layer (`result.success is False`). The CLI exit-1 and `{"error": ...}` rendering for a bad create key is reached only transitively through `_render_create_result`. One CLI case (`--backmatter Web=x --json` → exit 1, `{"error": "invalid backmatter key 'Web': ..."}`) would close the asymmetry.

**Choice**: discarded

**Rationale**: R13 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: Adjudication of the four computed fail-first replay rows (raised as required, all judged false positives, no action): `test_omitted_backmatter_keeps_template_reference`, `test_create_without_backmatter_writes_no_link`, `test_declared_answers_reach_the_template` and `test_answer_with_equals_reaches_params` are deliberate control arms for "callers that pass no backmatter behave exactly as before", so passing at base is their point; `test_backmatter_is_keyword_only` passes at base for an arity reason (base has no 4th parameter at all) but still binds to intent — it fails if `backmatter` is ever made positional; the two `test_cli.py` rows are 00249 review row 1/2 tightenings that pin text 00249 already shipped, and each asserted phrase breaks when its qualifier is removed from SKILL.md:289 and SKILL.md:172; the `test_create_edit_round_trip.py` rows are a pre-existing test adapted to pass each bundled template only its declared answers, with assertions unchanged as the PRD required.

**Choice**: discarded

**Rationale**: R14 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: `docs/source/tools/bim.rst` gained the two `--backmatter` option lines but never states the new strict failures (`-a` on an undeclared key or a value without `=`, `-s` on a value without `=`), although the Must-have says the Sphinx page describes the new behaviour; the `-a, --answer` line still reads as a permissive option

**Choice**: discarded

**Rationale**: R15 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: Duplicate options are resolved silently: `--backmatter web=a --backmatter web=b` (and `-a`/`-s` the same) keeps the last value through plain dict assignment in `split_pairs`, with no error or warning. Unspecified either way, but it is a quiet data-loss shape in an option built for URLs

**Choice**: discarded

**Rationale**: R16 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: Backmatter validation lives only in the CLI/command layer, so the serve `patch` action with `target: reference` still writes any key or value straight into `data.reference` (`_`-keys, multi-line values) that `bim create`/`bim edit` now reject. The PRD acknowledges that WebUI edit path, so this is informational asymmetry, not a spec break

**Choice**: discarded

**Rationale**: R17 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: The serve `create_note` action forwards `args.get("backmatter")` straight into `CreateNoteParams`, so a malformed payload (string or list value) raises a pydantic `ValidationError` inside the handler; `exec_action` has no guard, so it becomes a 500 rather than a `CommandResult` failure. Same pre-existing shape as `extra_answers`/`tags`, and the route is token-guarded

**Choice**: discarded

**Rationale**: R18 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: `test_empty_value_replaces_template_value` pins that an empty backmatter value blanks a template-built key at the use-case layer (`- web::`), while the PRD declares removing a backmatter key out of scope and an empty value an error. The CLI/command layer does reject it, so the behaviour is unreachable from `bim`, but the test now documents the opposite rule for the next change

**Choice**: discarded

**Rationale**: R19 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: `CHANGELOG.md` carries one `### Added` bullet beyond the three entries the PRD prescribes (the serve `create_note` action taking a `backmatter` map). Accurate and docs-only, but outside the specified edit

**Choice**: discarded

**Rationale**: R20 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: Both positional-rejection cases pass against the old API, which lacks the keyword altogether. In each case, first check that the method accepts `backmatter` by name, then check that it rejects the positional form.

**Choice**: discarded

**Rationale**: R21 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: The skill says values are written as given, while validation strips surrounding whitespace. Document the trimming and update the assertion that pins the current wording.

**Choice**: discarded

**Rationale**: R22 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: Both tightened PRD 00249 tests pass against base. Remove each inline-link, footnote, and multi-note qualifier from the skill independently and run `pytest tests/tools/bim/test_cli.py -k 'test_skill_forbids_sources_section_in_body or test_skill_says_format_without_output_changes_nothing'`. Confirm the corresponding test fails for each removal.

**Choice**: discarded

**Rationale**: R23 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: The omitted-backmatter control passes against base because it checks preservation of existing template references. That behavior is outside the feature change.

**Choice**: discarded

**Rationale**: R24 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: All nine adjusted round-trip cases pass against base. Filtering the fixture answers keeps the existing round-trip contract in scope while leaving the assertions unchanged, as the PRD requires.

**Choice**: discarded

**Rationale**: R25 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: Six create cases pass against base because they cover existing behavior when backmatter is omitted or supplied answers are valid. These are compatibility controls for behavior outside the feature change.

**Choice**: discarded

**Rationale**: R26 [1/4] low: single-voice, never a task (cycle 1 decision gate)

### [autonomous] 2026-12-10T22:56:43Z

**Decision**: PRD must-have "`bim create -a key=value` fails with exit 1 when the template has no question `key`" is unmet on the TUI dispatch path: `-a` was not added to `_dispatch_create`'s scripted tuple (only `bool(params.backmatter)` was), so the PRD's own Problem-1 command `bim create -t note -a web=https://x` (no `--title`) still exits 0, opens the TUI and drops the key — the TUI rebuilds `extra_answers` from declared widgets only (src/tools/bim/tui/create_note.py:185), so `_question_answers`' new check never runs. Verified by running `create_note` through `CliRunner` with the command and TUI patched: `exit 0`, `CreateNoteApp.called is True`, `CommandCreateNote.called is False`. Mitigation that keeps this at Medium: SKILL.md:78 already orders agents to "Always pass `-t` plus `--title` or `--source`", and `--json` also forces the scripted path, so a skill-following agent does get exit 1. The obvious fix (add `bool(params.extra_answers)` to the tuple) would break the documented `-a` TUI prefill at src/tools/bim/tui/create_note.py:110, so adjudicate rather than patch blind — validating declared-ness where the TUI assembles answers is the alternative.

**Choice**: auto-fixed

**Rationale**: fixed by review-close
