---
head_sha: 4753cb0e39aa394e59fe942d419899a98b5503e5
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: disabled
  eve: disabled
---

# Integrated BIM safety review, cycle 1

Diff range: 4e733247486c0936abd95090c23095c3849059f6..4753cb0e39aa394e59fe942d419899a98b5503e5

codex_rung_guard: not fired
provider_review_guard: satisfied
autocodex_alice_anthropic_receipt: /Users/bob/git/src/worktrees/gems/bugfix-bim-note-safety/docs/dev/project-management/autopilot/reports/00210-c1-alice.txt.receipt.json
autocodex_blake_anthropic_receipt: /Users/bob/git/src/worktrees/gems/bugfix-bim-note-safety/docs/dev/project-management/autopilot/reports/00210-c1-blake.txt.receipt.json
autocodex_bob_anthropic_receipt: /Users/bob/git/src/worktrees/gems/bugfix-bim-note-safety/docs/dev/project-management/autopilot/reports/00210-c1-bob.txt.receipt.json

The model-provider guard supersedes the legacy rung guard. Eve did not run. All three lenses used Kiro, claude-opus-5.5, xhigh, with independent sessions recorded in receipts. Carl omitted: no UI feature change; the required three-lens host roster is complete.

Consolidation used the script, then coordinator semantic dedup merged the TUI and hard-link duplicates that differed by cited path or wording. Blake normalization inserted only a newline before his first issue; immutable raw output and receipt remain unchanged. Bob disclosed a no-op shell true call contrary to transport instructions; it read and changed nothing, no policy denial occurred, and all evidence uses read tools.

