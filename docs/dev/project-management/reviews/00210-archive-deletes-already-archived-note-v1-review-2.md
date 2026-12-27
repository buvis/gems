---
prd: docs/dev/project-management/prds/wip/00210-archive-deletes-already-archived-note-v1.md
review: 2
date: 2026-12-20
head_sha: 5ece8a47deaebfab4124d35292e7807b95858ec8
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: disabled
  eve: disabled
dispatch_rows:
  bob: ea86d8d4
---

# Review: 00210-archive-deletes-already-archived-note-v1

Diff range: `4e733247486c0936abd95090c23095c3849059f6..5ece8a47deaebfab4124d35292e7807b95858ec8`

codex_rung_guard: not fired
Model-provider independence supersedes the legacy launcher guard. Eve did not run.
provider_review_guard: satisfied
autocodex_alice_anthropic_receipt: /Users/bob/git/src/worktrees/gems/bugfix-bim-note-safety/docs/dev/project-management/autopilot/reports/00210-c2-alice.txt.receipt.json
autocodex_blake_anthropic_receipt: /Users/bob/git/src/worktrees/gems/bugfix-bim-note-safety/docs/dev/project-management/autopilot/reports/00210-c2-blake.txt.receipt.json
autocodex_bob_anthropic_receipt: /Users/bob/git/src/worktrees/gems/bugfix-bim-note-safety/docs/dev/project-management/autopilot/reports/00210-c2-bob.txt.receipt.json

## Review Summary

Reviewed all 11 completed tasks. All three lenses ran independently through Kiro, actual Claude Opus 5.5 at xhigh effort, with immutable raw evidence and successful receipts. Carl disabled: no frontend change; Eve disabled under the authorized provider routing. Legacy Alice used; no Workflow engine available. Full release diff excludes only workflow records/raw logs. Stage pack succeeded. Schema and task counts valid. Fail-first evidence remains in task reports; no replay was run this cycle. No mechanical tautology findings. No prior verification queue exists.

