# Design: 00265 bim malformed front matter note rewritten

## Architecture fit

The change lands in two layers of the zettel subsystem plus the bim command layer:

- Rust `_core` parser (`src/rust/src/parser/`, `pybridge.rs`, `scanner.rs`): today `front_matter::extract_metadata` swallows a YAML parse failure and returns `(None, content)`, so `parse_content` yields a note with empty metadata and the whole text still in `sections`. `MarkdownZettelRepository.find_by_location` then hands that note to commands, which save it and `set_default_id`/filename enrichment rebuild the header (data loss).
- Python fallback parser (`file_parsers/parsers/markdown/helpers.py:extract_metadata`) already raises `ValueError("Failed to parse metadata: ...")`. It is the reference behaviour; Rust is brought to it.
- bim command layer: the load guards from PRDs 00260/00264 catch `(OSError, UnicodeError)` around `find_by_location`. A malformed note must be skipped by the same guards, so they widen to `(OSError, ValueError)` (`UnicodeError` is a `ValueError` subclass).

Bulk loaders (`load_all`, `load_filtered`, `search`, the cached scan) already collect per-file `(path, message)` errors and `MarkdownZettelRepository._warn_parse_errors` warns and skips. Once the Rust parser returns `Err` for bad front matter, bulk reads skip such notes with a warning, the same as the Python path's `except (OSError, ValueError)` in `find_all`.

## Module placement

Edits to existing files, plus one new Rust test file:

- `src/rust/src/parser/front_matter.rs`: `extract_metadata` returns `Result<(Option<IndexMap<String, YamlValue>>, String), String>`; the `parse_terminal` failure becomes `Err`.
- `src/rust/src/parser/mod.rs`: `ParseError` enum, `parse_content` and `parse_file` / `parse_file_with_fallback` return `Result<_, ParseError>`; its tests adapt (`.unwrap()` via a small `parse_ok` helper) and `empty_and_malformed_front_matter_yield_no_metadata` is replaced.
- `src/rust/src/pybridge.rs`: `parse_file` maps `ParseError::Read` to `PyIOError` (OSError) and `ParseError::FrontMatter` to `PyValueError`.
- `src/rust/src/scanner.rs`: the six `parser::parse_file(path, tz).map_err(|e| (path, e))` sites (lines ~57, 89, 212, 245, 337, 464) use `e.to_string()`. `CACHE_VERSION` stays 6 (see Interfaces).
- `src/tools/bim/**`: every load guard `except (OSError, UnicodeError)` around `find_by_location` / `from_file` becomes `except (OSError, ValueError)`. Load sites: `commands/{edit_note:37,archive_note:43,delete_note:30,show_note:38,format_note:40/71,import_note:55,sync_note:85}`, `shared/import_helpers.py:69`, `note_write_cli.py:448`, `tui/query.py:247/262/523/537`. `import_helpers.py:25` guards an output-file read, not a load: leave it. `note_write_cli.py:188` guards option parsing: leave it.
- `src/tools/bim/commands/serve/_routes.py` `get_zettel` (~line 184): wrap the `find_by_location` call in `except (OSError, ValueError)` and raise `HTTPException(422, detail=str(exc))`, as the neighbouring handler (~line 189) already does, so a malformed note gives 422, not a 500.
- Tests: `tests/lib/zettel/parity/test_rust_python_parity.py` (new class), the seven pinned load-`ValueError` tests (see Risks), the stale "deferred gap" comment and the Python-only malformed test in `tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_reader.py` (parametrize over both backends), plus new command tests per guard family. Put the new scanner `load_all` test in `src/rust/src/scanner_tests.rs` (`#[cfg(test)] mod scanner_tests;` in `lib.rs`; `scanner.rs` is 756 lines, cap 800), or in `parser/mod.rs`'s test module with a temp dir.
- CLI rendering: command warnings carry the YAML error text, which can contain `[...]` that Rich reads as markup (a `[/x` makes `console.warning` raise `MarkupError`). The seven CLI call sites pass `literal=True` to `console.report_result` (existing parameter, `console.py:292`): edit `note_write_cli.py:431`, archive `:508`, delete `:546`, scripted import `:82`, format `note_read_cli.py:83`, sync `:131`, show `:251`. The PRD's `f"{path.name}: {exc}"` string stays unchanged. `literal=True` renders through `console.render`, not `console.warning/failure/success`, so nine handler tests in `tests/tools/bim/test_bim_cli_handlers.py` that patch those methods change to assert the rendered text (`console.capture()`/capsys), reason: output moved to the literal renderer: `test_format_failure`, `test_sync_success_with_output`, `test_sync_failure`, `test_import_failure`, `test_archive_success`, `test_archive_failure`, `test_delete_success_with_count` (the warning assertion only), `test_delete_failure`, `test_show_failure`.
- `CHANGELOG.md` `[Unreleased]` `### Fixed`.