Fail-first replay skipped: temporary runner mise exit 1 produced no results. Original task fail-first evidence remains in build reports. No replay pass claimed.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟡 | The same write-then-delete loss that this PRD fixes for archive still exists in `bim import --force --remove-original`. A readable note already at its own `<id>.md` is written, then unlinked, and the command reports success. It is confirmed and recorded only in 00210-source-followups.md. Move it to a backlog PRD with an owner | src/tools/bim/commands/import_note/import_note.py:101 | 4 | ALICE, BLAKE, BOB |
| R2 | [3/3] | ⚪ | A blank line inside the Unreleased `### Fixed` list splits it before the "reject malformed note front matter" entry | CHANGELOG.md:37 | 5 | ALICE, BLAKE, BOB |
| R3 | [3/3] | 🟡 | No test covers the documented case where the filesystem does not support hard links. Add a regression where `os.link` raises a non-`FileExistsError` `OSError` (EPERM or ENOTSUP). It should assert that the source bytes are kept, no destination exists, no `.bim-archive-*` folder is left, and the warning holds the error. Today only the `FileExistsError` branch is tested | src/tools/bim/commands/archive_note/archive_note.py:124 | 3 | ALICE, BLAKE, BOB |
| R4 | [2/3] | 🟡 | CHANGELOG does not tell users that archive and undo now need hard-link support. On exFAT/FAT, some SMB mounts and cloud-provider folders, they now fail (the source is kept), where the old write-then-delete flow succeeded. Only bim.rst says this. Add an Upgrade notes or Changed entry | CHANGELOG.md:35 | 5 | ALICE, BOB |
| R5 | [2/3] | 🟡 | `_PublishedCopy` also holds the snapshot of the source (`original = _PublishedCopy(path.stat(), _digest(path))`), so the name is wrong for half its uses. Rename it to `_FileSnapshot` | src/tools/bim/commands/archive_note/archive_note.py:20 | 3 | ALICE, BOB |
| R6 | [2/3] | 🟡 | The new tests `test_empty_mutation_is_rejected_without_filesystem_side_effect` and `test_empty_batch_does_not_change_existing_destination` only check the existing pydantic `min_length` validation on params. They pass on the pre-change code and cannot catch a regression in this diff. Remove them or point them at changed behavior | tests/tools/bim/test_note_mutation_failures.py:83 | 3 | ALICE, BOB |
| R7 | [3/3] | 🟡 | The TUI archive, delete and format actions show warnings and errors through `notify_result`, which calls `notify` with markup on. The edit paths in the same file use `markup=False` and have "raises nothing with real notify" tests for bracket text. A malformed-YAML message from the Python backend (it echoes `[unclosed`) or a bracketed file name can break or garble these toasts. The existing archive, delete and format TUI tests mock `notify`, so they cannot catch this. | src/lib/buvis/pybase/result.py:63 | general | BLAKE, BOB, ALICE |
| R8 | [2/3] | ⚪ | The `bim edit` TUI-launch failure and the interactive-import failures use only `rich.markup.escape`, so emoji codes in loader text (`:x:`) still render as emoji. The batch paths use `literal=True`, and test_bim_cli_handlers_literal.py documents this exact gap. The same pattern is at src/tools/bim/shared/import_helpers.py:70 | src/tools/bim/note_write_cli.py:345 | 2 | ALICE, BOB |
| R9 | [1/3] | 🟡 | `_move_note` nests 5 levels (try > with > if > try > if), above the 4-level limit in AGENTS.md. Move the "recheck source, delete or roll back" block into a helper such as `_remove_source(zettel, source, original, saved, dest) -> tuple[bool, str | None]` | src/tools/bim/commands/archive_note/archive_note.py:97 | 3 | ALICE |
| R10 | [1/3] | 🟡 | `protected` is tested twice: once in the `if`, and again in the conditional expression that picks the warning text. Replace this with two early returns (protected first, then `is_file() and not force`). Behavior stays the same | src/tools/bim/commands/import_note/import_note.py:85 | 4 | ALICE |
| R11 | [1/3] | 🟡 | `test_archive_date_range_handling_lets_other_save_errors_escape` and its edit twin (tests/tools/bim/test_edit_note.py:137) now branch `if isinstance(exc, OSError): ...; return`. For that param the test asserts the opposite of its name. `test_io_failure_keeps_failed_note_and_continues_batch` already covers save OSError for edit, archive and undo. | tests/tools/bim/test_archive_note.py:375 | 3 | BOB |
| R12 | [1/3] | 🟡 | New test files re-declare scaffolding that already exists in tests/tools/bim/unreadable_note_helpers.py and the conftest `parser` fixture: `HAS_RUST`, `BAD_BYTES` and `_parser`/`PARSERS` here, and `_RUST_OFF`, `_BAD_BYTES` and a local `parser` fixture in tests/tools/bim/tui/test_unreadable_note_edit.py:19, :21, :35. Separately, tests/tools/bim/test_archive_note_resolution.py:11 imports private `_move`/`_paths` from a sibling test module. | tests/tools/bim/test_interactive_import_unreadable.py:24 | 2 | BOB |
| R13 | [1/3] | ⚪ | `_rollback_copy` puts an inner `except FileNotFoundError` inside an outer `except OSError`. It also turns the bare bool from `_remove_published_copy` (which means "copy changed") into a "Rollback failed" message. Flatten it: lstat first, return early when the inode differs, then call the remover in one try | src/tools/bim/commands/archive_note/archive_note.py:132 | 3 | ALICE |
| R14 | [1/3] | ⚪ | If staging cleanup fails after a successful move, the warning is the bare OSError text. The "Staging cleanup failed" prefix is only added when a warning already exists, so the user sees "Archived x" next to an unexplained errno line | src/tools/bim/commands/archive_note/archive_note.py:105 | 3 | ALICE |
| R15 | [1/3] | ⚪ | Three rollback branches have no test: the destination replaced between `lstat` and `rename` (the `not same_copy` relink), the "File retained at" error and the "Recovery folder cleanup failed" error | src/tools/bim/commands/archive_note/archive_note.py:165 | 3 | ALICE |
| R16 | [1/3] | ⚪ | Forced import added a new `path_output.resolve()` call with no guard. On Python 3.12 a destination symlink loop raises `RuntimeError`, which escapes as a traceback. The PRD treats this exact error as a warn-and-continue case for archive. The write and unlink at lines 97 and 101 are also unguarded (pre-existing, deferred in the followups report). | src/tools/bim/commands/import_note/import_note.py:84 | general | BLAKE |
| R17 | [1/3] | ⚪ | The final source check compares both inode identity and SHA-256 digest. Only atomic replacement (a new inode) is tested. An in-place source edit (same inode, new bytes) goes through the digest branch, and no test covers it. | tests/tools/bim/test_archive_note_safety.py:113 | general | BLAKE |
| R18 | [1/3] | ⚪ | The malformed-YAML parity pin is in `test_malformed_front_matter.py`, not in the `test_rust_python_parity.py` file the spec names. Its Rust half uses `importorskip`, so a missing extension silently passes. The build reports say 167 passed with no skips, but the gate does not enforce this. | tests/lib/zettel/parity/test_malformed_front_matter.py:53 | general | BLAKE |
| R19 | [1/3] | ⚪ | The spec lists `src/rust/src/scanner_tests.rs` as a location, but the file does not exist. No Rust scanner-level regression checks that `load_all`, `load_filtered` or `load_cached` put malformed notes in the error list. Only `parser::parse_file` is pinned. | src/rust/src/scanner.rs:57 | general | BLAKE |
| R20 | [1/3] | ⚪ | Forced-import protection matches resolved path strings. On case-insensitive APFS (macOS realpath keeps the given case), or with a hard-linked alias, an unreadable input passed under a different spelling is not recognized as the destination, and `atomic_write_text` replaces it. | src/tools/bim/commands/import_note/import_note.py:84 | 4 | BOB |
| R21 | [1/3] | ⚪ | Possible parity gap: Rust strips nested unknown YAML tags (`key: !custom v`), while Python SafeLoader rejects them with ValueError. The parity suite has no case for it. | src/rust/src/types.rs:128 | 1 | BOB |
| R22 | [1/3] | ⚪ | Cannot statically verify: the 16 skips and 1 xfail in the final gate predate this branch and hide no new failure. | N/A | general | BOB |
| R23 | [1/3] | ⚪ | Cannot statically verify: full pytest (11196 passed), cargo test (110 passed), ruff, mypy and pre-commit pass at 5233e0a4, as the supplied gate evidence states. | N/A | 5 | BOB |
| R24 | [1/3] | ⚪ | A KeyboardInterrupt or SystemExit between publication and source removal skips rollback. The archive keeps a duplicate marked processed, and a retry fails with "destination already exists". | src/tools/bim/commands/archive_note/archive_note.py:95 | 3 | BOB |
| R25 | [1/3] | ⚪ | Interactive `bim import` reports an unreadable or malformed note with ✘ but exits 0, and the new tests pin exit 0. | src/tools/bim/shared/import_helpers.py:70 | 2 | BOB |
| R26 | [1/3] | ⚪ | Both parsers share the unanchored `---\n(.*?)\n---` regex. A note without front matter that has two `---` rules is now rejected by Rust as well as Python (before, Rust silently dropped the text between the rules). No test pins this. | src/rust/src/parser/front_matter.rs:10 | 1 | BOB |
| R27 | [1/3] | ⚪ | `release_gate_order_00210.py` now only emits a summary line. The ordering hook was removed, so the name misleads. | docs/dev/project-management/autopilot/reports/release_gate_order_00210.py:1 | 5 | BOB |

