# Design: 00264 bim unreadable note, remaining read sites

## Architecture fit

Layers: `bim` tool, command layer (`src/tools/bim/commands/<cmd>/<cmd>.py`, returns `CommandResult`), CLI layer (`note_write_cli.py`, renders through `console`), TUI layer (`src/tools/bim/tui/`, reports through Textual `notify`). The library (`buvis.pybase.zettel`) is untouched: `MarkdownZettelRepository.find_by_location` keeps raising `OSError` (Rust parser) or `UnicodeDecodeError` (pure-Python fallback, a `ValueError` subclass that is also a `UnicodeError`).

The fix repeats the PRD 00260 guard shape already shipped in `edit_note.py:37`, `archive_note.py:43`, `delete_note.py:30`, `show_note.py:38`:

```python
try:
    zettel = self.repo.find_by_location(str(path))
except (OSError, UnicodeError) as exc:  # unreadable file, e.g. not UTF-8
    warnings.append(f"{path.name}: {exc}")
    continue
```

Command classes never call `console`, `sys.exit` or `print` (AGENTS.md "Error Handling"). The TUI is the one place a failure becomes a user-visible message without a `CommandResult`, so it uses `App.notify(..., severity="error")` (Textual API; `severity="error"` is asserted in `tests/tools/bim/tui/test_edit_note.py::test_save_failure_notifies_error_severity`, and `notify_result(result, self.notify)` at `tui/query.py:228` is the existing result-to-toast helper).

## Module placement

All edits to existing files; no new source file, one new test file.

- `src/tools/bim/commands/format_note/format_note.py`: guard the multi-path read (line 42) and the single-path `read_text` plus `reader.execute` (lines 60-61).
- `src/tools/bim/commands/import_note/import_note.py`: guard `reader.execute` (line 44).
- `src/tools/bim/commands/sync_note/sync_note.py`: guard `reader.execute` in `_sync_path` (line 83).
- `src/tools/bim/note_write_cli.py` (`_run_edit_tui`-area code at lines 424-433): guard `EditNoteApp(path=path)` construction (it loads the note in `__init__`).
- `src/tools/bim/tui/query.py`: guard `EditScreen(Path(fp))` construction in both `action_edit` methods (lines 243-248 and 513-518) and the `find_by_location` re-read in both `_on_edit_done` methods (lines 258, 527).
- `src/tools/bim/commands/sync_note/sync_note.py` also gains the private `_sync_note` method (Interfaces site 4).
- `src/tools/bim/shared/import_helpers.py`: guard `resolve_output_path` (site 9) and `interactive_import` (`bim import PATH` with no flags routes here, `note_write_cli.py:57-62`, not to `CommandImportNote`): the `read_text` at line 59 and `_load_note_for_import` (`reader.execute` at line 101).
- `src/tools/bim/tui/edit_note.py`: unchanged. `_load_zettel` keeps raising; callers guard. (Alternative weighed below.)
- `tests/tools/bim/test_unreadable_note_batch.py`: extended (still under 800 lines) with the three new commands and a parametrized parser switch.
- `tests/tools/bim/tui/test_edit_note.py` and a query-TUI test file: new TUI cases.
- `CHANGELOG.md`: one `### Fixed` bullet under `[Unreleased]`.
- `docs/source/tools/bim.rst`: sentence where the 00260 skip behaviour is documented, extended to format, import, sync (check with `rg "cannot be read|unreadable" docs/source/tools/bim.rst`; if 00260 documented nothing there, add nothing).

## Interfaces & contracts

No new public symbol. Exact behaviour per site:

1. `CommandFormatNote.execute`, multi-path branch (`len(self.params.paths) > 1`): wrap `zettel = reader.execute(str(path))` in `try/except (OSError, UnicodeError) as exc`; on error `warnings.append(f"{path.name}: {exc}")` then `continue`. Result stays `CommandResult(success=True, metadata={"formatted_count": n}, warnings=warnings)`. A multi-path batch where every note is unreadable keeps today's result (`success=True`, `formatted_count == 0`): this is the command's existing no-results path.
2. `CommandFormatNote.execute`, single-path branch: wrap `original_content = path.read_text(encoding="utf-8")` and `zettel = reader.execute(str(path))` in one `try/except (OSError, UnicodeError) as exc`; on error `return CommandResult(success=False, error=f"{path.name}: {exc}")`. The file is never written on this branch.
3. `CommandImportNote.execute`: wrap `note = reader.execute(str(path))` in `try/except (OSError, UnicodeError) as exc`; on error `warnings.append(f"{path.name}: {exc}")` then `continue`. The existing tail `if not messages and warnings: return CommandResult(success=False, error="\n".join(warnings), warnings=warnings)` is the no-results path. `remove_original` never runs for a skipped note (the `unlink` sits after the guard).
4. `CommandSyncNote._sync_path`: the current body already has six returns (Ruff `PLR0911` limit), so a seventh fails lint. Split it: `_sync_path` keeps the `is_file` check and does the read, then delegates; the remaining body moves unchanged into a new private method.

   ```python
   def _sync_path(self, path: Path, target: ZettelJiraAdapter) -> tuple[list[str], list[str], int]:
       """Return (messages, warnings, synced_count) for the given path."""
       if not path.is_file():
           return [], [f"{path} doesn't exist"], 0
       try:
           note = ReadZettelUseCase(self.repo).execute(str(path))
       except (OSError, UnicodeError) as exc:  # unreadable file, e.g. not UTF-8
           return [], [f"{path.name}: {exc}"], 0
       return self._sync_note(path, note, target)

   def _sync_note(self, path: Path, note: Zettel, target: ZettelJiraAdapter) -> tuple[list[str], list[str], int]:
       """Return (messages, warnings, synced_count) for one loaded note."""
       # body of today's _sync_path from `if isinstance(note, ProjectZettel):` on, unchanged
   ```

   `Zettel` is imported under `TYPE_CHECKING` from `buvis.pybase.zettel.domain.entities` (or typed `Any` if that import path does not exist; the build task checks with mypy). `execute` keeps returning `success=True` with the warnings (sync has no no-results failure path today and this PRD does not add one). Guarantee, stated precisely: no Jira issue is created or updated and no note is written for a skipped note, because the read precedes `target.create_from_project` and `update_description_from_project`. `ZettelJiraAdapter(...)` is still constructed once before the loop (`execute`, line 50) and may contact Jira as it does today; this PRD does not change that.
5. `note_write_cli.py`, TUI launch branch: replace `app = EditNoteApp(path=path)` by

   ```python
   try:
       app = EditNoteApp(path=path)
   except (OSError, UnicodeError) as exc:
       console.failure(escape(f"{path.name}: {exc}"))  # rich.markup.escape
       ctx.exit(1)
       return
   app.run()
   ```
6. `tui/query.py`, both `action_edit` methods: wrap `EditScreen(Path(fp))` construction:
   `except (OSError, UnicodeError) as exc: self.notify(f"{Path(fp).name}: {exc}", severity="error", markup=False); return`. `push_screen` is not reached.
7. `tui/query.py`, both `_on_edit_done` methods: wrap `meta = repo.find_by_location(fp).get_data().metadata` in the same exception tuple; on error `self.notify(f"{Path(fp).name}: {exc}", severity="error", markup=False)` and `return` (rows keep their previous values, no repopulate).

8. `interactive_import` (`shared/import_helpers.py`): wrap `original_content = path_note.read_text(encoding="utf-8")` and the `_load_note_for_import(path_note)` call in one `try/except (OSError, UnicodeError) as exc`; on error `console.failure(escape(f"{path_note.name}: {exc}"))` and `return` (nothing written, original untouched, no confirm prompt shown). This is the CLI/shared layer, where `console` is allowed. `interactive_import` has five returns today, so this adds the sixth and stays within `PLR0911`; add no further early return in that function.
9. `resolve_output_path` (`shared/import_helpers.py:22`), the overwrite preview of an existing destination: wrap `console.print(path_output.read_text(encoding="utf-8"), mode="raw")` in `try/except (OSError, UnicodeError) as exc`; on error `console.failure(escape(f"{path_output.name}: {exc}"))`, then `console.panic(escape(f"Can't import {path_note}"))` and `return path_output`, the same panic-and-return shape as the existing line 44. This keeps the guard out of `interactive_import` (no extra return there) and stops before any overwrite.

`sync` is the one exception to the PRD sentence "a batch whose only note is unreadable fails through the command's existing no-results path": `CommandSyncNote.execute` has no such path (always `success=True`), and this PRD adds none.