The initial suite omitted the fixture Git config: 11229 passed, 16 skipped, 1 xfailed, 10 Git commit fixture setup errors. Corrected canonical verification with the documented fixture-only Git config passed: 11239 passed, 16 skipped, 1 xfailed, 211.18s; PASS11239 FAIL0 SKIP17 EXIT0, recorded=true, dirty=false. Both logs are retained in reports/00210-c2-inputs. No code change or test waiver occurred.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟠 | The self-import guard still compares only resolved path strings (`if resolved_source == resolved_output`). On macOS, `Path.resolve()` keeps the case the caller typed. A readable note passed as `notes/ID.md`, while the configured vault is `Notes`, therefore gives two different strings for one file. A bind mount on Linux does the same. With `--force --remove-original` (CLI or the web `import` action), `atomic_write_text` replaces `Notes/ID.md`, and then `path.unlink()` at src/tools/bim/commands/import_note/import_note.py:97 removes that same directory entry. The only copy is gone, and the result is success ("Imported … / Removed …"). Task 11 fixed this exact alias mechanism for unreadable inputs with `samestat`, but not for this guard. CHANGELOG.md:35 promises "imports preserve sources already at their destination". The settled deferral no longer holds: 00210-source-followups.md ("Outer-adjudicated release safety correction") records that task 10 brought readable self-import into release scope. Interactive import has the same string-only check at src/tools/bim/shared/import_helpers.py:109, where only the Overwrite and Remove prompts stand between the user and the loss. Fix: also treat `output_stat is not None and samestat(output_stat, path.stat())` as "already at its import destination", and apply the same check in `_resolve_import_destination`. Add a readable case-alias regression with `force=True, remove_original=True` that reuses `_alias` from tests/tools/bim/test_import_note_identity.py | src/tools/bim/commands/import_note/import_note.py:114 | 11 | ALICE, BLAKE, BOB |
| R2 | [2/3] | ⚪ | The TUI success toasts `self.notify(f"Deleted {Path(fp).name}")` and `self.notify(f"Formatted {Path(fp).name}")` still use Textual's default `markup=True`. A file name such as `[draft].md` is parsed as markup and garbled. CHANGELOG.md:38 claims TUI notifications no longer interpret markup. The same lines are at src/tools/bim/tui/query.py:231, :484 and :509. These lines predate this diff, but they sit beside the `notify_result` fix and leave the "bracketed file name" part of cycle-1 R7 open. Pass `markup=False` | src/tools/bim/tui/query.py:202 | 8 | ALICE, BOB |
| R3 | [1/3] | 🟡 | Interactive import has the same gap. The same-path check at src/tools/bim/shared/import_helpers.py:109 compares `resolve()` strings, so a case-variant path passes it. The flow then shows "already exists", asks "Overwrite file?", writes, and asks "remove the original?". The unlink at src/tools/bim/shared/import_helpers.py:99 then deletes the only copy. Two prompts stand in the way, but the user is shown the note's own content as the "existing" file, so confirming looks safe. | src/tools/bim/shared/import_helpers.py | general | BLAKE |
| R4 | [1/3] | ⚪ | The archive same-file guard at src/tools/bim/commands/archive_note/archive_note.py:49 compares strings in the same way the spec words it. A case-variant path to a note already in the archive therefore skips the guard and loads the note. Exclusive `os.link` publication then refuses with `destination already exists: …`. The note is safe, but the user gets a generic message instead of the exact "is already in the archive" text. `samestat` would give the exact message. | src/tools/bim/commands/archive_note/archive_note.py | general | BLAKE |
| R5 | [1/3] | ⚪ | The implementation plan names tests/lib/zettel/parity/test_rust_python_parity.py, but that file has no malformed-YAML case. Both parsers are covered only indirectly, through the tool-level `parser` fixture with `load_error` (`ValueError`, `^Failed to parse metadata:`). No direct Rust-to-Python test exists that asserts the same input raises the same exception type in both parsers. | tests/lib/zettel/parity/test_rust_python_parity.py | general | BLAKE |
| R6 | [1/3] | ⚪ | A stale comment says the Rust backend silently accepts malformed YAML and calls this a deferred gap. This release reverses that behavior, so the comment is now wrong. The file still tests malformed-YAML `find_all` isolation on the Python fallback only, and a mixed-backend test still uses invalid UTF-8 for that reason. | tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_reader.py:32 | general | BLAKE |
| R7 | [1/3] | ⚪ | `src/rust/src/scanner_tests.rs`, named in the implementation location, does not exist. No Rust test checks that `load_all`, `load_cached` or `refresh_cache` report malformed front matter as parse errors instead of skipping those notes silently. The parser-level tests are in parser/malformed_tests.rs only. | src/rust/src/scanner.rs:50 | general | BLAKE |
| R8 | [1/3] | ⚪ | The "Note safety" section of docs/source/tools/bim.rst covers parser rejection and batch warnings only. It does not document the archive protections: the same-file refusal, the hard-link requirement with failure that keeps the source, refusal of an occupied destination, and rollback. It has no source attribution for 00265/00266. The CHANGELOG entries also carry no source attribution. The plan asks to "document attribution and user-visible protections". | docs/source/tools/bim.rst:87 | general | BLAKE |
| R9 | [1/3] | ⚪ | Two Unreleased Fixed bullets describe one unreleased protection. CHANGELOG.md:33 says "forced imports preserve unreadable inputs reached through hard links or case aliases", and CHANGELOG.md:35 says "forced imports preserve unreadable batch inputs". The alias gap never shipped, so users of the last release see two entries for one change | CHANGELOG.md:33 | 11 | BOB |
| R10 | [1/3] | ⚪ | `assert any(alias.name in warning ...)` is met by the writer's protection warning alone, because `alias.name == blocked.name`. The test would still pass if the unreadable alias were no longer reported. The byte assertions do pin the preservation intent | tests/tools/bim/test_import_note_identity.py:101 | 11 | BOB |
| R11 | [1/3] | ⚪ | Cannot statically verify: the full pytest run at 11d8b2a3 (11239 passed, 16 skipped, 1 xfailed), cargo 110 passed, parity/import 205 passed, ruff, mypy (599 files) and pre-commit, as the supplied gate evidence states | N/A | 11 | BOB |

## Dispositions and evidence