## Dispositions

No critical or high finding remains. Six multi-voice rows enter the tail sweep: literal TUI toasts, hard-link failure test, hard-link compatibility note, snapshot naming, redundant empty-batch tests and changelog spacing. Readable import self/chain loss remains outside selected malformed-input scope, tracked with reproduction and action in 00210-source-followups.md. Emoji fidelity is deferred: current escape prevents markup crashes; changing the console API is separate scope. Other single-voice medium/low rows are discarded under the source rule and retained in the ledger. Supplied gate evidence is canonical, not invalidated by a read-only reviewer being unable to rerun it. Alias hard-link replacement uses atomic destination replacement and does not mutate the other link; case-variant behavior and custom YAML tags remain unverified single-voice concerns, preserved here.

## Alice

[ALICE] 🟡 The TUI archive, delete and format actions show load errors through `notify_result`. That helper calls Textual `notify` with the default `markup=True`, and Textual renders the message with `Content.from_markup`, which turns any parse error into `MarkupError`. A malformed note whose Python-parser message quotes the bad line (`title: [broken ... ']'`), or any note with a bracketed name, can therefore crash the TUI instead of showing the error. Only the edit-load paths pass `markup=False`. Fix: pass `markup=False` in `notify_result` (src/lib/buvis/pybase/result.py:63), and add a real-notify TUI archive test with a malformed note | File: src/tools/bim/tui/query.py:154 | Task: 2
[ALICE] 🟡 No test covers the documented case where the filesystem does not support hard links. Add a regression where `os.link` raises a non-`FileExistsError` `OSError` (EPERM or ENOTSUP). It should assert that the source bytes are kept, no destination exists, no `.bim-archive-*` folder is left, and the warning holds the error. Today only the `FileExistsError` branch is tested | File: src/tools/bim/commands/archive_note/archive_note.py:124 | Task: 3
[ALICE] 🟡 CHANGELOG does not tell users that archive and undo now need hard-link support. On exFAT/FAT, some SMB mounts and cloud-provider folders, they now fail (the source is kept), where the old write-then-delete flow succeeded. Only bim.rst says this. Add an Upgrade notes or Changed entry | File: CHANGELOG.md:35 | Task: 5
[ALICE] 🟡 `_move_note` nests 5 levels (try > with > if > try > if), above the 4-level limit in AGENTS.md. Move the "recheck source, delete or roll back" block into a helper such as `_remove_source(zettel, source, original, saved, dest) -> tuple[bool, str | None]` | File: src/tools/bim/commands/archive_note/archive_note.py:97 | Task: 3
[ALICE] 🟡 `_PublishedCopy` also holds the snapshot of the source (`original = _PublishedCopy(path.stat(), _digest(path))`), so the name is wrong for half its uses. Rename it to `_FileSnapshot` | File: src/tools/bim/commands/archive_note/archive_note.py:20 | Task: 3
[ALICE] 🟡 `protected` is tested twice: once in the `if`, and again in the conditional expression that picks the warning text. Replace this with two early returns (protected first, then `is_file() and not force`). Behavior stays the same | File: src/tools/bim/commands/import_note/import_note.py:85 | Task: 4
[ALICE] ⚪ `_rollback_copy` puts an inner `except FileNotFoundError` inside an outer `except OSError`. It also turns the bare bool from `_remove_published_copy` (which means "copy changed") into a "Rollback failed" message. Flatten it: lstat first, return early when the inode differs, then call the remover in one try | File: src/tools/bim/commands/archive_note/archive_note.py:132 | Task: 3
[ALICE] ⚪ If staging cleanup fails after a successful move, the warning is the bare OSError text. The "Staging cleanup failed" prefix is only added when a warning already exists, so the user sees "Archived x" next to an unexplained errno line | File: src/tools/bim/commands/archive_note/archive_note.py:105 | Task: 3
[ALICE] ⚪ Three rollback branches have no test: the destination replaced between `lstat` and `rename` (the `not same_copy` relink), the "File retained at" error and the "Recovery folder cleanup failed" error | File: src/tools/bim/commands/archive_note/archive_note.py:165 | Task: 3
[ALICE] ⚪ The new tests `test_empty_mutation_is_rejected_without_filesystem_side_effect` and `test_empty_batch_does_not_change_existing_destination` only check the existing pydantic `min_length` validation on params. They pass on the pre-change code and cannot catch a regression in this diff. Remove them or point them at changed behavior | File: tests/tools/bim/test_note_mutation_failures.py:83 | Task: 3
[ALICE] ⚪ A blank line inside the Unreleased `### Fixed` list splits it before the "reject malformed note front matter" entry | File: CHANGELOG.md:37 | Task: 5
[ALICE] ⚪ The `bim edit` TUI-launch failure and the interactive-import failures use only `rich.markup.escape`, so emoji codes in loader text (`:x:`) still render as emoji. The batch paths use `literal=True`, and test_bim_cli_handlers_literal.py documents this exact gap. The same pattern is at src/tools/bim/shared/import_helpers.py:70 | File: src/tools/bim/note_write_cli.py:345 | Task: 2
[ALICE] ⚪ The same write-then-delete loss that this PRD fixes for archive still exists in `bim import --force --remove-original`. A readable note already at its own `<id>.md` is written, then unlinked, and the command reports success. It is confirmed and recorded only in 00210-source-followups.md. Move it to a backlog PRD with an owner | File: src/tools/bim/commands/import_note/import_note.py:101 | Task: 4

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

