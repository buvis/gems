---
prd: docs/dev/project-management/prds/wip/00162-bim-migrate-ids-to-utc-v1.md
review: 3
date: 2026-11-25
head_sha: fe7b2091e74959a4c7e4a252cf7f4c10f44b1126
codex_thread_id: 01a2114f-e26c-76e0-9307-703576a7ecea
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: a8e7992a
  carl: bd9c3170
---

# Review: 00162-bim-migrate-ids-to-utc-v1

Diff range: `f2705396f7913ae481694c874ef1478caabeec7a..fe7b2091e74959a4c7e4a252cf7f4c10f44b1126`

codex_rung_guard: not fired

## Review Summary

Reviewed: 5 completed tasks (task 5 is the cycle 2 rework, the inbox gap)
PRDs checked: 00162-bim-migrate-ids-to-utc-v1.md
Scope: incremental review (cycle 3), `review-stage --since f2705396` (cycle 2 head). Pack: ok. Fail-first replay: 0 touched tests ran; the new `test_migrate_ids_inbox.py` could not be collected at base (it fails there). Mechanical tautology check: 9 test functions checked, no `[MECH]` lines. No verification-check queue: Bob's VERIFY bucket is empty, and no cycle 2 checks file exists to carry forward.

Prior findings: Alice verified that the cycle 2 R1 inbox gap (with R7 and R8) is closed in code and tested (47 inbox tests pass). She found no regression to the settled deferrals R2-R6 and R13. Bob raised two new highs in the new inbox undo paths (R1, R2 below).

