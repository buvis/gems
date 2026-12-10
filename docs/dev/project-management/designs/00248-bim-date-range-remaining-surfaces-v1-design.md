# Design: 00248 bim date-range error on every remaining surface

PRD: `docs/dev/project-management/prds/wip/00248-bim-date-range-remaining-surfaces-v1.md`

## Architecture fit

All changes land in the bim tool layer (`src/tools/bim/`). The library is unchanged:
`buvis.pybase.zettel.naive_timezone.to_naive_timezone` already raises
`ValueError("date <iso> is outside the calendar range of time zone <zone>")` (PRD 00247),
and every formatter path (`PrintZettelUseCase.execute`, `MarkdownZettelRepository.save`
via `MarkdownZettelFormatter.format`) and `QueryZettelsUseCase.execute` lets it escape.

The pattern to copy is `CommandEditNote.execute`
(`src/tools/bim/commands/edit_note/edit_note.py:35-40`): load outside the `try`,
wrap only the format/save call in `try/except ValueError as exc`, append
`f"{path.name}: {exc}"` to `warnings`, `continue`.

Command classes keep the `CommandResult` discipline (AGENTS.md invariant). The CLI,
the query TUI actions (`tui/query.py`) and the serve action handlers
(`commands/serve/_actions.py`) drive the same command classes, so fixing a command
fixes every interface that drives it. Serve maps `success=False` to HTTP 422 in
`_envelope_response` (`commands/serve/_routes.py:34`); no serve code changes.

Interface glue outside command classes (`shared/import_helpers.py`,
`shared/query_paths.py`, `shared/query_presentation.py`, `tui/edit_note.py`,
`tui/create_note.py`) reports through `console.failure` or the TUI preview `Static`.

## Module placement

Edits only, no new source files:

- `src/tools/bim/commands/show_note/show_note.py`
- `src/tools/bim/commands/format_note/format_note.py`
- `src/tools/bim/commands/archive_note/archive_note.py`
- `src/tools/bim/commands/import_note/import_note.py`
- `src/tools/bim/commands/sync_note/sync_note.py`
- `src/tools/bim/shared/import_helpers.py`
- `src/tools/bim/shared/query_paths.py`
- `src/tools/bim/shared/query_presentation.py`
- `src/tools/bim/tui/edit_note.py`
- `src/tools/bim/tui/create_note.py`
- `CHANGELOG.md`, `docs/source/tools/bim.rst`

Tests (edits to existing files unless marked new):

- `tests/tools/bim/test_show_note.py`, `test_format_note.py`, `test_archive_note.py`,
  `test_import_note.py`, `test_sync_note.py`, `test_import_helpers.py`,
  `test_serve_actions.py`
- `tests/tools/bim/test_query_glue_date_range.py` (new)
- `tests/tools/bim/tui/test_edit_note.py`, `tests/tools/bim/tui/test_create_note.py`
  (both exist; add `date_range` tests)

## Interfaces & contracts

No public signature changes. Exact behaviors:

Common rule (C0): catch `ValueError` only, never `Exception`/`BaseException`; the
`try` body is exactly the named format/save/query call (plus, where stated, the write
that consumes its result). Loading (`self.repo.find_by_location`,
`ReadZettelUseCase(...).execute`) stays outside the `try`. The warning text is
`f"{path.name}: {exc}"` (as `CommandEditNote`). `OSError`, `KeyboardInterrupt` and other
exceptions propagate unchanged.

C1 `CommandShowNote.execute` (`show_note.py`): in the loop,
```python
zettel = self.repo.find_by_location(str(path))
try:
    results.append(use_case.execute(zettel.get_data()))
except ValueError as exc:  # date the configured zone cannot show
    warnings.append(f"{path.name}: {exc}")
```
When `results` is empty: unchanged `CommandResult(success=False, error="\n".join(warnings), warnings=warnings)`.

C2 `CommandFormatNote.execute` (`format_note.py`):
- Multi-path branch: wrap `formatted_content = printer.execute(zettel.get_data())` only;
  on `ValueError` append `f"{path.name}: {exc}"` and `continue` (no write, no count).
  `atomic_write_text(path, formatted_content)` stays after the `try` so a write
  `OSError` still propagates. Return shape unchanged: `success=True`,
  `metadata={"formatted_count": n}`, `warnings`.
- Single-path branch: wrap `formatted_content = printer.execute(zettel.get_data())`;
  on `ValueError` return `CommandResult(success=False, error=str(exc))` before any
  write (with or without `path_output`). Error text is the bare 00247 message (no
  `path.name:` prefix), as the PRD states.