Now the import note (forced import preservation).[BLAKE] 🟡 This is the same failure class as this PRD's headline bug, and it is still live in a file this release changed. `bim import --force --remove-original` on a readable note that is already at `<vault>/<id>.md` writes the note onto itself and then unlinks it. The result is success and the only copy is gone. Interactive import has the same unlink after "Overwrite?" and "remove the original?". It is recorded as deferred with a reproduction in `docs/dev/project-management/autopilot/reports/00210-source-followups.md`, but no PRD or issue owns it ("tracker item here until a dedicated issue or PRD takes ownership"). | File: src/tools/bim/commands/import_note/import_note.py:101 | Task: general
[BLAKE] 🟡 The TUI archive, delete and format actions show warnings and errors through `notify_result`, which calls `notify` with markup on. The edit paths in the same file use `markup=False` and have "raises nothing with real notify" tests for bracket text. A malformed-YAML message from the Python backend (it echoes `[unclosed`) or a bracketed file name can break or garble these toasts. The existing archive, delete and format TUI tests mock `notify`, so they cannot catch this. | File: src/lib/buvis/pybase/result.py:63 | Task: general
[BLAKE] ⚪ Forced import added a new `path_output.resolve()` call with no guard. On Python 3.12 a destination symlink loop raises `RuntimeError`, which escapes as a traceback. The PRD treats this exact error as a warn-and-continue case for archive. The write and unlink at lines 97 and 101 are also unguarded (pre-existing, deferred in the followups report). | File: src/tools/bim/commands/import_note/import_note.py:84 | Task: general
[BLAKE] ⚪ The spec requires that a filesystem without hard-link support keeps the source and reports failure. No test forces `os.link` to raise a non-EEXIST `OSError` (EPERM or ENOTSUP) during archive. Only the FileExistsError (occupied destination) branch has coverage. | File: src/tools/bim/commands/archive_note/archive_note.py:127 | Task: general
[BLAKE] ⚪ The final source check compares both inode identity and SHA-256 digest. Only atomic replacement (a new inode) is tested. An in-place source edit (same inode, new bytes) goes through the digest branch, and no test covers it. | File: tests/tools/bim/test_archive_note_safety.py:113 | Task: general
[BLAKE] ⚪ The malformed-YAML parity pin is in `test_malformed_front_matter.py`, not in the `test_rust_python_parity.py` file the spec names. Its Rust half uses `importorskip`, so a missing extension silently passes. The build reports say 167 passed with no skips, but the gate does not enforce this. | File: tests/lib/zettel/parity/test_malformed_front_matter.py:53 | Task: general
[BLAKE] ⚪ The spec lists `src/rust/src/scanner_tests.rs` as a location, but the file does not exist. No Rust scanner-level regression checks that `load_all`, `load_filtered` or `load_cached` put malformed notes in the error list. Only `parser::parse_file` is pinned. | File: src/rust/src/scanner.rs:57 | Task: general
[BLAKE] ⚪ A stray blank line splits the `[Unreleased]` / `### Fixed` list in CHANGELOG.md. The new entries have no source attribution (00265, 00266, 00260/00264). I cannot check commit-level attribution without git. | File: CHANGELOG.md:37 | Task: general

