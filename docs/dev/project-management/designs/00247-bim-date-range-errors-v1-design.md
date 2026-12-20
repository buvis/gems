# Design: 00247 BIM reports dates outside the configured zone's calendar range

## Architecture fit

The fix lands in three existing layers. No new module, class or exception type.

- **Library (`src/lib/buvis/pybase/zettel/naive_timezone.py`).** `to_naive_timezone` is the single place every BIM read and save path turns a stored instant into configured-zone wall time. Callers: `_show_in_zone` (query use case, `query_zettels_use_case.py:316`), `_datetime_text` (formatter, `markdown_zettel_formatter/helpers.py:62`), `_serialize_value` (serve, `_routes.py:80`), `create_note.py` and the two templates. Raising the contextual error here covers all of them at once. The library stays interface-agnostic (AGENTS.md invariant): it raises `ValueError`, it does not print or exit.
- **Command layer (`src/tools/bim/commands/query/query.py`).** `CommandQuery.execute` already turns one expected failure (`RuntimeError` from the Rust scanner) into a failed `CommandResult`. The CLI handler (`note_read_cli.py:202-204`) already renders a failed result with `console.panic`. Adding `ValueError` to that mapping is the whole CLI change.
- **HTTP adapter (`src/tools/bim/commands/serve/_routes.py`).** Read routes signal client errors with `HTTPException(status_code=..., detail=...)` (`_routes.py:43-47`). The query routes reach the conversion through `_run_query`; the note route through `_serialize_dict`. Both get a `ValueError` -> `HTTPException(422)` mapping.
- **Save path.** `MarkdownZettelRepository.save` formats the whole note before `atomic_write_text` runs (`markdown_zettel_repository/markdown_zettel_repository.py:65-66`). A conversion error during `MarkdownZettelFormatter.format` therefore aborts before any write, so note bytes are already preserved; persistence gets a regression test and no change. The command that saves notes, `CommandEditNote.execute` (`src/tools/bim/commands/edit_note/edit_note.py:31-37`), has no handler, so today the error reaches `bim edit` as a traceback, `PATCH /zettels` (`serve/_actions.py:40` -> `_envelope_response`) as HTTP 500, and the TUI (`tui/edit_note.py:135`, `:198`) as a crash. `CommandEditNote` gets the same per-path handling it already uses for a missing file (C4), so `bim edit` with change flags and `PATCH /zettels` render a failed `CommandResult` through code they already have. The edit TUI is not covered: it formats a preview on mount (`tui/edit_note.py:108`, `:171` -> `_update_preview` -> `PrintZettelUseCase`), before `CommandEditNote` runs; see Risks.

## Module placement

All edits go to existing files. No new files; tests extend existing test modules.

| File | Change |
|---|---|
| `src/lib/buvis/pybase/zettel/naive_timezone.py` | edit `to_naive_timezone`: catch `OverflowError`, raise contextual `ValueError` |
| `src/tools/bim/commands/query/query.py` | edit `CommandQuery.execute`: add `except ValueError` branch |
| `src/tools/bim/commands/serve/_routes.py` | edit `_run_query` and `get_zettel`: map `ValueError` to `HTTPException(422)` |
| `src/tools/bim/commands/edit_note/edit_note.py` | edit `CommandEditNote.execute`: per-path `except ValueError` -> warning |
| `tests/tools/bim/test_edit_note.py` | add 1 test |
| `tests/lib/zettel/test_naive_timezone.py` | add 2 tests |
| `tests/tools/bim/test_query.py` | add 1 test (parametrized) |
| `tests/tools/bim/test_serve_queries.py` | add 1 test (parametrized) |
| `tests/tools/bim/test_serve_zettels.py` | add 1 test (parametrized) |
| `tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_writer.py` | add 1 test |
| `docs/source/tools/bim.rst` | add one paragraph |
| `CHANGELOG.md` | add one `### Fixed` bullet under `[Unreleased]` |