C3 `CommandArchiveNote.execute` (`archive_note.py`):
```python
data.file_path = str(dest)
try:
    update_use_case.execute(zettel, changes)
except ValueError as exc:  # date the configured zone cannot show
    warnings.append(f"{path.name}: {exc}")
    continue
finally:
    data.file_path = source
delete_use_case.execute(zettel)
```
`delete_use_case.execute` is never reached for a failing path. The save formats before
`atomic_write_text`, so no file appears at `dest`. `destination.mkdir` may still have
created the archive directory; that is allowed (the PRD forbids a file, not the
directory). Nothing-done shape unchanged: `success=False, error="\n".join(warnings), warnings=warnings`.

C4 `CommandImportNote.execute` (`import_note.py`): wrap only
`formatted = PrintZettelUseCase(self.formatter).execute(note.get_data())`; on
`ValueError` append `f"{path.name}: {exc}"` and `continue` (before
`atomic_write_text` and before `path.unlink()`). Nothing-done shape unchanged.

C5 `CommandSyncNote._sync_path` (`sync_note.py`): after the
`if current_us == ignore_flag:` return and before the `if current_us:` branch:
```python
try:
    PrintZettelUseCase(self.formatter).execute(project.get_data())  # pre-flight; result discarded
except ValueError as exc:  # a date the configured zone cannot show: stop before Jira
    return [], [f"{path.name}: {exc}"], 0
```
`execute()` keeps returning `success=True` with the collected warnings (unchanged shape).

C6 `interactive_import` (`shared/import_helpers.py`):
```python
try:
    formatted_content = PrintZettelUseCase(get_formatter()).execute(note.get_data())
except ValueError as exc:
    console.failure(str(exc))
    return
```
placed where line 67 is today, so `_confirm_import` (the confirm prompt) never runs.
`_suggest_tags` changes its return type to `str | None`: it wraps its final
`PrintZettelUseCase(get_formatter()).execute(note.get_data())` and on `ValueError` calls
`console.failure(str(exc))` and returns `None`. `interactive_import` does
`formatted = _suggest_tags(...)`; `if formatted is None: return`;
`formatted_content = formatted`, before `atomic_write_text`.

C7 `resolve_query_paths` (`shared/query_paths.py`):
```python
try:
    rows = QueryZettelsUseCase(repo, get_evaluator()).execute(spec)
except ValueError as exc:
    console.failure(str(exc))
    return None
```

C8 `_finish_refresh` (`shared/query_presentation.py`): inside the existing
`with console.status(...)` block,
the `else:` branch of `if not summary:` becomes
```python
try:
    new_rows = use_case.execute(spec)
except ValueError as exc:
    failure = str(exc)
else:
    if original_rows is None:
        stale = bool(new_rows)
    else:
        stale = not _results_match(original_rows, new_rows)
```
so `new_rows` and the `stale` computation are read only when the query succeeded.
Initialise `failure: str | None = None` and `stale = False` before the `with`. After the
`with` block exits, `if failure is not None: console.failure(failure); return` before the
stale/up-to-date branch, so neither `console.success` nor `console.warning` runs and
`stale` is never read on the failure path. (Calling `console.failure` after leaving the
status block keeps it off the spinner line.)

C9 `EditNoteApp._update_preview` and `EditScreen._update_preview` (`tui/edit_note.py`):
```python
try:
    preview.update(PrintZettelUseCase(get_formatter()).execute(data))
except ValueError as exc:
    preview.update(str(exc))
```
The `#save-btn` is never disabled by this path.

C10 `CreateNoteApp._update_preview` (`tui/create_note.py`): move
`zettel = Zettel(data)`, `zettel = ZettelFactory.create(zettel)` and
`content = PrintZettelUseCase(get_formatter()).execute(zettel.get_data())` into the
existing `try` that holds `data = self._current_template.build_data(answers)`, so its
`except ValueError as exc: preview.update(str(exc)); create_btn.disabled = True; return`
branch covers formatting too. The success tail stays `preview.update(content)`,
`create_btn.disabled = False`.

Docs: `docs/source/tools/bim.rst` "Dates and ids" paragraph gains a sentence naming
`bim show`, `bim format`, `bim archive`, `bim import`, `bim sync` and the TUI as
reporting the error and leaving the note unchanged. `CHANGELOG.md` `[Unreleased]`
`### Fixed` gains one `**bim**:` line for these surfaces, in the same commit as the
first `fix` commit.

