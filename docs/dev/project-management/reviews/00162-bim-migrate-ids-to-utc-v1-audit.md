# Decision Audit Log: 00162-bim-migrate-ids-to-utc-v1

PRD: `00162-bim-migrate-ids-to-utc-v1.md`
Started: 2026-11-28T22:08:49Z
Completed: 2026-11-28T22:08:49Z
Autonomous: 15  |  Deferred: 24  |  Doubts: 0

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: design approach for 00162

**Choice**: Byte-level frontmatter edits, two-phase temp rename (all renames to *.migrating, then atomic writes), hash-verified reverse transform for undo with a skip fixpoint, vault-wide casefolded stem occupancy including existing link targets, leftover scan in memory before writes and on disk after.

**Rationale**: 3 reviewer dispatches; dispatch-3 findings adjudicated by author after the ceiling: rejected backup-in-code and resource-limit cardinal sins (owner backup is PRD scope; one-off run explicitly accepted), rejected no-clobber concurrent-writer blocker (PRD: no mitigation in code). Open non-blockers in the design Review log.

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: The post-apply leftover scan reads only `<vault>/notes` (`_read_notes(plan.vault / "notes")`). `.md` files elsewhere in the vault that link an old stem are only reported as a stderr warning and are never rewritten or failed. The spec says "scan every `.md` file ... any hit fails the run", and its success metric says no wikilink to a renamed note remains. A daily note or board outside `notes/` would keep a dead link and the run would still exit 0

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: Undo can mistake a migrated file for an untouched one in a rename chain. If A moves into B’s old path and A’s after bytes equal B’s before bytes, B is classified as unchanged even though its migrated copy exists. Undo stages A away and leaves B’s old path empty. Resolve file ownership across the chain before classifying entries.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: Undo protects links only from skipped map entries. A note added after apply, or an untouched note edited to link to a migrated stem, has no map entry. Undo can remove its target and report success. Include live Markdown outside the map in the dependency scan.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: A pre-existing apply temp with the expected before hash is deleted by undo. Apply writes the map before checking for temp conflicts, then undo treats that file as its own redundant temp. Check all temp paths for conflicts before publishing the map or staging files.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: Undo accepts any confined path as `temp_path` and can delete an ordinary note there if its bytes match the before hash. Require the exact temp path derived from `old_path` and `run_id`, and check old and new path uniqueness after normalization.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: Apply omits the required CLI vault recheck and does not revalidate the `notes` root. If the root becomes a symlink to an identical copy after planning, the byte hashes still match and apply can mutate the copy. Recheck the resolved CLI vault and refuse a symlinked `notes` root before reading the plan inputs again.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: A `> ``` ` line inside a top-level backtick fence can close it in the regex. Subsequent links inside the actual code block can then be rewritten. Match closing fences in the opener’s container and add a regression with a blockquote marker inside fenced code.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: A document zettel with valid YAML `type: &kind document` bypasses both type checks and can have its id and PDF-linked filename changed. Skip type values the byte parser cannot classify safely.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: cycle 1 decision gate: 8 high findings, 14 single-voice medium/low

**Choice**: 8 highs (R1 Bob half, R2-R8) grouped into rework task 4 at opus; R9-R22 discarded single-voice and ledgered; R1 Blake half deferred

**Rationale**: highs are bounded and in scope; opus matches the build tasks' algorithmic_risk tier for the undo/fence logic

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: links to renamed notes from .md files outside notes/ (review-1 R1 Blake half)

**Choice**: owner chose C': rewrite references in <vault>/inbox too, record those files in the map, undo restores them; leftover scan covers notes/ and inbox/; other outside files stay warn-only. PRD Apply section updated; ledger settled-deferral removed so cycle 2 builds it

**Rationale**: read-only probe of ~/bim: 883 renames, 6 links in 5 inbox/ files would break, none are templates; owner decision 2026-11-25

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: The owner decision of 2026-11-25 (PRD Apply section, option C') is not implemented. `grep inbox` over the spike directory returns nothing. `_prepare` reads only `<vault>/notes` (migrate_ids.py:431). `_outside_references` (migrate_ids.py:464) still only warns about `.md` files outside `notes/`, and `<vault>/inbox` files are never rewritten. Nothing records them in the map, so undo cannot restore them. The pre-write leftover scan (migrate_ids.py:446) and the post-write scan (migrate_ids.py:521) cover `notes/` only. Undo's `unmapped` link guard (migrate_ids.py:677) also reads `notes/` only. On the real vault, the 6 links to renamed notes in 5 inbox files would die while apply exits 0. Rework: read the `inbox/` `.md` files in `_prepare` and treat them as kept files (rewrite, drift hash, reversibility check, map record). Extend both leftover scans, `_load_map` path confinement and the undo `unmapped` scan to `inbox/`. Apply and undo tests are needed.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: cycle 2 decision gate: R1 inbox gap [4/4], R2-R6/R13 single-voice highs, R7-R12 medium/low

**Choice**: R1 + R7/R8 tests -> rework task 5 at opus; R2-R6, R13 defer (owner-deferred); R9-R11 discard single-voice; R12 discard all-clear

**Rationale**: owner decision 2026-11-25 at cap pause option 1: fix only the inbox gap

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: cycle 3 cap pause: R1, R2 Bob highs in inbox undo; R4-R15 medium/low

**Choice**: R1, R2 fixed outside the cap at d5e34591 with fail-first tests (undo skips a record when any of its paths is a symlink; undo temps only for renamed records); Bob checked the fix alone in his resumed thread: R2 pass, R1 fail on a symlinked parent folder; R4-R15 deferred as cap-overflow

**Rationale**: owner decision 2026-11-28 at the cycle 3 cap pause (option 1: fix R1 and R2, Bob checks only the fix, no full cycle 4)

### [autonomous] 2026-11-28T22:08:49Z

**Decision**: Bob fix check: a symlinked parent folder bypasses the R1 leaf symlink check (undo writes through it)

**Choice**: rejected; pinned by test_undo_through_a_folder_that_became_a_symlink_keeps_the_symlink (79c4c4a0)

**Rationale**: the R1 harm is undo replacing a symlink with a regular file; through a symlinked folder the symlink survives and undo restores the same bytes-verified file where it now lives, so nothing is lost; for an inbox record the moved file stays unmapped and links the new stem, so the fixpoint already skips it

### [deferred] 2026-11-28T22:08:49Z

**Decision**: A stopped undo can become impossible to resume in the byte-identical chain this rework targets (_classify picks the live path before the verified undo temp)

**Choice**: defer to batch end

**Rationale**: owner decision 2026-11-25 at the cycle 2 cap pause (option 1): fix only the inbox gap, defer single-voice edge cases

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Undo excludes all old map paths from the new dependency scan; a new note at a vacated old path linking a migrated stem can lose its target

**Choice**: defer to batch end

**Rationale**: owner decision 2026-11-25 at the cycle 2 cap pause (option 1): fix only the inbox gap, defer single-voice edge cases

### [deferred] 2026-11-28T22:08:49Z

**Decision**: The temp preflight uses exists(), which misses dangling symlinks at apply temp paths

**Choice**: defer to batch end

**Rationale**: owner decision 2026-11-25 at the cycle 2 cap pause (option 1): fix only the inbox gap, defer single-voice edge cases

### [deferred] 2026-11-28T22:08:49Z

**Decision**: The fence fix permits any closing quote depth; a nested > > backtick marker inside a one-level quoted fence can close it early

**Choice**: defer to batch end

**Rationale**: owner decision 2026-11-25 at the cycle 2 cap pause (option 1): fix only the inbox gap, defer single-voice edge cases

### [deferred] 2026-11-28T22:08:49Z

**Decision**: A comment-only type: line followed by an indented document is not recognized, so a document zettel can be renamed

**Choice**: defer to batch end

**Rationale**: owner decision 2026-11-25 at the cycle 2 cap pause (option 1): fix only the inbox gap, defer single-voice edge cases

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Undo still checks path uniqueness on raw JSON strings, not normalized paths

**Choice**: defer to batch end

**Rationale**: owner decision 2026-11-25 at the cycle 2 cap pause (option 1): fix only the inbox gap, defer single-voice edge cases

### [deferred] 2026-11-28T22:08:49Z

**Decision**: A stopped undo can become impossible to resume in the byte-identical chain this rework targets. If undo restores B first and stops before restoring A, B’s restored bytes can match A’s after hash while A’s verified undo temp still exists. `_classify` chooses the live path first, so the retry tries to stage it into the occupied temp. Resolve source ownership using the verified undo temp and test a stop after B’s restore.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Undo excludes all old map paths from the new dependency scan. If the owner creates a note at A’s vacated old path and links it to B’s migrated stem, undo preserves the new note but can move B and break its link. Scan live files that no entry actually owns, including files at reused old paths.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-28T22:08:49Z

**Decision**: The temp preflight uses `exists()`, which misses dangling symlinks. An existing dangling symlink at an apply temp path can be replaced by `os.rename` after the map is written. Treat symlinks as occupied in both the preflight and staging checks.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-28T22:08:49Z

**Decision**: The fence fix checks whether the opener has a blockquote prefix, then permits any closing quote depth. Inside a one-level quoted fence, a `> >` line with a backtick marker is code content but can close the regex match. Links later in the same fence can then be rewritten. Match the opener’s quote depth and add a nested-marker regression.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-28T22:08:49Z

**Decision**: A comment-only `type: # scanned` line followed by an indented `document` is valid YAML. Neither type regex recognizes it, so the script can rename the PDF-linked note. Treat a comment-only type line as indeterminate and add a regression.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Undo still checks path uniqueness on raw JSON strings. `notes/a.md` and `notes/./a.md` pass that check but become the same `Path`, so two map records can act on one file. Reject duplicate normalized paths before classification.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-28T22:08:49Z

**Decision**: No test for the symlinked inbox root refusal or the inbox record rules in _check_record

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Inbox linking test is an either-or hedge with try/except return

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Extra skip reasons beyond the spec, STEM_SHARED changes the rename rule

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Inbox map records may carry non-null id and date fields

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Inbox leftover test covers only the pre-write scan

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: No-inbox test cases also pass against the old code

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: plan_migration combines note and inbox data three times

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Design doc still describes notes-only scans and undo confinement

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Symlinked .md under inbox/ is dropped silently

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Undo module wired in with a path loader and _m global injection

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Reference matching and leftover scan are case-sensitive

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2

### [deferred] 2026-11-28T22:08:49Z

**Decision**: Outside-reference warnings use bare print to stderr

**Rationale**: rework cap reached with this finding unresolved; owner decision 2026-11-28 (option 1) fixed only R1 and R2