## Interfaces & contracts

### C1. `to_naive_timezone` (library)

Signature unchanged: `def to_naive_timezone(value: datetime) -> datetime:`.

Body, verbatim:

```python
def to_naive_timezone(value: datetime) -> datetime:
    """Show the instant of ``value`` in the active zone (naive values are localized first).

    Raises:
        ValueError: The instant falls outside years 1-9999 in the active zone.
    """
    zone = get_naive_timezone()
    try:
        return localize(value).astimezone(timezone.utc).astimezone(zone)
    except OverflowError as exc:
        msg = f"date {value.isoformat()} is outside the calendar range of time zone {zone.key}"
        raise ValueError(msg) from exc
```

- Catch **only** `OverflowError`. Every other exception propagates unchanged.
- `value.isoformat()` is the input as given (not converted). Boundary messages, exactly:
  - Prague: `date 9999-12-31T23:59:59+00:00 is outside the calendar range of time zone Europe/Prague`
  - Chicago: `date 0001-01-01T00:00:00+00:00 is outside the calendar range of time zone America/Chicago`
- `__cause__` is the original `OverflowError`.
- Successful return value, type and `fold` are unchanged. `CalendarDate` is not touched (`calendar_date` builds local midnight via `localize`, not via this function).

### C2. `CommandQuery.execute` (command)

Add a second `except` after the existing `RuntimeError` branch, verbatim:

```python
        except ValueError as exc:  # query spec, expression, and date-range errors
            return CommandResult(success=False, error=str(exc))
```

- The `RuntimeError` branch and its hint text stay byte-identical.
- Success path and its `metadata` keys stay unchanged.
- Consequence (intended, recorded): any `ValueError` raised inside `QueryZettelsUseCase.execute` (unknown operator, missing filter field, invalid expression, lookup without `source.directory`, date range) now returns a failed result with the same message instead of escaping as a traceback. This follows AGENTS.md "Catch expected exceptions internally, return `CommandResult(success=False, error=str(exc))`".

### C3. Serve read routes (HTTP)

`_run_query`, verbatim replacement of its `rows = ...` line through the `rows` serialization, by wrapping the two calls that convert dates:

```python
def _run_query(spec: Any, directory: str) -> dict[str, Any]:
    if spec.source.directory is None:
        spec.source.directory = directory
    repo = get_repo(extensions=spec.source.extensions)
    use_case = QueryZettelsUseCase(repo, get_evaluator())
    try:
        rows = use_case.execute(spec)
        serialized_rows = [_serialize_row(r) for r in rows]
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    ...
    return {
        "rows": serialized_rows,
        ...  # every other key unchanged
    }
```

`get_zettel`, wrap only the two serialization calls:

```python
    data = zettel.get_data()
    try:
        metadata = _serialize_dict(data.metadata)
        reference = _serialize_dict(data.reference)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "metadata": metadata,
        "reference": reference,
        "sections": [{"heading": h, "body": b} for h, b in data.sections],
        "file_path": data.file_path,
    }
```

- Status code: `422`. Response body: FastAPI's standard `{"detail": "<ValueError message>"}`.
- Successful response shapes for `exec_query`, `exec_adhoc` and `get_zettel` are byte-identical to today.
- `_serialize_value`, `_serialize_row`, `_serialize_dict` signatures unchanged.

### C4. Save path

Persistence: no production change. `MarkdownZettelRepository.save` raises the C1 `ValueError` out of `MarkdownZettelFormatter.format`; `atomic_write_text` never runs.

Command: in `CommandEditNote.execute`, replace the two loop lines

```python
            zettel = self.repo.find_by_location(str(path))
            use_case.execute(zettel, self.params.changes, self.params.target)
            results.append(f"Updated {path.name}")
```

with, verbatim:

```python
            zettel = self.repo.find_by_location(str(path))
            try:
                use_case.execute(zettel, self.params.changes, self.params.target)
            except ValueError as exc:  # formatting or save failed, e.g. a date the zone cannot show
                warnings.append(f"{path.name}: {exc}")
                continue
            results.append(f"Updated {path.name}")
```

- Same per-path semantics as the existing missing-file warning: a path that fails is reported and skipped, every other path still saves (each path is its own atomic write; no path is ever half-written).
- One path that fails, or every path failing: `results` is empty, so the existing branch returns `CommandResult(success=False, error="<path name>: <message>", warnings=[...])`. `bim edit` with change flags reports it as a failure, and `PATCH /zettels` returns 422 through `_envelope_response`. The TUI save buttons call the same command, but the TUI already fails earlier, at preview (Risks).
- Several paths, some failing: success with the failures in `warnings`, exactly like a missing path today.

### C5. Test names (exact)

| File | Test |
|---|---|
| `tests/lib/zettel/test_naive_timezone.py` | `test_zoned_date_outside_calendar_range_reports_value_and_zone` (parametrized over the two boundary cases) |
| `tests/lib/zettel/test_naive_timezone.py` | `test_utc_date_boundaries_still_convert` |
| `tests/tools/bim/test_query.py` | `test_query_date_range_returns_failed_result` (in `TestQueryConfiguredZone`, parametrized over both cases) |
| `tests/tools/bim/test_serve_queries.py` | `test_serve_query_date_range_returns_422` (in `TestServeConfiguredZone`, parametrized) |
| `tests/tools/bim/test_serve_zettels.py` | `test_serve_note_date_range_returns_422` (in `TestServeZettels`, parametrized; one case puts the value in a nested field) |
| `tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_writer.py` | `test_out_of_range_date_save_preserves_note` (in `TestSave`) |
| `tests/tools/bim/test_edit_note.py` | `test_edit_date_range_returns_failed_result_and_keeps_note` (real repository, one note file with the boundary `date` in front matter, Prague; asserts `success is False`, `error` ends with the exact C1 message, file bytes unchanged) |

Boundary cases, used by every parametrized test:

| id | zone | value |
|---|---|---|
| `prague-upper` | `Europe/Prague` | `datetime(9999, 12, 31, 23, 59, 59, tzinfo=timezone.utc)` |
| `chicago-lower` | `America/Chicago` | `datetime(1, 1, 1, tzinfo=timezone.utc)` |

### C6. Docs and changelog

