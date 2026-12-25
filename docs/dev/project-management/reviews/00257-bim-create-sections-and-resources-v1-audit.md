# Decision Audit Log: 00257-bim-create-sections-and-resources-v1

PRD: `00257-bim-create-sections-and-resources-v1.md`
Started: 2026-12-13T10:42:33Z
Completed: 2026-12-13T10:42:33Z
Autonomous: 7  |  Deferred: 3  |  Doubts: 0

### [autonomous] 2026-12-13T10:42:33Z

**Decision**: PRD 00257 puts both CHANGELOG entries in the docs task, but a feat commit must carry its CHANGELOG entry

**Choice**: planning moved both Added entries to task 3 (the feat commit), text unchanged; task 4 changes no CHANGELOG line

**Rationale**: AGENTS.md blocking changelog rule; same move as PRD 00256

### [autonomous] 2026-12-13T10:42:33Z

**Decision**: PRD 00257 tells the build to replace an inline try block in create_note, but the shipped parse block is the helper _split_create_pairs in note_write_cli.py

**Choice**: task 3 keeps the PRD option, messages and _parse_create_options and fits them into _split_create_pairs (new section parameter, wider except, three-part return)

**Rationale**: PRD Risks section prescribes this fit; the Phase 1 premise (collect_pairs found in the create option parsing) holds

### [autonomous] 2026-12-13T10:42:33Z

**Decision**: Model tier of tasks 1 and 3 against the PRD floor default_model sonnet

**Choice**: both classified opus (contract): task 1 adds a keyword to the exported prepare and execute methods, task 3 adds a key to the create JSON record, a CLI option, a params field and an API argument

**Rationale**: plan-tasks evidence rule for contract_edit; the frontmatter value is a floor, not a cap

### [autonomous] 2026-12-13T10:42:33Z

**Decision**: Qwen eligibility split and its infra preflight at planning

**Choice**: preflight not run and no task split: task 3 is one coupled change (params field, command, serve action and CLI share CreateNoteParams.sections) and task 4 (two doc files) stays whole

**Rationale**: the split is optional; a split of task 4 adds one dispatch round for two short doc edits pinned by one acceptance line, and the preflight would load the local model to decide nothing

### [autonomous] 2026-12-13T10:42:33Z

**Decision**: Review cycle 1 rows R1, R4, R13: project notes lose indentation on save; a --section file under an unknown home ends in a traceback and a non-UTF-8 file error does not name the file; docs say contact links cover the body only

**Choice**: deferred by the decision gate; follow-up backlog PRD 00262-bim-project-indentation-and-section-file-errors-v1.md owns all three and runs on this branch before the pull request

**Rationale**: the gate reproduced R1 and R4 in a scratch vault and confirmed R13 by reading; a single-voice medium or low row cannot become a rework task (review-close refuses it), and R1 predates PRD 00257

### [autonomous] 2026-12-13T10:42:33Z

**Decision**: Review cycle 1 rows R2, R3, R5, R6, R7, R8, R9, R10, R11, R12, R14: eleven single-voice medium or low rows

**Choice**: discarded, one ledger entry per row with its reason

**Rationale**: single-voice; R2 R3 R8 are code the PRD prescribes, R5 is the documented article design, R6 and R7 are behavior the PRD leaves open or lists as an accepted risk, R9 passes at base by PRD design, R10 and R12 ask for no action, R11 and R14 repeat R4 and R1, which are deferred to PRD 00262

### [autonomous] 2026-12-13T10:42:33Z

**Decision**: Tail sweep of cycle 1 and the open build notes in assumptions.md (00257 sections 1 to 4)

**Choice**: tail sweep skipped; the indentation note goes to PRD 00262, the per-task reviewer LOW is discarded as R10, the two template paths in the extends docs paragraph stay as written

**Rationale**: no row has two voices, so nothing qualifies for the sweep; get_config_dirs returns the machine-local and the default config directory and the template loader scans templates in each, so both documented paths are right

### [deferred] 2026-12-13T10:42:33Z

**Decision**: `--section` text for a `project` note loses its indentation. `fix_lists_bullets` runs `line.strip()` on every section line (src/lib/buvis/pybase/zettel/domain/entities/project/fixers/fix_lists_bullets.py:33), so a nested checklist in `--section Plan=plan.md` is saved flat. The same happens to `--body-file`. This was there before the PRD, but it hits the main use case of the new option (a project's `## Description` and `## Plan`). The tests cover indentation only on a `note` template (tests/tools/bim/test_create_note_sections.py:80). Decide fix or backlog PRD (the plan's step 6 holds this decision). A backlog PRD must be done on this branch before the PR. If it is not fixed, SKILL.md and bim.rst should say that project notes drop section indentation.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-13T10:42:33Z

**Decision**: The section file error handler misses `RuntimeError` from `Path.expanduser()` when a home directory cannot be resolved. Catch it at the file read so `--json` returns the required error object. Include the file name in decoding errors as well.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-13T10:42:33Z

**Decision**: The JSON contract describes `linked_contacts` as links added to the body only. Update it to include links added to named sections.

**Choice**: deferred

**Rationale**: deferred by review-close