R1 remains unresolved HIGH. All three reviewers independently found the readable case alias. Coordinator reproduced it with real repository/formatter and temporary files: samefile before=true, resolved_equal=false, success=true, imported_count=1, source_exists=false, destination_exists=false. Task 11 malformed-alias protection remains intact. The broad readable alias was allowed separate tracking by the operator, but the reviewed task-10 guard and changelog now promise self-import preservation. Do not silently use the stale cycle-1 deferral to dismiss this evidence. Canonical cap handling decides this boundary; no further repair or optional scope is authorized here.

R2 accepted LOW, unchanged success toasts; follow-up: use markup=False with real-notify regression. R3 accepted MEDIUM, interactive counterpart of R1; follow-up: identity guard and case-alias test. R4 discarded: the PRD explicitly requires resolved-path equality, while exclusive publication preserves case aliases. R5 rejected: tests/lib/zettel/parity/test_malformed_front_matter.py directly tests the public parsers; its location differs, not the coverage. R6 accepted LOW stale pre-existing comment; follow-up: correct comment and scanner regression under parser follow-up. R7 single-voice LOW, retained for scanner-focused regression follow-up, not a missing release behavior. R8 attribution already lives in source integration evidence/commits; archive user protections are documented in the command section, not the Note safety heading. Reject absence claim; no new docs task. R9 accepted LOW duplicate changelog wording; merge before eventual release. R10 accepted LOW warning specificity; byte-preservation assertions are effective; tighten warning assertion in a future test correction. R11 rejected as a release failure: actual runtime evidence supplied and full pytest rerun this cycle. Bob's VERIFY paragraph names multiple commands and results, so no compound verification command is queued; equivalent full gate already ran and prior cargo/parity/lint evidence remains valid for unchanged code.

No new implementation or sweep ran in this session. No upstream PRD was selected or closed. The source branch remains untouched. Stop selection after this PRD.

## Alice

Prior cycle-1 findings: R2, R3, R4, R5, R6 and R7 are resolved in the code. The task-10 import resolve guard and the task-11 unreadable-alias protection are in place.

[ALICE] 🟠 The self-import guard still compares only resolved path strings (`if resolved_source == resolved_output`). On macOS, `Path.resolve()` keeps the case the caller typed. A readable note passed as `notes/ID.md`, while the configured vault is `Notes`, therefore gives two different strings for one file. A bind mount on Linux does the same. With `--force --remove-original` (CLI or the web `import` action), `atomic_write_text` replaces `Notes/ID.md`, and then `path.unlink()` at src/tools/bim/commands/import_note/import_note.py:97 removes that same directory entry. The only copy is gone, and the result is success ("Imported … / Removed …"). Task 11 fixed this exact alias mechanism for unreadable inputs with `samestat`, but not for this guard. CHANGELOG.md:35 promises "imports preserve sources already at their destination". The settled deferral no longer holds: 00210-source-followups.md ("Outer-adjudicated release safety correction") records that task 10 brought readable self-import into release scope. Interactive import has the same string-only check at src/tools/bim/shared/import_helpers.py:109, where only the Overwrite and Remove prompts stand between the user and the loss. Fix: also treat `output_stat is not None and samestat(output_stat, path.stat())` as "already at its import destination", and apply the same check in `_resolve_import_destination`. Add a readable case-alias regression with `force=True, remove_original=True` that reuses `_alias` from tests/tools/bim/test_import_note_identity.py | File: src/tools/bim/commands/import_note/import_note.py:114 | Task: 11
[ALICE] ⚪ The TUI success toasts `self.notify(f"Deleted {Path(fp).name}")` and `self.notify(f"Formatted {Path(fp).name}")` still use Textual's default `markup=True`. A file name such as `[draft].md` is parsed as markup and garbled. CHANGELOG.md:38 claims TUI notifications no longer interpret markup. The same lines are at src/tools/bim/tui/query.py:231, :484 and :509. These lines predate this diff, but they sit beside the `notify_result` fix and leave the "bracketed file name" part of cycle-1 R7 open. Pass `markup=False` | File: src/tools/bim/tui/query.py:202 | Task: 8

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

