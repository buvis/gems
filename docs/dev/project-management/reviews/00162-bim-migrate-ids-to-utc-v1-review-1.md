---
prd: docs/dev/project-management/prds/wip/00162-bim-migrate-ids-to-utc-v1.md
review: 1
date: 2026-11-25
head_sha: b963c11ed53549eb20d691255ab8099a5089293d
codex_thread_id: 01a2114f-e26c-76e0-9307-703576a7ecea
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: d269aa53
  carl: 607dc6e2
---

# Review: 00162-bim-migrate-ids-to-utc-v1

Diff range: `614d54b46da1b93286e34813694ba9adddd05a3f..b963c11ed53549eb20d691255ab8099a5089293d`

codex_rung_guard: not fired

## Review Summary

Reviewed: 3 completed tasks
PRDs checked: 00162-bim-migrate-ids-to-utc-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha`. Pack: ok. Fail-first replay: not run (all tests are in new files that test a new module, so a replay against the base cannot pass by construction; the build recorded `red_check: n/a:new_module`). Mechanical tautology check: no `[MECH]` lines.

### Agent Status
- Alice: ✅ Available (legacy consensus engine)
- Blake: ✅ Available
- Bob: ✅ Available (codex, inlined prompt)
- Carl: ✅ Available (backend copilot, model gemini-3.8-flash)
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented

Consolidation note: the script merged Blake's finding at `migrate_ids.py:576` (leftover scan does not cover `.md` outside `notes/`) with Bob's finding at `migrate_ids.py:555` (pre-write scan covers only changed buffers) after suffix stripping. They are two distinct defects; row R1 carries Blake's wording, and Bob's wording is: "Apply scans only changed buffers before writing. A file whose sole link is `[[old ]]` stays out of `kept`, so the post-write scan first detects it after the vault has changed. Scan every after buffer before writing the map." The decision gate treats both.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟠 | The post-apply leftover scan reads only `<vault>/notes` (`_read_notes(plan.vault / "notes")`). `.md` files elsewhere in the vault that link an old stem are only reported as a stderr warning and are never rewritten or failed. The spec says "scan every `.md` file ... any hit fails the run", and its success metric says no wikilink to a renamed note remains. A daily note or board outside `notes/` would keep a dead link and the run would still exit 0 | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:576 | 2 | BLAKE, BOB |
| R2 | [1/4] | 🟠 | Undo can mistake a migrated file for an untouched one in a rename chain. If A moves into B’s old path and A’s after bytes equal B’s before bytes, B is classified as unchanged even though its migrated copy exists. Undo stages A away and leaves B’s old path empty. Resolve file ownership across the chain before classifying entries. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:659 | 2 | BOB |
| R3 | [1/4] | 🟠 | Undo protects links only from skipped map entries. A note added after apply, or an untouched note edited to link to a migrated stem, has no map entry. Undo can remove its target and report success. Include live Markdown outside the map in the dependency scan. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:691 | 2 | BOB |
| R4 | [1/4] | 🟠 | A pre-existing apply temp with the expected before hash is deleted by undo. Apply writes the map before checking for temp conflicts, then undo treats that file as its own redundant temp. Check all temp paths for conflicts before publishing the map or staging files. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:555 | 2 | BOB |
| R5 | [1/4] | 🟠 | Undo accepts any confined path as `temp_path` and can delete an ordinary note there if its bytes match the before hash. Require the exact temp path derived from `old_path` and `run_id`, and check old and new path uniqueness after normalization. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:595 | 2 | BOB |
| R6 | [1/4] | 🟠 | Apply omits the required CLI vault recheck and does not revalidate the `notes` root. If the root becomes a symlink to an identical copy after planning, the byte hashes still match and apply can mutate the copy. Recheck the resolved CLI vault and refuse a symlinked `notes` root before reading the plan inputs again. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:488 | general | BOB |
| R7 | [1/4] | 🟠 | A `> ``` ` line inside a top-level backtick fence can close it in the regex. Subsequent links inside the actual code block can then be rewritten. Match closing fences in the opener’s container and add a regression with a blockquote marker inside fenced code. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:43 | 1 | BOB |
| R8 | [1/4] | 🟠 | A document zettel with valid YAML `type: &kind document` bypasses both type checks and can have its id and PDF-linked filename changed. Skip type values the byte parser cannot classify safely. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:242 | 1 | BOB |
| R9 | [1/4] | 🟡 | Stem collision checks casefold names, but rewriting and leftover checks match exact bytes. On a case-insensitive vault, `[[12345678901234-MEETING]]` can resolve to `12345678901234-meeting.md` before the rename and silently lose its target afterward. Handle these links consistently with the casefolded inventory and verify exact undo. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:155 | general | BOB |
| R10 | [1/4] | 🟡 | The missing-date fallback can abort planning when UTC conversion overflows. A year-one old id at local midnight in Prague reaches `_Note.base` without the guard used for explicit dates. Validate UTC conversion before accepting the fallback and report the note as skipped. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:233 | 1 | BOB |
| R11 | [1/4] | 🟡 | A planning read error escapes the CLI as a traceback because `_read_notes` runs outside the apply error wrapper and `main` catches only `MigrationError`. Translate planning filesystem errors into a path-specific `MigrationError` and test exit code 1. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:342 | 3 | BOB |
| R12 | [1/4] | 🟡 | The CLI gives only aggregate skip counts in dry run and gives no skip summary on apply. The owner cannot identify which notes need follow-up. Print each skipped path with its reason. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:751 | 3 | BOB |
| R13 | [1/4] | 🟡 | `_free_id` repeats the same UTC conversion and formatting for every suffix. Compute the base id once and use it to generate the candidates. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:290 | 1 | BOB |
| R14 | [1/4] | ⚪ | migrate_ids.py is exactly 800 lines, because the task 3 commit compacted blank lines and reflowed about 20 hunks to fit under the cap. Any later edit breaks the 800-line limit, and the churn hides the real diff. Move the undo or apply helpers to a sibling module, or leave it as is for a throwaway spike | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:800 | 3 | ALICE |
| R15 | [1/4] | ⚪ | Both error wrappers format `exc.filename`, which is None for an OSError raised without a path. The message then reads "None: ...", although the contract says the message names the file. Fall back to `exc` alone, or track a `current` path as `_execute` does | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:578 | 2 | ALICE |
| R16 | [1/4] | ⚪ | `--undo` labels every skipped entry "skipped, changed since apply". Skips from the blocked-chain and link-loss fixpoint rules are not edits, so the label misleads. Use a neutral label such as "skipped, left untouched" | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:756 | 3 | ALICE |
| R17 | [1/4] | ⚪ | The apply premise "the vault is the one given with `--vault`" is vacuous in code. `plan_migration` resolves the vault, so a later comparison against `plan.vault` cannot fail. The map-dir-outside-vault half is enforced and tested. Drop the claim or document it as satisfied by construction | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:762 | 2 | ALICE |
| R18 | [1/4] | ⚪ | The diff overwrites the whole PRD 00161 assumptions ledger with the 00162 ledger, so the 00161 entries are gone from the file. It also adds the unrelated `intake/new/00165-bim-naive-timezone/discovery.md`. Confirm that the per-PRD overwrite is the autopilot convention, and that git history for the 00161 entries is enough | docs/dev/project-management/meta/assumptions.md:1 | general | ALICE |
| R19 | [1/4] | ⚪ | A note whose new id equals its old id ("already on UTC") still gets a changed `date` line when the date was naive or missing. The spec says such a note "is left alone". The outcome is defensible because the spec also says to write the offset into `date`, but the two rules conflict and the code resolves them silently | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:367 | 1 | BLAKE |
| R20 | [1/4] | ⚪ | The script adds skip reasons and guards the spec does not list: symlink, non-UTF-8 frontmatter, stem shared by two files, block-scalar `type`, stem-collision-aware id choice, drift-since-plan refusal, a reversibility pre-check, and an `.undo-…` temp scheme. All are fail-safe and add no flags, so I judge this harmless scope growth | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:28 | general | BLAKE |
| R21 | [1/4] | ⚪ | `_execute` checks `op.dest.exists()` and then calls `atomic_write_bytes`, which uses `os.replace`. This is a check-then-act gap: a file created between the check and the write (for example by Obsidian) would be overwritten. The impact is low because the script is single-user and the spec tells the owner to close Obsidian | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:465 | 2 | BLAKE |
| R22 | [1/4] | ⚪ | Called directly, `plan_migration` raises an uncaught `ZoneInfoNotFoundError` for a bad zone. Only the CLI path validates the zone and turns it into a `MigrationError` | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:348 | 1 | BLAKE |

## Alice

Five low findings (rows R14-R18). Ran the PRD gate (23 passed) and a scratch-vault plan/apply/undo round trip with CRLF and LF notes, quoted dates with comments, a rename chain, a table-escaped alias and a heading link: renames and rewritten links were correct and undo restored every byte.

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

One medium (part of R1) and four low findings (R19-R22). Verified all 23 spec-named tests exist and pass, the CLI flag surface, map-before-rename order, map-dir-outside-vault refusal, the XDG default, hash-classified undo and byte-level frontmatter edits.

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

Eight high (R1 part, R2-R8) and five medium (R9-R13) findings, all in the FIX bucket. VERIFY and KNOWN buckets empty.

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

No issues found (backend copilot, model gemini-3.8-flash).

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

Verdict: 22 findings
Tests: 7519 passed, 0 failed, 16 skipped (suite run this cycle)