## Interfaces & contracts

Rust (verbatim):

```rust
// src/rust/src/parser/mod.rs
#[derive(Debug)]
pub enum ParseError {
    Read(String),        // "Failed to read <path>: <io error>"
    FrontMatter(String), // "Failed to parse metadata: <yaml error>"
}
impl std::fmt::Display for ParseError { /* writes the inner String */ }

pub fn parse_content(content: &str, tz: Tz) -> Result<ZettelData, ParseError>;
pub fn parse_file(path: &Path, tz: Tz) -> Result<ZettelData, ParseError>;
pub fn parse_file_with_fallback(path: &Path, tz: Tz) -> Result<ZettelData, ParseError>;

// src/rust/src/parser/front_matter.rs
pub fn extract_metadata(
    content: &str,
    tz: Tz,
) -> Result<(Option<IndexMap<String, YamlValue>>, String), String>;
```

- `extract_metadata`: after a successful parse, a value that is not a mapping is also an error unless it is empty in Python's sense (`yaml.load(...) or {}`): `Null`, empty string, `0`, `0.0`, `false` and an empty sequence stay `Ok` with an empty map; any other non-mapping returns `Err(format!("Failed to parse metadata: expected a mapping, got {kind}"))` with `kind` in `str`, `list`, `int`, `float`, `bool`, `tagged` (a `Value::Tagged` root). Python's `helpers.py:206` `normalize_dict_keys` uses the same prefix and wording; the kind name may differ (a date-only block reads `datetime` there), and only the prefix is pinned. Multi-document blocks (a `...` line inside) are probed by a Rust test: if `serde_yml` returns `Ok` for the first document, `parse_terminal` must reject more than one document (`from_str_multi` or a document count), since PyYAML raises. This is the common case of prose between two `---` rules: valid YAML, a plain string, and today Rust drops the block and its text. No `---\n...\n---` match stays `Ok((None, content))`. A match whose YAML fails both `parse_terminal` attempts returns `Err(format!("Failed to parse metadata: {err}"))`, where `err` is the error of the first `serde_yml::from_str` attempt. `parse_terminal` returns `Result<serde_yml::Value, serde_yml::Error>`. The message text need not equal PyYAML's; the prefix `Failed to parse metadata: ` must match.
- `pybridge.parse_file`: `Err(ParseError::Read(m))` raises `PyIOError(m)`; `Err(ParseError::FrontMatter(m))` raises `PyValueError(m)`.
- Scanner: `.map_err(|e| (path.to_string_lossy().to_string(), e.to_string()))`; the error tuple shape `(path, message)` is unchanged, so `_warn_parse_errors` needs no edit.
- `scanner.rs`: `CACHE_VERSION` stays 6. The cache never serves a note from cached metadata: warm `load_cached` uses it only to filter, then re-runs `parser::parse_file` on each match, so a stale entry re-parses to `Err` and is reported. A bump would only force a cold rebuild and break the hardcoded-6 tests.
- Python: `MarkdownZettelRepository.find_by_location` is unchanged. Where both YAML engines reject the front matter, both parsers raise `ValueError` whose text starts `Failed to parse metadata: `. Missing file: `OSError` on both. Non-UTF-8 bytes: `OSError` (Rust) / `UnicodeDecodeError` (Python); `(OSError, ValueError)` catches both. Parity holds only where both engines reject; Rust accepts some scalars PyYAML rejects (e.g. `title: @home`), a documented divergence outside this PRD.
- bim batch guard contract (edit, archive, delete, show, import): `warnings.append(f"{path.name}: {exc}")`, `continue`, file untouched; `success=False` only when nothing else succeeded. `format` and `sync` keep their own result shape (`success=True` with the warning); TUI sites keep their notify, and `note_write_cli.py:448` / `import_helpers.py:69` keep `console.failure`; each now also covers malformed front matter.

## Data flow

1. Command calls `repo.find_by_location(path)`.
2. Rust `_core.parse_file` reads the file (`ParseError::Read` on failure), `extract_metadata` regex-matches the block and parses YAML (`ParseError::FrontMatter` on failure), then back matter and sections.
3. `pybridge` converts the `Err` into `OSError` or `ValueError`; the Python fallback raises the same types.
4. The command guard catches `(OSError, ValueError)`, records `f"{path.name}: {exc}"` as a warning, and moves to the next path. No save, move or delete runs for that note.
5. Bulk path: `scanner::load_all`/`load_filtered`/`search`/cold cached scan push `(path, e.to_string())` into `errors`, and `_warn_parse_errors` prints one warning listing the skipped paths. A note that fails to parse is never inserted in the cache, so warm filtered runs omit it without a warning (already true for unreadable files); recorded as a follow-up, not fixed here.

