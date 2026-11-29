---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: one fixer branch with exact text, plus rewrites of two pinned tests guarded by an rg -c premise
---

# Zettel leaves the id unset when the date is not a date

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (found while drafting `00229-zettel-date-text-parity-v1`, 2026-11-29: Python and Rust `set_default_id` disagree on a string `date`). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

When a note has no `id` and its front-matter `date` is not a datetime (`date: someday`, or text the strict date rule keeps as a string, such as `2026-11-17T08:37:39`), the two runtimes disagree:

- Rust `set_default_id` (src/rust/src/consistency/defaults.rs:34) sets an id only from a `YamlValue::DateTime`, so the note loads with no id.
- Python `set_default_id` raises `ValueError("Invalid date format")`.

What the user sees today (measured 2026-11-29 on HEAD a199c9fc with the real `MarkdownZettelRepository`, note `date: 2026-11-17T08:37:39`, no id):

- `bim query` and `bim show` (Rust read): the note is listed, the id is empty.
- `bim edit` and `bim archive`: `find_by_location` reads the note through Rust, then `MarkdownZettelRepository.save` runs the Python `ensure_consistency` and raises `Invalid date format`. `CommandEditNote.execute` does not catch it, so the user gets a traceback and the edit is lost. In a multi-path edit, the notes after it are not edited.
- Python fallback (no `_core`): `find_all` calls `ZettelFactory.create` outside its `try`, so one such note stops the whole listing with a traceback.
- `bim create`: not affected (templates always set a datetime `date`).

## Solution

Rust's read behavior is canonical: an id that cannot be derived from `date` stays unset, and nothing fails. Python `set_default_id` returns without setting an id when `date` is not a `datetime`, so read, edit and archive work in both runtimes. The note keeps its `date` text as written, and a save writes no `id` line. A user can add an id later with `bim edit`. Rejected: keeping the raise and catching it in each command. A save that adds a title would still be refused, the Rust read path would still list the note, and the Python fallback would still need the same change.

The `Invalid ID format` raise (a datetime that cannot form 14 digits) is not changed.

## Requirements

### Must have
- `set_default_id` leaves `metadata` unchanged when `date` is not a `datetime`, and raises nothing.
- A note with a string `date` and no id loads in both runtimes with no id, and a save through `MarkdownZettelRepository` succeeds and keeps `date` as written.
- `CHANGELOG.md` `[Unreleased]` `### Fixed`: `- **bim**: editing or archiving a note whose date is not a date no longer fails with "Invalid date format"; the note keeps its text and gets no id`.

### Nice to have
- None.

## Implementation

### Module: id fixer
- **Location**: `src/lib/buvis/pybase/zettel/domain/entities/zettel/fixers/set_default_id.py`
- **Responsibility**: Derive the default id from a datetime `date`; leave it unset otherwise.
- **Exports**: `set_default_id()` - unchanged signature.

### Module: tests and docs
- **Location**: `tests/lib/zettel/entities/zettel/fixers/test_set_default_id.py`, `tests/lib/zettel/parity/test_rust_python_parity.py`, `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: Pin the rule in both runtimes and the save path; state it for users.
- **Exports**: `test_non_date_value_leaves_id_unset`, `test_string_date_without_id_loads_and_saves_in_both_runtimes`
- New symbols: `test_non_date_value_leaves_id_unset`, `test_string_date_without_id_loads_and_saves_in_both_runtimes`

### Dependencies
- tests and docs: No dependencies (foundation)
- id fixer: Depends on [tests and docs]

## Tasks

### Phase 0: Foundation
- [ ] Rewrite the pinned tests in `tests/lib/zettel/entities/zettel/fixers/test_set_default_id.py`. Premise: `rg -cF 'match="^Invalid date format$"'` on that file prints 2; if not, stop and report. Rename `test_raises_on_invalid_date` to `test_non_date_value_leaves_id_unset`, keep its six parameters, and replace its `with pytest.raises(...)` block with a plain `set_default_id(zettel_data)` call; keep `assert "id" not in zettel_data.metadata`. In `test_invalid_date_keeps_metadata_and_sets_no_id`, replace the `with pytest.raises(...)` block with a plain call and keep both assertions. (no deps) - Acceptance: `uv run pytest tests/lib/zettel/entities/zettel/fixers/test_set_default_id.py -k "non_date_value or invalid_date_keeps"` fails with `ValueError: Invalid date format` before Phase 1.
- [ ] Add `test_string_date_without_id_loads_and_saves_in_both_runtimes` to `tests/lib/zettel/parity/test_rust_python_parity.py`: a note `---\ntitle: x\ndate: someday\n---\n\n# x\n` in `tmp_path`; Rust `parse_file` metadata has no `id` key; `Zettel(ZettelFileParser.from_file(note))` then `ensure_consistency()` raises nothing and leaves no `id`; `MarkdownZettelRepository().find_by_location(str(note))` then `UpdateZettelUseCase(repo).execute(zettel, {"title": "y"})` raises nothing, and the saved file has the line `date: someday` and no line starting `id:`. (no deps) - Acceptance: the test fails before Phase 1 with `Invalid date format`.

### Phase 1: Core
- [ ] In `set_default_id.py` replace `raise ValueError("Invalid date format")` with `return`, and change the docstring `Raises:` line to `ValueError: If the date cannot form a 14-digit ID.` plus a sentence before `Args:`: `A date that is not a datetime leaves the ID unset.` (depends on: Phase 0) - Acceptance: `uv run pytest tests/lib/zettel/entities/zettel/fixers/test_set_default_id.py` and `uv run pytest tests/lib/zettel/parity/test_rust_python_parity.py -k string_date_without_id` pass, the second with no skip.
- [ ] Docs and changelog: in `docs/source/tools/bim.rst` section "Dates and ids", after the sentence that ends with the example id ``20261117073739`` (line 50), add `A note whose date is not a date gets no default id.` Add the CHANGELOG line from Requirements. (no deps) - Acceptance: `rg -n "gets no default id" docs/source/tools/bim.rst` and `rg -n "no longer fails with \"Invalid date format\"" CHANGELOG.md` each find one line.

## Success Criteria

- The two rewritten fixer tests and `test_string_date_without_id_loads_and_saves_in_both_runtimes` pass; the parity test runs against the rebuilt extension, so a skip is a failure to report.
- Full gate: `uv run pytest`, `uv run mypy src/lib/ src/tools/`, ruff, and `cargo test --manifest-path src/rust/Cargo.toml` pass, with skips reported.
- Ordering: run after `00229-zettel-date-text-parity-v1`, which turns more Python values into strings; that PRD's string parity cases keep a stored id and do not depend on this one.