I mapped B15 to Phase 0 plus the integrated task sequence. The PRD has no Phase 2 or 3, so B16 and B17 pass because there is nothing to check.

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
B12: fail
B13: pass
B14: fail
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Note: I made one no-op shell call (`true`) by mistake. It read nothing and changed nothing. All evidence below comes from the read, grep and code tools.

[BOB] 🟡 The query and kanban TUI archive, delete and format actions report command warnings and errors through `notify_result`, which calls Textual `notify` with its default `markup=True` (textual/app.py:4627). Textual raises `MarkupError` on an unmatched closing tag (textual/markup.py:425). A malformed-note warning such as Python-loader snippet text holding `[/x]` can therefore crash the toast. The edit paths in the same file already pass `markup=False`. This leaves the task-2 detail "literal warning rendering to prevent malformed YAML from breaking Rich" only partly done. | File: src/lib/buvis/pybase/result.py:63 | Task: 2
[BOB] 🟡 No test covers the hard-link-unsupported publication path (`except OSError` after `os.link`). Docs/source/tools/bim.rst documents this contract ("publication fails with a warning and the source remains in place"). The task-3 Pat review flagged the missing test and it is still absent. | File: src/tools/bim/commands/archive_note/archive_note.py:127 | Task: 3
[BOB] 🟡 CHANGELOG has no user-visible entry for the new requirement that archive and undo need hard links. On exFAT, FAT or some SMB mounts they used to work and now fail. Only bim.rst says this. | File: CHANGELOG.md:24 | Task: 5
[BOB] 🟡 Two new tests only check the existing pydantic `PathParams` min-length validation, which this diff does not touch. They pass on the pre-change code and pin no 00210 behaviour: `test_empty_mutation_is_rejected_without_filesystem_side_effect` and `test_empty_batch_does_not_change_existing_destination` (tests/tools/bim/test_import_note_preservation.py:103). assumptions.md itself says "Existing empty-path validation remains unchanged". | File: tests/tools/bim/test_note_mutation_failures.py:83 | Task: general
[BOB] 🟡 `test_archive_date_range_handling_lets_other_save_errors_escape` and its edit twin (tests/tools/bim/test_edit_note.py:137) now branch `if isinstance(exc, OSError): ...; return`. For that param the test asserts the opposite of its name. `test_io_failure_keeps_failed_note_and_continues_batch` already covers save OSError for edit, archive and undo. | File: tests/tools/bim/test_archive_note.py:375 | Task: 3
[BOB] 🟡 Two names mislead. `_PublishedCopy` also holds the source snapshot (`original = _PublishedCopy(path.stat(), _digest(path))`, line 57). `_remove_published_copy` returns a bool that means "copy changed", and `_rollback_copy` turns it into a message. Pat recorded this in task 3 and it was not addressed. | File: src/tools/bim/commands/archive_note/archive_note.py:20 | Task: 3
[BOB] 🟡 New test files re-declare scaffolding that already exists in tests/tools/bim/unreadable_note_helpers.py and the conftest `parser` fixture: `HAS_RUST`, `BAD_BYTES` and `_parser`/`PARSERS` here, and `_RUST_OFF`, `_BAD_BYTES` and a local `parser` fixture in tests/tools/bim/tui/test_unreadable_note_edit.py:19, :21, :35. Separately, tests/tools/bim/test_archive_note_resolution.py:11 imports private `_move`/`_paths` from a sibling test module. | File: tests/tools/bim/test_interactive_import_unreadable.py:24 | Task: 2
[BOB] ⚪ A stray blank line inside `### Fixed` splits the new bullets from the rest of the list. | File: CHANGELOG.md:37 | Task: 5
[BOB] ⚪ Forced-import protection matches resolved path strings. On case-insensitive APFS (macOS realpath keeps the given case), or with a hard-linked alias, an unreadable input passed under a different spelling is not recognized as the destination, and `atomic_write_text` replaces it. | File: src/tools/bim/commands/import_note/import_note.py:84 | Task: 4
[BOB] ⚪ Possible parity gap: Rust strips nested unknown YAML tags (`key: !custom v`), while Python SafeLoader rejects them with ValueError. The parity suite has no case for it. | File: src/rust/src/types.rs:128 | Task: 1
[BOB] ⚪ Cannot statically verify: the 16 skips and 1 xfail in the final gate predate this branch and hide no new failure. | File: N/A | Task: general
[BOB] ⚪ Cannot statically verify: full pytest (11196 passed), cargo test (110 passed), ruff, mypy and pre-commit pass at 5233e0a4, as the supplied gate evidence states. | File: N/A | Task: 5
[BOB] ⚪ A KeyboardInterrupt or SystemExit between publication and source removal skips rollback. The archive keeps a duplicate marked processed, and a retry fails with "destination already exists". | File: src/tools/bim/commands/archive_note/archive_note.py:95 | Task: 3
[BOB] ⚪ Pre-existing data loss: `--force --remove-original` writes and then unlinks when source equals destination. In a forced batch this also happens when one readable input is another's destination: A overwrites B, then B imports onto itself and is unlinked, so A's content is lost too. 00210-source-followups.md tracks this. | File: src/tools/bim/commands/import_note/import_note.py:101 | Task: 4
[BOB] ⚪ Interactive `bim import` reports an unreadable or malformed note with ✘ but exits 0, and the new tests pin exit 0. | File: src/tools/bim/shared/import_helpers.py:70 | Task: 2
[BOB] ⚪ The edit-CLI and interactive-import failures use `rich.markup.escape`. Emoji codes in loader text (`:smile:`) still render as emoji there. The batch `report_result(literal=True)` path keeps them literal. | File: src/tools/bim/note_write_cli.py:345 | Task: 2
[BOB] ⚪ Both parsers share the unanchored `---\n(.*?)\n---` regex. A note without front matter that has two `---` rules is now rejected by Rust as well as Python (before, Rust silently dropped the text between the rules). No test pins this. | File: src/rust/src/parser/front_matter.rs:10 | Task: 1
[BOB] ⚪ `release_gate_order_00210.py` now only emits a summary line. The ordering hook was removed, so the name misleads. | File: docs/dev/project-management/autopilot/reports/release_gate_order_00210.py:1 | Task: 5