## Data flow

Command path: CLI/TUI/serve -> command class -> load note (unguarded) ->
format/save (guarded) -> `ValueError` -> per-path warning (or single-path failed result)
-> `CommandResult` -> `console.report_result` (CLI), `notify_result` (TUI),
`_envelope_response` -> 422 when `success=False` (serve).

Serve single-path actions: `handle_format` (one path with `path_output`) returns the
C2 single-path failure -> 422. `handle_archive` and `handle_import` pass one path; with
no message the C3/C4 nothing-done shape is `success=False` -> 422.

Sync: load -> project check -> ignore-flag check -> C5 pre-flight -> only then Jira
adapter (`create_from_project` / `update_description_from_project`).

Glue: `ValueError` -> `console.failure(str(exc))` -> early return (C6-C8); TUI ->
preview text (C9-C10).

## Reuse inventory

- `CommandEditNote.execute` (`src/tools/bim/commands/edit_note/edit_note.py:35-40`): the per-path `except ValueError` pattern and warning text; copy it.
- `tests/tools/bim/date_range_cases.py`: `DATE_RANGE` parametrize (zone, other_zone, value, near, message) and `date_zettel(title, when)`; reuse for mocked-repo tests.
- `tests/tools/bim/test_edit_note.py:20-21` `_with_date(zettel, date)` + `minimal_zettel` fixture: on-disk notes with an extreme date for real-repo tests (archive, import, format bytes-unchanged checks).
- `buvis.pybase.zettel.naive_timezone.set_naive_timezone(zone)`: select the configured zone in tests.
- `_envelope_response` (`commands/serve/_routes.py:34`): already maps a failed result to 422.
- `CreateNoteApp._update_preview`'s existing `except ValueError` branch (`tui/create_note.py:166-171`).
- Greps tried for a shared "guard format" helper: `rg "except ValueError" src/tools/bim`, `rg "def .*safe.*format|def .*try_format|render_or"` - nothing found; no helper exists, and each site differs in its reporting channel.

## Alternatives considered

1. **Per-site `try/except ValueError` (chosen, smallest diff).** Ten small guards that
   follow the `CommandEditNote` precedent. Each site keeps its own reporting channel.
2. **Shared helper `format_or_warn(printer, data, path, warnings) -> str | None`.** Saves a
   few lines in four commands, but the sites report differently (warning, failed result,
   early return, console, preview); a helper with one implementation per channel is an
   unrequested abstraction. Rejected.
3. **Catch at the interface edges (CLI wrapper, serve route, TUI app).** One catch per
   interface, but it loses per-path partial success (a two-path archive would abort after
   the first note), and serve would need a new exception mapping. Rejected: PRD requires
   per-path warnings and the rest of the command keeps working.

## Risks & edge cases

- A broad catch hides real bugs: C0 restricts to `ValueError` and to the one call; tests
  pin that `OSError`/`KeyboardInterrupt` propagate.