## Reuse inventory

- `MarkdownZettelRepository._warn_parse_errors` and the `(results, errors)` scanner contract: reused unchanged for bulk reads.
- The 00260/00264 guards and their helpers `tests/tools/bim/unreadable_note_helpers.py`, `test_unreadable_note_batch.py`, `test_unreadable_note_batch_more.py`: extend with a malformed-front-matter case instead of new fixtures.
- Python `helpers.extract_metadata` already raises `ValueError("Failed to parse metadata: ...")`: the reference behaviour, no change.
- Rust `parse_terminal` already isolates the YAML attempt: only its return type changes.
- greps tried: `extract_metadata`, `_HAS_RUST`, `ValueError`, `UnicodeError`, `find_by_location`, `parse_file`, `CACHE_VERSION`.

## Alternatives considered

1. Smallest diff: keep the Rust parser silent and make `MarkdownZettelRepository.find_by_location` raise when the Rust result has empty metadata but the file contains a `---\n...\n---` block. Smallest, but it duplicates the front matter regex in Python, mislabels notes that really have an empty block, and leaves the scanner, cache and search paths reading such notes as metadata-less. Rejected.
2. Chosen: Rust `Err` with a typed `ParseError`, mapped to `ValueError`/`OSError` at the bridge. Extra size over option 1 buys one source of truth, bulk-read skipping through the existing error list, and identical exception types on both parsers.
3. Rust returns `Err(String)` only and `pybridge` decides the type by string prefix. Fewer edits in `scanner.rs`, but a prefix test is brittle and a renamed message silently turns a data-loss guard into `OSError`. Rejected.

## Risks & edge cases