Markup rule (a `PermissionError` text can hold a path with `[brackets]`, which Rich and Textual read as markup and raise `MarkupError` on, defeating the guard): every dynamic string handed to `console.failure` or `console.panic` (sites 5, 8, 9) is wrapped in `rich.markup.escape(...)` (the #325 fix pattern), and every `self.notify(...)` in sites 6 and 7 passes `markup=False` (Textual `App.notify` has `markup: bool = True`, verified in the installed `textual/app.py`). Warnings put in `CommandResult.warnings` (sites 1-4) stay plain strings; the CLI renders them through `console.report_result`, unchanged from the 00260 commands.

Warning text is always `f"{path.name}: {exc}"`, identical to the 00260 commands. Exception tuple is always `(OSError, UnicodeError)`, in this order, so the PRD's grep `except \(OSError, UnicodeError\)` lists all seven command files (sites 1-4 use the tuple literally; `note_write_cli.py` and `tui/` also match, which the success criterion tolerates because it lists the seven required files, not an exclusive set).

Out of scope, unchanged: a `ValueError` from `find_by_location` (malformed front matter on the pure-Python parser) still escapes. `UnicodeDecodeError` is a `UnicodeError` and a `ValueError`; catching `UnicodeError` therefore also catches that one error subclass, which is intended.

## Data flow

CLI `bim format|import|sync PATHS` -> command `execute` loops over paths -> `ReadZettelUseCase.execute(str(path))` -> `MarkdownZettelRepository.find_by_location` -> Rust `parse_file` (raises `OSError` on non-UTF-8) or `ZettelFileParser.from_file` (raises `UnicodeDecodeError`). The guard turns the exception into a warning string in `CommandResult.warnings`, the loop continues, later notes are processed, and the skipped file is never opened for write. The CLI layer renders warnings through `console.report_result` as today.

TUI: `bim edit PATH` with no change flags -> `note_write_cli` builds `EditNoteApp` (loads in `__init__`) -> failure becomes `console.failure` + exit 1. Query TUI `e` key -> `EditScreen.__init__` loads -> failure becomes a toast; after a successful edit `_on_edit_done` re-reads the note -> failure becomes a toast and the table is not refreshed.

## Reuse inventory

- The 00260 guard in `edit_note.py:37`, `archive_note.py:43`, `delete_note.py:30`, `show_note.py:38`: copy the shape (path + `f"{path.name}: {exc}"` + tuple).
- `tests/tools/bim/test_unreadable_note_batch.py`: `_Batch` fixture, `_BAD_BYTES`, `_NOTE`, `_assert_skipped_b`; extend with `format`, `import`, `sync` builders.
- Pure-Python parser switch: `patch("buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository._HAS_RUST", False)` (precedent `tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_reader.py:71`).
- TUI test host: `tests/tools/bim/tui/test_edit_note.py` already drives `EditNoteApp`/`EditScreen` with Textual's `run_test` (class `TestEditScreenDateRange`, lines 461-520, tests a failure shown in the preview); reuse its pattern for the toast assertions.
- `console.failure` in `note_write_cli.py` (used at line 421 and 426) for the CLI TUI-launch failure.
- Reuse sweep greps tried: `rg "OSError, UnicodeError" src/tools/bim`, `rg "find_by_location|_load_zettel|read_text" src/tools/bim/tui`, `rg "EditNoteApp|EditScreen" src tests`, `rg "_HAS_RUST" src/lib tests`. No shared "safe read" helper exists; two verb/noun variants (`safe_read`, `try_read`, `read_or_skip`) are not present in `src/tools/bim`.

## Alternatives considered

A. (Chosen) Repeat the inline guard at each site, TUI guards in the callers. Seven near-identical 4-line blocks; same shape as 00260, greppable by the PRD's success criterion, no new abstraction.

B. Smallest-diff: guard only the three commands and leave the TUI as is. Rejected: the PRD's Must-have names the TUI sites, and the 00260 CHANGELOG line claims `bim edit` skips such a note.

C. Extract a helper `read_zettel_or_warn(repo, path, warnings)` shared by all 11 sites. Rejected: the sites differ in what they do after failure (continue, return a tuple, return `CommandResult`, notify), so the helper would return an `Optional` and every caller keeps its own branch; the helper saves two lines per site and breaks the PRD's grep criterion that expects the literal tuple in each file.

D. Move the guard into `edit_note._load_zettel` and make it return `None` / raise a typed error. Rejected: `EditNoteApp.__init__` and `EditScreen.__init__` need the data to build the form, so a `None` still forces every caller to branch; constructing a Textual `App` that cannot render is worse than failing before construction.

The chosen design is the smallest-diff version that satisfies every Must-have; its extra size over B is exactly the TUI guards plus tests the PRD requires.

## Risks & edge cases

- `bim format` single path on a note that cannot be read: today `path.read_text(encoding="utf-8")` raises `UnicodeDecodeError`, which is raised before the Rust parser is tried; the guard must cover both calls, or the `UnicodeError` arm stays untested for that path.
- `Path.is_file()` can be true while the read fails (permission denied); `OSError` covers it. Not separately tested.
- `bim sync`: `sync_note` returns `success=True` even when every note is skipped. A caller wanting a non-zero exit is not served; flagged, not changed (PRD: "existing no-results path").
- Out of scope, recorded here so they are not lost: `bim doc migrate-layout` (`commands/doc/migrate/migrate_layout.py:96-126,144-152`, catches `OSError` only, `UnicodeDecodeError` stops an `--apply` batch after earlier moves); `Path.is_file()` raising `PermissionError` when an ancestor is not searchable (outside every guard); `bim import --force` overwriting an input that was skipped as unreadable when a later note has the same id. Each goes to the batch deferred record for a follow-up PRD.
- `EditScreen._save` dismisses with the path after any save outcome (even no changes), so `_on_edit_done` can run after a failed save; a note that became unreadable while the modal was open may show a save toast and a refresh toast. Two toasts are acceptable; the callback test stays independent of save success.
- TUI: `_on_edit_done` is a callback after the screen closed; raising there crashed the whole Textual app, so the guard must `return` before touching `self._rows`.
- Next likely changes: PRD 00265 (malformed front matter loads and gets rewritten) will widen the same guard to `ValueError`; with seven repeated tuples that is seven edits, but the grep criterion makes them findable. PRD 00266 (write/remove failures) adds `try/except OSError` around `atomic_write_text` in the same loops; this design leaves those lines alone so the two do not conflict.
- The warning text includes the exception text, which for `OSError` contains the absolute path; same as 00260.

## Test strategy outline

All tests bind to a rule, named for it (e.g. `format_skips_unreadable_note_and_formats_the_rest`).

1. Extend `test_unreadable_note_batch.py` builders: `format` (`CommandFormatNote`, `FormatNoteParams(paths=...)`, `repo=MarkdownZettelRepository()`, `formatter=get_formatter()`), `import` (`CommandImportNote`, `ImportNoteParams`, `path_zettelkasten` under `tmp_path`), `sync` (`CommandSyncNote` with `ZettelJiraAdapter` patched in `bim.commands.sync_note.sync_note`, the good notes are plain notes so each yields an `is not a project` warning that proves the loop continued; also one `project` note case asserting no Jira call is made for `b.md`).
1b. Import fixture rule: the good notes `a.md` and `c.md` must carry distinct ids (the shared `_NOTE` template hard-codes one id, so the import and format builders write `a.md`/`c.md` from a template with an `{id}` slot). The import test asserts `imported_count == 2`, that both destination files exist with their own title, and that `b.md` is the only warning.
1c. Both-read coverage: for the two paths with a direct read before the parser read (single-path `format`, interactive import) and for every site, add a parametrized case where the note is good and `MarkdownZettelRepository.find_by_location` is patched to raise `OSError("denied")` or `UnicodeDecodeError(...)`. This reaches the second read, covers both tuple arms at every site independent of the parser, and fails if the guard drops either arm or the second call leaves the `try`.
1d. Destination guard (site 9): a readable source with an existing destination, once with `_BAD_BYTES` and once with `Path.read_text` patched to raise `OSError`; assert exit code 1 (`SystemExit`), `console.failure` names the destination file, no overwrite prompt is shown, and the destination bytes are unchanged. Test 1c covers repository reads only.
1e. Markup: one case per surface (interactive import `console.failure`, standalone edit `console.failure`, query-TUI toast) where the exception text contains `[bad]` (e.g. `OSError("[bad] denied")`) and real rendering does not raise `MarkupError`; the toast case asserts `markup=False` reached `notify`.
2. Multi-path cases for the three new commands: `b.md` skipped with warning starting `b.md: `, `b.md` bytes unchanged, `a.md` and `c.md` processed (format rewrote them; import wrote `<id>.md` files; sync warned for both).
3. Single-path / only-unreadable cases: `format` single path -> `success is False`, `error.startswith("b.md: ")`, bytes unchanged; `import` -> `success is False`, error contains `b.md: `; `sync` -> `success is True`, one warning `b.md: ...`.
4. Parser switch: the whole class is parametrized over `rust` and `python` (`_HAS_RUST` patched to `False` for `python`) and covers all seven commands (edit, archive, delete, show, format, import, sync). Mutation check to run once during build: remove `UnicodeError` from any one of the seven tuples and see the `python` variant fail.
5a. Interactive import: `CliRunner` on `bim import b.md` (no flags) with the bad-bytes note: output shows `b.md:` via `console.failure`, no traceback, file bytes unchanged.
5b. TUI hosts: `tests/tools/bim/tui/test_query.py` (`action_edit`, `_on_edit_done`) and `tests/tools/bim/tui/test_kanban.py` (kanban `action_edit`, `_on_edit_done`); the bad note is a real `_BAD_BYTES` file with `get_repo` unpatched, toasts are asserted by patching `notify` (as `test_edit_note.py` does). All four query/kanban guards get a test, so removing any one fails a test; the TUI tests also run under `_HAS_RUST=False`.
5c. TUI: `EditNoteApp(path)` for a bad-bytes note raises today; new test through the CLI (`CliRunner` on `bim edit b.md` with `EditNoteApp` not patched) asserts exit code 1 and `b.md:` in the output, no traceback. Query TUI: `action_edit` on a bad note posts an error notification and does not push `EditScreen`; `_on_edit_done` with a bad file posts an error and leaves rows unchanged.
6. Full gate: `uv run pytest`, `uv run ruff check src/ tests/`, `uv run mypy src/lib/ src/tools/` (env traps: `BUVIS_SKIP_FRONTEND=1`, scratch `CARGO_HOME`, `BUVIS_DEV_MODE=1`).

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 3, question 2
- non-blocker: `interactive_import` (`bim import PATH`, no flags) was an unguarded site; folded in as Interfaces site 8 (decision: in scope, same shape, PRD title says "other commands").
- non-blocker: false `severity=` citation; fixed in Architecture fit.
- non-blocker: query-TUI test hosts unnamed; fixed in Test strategy 5b.
- question: mutation check is manual; accepted, TUI tests also run under `_HAS_RUST=False` (5b).
- question: `sync` all-unreadable stays `success=True`; recorded under Interfaces as the one exception to the PRD sentence.

dispatch 2 (codex): cardinal-sin 0, blocker 3, non-blocker 5, question 1
- blocker (fixed): seventh return in `_sync_path` fails `PLR0911`; split into `_sync_path` + `_sync_note` (site 4).
- blocker (fixed): import test fixture shared one id for `a.md`/`c.md`; distinct ids and `imported_count == 2` (test 1b).
- blocker (fixed): interactive import destination preview read unguarded; site 9 in `resolve_output_path`, no extra return in `interactive_import` (`PLR0911`).
- non-blocker (fixed): raw-read tests never reached the second read; test 1c patches `find_by_location` for both arms.
- non-blocker (fixed): Jira guarantee restated as no create/update/write (site 4); adapter construction unchanged.
- non-blocker (recorded): modal callback runs after any save outcome (Risks).
- non-blocker (out of scope, Risks): `bim doc migrate-layout` same failure; `is_file()` `PermissionError`.
- question (out of scope, Risks): `--force` overwrite of a skipped input.

dispatch 3 (codex): cardinal-sin 0, blocker 1, non-blocker 1, question 0
- blocker (fixed after the last dispatch, mechanical): exception text with `[brackets]` raises `MarkupError` in Rich and Textual; `rich.markup.escape` for `console.failure`/`console.panic`, `markup=False` for toasts (Interfaces markup rule, test 1e). Textual `App.notify(markup=...)` verified in the installed package. The fix was not re-reviewed (3-dispatch ceiling).
- non-blocker (fixed): destination test lacked the `OSError` arm; test 1d covers both, 1c scoped to repository reads.
- verified by codex: sync split passes Ruff and mypy (`Any` fallback unneeded, `Zettel` is exported); import fixture assertions can fail; site 9 `panic` exits 1 before the overwrite prompt, `interactive_import` stays at six returns.