FIX:
- TUI toasts parse markup from command warnings — src/lib/buvis/pybase/result.py:63 — pass `markup=False` in all three `notify` calls (lines 63, 66, 68). Add a QueryTuiApp pilot test that archives a malformed note under the Python parser with front matter `title: [/x] [broken` and asserts no exception and literal toast text.
- Hard-link-unsupported path untested — src/tools/bim/commands/archive_note/archive_note.py:127 — add an archive-and-undo test with `patch("os.link", side_effect=OSError(errno.EPERM, "Operation not permitted"))`. Assert `success is False`, warning `note.md: [Errno 1] Operation not permitted`, unchanged source bytes, no destination and no leftover `.bim-archive-*` directory.
- CHANGELOG omits the hard-link requirement — CHANGELOG.md:24 — add a `### Changed` bullet: "**bim**: archive and undo need hard-link support in the destination folder; without it they fail and keep the note".
- Tautological empty-batch tests — tests/tools/bim/test_note_mutation_failures.py:83 — delete it and `test_empty_batch_does_not_change_existing_destination` at tests/tools/bim/test_import_note_preservation.py:103.
- OSError branch contradicts the test name — tests/tools/bim/test_archive_note.py:375 — remove the `save-os-error` param and the `isinstance(exc, OSError)` branch here and at tests/tools/bim/test_edit_note.py:137. `test_io_failure_keeps_failed_note_and_continues_batch` already covers that case.
- Misleading snapshot and rollback names — src/tools/bim/commands/archive_note/archive_note.py:20 — rename `_PublishedCopy` to `_FileSnapshot`. Rename `_remove_published_copy` to `_unpublish_unless_changed` (or similar) so its bool reads as "kept a changed copy".
- Duplicated test scaffolding — tests/tools/bim/test_interactive_import_unreadable.py:24 — import `HAS_RUST`/`BAD_BYTES` from `unreadable_note_helpers` and use the conftest `parser` fixture here and in tests/tools/bim/tui/test_unreadable_note_edit.py. Move `_move`/`_paths` into a shared helpers module.
- Stray blank line in Fixed list — CHANGELOG.md:37 — delete it.
- Forced-import protection keyed on path strings — src/tools/bim/commands/import_note/import_note.py:84 — store `(st_dev, st_ino)` of unreadable inputs at line 46. Compare with `os.path.samestat` against `path_output.stat()` only when `unreadable_paths` is non-empty and the output exists.