- Existing vaults: a note with malformed front matter used to load as metadata-less; it now appears in a skip warning for cold `query`/`find_all`, and `find_by_location` raises. Intended behaviour change, named in the CHANGELOG. The same applies to a note with no front matter but two `---` lines with prose between them (the unanchored `METADATA_RE`, same as Python's `re.search`; the prose parses as a non-mapping): such notes now refuse to load. The CHANGELOG entry names notes that cannot load (malformed front matter, a non-mapping block, or dates out of range, since the widened guard also skips those `ValueError`s) as skipped with a warning, and the data loss it removes. The only way to remove such a note is outside bim; per-file commands show the YAML error, bulk reads list only the path.
- Caches built by the old binary hold entries for such notes; they stay until the file changes, and warm runs may warn about them or omit them silently. No data risk.
- Warm cached filtered runs omit an unparseable note silently and `refresh_cache` counts it "new" every run (already true for unreadable files). Follow-up PRD, not this one.
- Unguarded callers: `serve/_routes.py` `get_zettel` gets the 422 guard above. `create_note.py` catches `Exception`; `read_zettel_use_case.py` passes through; `tui/edit_note.py` `_load_zettel` is guarded by its callers; `serve/_actions.py` goes through the guarded commands; `klyreon/**` does not use the zettel repository.
- Same data-loss class remains in Rust back matter (`back_matter.rs:22-25` returns `(None, content)` on a YAML error; a body `---` rule followed by prose loads with the prose dropped, Python raises). Out of scope: follow-up PRD for back-matter parity (a likely next change).
- Rust tests that expect empty metadata for malformed input change with a recorded reason: `mod.rs` `empty_and_malformed_front_matter_yield_no_metadata` (keep the `""` half, `Ok`), `front_matter.rs` `trailing_malformed_yaml_returns_no_metadata` (:322, replaced by an `Err` assertion), and the 8 tuple-destructuring sites in `front_matter.rs` tests (204, 218, 226, 241, 253, 310, 324, 332) plus the direct `extract_metadata` calls in `mod.rs` tests (176, 210, 415, 427, 430) take `.unwrap()`.
- Seven pinned tests assert a load `ValueError` escapes a widened guard. They change because `ValueError` is now the documented skip signal; each commit body records that reason: `test_edit_note.py` row `load-value-error` (:133), `test_archive_note.py:273` row `load-value-error`, `test_show_note.py:200`, `test_format_note.py:472` `test_date_range_guard_lets_load_value_error_propagate`, `test_import_note.py:479` `test_import_date_range_guard_lets_load_value_error_propagate`, `test_sync_note.py:656` `test_date_range_value_error_while_loading_propagates`, `test_import_helpers.py:266` `test_date_range_guard_leaves_a_load_value_error_unhandled`. Replace each escape assertion with a skip assertion (warning `f"{path.name}: {exc}"`, no save). `test_archive_note.py:295` (`delete refused`) is a save-side `ValueError` and stays.
- `_core` is a build artifact: the Rust task must rebuild and codesign the `.so` (project memory rebuild workflow), or the parity test runs the old binary.
- Input Rust's YAML engine rejects but PyYAML accepts (YAML 1.1 forms) now refuses the note under Rust: the safe direction (it used to lose data). Probe a few forms (merge keys, YAML 1.1 booleans, sexagesimal) when writing the parity test.
- Likely next changes: 00266 (unwritable note stops batch) adds `OSError` guards around save; a typed `ParseError` leaves room for more variants. A future "repair malformed note" command would want the YAML error location, which `ParseError::FrontMatter` carries only as text; box-in is mild.

## Test strategy outline

- Rust (`cargo test`): `extract_metadata("---\nid: [1\ntitle: x\n---\n\n# X\n")` is `Err` starting `Failed to parse metadata: `; `parse_file` on a temp file returns `ParseError::FrontMatter`; a missing file returns `ParseError::Read`; scanner `load_all` over a dir with one good and one malformed note returns one result and one `(path, message)` error.
- Parity (`tests/lib/zettel/parity/test_rust_python_parity.py`, new `TestMalformedFrontMatterParity`): the PRD's `b.md` raises `ValueError` from both `_core.parse_file` and `ZettelFileParser.from_file`, both messages start with `Failed to parse metadata: `; a `OSError` for a missing path from both.
- Command tests (`tests/tools/bim/`): with `MarkdownZettelRepository()` and the PRD's file, `CommandEditNote` returns `success=False`, error starts `b.md: `, file bytes equal before and after; the same for archive, delete (file still exists), show, format, import and sync via the existing unreadable-note helpers, and extend `tests/tools/bim/tui/test_unreadable_note_edit.py` and `tests/tools/bim/test_interactive_import_unreadable.py` with a malformed case (TUI query and interactive import guards); a serve `GET` on the file returns 422; a good plus a bad note in one batch updates the good one and warns for the bad one. Run each family under both the Rust build and a monkeypatched `_HAS_RUST = False`.
- Updated tests: the seven pinned load-`ValueError` tests listed in Risks now assert the skip, not the escape. Sync and multi-path format return `success=True` with a warning (pinned by `test_unreadable_note_batch_more.py:176`, `format_note.py:50`): their tests assert the warning and unchanged bytes, not `success=False`.
- Non-mapping cases (prose between two `---` rules, a list block) get Rust tests and parity cases; the empty-block tests name both `---\n\n---` and `---\n# c\n---` and assert `Ok`. Parity cases avoid `no`/`off` and other YAML 1.1 falsy scalars (Python reads those as empty, Rust refuses: a recorded divergence next to `title: @home`). A CLI test uses malformed front matter containing `[/x` and `[word` and asserts no traceback with `literal=True`.
- Full gate: `uv run pytest` (with `BUVIS_DEV_MODE=1`, `CARGO_HOME`, `BUVIS_SKIP_FRONTEND=1` per project memory), `ruff check`, `mypy`, `cargo test`.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 2, non-blocker 9, question 3
- Blockers fixed: seven pinned tests listed (was three); `CACHE_VERSION` bump dropped (cache never serves a note from cached metadata).
- Non-blockers folded in: Rust test edit list, guard-site list corrected, serve `get_zettel` 422 guard, stale reader-test comment, scanner.rs size cap, CHANGELOG wording for the two-`---` note shape.
- Recorded, not fixed here: warm cached run omits an unparseable note silently and `refresh_cache` counts it "new" every run (follow-up PRD); Rust back-matter parity gap (follow-up PRD); Rust-lenient scalars (`title: @home`) are a documented divergence; `bim delete` refuses a malformed note, so removal is outside bim (questions: accepted as the PRD text states).

dispatch 2: codex unavailable, Claude fallback (codex sandbox failed: `sandbox-exec: sandbox_apply: Operation not permitted`)
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 1, non-blocker 7, question 1
- Blocker fixed: a non-mapping front matter block (prose between two `---` rules, a list) also loses data on Rust; `extract_metadata` now errs on it like Python's `normalize_dict_keys`.
- Non-blockers folded in: Rich markup in warnings (`literal=True` in `report_result`), sync/format result shape, seven-test wording, new scanner test file, bulk-read warning wording, old-binary cache entries, CHANGELOG wording, ValueErrors from date conversion now skipped too. YAML-1.1-only forms: accepted (Rust refuses, safe direction).

dispatch 3 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 4, question 1
- Folded in: the nine `test_bim_cli_handlers.py` tests that `literal=True` changes, the seven CLI call sites, `0.0` and `tagged` in the non-mapping rule, a multi-document probe, empty-block test names.