[BLAKE] 🟠 Forced import with `--remove-original` deletes a readable note that is already at its import destination when the caller reaches it through a case-variant path on case-insensitive APFS. Example: the vault is configured as `notes` and the caller passes `Notes/<id>.md`. The same-file check at src/tools/bim/commands/import_note/import_note.py:114 compares `resolve()` strings, and `Path.resolve()` keeps the caller's case, so the check misses this alias. This is the same alias class as R20. The command then rewrites the destination at src/tools/bim/commands/import_note/import_note.py:93 and unlinks the same directory entry at src/tools/bim/commands/import_note/import_note.py:97. It reports "Imported … / Removed …" with success, and the note is gone. The unreadable-input check two lines above already uses `samestat`; this check should too. The CHANGELOG.md:35 claim "imports preserve sources already at their destination" does not hold on this platform. test_import_note_preservation.py covers only a symlink alias, and test_import_note_identity.py covers case aliases only for malformed inputs. | File: src/tools/bim/commands/import_note/import_note.py | Task: general
[BLAKE] 🟡 Interactive import has the same gap. The same-path check at src/tools/bim/shared/import_helpers.py:109 compares `resolve()` strings, so a case-variant path passes it. The flow then shows "already exists", asks "Overwrite file?", writes, and asks "remove the original?". The unlink at src/tools/bim/shared/import_helpers.py:99 then deletes the only copy. Two prompts stand in the way, but the user is shown the note's own content as the "existing" file, so confirming looks safe. | File: src/tools/bim/shared/import_helpers.py | Task: general
[BLAKE] ⚪ The archive same-file guard at src/tools/bim/commands/archive_note/archive_note.py:49 compares strings in the same way the spec words it. A case-variant path to a note already in the archive therefore skips the guard and loads the note. Exclusive `os.link` publication then refuses with `destination already exists: …`. The note is safe, but the user gets a generic message instead of the exact "is already in the archive" text. `samestat` would give the exact message. | File: src/tools/bim/commands/archive_note/archive_note.py | Task: general
[BLAKE] ⚪ The implementation plan names tests/lib/zettel/parity/test_rust_python_parity.py, but that file has no malformed-YAML case. Both parsers are covered only indirectly, through the tool-level `parser` fixture with `load_error` (`ValueError`, `^Failed to parse metadata:`). No direct Rust-to-Python test exists that asserts the same input raises the same exception type in both parsers. | File: tests/lib/zettel/parity/test_rust_python_parity.py | Task: general
[BLAKE] ⚪ A stale comment says the Rust backend silently accepts malformed YAML and calls this a deferred gap. This release reverses that behavior, so the comment is now wrong. The file still tests malformed-YAML `find_all` isolation on the Python fallback only, and a mixed-backend test still uses invalid UTF-8 for that reason. | File: tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_reader.py:32 | Task: general
[BLAKE] ⚪ `src/rust/src/scanner_tests.rs`, named in the implementation location, does not exist. No Rust test checks that `load_all`, `load_cached` or `refresh_cache` report malformed front matter as parse errors instead of skipping those notes silently. The parser-level tests are in parser/malformed_tests.rs only. | File: src/rust/src/scanner.rs:50 | Task: general
[BLAKE] ⚪ The "Note safety" section of docs/source/tools/bim.rst covers parser rejection and batch warnings only. It does not document the archive protections: the same-file refusal, the hard-link requirement with failure that keeps the source, refusal of an occupied destination, and rollback. It has no source attribution for 00265/00266. The CHANGELOG entries also carry no source attribution. The plan asks to "document attribution and user-visible protections". | File: docs/source/tools/bim.rst:87 | Task: general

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
B16: fail
B17: pass
B18: pass
B19: pass

## Bob