### Agent Status
- Alice: ✅ Available (legacy consensus engine)
- Blake: ✅ Available
- Bob: ✅ Available (codex, inlined prompt, resumed thread 01a2114f)
- Carl: ✅ Available (backend copilot, model gemini-3.8-flash; output carries tool-trace noise, all-clear issue line parsed)
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/4] | 🟠 | Undo can replace an inbox symlink created after apply. Map validation accepts a symlink whose target stays within `notes/` or `inbox/` and `_read` hashes the target bytes. If that hash matches, the in-place write replaces the symlink with a regular file. Reject symlinked map paths before classification and test with a byte-identical target. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:46 | 5 | BOB |
| R2 | [1/4] | 🟠 | Undo reads and may delete an undo temp for an in-place inbox record, even though the script never stages those records. A later undo can delete an unrelated file at that temp path if its bytes match the after hash. Derive and inspect undo temps only for renamed records. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:116 | 5 | BOB |
| R3 | [1/4] | 🟡 | Inbox rework: verified resolved: the cycle 2 R1 inbox gap is closed in code. Inbox .md files are read, hashed for drift, rewritten, recorded in the map, covered by both leftover scans, `_check_record` confinement and the undo `unmapped` guard. The undo code moved to a sibling module and rebinds the same patch points. The inbox tests pass (47 passed). I found no regression to the deferred items R2-R6 and R13. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:220 | 5 | ALICE |
| R4 | [1/4] | 🟡 | Two new behaviors have no test: the symlinked `inbox/` root refusal (`_read_inbox`, raised in plan, apply and undo) and the new inbox record rules in `_check_record` (an inbox record needs a null `temp_path` and `old_path == new_path`, and notes/inbox path confinement). `rg symlink` over test_migrate_ids_inbox.py is empty, and the only `bad record` test (test_migrate_ids_apply.py:386) predates the inbox. A crafted map with an inbox record that has a temp or a rename would be rejected only by untested code. Add two small tests (a symlinked inbox refused by plan, apply and undo, and a crafted inbox record refused by undo). | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:46 | 5 | ALICE |
| R5 | [1/4] | 🟡 | `test_inbox_file_already_linking_a_new_id_is_refused_or_restored_byte_for_byte` is an either-or hedge. Its `try/except MigrationError ... return` passes whether apply refuses or succeeds, so the refuse branch has no intent behind it. The current code takes only the success branch, because a linked stem is occupied and the plan picks another id. Pin that one outcome and drop the try/except. The fail-first replay could not collect the test file at base, so there is no machine evidence that it fails against the old code. | docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:325 | 5 | ALICE |
| R6 | [1/4] | 🟡 | Extra skip reasons are not in the spec. These are symlink, frontmatter not UTF-8, `type` block scalar or anchor, and "old stem shared with another file". The last one changes the spec rule: a note whose stem starts with its id is renamed, but here it is skipped when another .md file anywhere in the vault has the same stem. The plan also treats existing stems and link targets as occupied when it picks a suffix, which the spec does not describe. All of this errs on the safe side, but it is beyond the PRD, and the STEM_SHARED skip would surprise the owner if the real vault has duplicate stems. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:36 | 1 | BLAKE |
| R7 | [1/4] | 🟡 | Inbox map validation accepts non-null ID and date fields. A malformed record with a matching after hash can reach `_edit_note` and raise `AttributeError` on an inbox file without front matter. Require all four note metadata fields to be null for inbox records. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_undo.py:46 | 5 | BOB |
| R8 | [1/4] | 🟡 | The inbox leftover test exercises only the pre-write scan. It still passes if inbox is removed from the post-write scan. Inject a leftover into the on-disk inbox file after its atomic write and assert that apply raises with the saved map path. | docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:174 | 5 | BOB |
| R9 | [1/4] | 🟡 | All three cases of `test_vault_without_inbox_md_files_plans_and_applies` also pass against the previous implementation, which already ignored missing, empty, and non-Markdown inboxes. Keep those cases as compatibility coverage and exclude them from the fail-first evidence. | docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_inbox.py:437 | 5 | BOB |
| R10 | [1/4] | 🟡 | `plan_migration` combines the same note and inbox data three times. Compute the combined mapping once after note selection and reuse it for target detection, reference counts, and hashes. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:300 | 5 | BOB |
| R11 | [1/4] | 🟡 | The design still describes notes-only apply scans and undo confinement. Update those contracts to include inbox Markdown and specify that inbox map records are in-place and contain no note metadata or temp path. | docs/dev/project-management/designs/00162-bim-migrate-ids-to-utc-v1-design.md:1 | 5 | BOB |
| R12 | [1/4] | ⚪ | A symlinked `.md` under `inbox/` is dropped silently. `_read_inbox` discards the skip list, so nothing is rewritten, scanned, counted or warned, and `_outside_references` excludes the inbox tree. A link in it to a renamed note dies with exit 0. The same case under `notes/` is reported as `REASON_SYMLINK`. Report it as a skip or an outside reference, or note the gap in the hand-off. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:225 | 5 | ALICE |
| R13 | [1/4] | ⚪ | The structure section lists two files, `migrate_ids.py` and `test_migrate_ids.py`. The implementation adds two modules, `migrate_ids_text.py` and `migrate_ids_undo.py`, and three more test files. The undo module is wired in with a path-based loader and a `_m` global injection, which is fragile. All spec-named tests exist in `test_migrate_ids.py`, `test_migrate_ids_apply.py` and `test_migrate_ids_inbox.py`. The `uv run pytest docs/dev/project-management/spikes/bim-migrate-ids` gate gave 129 passed, which I ran. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:538 | general | BLAKE |
| R14 | [1/4] | ⚪ | Reference matching is case-sensitive, and so is the leftover scan. A link like `[[<id>_A]]` that Obsidian resolves case-insensitively would be neither rewritten nor caught by the scan. This is irrelevant for pure-digit ids and only matters for `_x` suffixed stems. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_text.py:59 | 2 | BLAKE |
| R15 | [1/4] | ⚪ | Outside-reference warnings go out through bare `print(..., file=sys.stderr)` inside `apply_migration`. That is acceptable in a spike, but the spec calls them "warnings" and does not say how they are surfaced. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:519 | 2 | BLAKE |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 Apply adds a plan-drift refusal (`changed since the plan`) and a pre-write reversibility check (`_check_reversible`) that the spec does not list. They are safe, and they add more ways for apply to refuse. The CLI owner should know about them. | File: docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:441 — single-voice

## Alice

She verified that the cycle 2 inbox gap is resolved. She also raised two mediums (R4, R5) and one low (R12). R3 is her resolution note.

R1: fail
R2: fail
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

Two mediums (R6, plus one dismissed by the ledger as single-voice) and three lows (R13, R14, R15). He confirmed every other spec point, including the inbox rewrite, the map record and the leftover scan over `notes/` and `inbox/`.

B1: pass
B2: pass
B3: pass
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
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Two highs (R1, R2) and five mediums (R7-R11), all in the FIX bucket. The VERIFY and KNOWN buckets are empty.

R1: fail
R2: fail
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

No issues found. Backend copilot, model gemini-3.8-flash.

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

Verdict: 15 findings
Tests: 7625 passed, 0 failed, 16 skipped (reused from last-verification.json at 8483b84)