VERIFY:
- Rust/Python parity for nested unknown tags — add `pytest.param("key: !custom value", id="unknown-local-tag")` to `MALFORMED_FRONT_MATTER` in tests/lib/zettel/parity/test_malformed_front_matter.py. Run `uv run pytest tests/lib/zettel/parity/test_malformed_front_matter.py -k unknown-local-tag`. A failing rust param confirms the gap.
- Skips and xfail predate the branch — run `uv run pytest -q -rsx` at `4e733247` and at `5233e0a4`, then diff the SKIPPED/XFAIL node ids. Any id present only at `5233e0a4` is a masked failure.
- Release gates pass — run `env PYTHONPATH=docs/dev/project-management/autopilot/reports GIT_CONFIG_GLOBAL=docs/dev/project-management/autopilot/reports/00210-test.gitconfig GIT_CONFIG_NOSYSTEM=1 uv run python -m pytest -p release_gate_order_00210 -q --tb=line`, then `cargo test --manifest-path src/rust/Cargo.toml`. Expect `PASS 11196 FAIL 0 SKIP 17 EXIT 0` and 110 passed.

KNOWN:
- BaseException after publication leaves a duplicate — the PRD only requires that BaseException escapes. No note is lost (the source stays), and the task-3 progress report records the decision.
- Readable self-import and batch-chain data loss — pre-existing on origin/master and pre-task-4 code. 00210-source-followups.md ("Readable self-import") records it with an action. The same-path refusal fix closes the batch variant too.
- Interactive import exits 0 on failure — this is the pre-existing interactive contract (a missing file also exits 0). Exit-code semantics for the interactive flow are not part of 00210.
- Emoji codes rendered at the escape() sites — `escape()` already prevents MarkupError, which is the PRD need. Emoji fidelity needs a literal mode on `console.failure`, which is a library API change outside the guarded-read scope.
- Rust now rejects front-matter-less notes with two `---` rules — this follows the Python reference and replaces a silent body-text drop with a refusal that keeps the bytes. Anchoring the shared regex changes front-matter detection in both parsers and needs its own PRD.
- Gate plugin name — renaming it now would break the gate command recorded in 00210-release-gates.md that this review cycle runs. Rename at closeout.

R1: fail
R2: fail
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

```
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

Verdict: 27 findings
Tests: 11196 passed, 0 failed, 17 skipped (reused from last-verification.json at 5233e0a)

Native pytest: 11196 passed, 16 skipped, 1 xfailed. Cargo 110 passed; Rust/Python parity 167 passed; ruff, mypy (599 files), pre-commit all-files passed in recorded build gates.