- `docs/source/tools/bim.rst`: one paragraph in the date/ID section that already documents `id_naive_timezone`. It states: a stored instant can fall outside years 1-9999 once shown in the configured zone; both boundary examples (Prague upper, Chicago lower); BIM then reports an error that names the date and the zone (`bim query` fails, the web UI's query and note views get HTTP 422, a save leaves the note unchanged); the two remedies: correct the value, or choose a zone that can show it.
- `CHANGELOG.md` `[Unreleased]` `### Fixed`: `- **bim**: report a date that falls outside years 1-9999 in the configured time zone as an error naming the date and zone, instead of crashing `bim query`, the web UI's query and note views, `bim edit` with change flags, or the web UI's field edit`

## Data flow

```
note file --parse--> aware datetime (UTC, years 1-9999)
   |
   +-- query:  QueryZettelsUseCase.execute -> _show_in_zone -> to_naive_timezone
   |              OverflowError -> ValueError(C1)
   |              -> CommandQuery.execute -> CommandResult(success=False) (C2)
   |              -> note_read_cli -> console.panic(message)
   |
   +-- serve query: _run_query -> use_case.execute / _serialize_row -> to_naive_timezone
   |              ValueError -> HTTPException(422, detail) (C3)
   |
   +-- serve note:  get_zettel -> _serialize_dict -> _serialize_value -> to_naive_timezone
   |              ValueError -> HTTPException(422, detail) (C3)
   |
   +-- save:   CommandEditNote.execute -> UpdateZettelUseCase.execute -> repository.save
                  -> MarkdownZettelFormatter.format -> _datetime_text -> to_naive_timezone
                  ValueError; atomic_write_text never called; bytes unchanged
                  -> per-path warning; no path saved -> CommandResult(success=False) (C4)
                  -> bim edit: failure; PATCH /zettels: 422 envelope
```

The parsed instant is never rewritten; the error carries the input text and the zone name only.

## Reuse inventory

- `naive_timezone.get_naive_timezone()` (`naive_timezone.py:72`): returns the active `ZoneInfo`; its `.key` is the IANA name used in the message. Reuse, do not re-read settings.
- `CommandResult(success=False, error=...)` (`buvis.pybase.result`): failure envelope, as `query.py:38-41` already does.
- `HTTPException(status_code=..., detail=...)` (`fastapi`, already imported in `_routes.py`): read-route error shape (`_routes.py:43-47`).
- `note_read_cli.py:202-204`: CLI already panics on a failed `CommandResult`; no CLI edit needed.
- `tests/conftest.py:64-67`: autouse fixture resets the zone to `Europe/Prague` before each test; tests set Chicago with `set_naive_timezone("America/Chicago")` and need no teardown.
- `tests/tools/bim/test_serve_zettels.py:17-42` (`test_get_zettel`): pattern for a note-detail request with a mocked repo returning a `SimpleNamespace` data object.
- `tests/tools/bim/test_serve_queries.py:437` `_exec_rows` and `:454` `_zettel_metadata`: helpers that run a query / note request through the client; reuse them where they fit the 422 case, otherwise follow the `test_exec_query` pattern.
- `tests/tools/bim/test_query.py:44` `_zettel` and `:51` `_run`: build notes and run the use case; the C2 test needs `CommandQuery`, so it wraps a mocked repository returning `[_zettel(...)]`.
- `test_markdown_zettel_repository_writer.py:50-77`: pattern for "save fails, file unchanged".
- Searches run: `rg "to_naive_timezone|raise ValueError|except ValueError" src/lib/buvis/pybase/zettel src/tools/bim`, `rg "status_code=|HTTPException\(" _routes.py`, `rg "CommandQuery\(" src/tools/bim`. Nothing in the repo already maps `OverflowError`; `rg OverflowError src` finds no handler (proven pattern works with `rg ValueError`).

## Alternatives considered

1. **Smallest diff: catch `OverflowError` at each interface only** (CommandQuery, two serve routes, no library change). Rejected: the message would lack the date and zone unless each site rebuilt it, and the library would keep raising a raw `OverflowError` to every other caller (templates, `create_note`). Three copies of the same context logic.
2. **Chosen: contextual `ValueError` in `to_naive_timezone`, mapped at the two interface boundaries.** One message source; the interfaces only translate a `ValueError` they already know how to show. Diff is ~20 production lines. The extra size over option 1 buys one message definition and correct behavior for every other caller.
3. **Dedicated `DateRangeError(ValueError)` subclass, caught narrowly.** Would let `CommandQuery` and `_run_query` catch only the date case. Rejected: PRD Risks forbid a new control-flow exception class, and AGENTS.md says no custom exception classes for control flow.

Also rejected by the PRD's settled decision: silent UTC fallback, clamping, partial success, expanded-year models.

## Risks & edge cases

- **Broader `ValueError` capture in `CommandQuery.execute` and `_run_query`.** Spec and expression `ValueError`s now become a failed result / HTTP 422 with the same message, instead of a traceback / HTTP 500. This is the documented error-handling convention and does not change any successful result. No existing test expects a `ValueError` to escape `CommandQuery.execute` (`rg "pytest.raises\(ValueError" tests/tools/bim/test_query.py` finds only the unrelated `set_naive_timezone` case).
- **Partial note detail.** `get_zettel` must fail as a whole: both serializations run inside one `try`, so no mixed response is built.
- **Naive inputs.** `localize` attaches the zone with `replace`, which cannot overflow; only the two `astimezone` calls can. An aware value with a non-UTC offset near year 1 or 9999 can overflow in the UTC step; the same `except` covers it and the message still names the configured zone (the operation that failed is "show in the configured zone").
- **`zone.key` is `None`** only for a `ZoneInfo` built from a file object; `get_naive_timezone` always builds from a name, so it is never `None`.
- **Rust core.** Rust has its own chrono bounds and is not in scope; Python conversion is what overflows in the reproduced paths.
- **DST comparison and `CalendarDate`.** `_apply_operator` and `calendar_date` do not call `to_naive_timezone`; untouched.
- **Residual leaks, out of this PRD's scope (record as follow-up).** These paths still raise the C1 `ValueError` (a raw `OverflowError` today) as a traceback or HTTP 500. Note bytes stay unchanged in every one, because save formats before it writes. (1) Edit TUI preview on mount (`tui/edit_note.py:108`, `:171`). (2) `CommandShowNote`, `CommandFormatNote`, `CommandArchiveNote`, `CommandImportNote` and their serve `/actions/*` routes (`_routes.py:213-225`). (3) `-Q/-q` path selection (`shared/query_paths.py:70`) and the query TUI refresh (`shared/query_presentation.py:238`). The PRD names query, HTTP reads and save; this design covers the query command, the two read routes, and the edit command that saves.
- **C4 capture is broader than date range.** `UpdateZettelUseCase.execute` can also raise `ValueError("Invalid ID format")` (`set_default_id.py:33-34`) or a `UnicodeEncodeError` from the write. Those now become per-path warnings too, with no byte change, like C2's broader capture.
- **Likely next changes:** (a) closing the residual leaks above, starting with the query TUI refresh and the edit TUI preview; (b) a `create_note` date-range message for a far-future `--date` (gets the C1 error for free); (c) Rust-side bound checks if the cache starts storing zoned values. Nothing here boxes these in.

## Test strategy outline

Fail-first: each new test is written and run against the current code first and must fail (raw `OverflowError`, HTTP 500, or an uncaught exception), then pass after the change.

- **Library (Phase 0):** `test_zoned_date_outside_calendar_range_reports_value_and_zone` sets the zone, calls `to_naive_timezone(value)`, asserts `pytest.raises(ValueError, match=^<exact message>$)` and `isinstance(exc.__cause__, OverflowError)`. `test_utc_date_boundaries_still_convert` sets `UTC`, converts both bound values, asserts they equal the input instant and keep year 9999 / year 1; also asserts an ordinary `CalendarDate` from `calendar_date(date(2026, 12, 1))` passed through `to_naive_timezone` still yields a value equal to the input instant (type origin of `calendar_date` itself is unchanged).
- **Command (Phase 1):** `test_query_date_range_returns_failed_result` builds `CommandQuery` with a mocked repo returning one note whose `date` is the boundary value and a `QueryColumn(field="date")`; asserts `result.success is False` and `result.error` equals the exact message.
- **HTTP query (Phase 1):** `test_serve_query_date_range_returns_422` runs `exec_query` through the client with a patched repo; asserts status 422 and `response.json()["detail"]` equals the exact message.
- **HTTP note (Phase 1):** `test_serve_note_date_range_returns_422`, cases: top-level `metadata["date"]` and nested `metadata["log"] = [{"at": value}]`; asserts 422 and the exact detail.
- **Edit command (Phase 1):** `test_edit_date_range_returns_failed_result_and_keeps_note` writes a real note whose front matter holds `date: 9999-12-31T23:59:59+00:00`, runs `CommandEditNote` with a metadata change, and asserts the failed result, the exact message suffix, and unchanged bytes. Fails today with an uncaught `OverflowError`.
- **Save (Phase 1):** `test_out_of_range_date_save_preserves_note` writes original bytes, builds a `MagicMock(spec=Zettel)` whose `get_data()` returns `ZettelData(metadata={"date": value}, file_path=...)`, uses the real formatter, asserts `pytest.raises(ValueError, match=<message>)` and `file_path.read_bytes() == original`.
- **Regression (Phase 2 exit):** full gate once; existing DST query, date-text parity, date-only save and cache-zone tests must pass unchanged.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 5, question 1
- Fixed blocker: save-path commands (`bim edit`, `PATCH /zettels`, TUI edit) leaked the error as traceback / HTTP 500 / crash. C4 now adds per-path `except ValueError` in `CommandEditNote.execute` plus `test_edit_date_range_returns_failed_result_and_keeps_note`; probe confirmed the raw `OverflowError` today and unchanged bytes.
- Non-blocker: `src/tools/bim/shared/query_paths.py:70` (`-Q/-q` path selection for write commands) and `src/tools/bim/shared/query_presentation.py:238` (`_finish_refresh`) run `QueryZettelsUseCase.execute` outside `CommandQuery`, so a boundary date still escapes there.
- Non-blocker: the broader C2 capture sends arbitrary `ValueError` text to `console.panic` unescaped (`note_read_cli.py:203`); a message with `[...]` would be read as Rich markup. The date message has no brackets.
- Non-blocker: `test_utc_date_boundaries_still_convert` is a guard and passes on current code; the fail-first rule applies to the error-path tests only.
- Non-blocker: the CalendarDate check should assert `type(...) is CalendarDate`, also under Prague, to match the PRD's "retains its type".
- Non-blocker: `_exec_rows` / `_zettel_body` assert 200 inside the helper, so the 422 tests need their own request code; the serve query test should cover both a real use case (error in `use_case.execute`) and a mocked one (error in `_serialize_row`).
- Question: is HTTP 422 for query-spec and expression `ValueError`s from `exec_query` / `exec_adhoc` (500 today) an intended public API change? No test depends on 500; the CHANGELOG entry could name it.
dispatch 2: codex unavailable, Claude fallback (codex-run.sh exit 0, but codex's local tools failed at sandbox startup and it read no repo file; output `docs/dev/tmp/design-codex-output-00247-d2.txt`)
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 1, non-blocker 4, question 0
- Fixed blocker: C4 claimed the edit TUI shows the failed result, but the TUI formats a preview on mount (`tui/edit_note.py:108`, `:171`) before `CommandEditNote` runs. Removed the claim; recorded the TUI preview as a residual leak under Risks.
- Non-blocker: show, format, archive, import and their serve `/actions/*` routes still leak the error; recorded under Risks as residual leaks, and the C6 CHANGELOG wording narrowed to what this design fixes.
- Non-blocker: the C4 `except ValueError` also catches `Invalid ID format` and `UnicodeEncodeError`; comment generalized and a Risks line added.
- Non-blocker: C4 warning names the path with `path.name`, the missing-file warning next to it uses the full `path`; same-named files from `-Q` cannot be told apart.
- Non-blocker: no end-to-end test for PATCH 422 or the `bim edit` exit; the unmocked PATCH round trip at `test_serve_zettels.py:122` could take one case.
dispatch 3: codex unavailable, Claude fallback (same sandbox startup failure as dispatch 2)
dispatch 3 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 2, question 1
- Verified: both earlier blockers fixed and consistent across all sections; C1-C4 blocks match the real files.
- Non-blocker (applied, completes the dispatch 2 fix): C6 CHANGELOG and docs wording still said "note edits" and "the web UI" without qualification; now names `bim edit` with change flags, the web UI's field edit, and the query and note views.
- Non-blocker (applied): Risks "Likely next changes" (a) said the TUI query path goes through `CommandQuery`, contradicting residual leak (3); now points at the residual leaks.
- Question: a multi-path edit where some paths fail returns success with warnings. Is that the "partial success" the PRD rejects? The design keeps the existing per-note warning contract (`edit_note.py:32-34`); the PRD's "partial success" is read as a partial result inside one read or one save.