- Other `ValueError` sources inside the guarded call are reported the same way (e.g.
  `MarkdownZettelRepository.save`'s "Cannot save zettel without file_path"). That is an
  acceptable widening: the message still names the path and nothing is written.
- Archive half-move: C3 ensures delete never runs; `finally` restores `data.file_path`.
- Sync orphan issue: C5 runs before any adapter call. `_create_issue` later mutates the
  project (`us`, log entry) and formats again; the pre-flight covers the dates already
  present, and the added log line is plain text, so the second format cannot newly fail
  on a date.
- `_suggest_tags` return type widens to `str | None`; its only caller is `interactive_import`.
- Rich markup: the 00247 message has no `[`, so `console.failure(str(exc))` renders as is.
- Likely next changes: (a) the Rust scanner/cache side reporting the same range;
  (b) a batch `bim format -Q` progress report; (c) a serve `sync_note` 422 mapping (sync
  stays `success=True` with warnings today). None is boxed in by per-site guards.

## Test strategy outline

All new tests carry `date_range` in their name so `pytest tests/tools/bim -k date_range`
selects them; each is written first and seen failing against the unguarded code.

- Commands, real `MarkdownZettelRepository` on `tmp_path` notes via `_with_date`, zone via
  `set_naive_timezone`: show (warning text, two-path partial success), format (single-path
  failed result, file bytes unchanged, no `path_output` file; multi-path warning and the
  in-range note formatted), archive (warning, source bytes kept, no file in archive dir,
  in-range note archived), import (warning, no output file, original kept with
  `remove_original=True`), propagation of a patched `OSError` from save/format.
- Sync: mocked `ZettelJiraAdapter`; out-of-range project -> warning, adapter mock has no
  `create_from_project` / `update_description_from_project` call (both `us` set and unset).
- Serve: `TestClient` posts `/actions/format`, `/actions/archive`, `/actions/import` for an
  out-of-range note inside the vault -> 422, body carries the message, bytes unchanged.
- Glue: `interactive_import` with patched `console` -> `failure` called with the message,
  `confirm` not called, no output file, original kept; `_suggest_tags` returns `None` and
  calls `failure`. `resolve_query_paths` with a repo whose zettel is out of range ->
  `None`, `failure(message)`. `_finish_refresh` with a fake `proc` returning a summary and
  a `use_case` whose `execute` raises -> `failure(message)`, no `success`/`warning`.
- TUI: Textual `run_test` pilot; edit preview shows the message and `#save-btn` enabled;
  create preview shows the message and `#create-btn` disabled.
- Near-miss instants from `DATE_RANGE` pass through each surface unchanged.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 6, question 2
- fixed blocker: C8 left `new_rows` unbound on the error path; `stale` now computed in the `try`'s `else:`.
- non-blocker: serve 422 test fixture traps: `client` fixture's `archive_directory="archive"` resolves against cwd (use a `tmp_path` archive dir or `monkeypatch.chdir`); import note must not already sit at `<vault>/{id}.md` (rename or `force: true`).
- non-blocker: test outline names one edit preview; add an `EditScreen` `run_test` case too.
- non-blocker: Risks promises a `KeyboardInterrupt` propagation test; outline plans only `OSError`. Add one `KeyboardInterrupt` case.
- non-blocker: C10's `try` is wider than C0 (`Zettel(data)`, `ZettelFactory.create`); accepted as the PRD-prescribed reuse of the existing `except` branch.
- non-blocker: C7/C8 also report query spec `ValueError`s via `console.failure` (same as `commands/query/query.py:42`); accepted.
- non-blocker: `ZettelJiraAdapter(...)` construction contacts Jira before the pre-flight (read-only handshake); "no Jira call" means no issue create/update. Tests mock the adapter.
- question: `-Q`/`-q` range error exits 0 after `console.failure` (PRD prescribes `failure`; the invalid-query branch uses `panic`).
- question: create-preview test mechanism: patch `PrintZettelUseCase.execute`/`get_formatter` to raise the 00247 `ValueError`, or a template answer carrying the extreme date.

dispatch 2: codex unavailable, Claude fallback (codex sandbox could not read the repo; output held no findings)
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 6, question 2
- non-blocker: serve tests must post `/api/actions/{format,archive,import}` with the `X-Buvis-Token` header (router prefix `/api`, `serve/_app.py:51`), not `/actions/...`.
- non-blocker: `_with_date` is private to `test_edit_note.py`; move it to `tests/tools/bim/date_range_cases.py` under a public name before reusing it.
- non-blocker: PRD docs check `rg -n "bim show" docs/source/tools/bim.rst` already passes (`bim.rst:422,429`); check the "Dates and ids" paragraph itself, and name the web UI actions (422) in the sentence.
- non-blocker: the format `OSError` propagation test must use the multi-path branch (single-path `-o` already catches `OSError`, `format_note.py:58-65`); archive/import tests patch `atomic_write_text` or repo `save`.
- non-blocker: `console.failure`/`console.warning` interpret Rich markup; file names in `f"{path.name}: {exc}"` and forwarded query `ValueError`s could carry `[`. Existing "doesn't exist" warnings share this exposure (PRD 00216 territory).
- non-blocker: CHANGELOG `[Unreleased]` already has the 00247 `**bim**:` line (`CHANGELOG.md:31`); extending it instead of adding a near-duplicate also meets the PRD check.
- question: the `_suggest_tags` guard is defensive (the first format in `interactive_import` already catches the range error); its test patches `PrintZettelUseCase.execute` to raise on the second call.
- question: the edit TUI has no date field (`tui/edit_note.py:_build_form_fields`), so "user may be editing the date" does not hold; Save stays enabled anyway (harmless, `CommandEditNote` reports the failure).
- out of scope (record as deferred): `resolve_query_paths` does not catch `FileNotFoundError` from `resolve_query_file` (`query_paths.py:50`), so `bim show -Q missing-query` still prints a traceback.