[BOB] Prior tail-sweep and rework rows are resolved in code: the changelog blank line, the hard-link Changed entry, the EPERM/ENOTSUP test, `_FileSnapshot`, removal of the empty-batch tests, `markup=False` in `notify_result`, the guarded resolve, the self-import refusal and the R20 alias identity check. The one regression is below.
[BOB] 🟠 The readable self-import guard that task 10 added still compares resolved path strings (`resolved_source == resolved_output`). macOS `realpath` keeps the case the caller typed. So on case-insensitive APFS, an input spelled `chosenvault/<id>.md` (or `<id>.MD`) does not match `ChosenVault/<id>.md`. `--force --remove-original` then runs `atomic_write_text` on that file and `path.unlink()` deletes the same directory entry. The only copy is lost, and the command reports "Imported … Removed …". This is the alias mechanism task 11 proved on this volume, but task 11 applied `samestat` only to unreadable inputs. The interactive path at src/tools/bim/shared/import_helpers.py:109 has the same gap: after the user accepts "Overwrite?" and "remove the original?", it deletes the note. CHANGELOG.md:35 claims "imports preserve sources already at their destination". The settled-deferral reason ("predates release scope") no longer holds, because 00210-source-followups.md records that the operator brought readable self-import into scope and task 10 shipped the fix | File: src/tools/bim/commands/import_note/import_note.py:114 | Task: 10
[BOB] ⚪ Two Unreleased Fixed bullets describe one unreleased protection. CHANGELOG.md:33 says "forced imports preserve unreadable inputs reached through hard links or case aliases", and CHANGELOG.md:35 says "forced imports preserve unreadable batch inputs". The alias gap never shipped, so users of the last release see two entries for one change | File: CHANGELOG.md:33 | Task: 11
[BOB] ⚪ `assert any(alias.name in warning ...)` is met by the writer's protection warning alone, because `alias.name == blocked.name`. The test would still pass if the unreadable alias were no longer reported. The byte assertions do pin the preservation intent | File: tests/tools/bim/test_import_note_identity.py:101 | Task: 11
[BOB] ⚪ The pre-existing success toasts `self.notify(f"Deleted {Path(fp).name}")` and `self.notify(f"Formatted {Path(fp).name}")` (query and kanban) still render markup, so a bracketed file name is garbled. This is outside the diff | File: src/tools/bim/tui/query.py:202 | Task: 8
[BOB] ⚪ Cannot statically verify: the full pytest run at 11d8b2a3 (11239 passed, 16 skipped, 1 xfailed), cargo 110 passed, parity/import 205 passed, ruff, mypy (599 files) and pre-commit, as the supplied gate evidence states | File: N/A | Task: 11

FIX:
- Readable self-import through a case alias deletes the only copy under `--force --remove-original` — src/tools/bim/commands/import_note/import_note.py:114 — inside the existing `try`, compute `same_file = output_stat is not None and samestat(output_stat, path.stat())`. Refuse when `resolved_source == resolved_output or same_file`. In src/tools/bim/shared/import_helpers.py:109, use `same_path = path_note.resolve() == path_output.resolve() or (path_output.exists() and path_note.samefile(path_output))`. Add `"case"` and `"hardlink"` variants to tests/tools/bim/test_import_note_preservation.py:144 and to the interactive test at :207, reusing the `_alias` skip pattern, and watch them fail first. A hard-linked readable alias is then refused instead of replaced; it is the same file, so this is safe.
- Duplicate forced-import changelog bullets — CHANGELOG.md:33 — merge the alias wording into the CHANGELOG.md:35 bullet ("forced imports preserve unreadable batch inputs, including ones reached through hard links or case aliases, ...") and delete line 33.
- Loose alias warning assert — tests/tools/bim/test_import_note_identity.py:101 — replace it with `assert any(w.startswith(f"{alias.name}: ") for w in result.warnings)` and assert the exact protection text `f"{blocked.name} was skipped as unreadable and is left unchanged; not overwritten by {writer.name}"`.
VERIFY:
- Release gates at the reviewed HEAD — run `env PYTHONPATH=docs/dev/project-management/autopilot/reports GIT_CONFIG_GLOBAL="$PWD/docs/dev/project-management/autopilot/reports/00210-test.gitconfig" GIT_CONFIG_NOSYSTEM=1 uv run python -m pytest -p release_gate_order_00210 -q` and expect `11239 passed, 16 skipped, 1 xfailed`. Then run `cargo test --manifest-path src/rust/Cargo.toml` and expect `110 passed`.
KNOWN:
- Markup-rendered "Deleted"/"Formatted" success toasts — these lines predate the diff and were not in the R7 tail scope. A POSIX basename cannot contain `/`, so no unmatched closing tag (MarkupError) is possible. The only effect is cosmetic garbling.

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

```
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

Verdict: 11 findings
Tests: 11239 passed, 0 failed, 17 skipped (reused from last-verification.json at 5ece8a4)
