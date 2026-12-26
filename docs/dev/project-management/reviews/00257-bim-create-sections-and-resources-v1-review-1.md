---
prd: docs/dev/project-management/prds/wip/00257-bim-create-sections-and-resources-v1.md
review: 1
date: 2026-12-13
head_sha: b89febd7d016c84c5486436876d90022fb7884c6
codex_thread_id: 01a26e82-401b-7df3-81e9-f3f1b785c426
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
  eve: disabled
dispatch_rows:
  bob: 90ee3e8d
  carl: b0dde28c
---

# Review: 00257-bim-create-sections-and-resources-v1

Diff range: `2dc1b613116c47695fa6b82673cda5b2c83631b8..b89febd7d016c84c5486436876d90022fb7884c6`

codex_rung_guard: not fired

Full review, cycle 1, of the whole work range of the PRD (4 tasks, all built by
Claude, so the codex doubt-roster guard did not fire and Eve was not activated).
Engram context pack: ok. Consensus engine: legacy. Doubt reviewer: codex (Bob),
on the inlined prompt. Carl ran on the copilot backend (`gemini-3.8-flash`),
read the context and the diff in slices because each was too large for one
read, and ran `ruff`, `mypy`, the new test files and `pytest -m "bim"` himself.
All four reviewers returned usable output with complete per-rule verdict lines;
no retry was needed. Consolidation was script-side.

Mechanical test checks: no tautological shape in the 88 checked test functions.
The fail-first replay ran 55 touched tests: 54 fail against the base code, and 1
passes there (`test_same_name_config_template_extends_bundled_one`). That one is
absorbed into row R9 below, with `mech-check` added to its finders.

Verification-check queue: none written. Bob's VERIFY bucket is empty.

