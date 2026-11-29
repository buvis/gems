---
prd: docs/dev/project-management/prds/wip/00162-bim-migrate-ids-to-utc-v1.md
review: 2
date: 2026-11-25
head_sha: f2705396f7913ae481694c874ef1478caabeec7a
codex_thread_id: 01a2114f-e26c-76e0-9307-703576a7ecea
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: eb1ad47a
  carl: ed7749ba
---

# Review: 00162-bim-migrate-ids-to-utc-v1

Diff range: `b963c11ed53549eb20d691255ab8099a5089293d..f2705396f7913ae481694c874ef1478caabeec7a`

codex_rung_guard: not fired

## Review Summary

Reviewed: 4 completed tasks (task 4 is the cycle 1 rework)
PRDs checked: 00162-bim-migrate-ids-to-utc-v1.md
Scope: incremental review (cycle 2), `review-stage --since b963c11e` (cycle 1 head). Pack: ok. Fail-first replay: skipped (the base worktree venv has no pytest: `No module named pytest`). Mechanical tautology check: no `[MECH]` lines.

Prior findings: Alice verified all eight cycle 1 highs (R1-R8) fixed in code, each with a regression test. Bob re-raised narrower variants of cycle 1 R2, R5 (path normalization), R7 (fence) and R8 (type) as new findings below.

### Agent Status
- Alice: ✅ Available (legacy consensus engine)
- Blake: ✅ Available
- Bob: ✅ Available (codex, inlined prompt, resumed thread 01a2114f)
- Carl: ✅ Available (backend copilot, model gemini-3.8-flash; output carries tool-trace noise, one issue line parsed)
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented

Consolidation note: the script merged six citations into row R1 after suffix stripping. One of them is a distinct Bob finding (`migrate_ids.py:552`, path uniqueness on raw JSON strings), so it was added back by hand as row R13 with Bob's own wording. Blake's leftover-scan finding (`migrate_ids.py:521`) and Bob's `migrate_ids.py:425` finding are the inbox gap and correctly belong in R1.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [4/4] | 🟠 | The owner decision of 2026-11-25 (PRD Apply section, option C') is not implemented. `grep inbox` over the spike directory returns nothing. `_prepare` reads only `<vault>/notes` (migrate_ids.py:431). `_outside_references` (migrate_ids.py:464) still only warns about `.md` files outside `notes/`, and `<vault>/inbox` files are never rewritten. Nothing records them in the map, so undo cannot restore them. The pre-write leftover scan (migrate_ids.py:446) and the post-write scan (migrate_ids.py:521) cover `notes/` only. Undo's `unmapped` link guard (migrate_ids.py:677) also reads `notes/` only. On the real vault, the 6 links to renamed notes in 5 inbox files would die while apply exits 0. Rework: read the `inbox/` `.md` files in `_prepare` and treat them as kept files (rewrite, drift hash, reversibility check, map record). Extend both leftover scans, `_load_map` path confinement and the undo `unmapped` scan to `inbox/`. Apply and undo tests are needed. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:431 | general | ALICE, BLAKE, BOB, CARL |
| R2 | [1/4] | 🟠 | A stopped undo can become impossible to resume in the byte-identical chain this rework targets. If undo restores B first and stops before restoring A, B’s restored bytes can match A’s after hash while A’s verified undo temp still exists. `_classify` chooses the live path first, so the retry tries to stage it into the occupied temp. Resolve source ownership using the verified undo temp and test a stop after B’s restore. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:606 | 4 | BOB |
| R3 | [1/4] | 🟠 | Undo excludes all old map paths from the new dependency scan. If the owner creates a note at A’s vacated old path and links it to B’s migrated stem, undo preserves the new note but can move B and break its link. Scan live files that no entry actually owns, including files at reused old paths. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:668 | 4 | BOB |
| R4 | [1/4] | 🟠 | The temp preflight uses `exists()`, which misses dangling symlinks. An existing dangling symlink at an apply temp path can be replaced by `os.rename` after the map is written. Treat symlinks as occupied in both the preflight and staging checks. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:498 | 4 | BOB |
| R5 | [1/4] | 🟠 | The fence fix checks whether the opener has a blockquote prefix, then permits any closing quote depth. Inside a one-level quoted fence, a `> >` line with a backtick marker is code content but can close the regex match. Links later in the same fence can then be rewritten. Match the opener’s quote depth and add a nested-marker regression. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_text.py:19 | 4 | BOB |
| R6 | [1/4] | 🟠 | A comment-only `type: # scanned` line followed by an indented `document` is valid YAML. Neither type regex recognizes it, so the script can rename the PDF-linked note. Treat a comment-only type line as indeterminate and add a regression. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids_text.py:27 | 4 | BOB |
| R7 | [1/4] | 🟡 | The rework adds no test for any inbox behavior (rewrite of inbox links, an inbox leftover failing apply, undo restoring inbox bytes, the undo link guard seeing inbox links). `test_migrate_ids_review.py` only builds fixtures under `notes/`. | docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:1 | general | ALICE |
| R8 | [1/4] | 🟡 | No test covers inbox rewrite, inbox in the map file, inbox restore on undo, or the inbox leftover scan. The named test list does not require one, but the revised Apply behavior is untested. | docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_apply.py | general | BLAKE |
| R9 | [1/4] | 🟡 | The `vault-root` case of the foreign-temp regression already passes against the previous revision because confinement rejects the path before the new temp-ownership check matters. Keep it as a confinement check and exclude it from the fail-first cases for temp ownership. | docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:303 | 4 | BOB |
| R10 | [1/4] | 🟡 | The new review test module copies fixture helpers for loading the script, building vaults, and taking snapshots from the apply test module. Share the identical helpers through one test support module and keep scenario-specific assertions in their test files. | docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:45 | 4 | BOB |
| R11 | [1/4] | ⚪ | `test_yaml_tagged_type_is_skipped` asserts the constant `_mod.REASON_TYPE_UNKNOWN == "type is a block scalar or empty"` (self-pinning, can never fail on logic). The reason text is now also misleading for anchor, tag and alias values, which the TYPE_BLOCK widening skips under it. Drop the constant assert, or reword the reason in both the code and the design. | docs/dev/project-management/spikes/bim-migrate-ids/test_migrate_ids_review.py:1308 | 4 | ALICE |
| R12 | [1/4] | ⚪ | Apart from the inbox gap, I found no other spec deviation. Map-dir-inside-vault abort, the XDG default, atomic writes, longest-first single-pass rewrite, the four CLI flags, and the dry-run counts all match the spec. I did not run any tests. The test gate reports 7578 passed and 0 failed for the cycle. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:498 | general | BLAKE |
| R13 | [1/4] | 🟠 | Undo still checks path uniqueness on raw JSON strings. `notes/a.md` and `notes/./a.md` pass that check but become the same `Path`, so two map records can act on one file. Reject duplicate normalized paths before classification. | docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:552 | 4 | BOB |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 The implementation adds behavior the spec does not list, as safeguards. These are skip reasons for symlinks, a shared stem, a non-UTF-8 frontmatter, and a block-scalar `type`. It also adds a reversibility pre-check that aborts the apply (`_check_reversible`), a drift check against the plan, and a refusal on an existing temp file. These are defensible for data safety. Even so, they make skip categories and abort conditions that the spec's skip-by-reason list does not define. | File: docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py:29 — single-voice

## Alice

One high (R1, the unimplemented inbox owner decision), one medium (R7) and one low (R11). She verified that all eight cycle 1 highs are fixed in code and that each has a regression test. The spike gate passed (82 passed). `migrate_ids.py` is 751 lines and no function is over 50 lines.

R1: fail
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

Two highs, both about the inbox gap (merged into R1). Two mediums (R8, plus a single-voice dismissal by the ledger). One low (R12, an all-clear on every other spec point).

B1: fail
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

Seven highs (part of R1, R2-R6 and R13) and two mediums (R9, R10). All are in the FIX bucket. The VERIFY and KNOWN buckets are empty.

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

One high, the inbox gap (merged into R1). Backend copilot, model gemini-3.8-flash.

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

Verdict: 13 findings
Tests: 7578 passed, 0 failed, 16 skipped (suite run this cycle)