Prior-cycle checks: none (cycle 1). Settled-decisions ledger: none existed at
the start of this cycle.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/4] | 🟡 | `--section` text for a `project` note loses its indentation. `fix_lists_bullets` runs `line.strip()` on every section line (src/lib/buvis/pybase/zettel/domain/entities/project/fixers/fix_lists_bullets.py:33), so a nested checklist in `--section Plan=plan.md` is saved flat. The same happens to `--body-file`. This was there before the PRD, but it hits the main use case of the new option (a project's `## Description` and `## Plan`). The tests cover indentation only on a `note` template (tests/tools/bim/test_create_note_sections.py:80). Decide fix or backlog PRD (the plan's step 6 holds this decision). A backlog PRD must be done on this branch before the PR. If it is not fixed, SKILL.md and bim.rst should say that project notes drop section indentation. | src/lib/buvis/pybase/zettel/domain/entities/project/fixers/fix_lists_bullets.py:33 | general | ALICE |
| R2 | [1/4] | 🟡 | A dry run can report `resources` when the template supplies a file link in its initial metadata. Omit the key on previews and test with a template that already has the link. | src/tools/bim/commands/create_note/create_note.py:111 | 3 | BOB |
| R3 | [1/4] | 🟡 | The resources parser can return `.` for a file URI with no path, discard the host from a network file URI, or raise on a malformed authority during result construction. Validate the URI before converting it to a path and test that invalid links leave the key absent. | src/tools/bim/commands/create_note/create_note.py:311 | 3 | BOB |
| R4 | [1/4] | 🟡 | The section file error handler misses `RuntimeError` from `Path.expanduser()` when a home directory cannot be resolved. Catch it at the file read so `--json` returns the required error object. Include the file name in decoding errors as well. | src/tools/bim/note_write_cli.py:202 | 3 | BOB |
| R5 | [1/4] | 🟡 | An article with an unknown section writes its archive before section validation. The rollback removes the archive file after the write. Validate section names before archiving and test that the archive writer is never called for an invalid section. | src/tools/bim/commands/create_note/create_note.py:124 | 3 | BOB |
| R6 | [1/4] | 🟡 | Repeated sections can put a contact link in the wrong section. The deduplicated mapping keeps a key’s first position when its value is replaced, so `Plan`, `Description`, `Plan` processes the final Plan before Description. Preserve the order of the surviving options and test this case with the same contact in both files. | src/tools/bim/note_write_cli.py:202 | 3 | BOB |
| R7 | [1/4] | 🟡 | The tests omit the explicit rule that a repeated template heading fills only its first occurrence. Add a template with two identical headings and assert that the second keeps its text. | tests/lib/zettel/application/test_create_zettel_sections.py:36 | 1 | BOB |
| R8 | [1/4] | 🟡 | The exception tuple lists both `ValueError` and its subclass `UnicodeError`. Remove the redundant subclass from the tuple. | src/tools/bim/note_write_cli.py:187 | 3 | BOB |
| R9 | [1/4] | ⚪ | `test_same_name_config_template_extends_bundled_one` passes against the pre-change code (the context's fail-first replay). The PRD asks for this on purpose: it pins the documented recipe and no `src/` change is needed. No action beyond noting it. | tests/lib/zettel/templates/test_discovery.py:64 | 2 | ALICE, mech-check |
| R10 | [1/4] | ⚪ | The context notes one open LOW on task 1's test file: `HEADING_OF` is a dict comprehension where `dict(zip(...))` does, and `_template_text_kept` repeats expected texts that some tests spell inline. Style only, no behavior change. | tests/lib/zettel/application/test_create_zettel_sections.py:21 | 1 | ALICE |
| R11 | [1/4] | ⚪ | A `--section` file that is not valid UTF-8 fails with the bare `UnicodeDecodeError` text, which does not name the file. A missing file (`OSError`) does name the path. The PRD only requires that it fail with exit 1 and a JSON `error` before anything is written, and it does. | src/tools/bim/note_write_cli.py:202 | general | BLAKE |
| R12 | [1/4] | ⚪ | The `--section` read happens before the `--list` and template checks in the parse step. A bad `--section` file therefore fails first, even when another input is also wrong. It still happens before any write. This is harmless and matches the spec's "before anything is written". | src/tools/bim/note_write_cli.py:158 | general | BLAKE |
| R13 | [1/4] | ⚪ | The JSON contract describes `linked_contacts` as links added to the body only. Update it to include links added to named sections. | docs/source/tools/bim.rst:306 | 4 | BOB |
| R14 | [1/4] | ⚪ | Project notes flatten indented lists supplied through `--section`. The supplied build evidence traces this to the existing project formatter, which also affects `--body-file`. The worktree plan tracks it in step 6. | docs/dev/project-management/plans/next-feature-bim-source-links.md:15 | general | BOB |

No 🔴 CRITICAL and no 🟠 HIGH row this cycle. Every row is single-voice. The
consolidator kept R1 and R14 apart, and R4 and R11 apart, because their File
cells or wording differ; the gate reads each pair as one defect.

Gate checks, run by the review session in a scratch vault with a scratch config
(nothing was written to the real vault):

- R1 and R14 reproduce. `bim create -t project --section Plan=FILE` with a
  nested checklist and a Python code block saves every Plan line at column 0.
  With the Python fixer patched in memory to strip trailing whitespace only, the
  same create keeps the indentation, so the fixer is the only Python step that
  drops it. The Rust load path (`parse_file`) drops it too
  (`src/rust/src/consistency/fixers.rs:78`). With that patch, the tests under
  `tests/lib/zettel` and `tests/tools/bim` that pass today still pass.
- R4 reproduces. `--section Plan=~nosuchuserxyz/plan.md --json` exits 1 with a
  Python traceback (`RuntimeError: Could not determine home directory.`) and no
  JSON. This breaks the PRD rule for an unreadable file and the repository rule
  that no raw exception reaches the user.
- R11 reproduces. A Latin-1 file fails with exit 1 and a JSON error whose text
  is the codec message only.
- R13 is true. `docs/source/tools/bim.rst`, `src/tools/bim/SKILL.md` and the
  `--no-link-contacts` help all say "the body" only.
- The Sphinx build of `docs/source` exits 0 with no warning on the new text.

Dispositions. R1, R4 and R13 are deferred to backlog PRD
`docs/dev/project-management/prds/backlog/00262-bim-project-indentation-and-section-file-errors-v1.md`,
which runs on this branch before the pull request. R14 and R11 are discarded as
the second voice of R1 and R4. The other nine rows are single-voice Medium or
Low and are discarded; the ledger gives the reason for each
(`docs/dev/project-management/reviews/00257-bim-create-sections-and-resources-v1-ledger.json`).
No row is swept, so the tail sweep is skipped.

Open notes of the build (`docs/dev/project-management/meta/assumptions.md`,
00257 sections 1 to 4): the indentation loss is R1 (PRD 00262); the per-task
reviewer's LOW on task 1's test file is R10 (style only, discarded); the two
template paths in the `extends` docs paragraph are both right, because
`get_config_dirs` returns the machine-local directory and the default directory
and the template loader scans `templates/` in each, so the docs stay as written.

## Alice

Consensus lens, implementation-aware. Three findings: the indentation loss on
project notes (R1, medium), the replay test that passes at base by PRD design
(R9, low) and the per-task reviewer's style note (R10, low).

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

Blind lens, PRD only; located the code himself and ran the five relevant test
files (114 passed), reading the cycle's `Tests:` line instead of a new suite
run. Two low findings (R11, R12).

[BLAKE] ⚪ A `--section` file that is not valid UTF-8 fails with the bare `UnicodeDecodeError` text, which does not name the file. A missing file (`OSError`) does name the path. The PRD only requires that it fail with exit 1 and a JSON `error` before anything is written, and it does. | File: src/tools/bim/note_write_cli.py:202 | Task: general

[BLAKE] ⚪ The `--section` read happens before the `--list` and template checks in the parse step. A bad `--section` file therefore fails first, even when another input is also wrong. It still happens before any write. This is harmless and matches the spec's "before anything is written". | File: src/tools/bim/note_write_cli.py:158 | Task: general

Everything else he checked matches the spec: section placement in
`_fill_sections` with the exact unknown-name error text; the create command
(`_Plan.sections`, `_link_contacts`, `_parse_resources_dir`, `resources` only
when a `file://` link is present, so a dry run gets none); `CreateNoteParams.sections`
and the serve `handle_create_note` forward; the repeatable `--section` option
with last-file-wins and the widened `except`; the SKILL.md, `bim.rst` and
CHANGELOG text; every test the PRD names. No extra option, no new dependency, no
TUI field, no destructive operation.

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

Doubt lens (D1-D5) plus de-slop, codex, static-only sandbox with the context and
the diff inlined. Nine findings (R2 to R8 medium, R13 and R14 low).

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

FIX:

- Dry runs can expose `resources` from template metadata. Gate the key on real creates and add a preview regression test. `src/tools/bim/commands/create_note/create_note.py:111`
- Invalid or remote file URIs can produce incorrect paths or interrupt result construction. Validate URI authority and path and test both cases. `src/tools/bim/commands/create_note/create_note.py:311`
- Home expansion can escape the CLI error handler. Handle the failure at the file read and include the path in read and decoding errors. `src/tools/bim/note_write_cli.py:202`
- Invalid article sections trigger an archive write. Validate before archiving and assert the writer receives no call. `src/tools/bim/commands/create_note/create_note.py:124`
- Repeated options can reorder the surviving section texts. Keep the order of the final occurrences and test contact placement. `src/tools/bim/note_write_cli.py:202`
- Repeated template headings lack coverage. Assert that only the first matching heading changes. `tests/lib/zettel/application/test_create_zettel_sections.py:36`
- The exception tuple contains a redundant subclass. Remove `UnicodeError` from the tuple. `src/tools/bim/note_write_cli.py:187`
- The JSON contract omits section contact links. Document that `linked_contacts` covers sections and body. `docs/source/tools/bim.rst:306`

VERIFY:

- (none)

KNOWN:

- Project indentation loss belongs to the existing formatter and affects both input routes. Worktree plan step 6 tracks its disposition. `docs/dev/project-management/plans/next-feature-bim-source-links.md:15`

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Bob's R-verdict fails are his static-sandbox reading of the rubric against his
own findings. Alice and Carl pass those rules on the same diff, and Blake passes
his whole blind rubric. The decision gate adjudicates the findings, not the
verdict letters: R2, R3, R5 and R8 are the PRD's own prescribed code or a
documented design; R4 and R13 are true and go to PRD 00262.

## Carl

Frontend and design specialist, gemini on the copilot backend
(`gemini-3.8-flash`). He read the context and the diff in slices and the pack
whole, read the changed code paths, and ran `ruff`, `mypy`, the new test files
and `pytest -m "bim"` himself. The change has no frontend part.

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

Verdict: 14 findings
Tests: 4814 passed, 0 failed, 0 skipped (reused from last-verification.json at 685149b)
