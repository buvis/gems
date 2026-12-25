---
eligibility: test -f docs/dev/project-management/prds/done/00257-bim-create-sections-and-resources-v1.md
design: skip
default_model: sonnet
model_tier_rationale: transcription only - every non-test edit carries its exact final text and each rule has a named failing test; the one trap, a stale Rust extension, is named in its task
---

# bim: project notes keep indentation, and --section names a file it cannot read

Source: PRD 00257 review cycle 1, rows R1, R4 and R13 (`docs/dev/project-management/reviews/00257-bim-create-sections-and-resources-v1-review-1.md`), settled as deferrals in `docs/dev/project-management/reviews/00257-bim-create-sections-and-resources-v1-ledger.json`. Rows R14 and R11 of that review name the same defects as R1 and R4. The `eligibility:` line keeps the PRD on branch `feature/bim-source-links`, where it runs by filename.

## Problem

Three defects around `bim create --section`, each reproduced on 2026-12-13 in a scratch vault.

1. A project note loses the indentation of every section line. The project fixer strips both ends of each line on create, on load and on save. The Python fixer and its Rust twin do the same:

   `src/lib/buvis/pybase/zettel/domain/entities/project/fixers/fix_lists_bullets.py:33`

   `src/rust/src/consistency/fixers.rs:78`

   A plan with nested checklist items or a code block is saved flat: a nested step moves to column 0 and a Python body line loses its four spaces. This is the main use of `--section Plan=FILE` on a project. The loss is older than PRD 00257 (it also hits a hand-edited project note on its next save); `--section` makes it easy to hit.
2. A `--section` file under an unknown home (`Plan=~nosuchuserxyz/plan.md`) ends in a Python traceback (`RuntimeError`: Could not determine home directory) and prints no JSON with `--json`. A file that is not UTF-8 fails with a codec message that does not name the file.
3. The reference docs, the agent skill and the option help say that contact linking touches the body. Since PRD 00257 it also links names in the `--section` texts, and `--no-link-contacts` keeps those texts verbatim too.

## Solution

1. Strip only trailing whitespace in both fixers. The bullet rule stays as it is: a line that starts with `* ` becomes a `- ` bullet.
2. Read each `--section` file through one helper that turns `RuntimeError` and `UnicodeError` into a `ValueError` that names the file. The handler in `_split_create_pairs` already prints a `ValueError` as one error line, or as one JSON error object with `--json`.
3. Correct the doc passages and the help string.

Verified on 2026-12-13: with the Python fixer patched in memory to the text below, `bim create -t project --section Plan=FILE` saves nested items and a code block with their indentation, so no other Python step strips it. The Rust load path still flattens the same file, and the only whole-line trim in `src/rust/src/consistency/` is the one this PRD changes. With the same patch, every test under `tests/lib/zettel` and `tests/tools/bim` that passes today still passes, so no Python test pins the old flattening.

Out of scope: turning an indented `* ` bullet into `- `; the legacy project log migration in `src/rust/src/migration/project.rs`, which trims the log lines it rewrites; restoring indentation that saved notes already lost; the redundant `UnicodeError` in the exception tuple of `_split_create_pairs`.

## Requirements

### Must have
- A project note keeps the leading whitespace of every section line through create, load and save. Trailing whitespace is still removed, and a line that starts with `* ` still becomes a `- ` bullet.
- The Python fixer and the Rust fixer give the same text for the same section.
- `bim create --section NAME=FILE` with a FILE under an unknown home, or a FILE that is not valid UTF-8, exits 1 with one error (one JSON error object with `--json`) that starts with `cannot read --section file FILE: `, prints no traceback and creates no note.
- A missing FILE fails as today; its message already names the path.
- The reference docs, the agent skill and the `--no-link-contacts` help say that contact links cover the `--section` texts and the body.
- `CHANGELOG.md` `[Unreleased]` `### Fixed` gets the two entries given in the Tasks section.

### Nice to have
- none

## Implementation

### Module: python fixer
- **Location**: `src/lib/buvis/pybase/zettel/domain/entities/project/fixers/fix_lists_bullets.py`
- **Responsibility**: normalize list bullets in project sections and leave indentation alone.
- **Exports**: `fix_lists_bullets` (signature unchanged)

In the generator expression of `fix_lists_bullets`, replace `else line.strip()` by `else line.rstrip()`. The bullet branch does not change.

### Module: rust fixer
- **Location**: `src/rust/src/consistency/fixers.rs`
- **Responsibility**: the same rule on the Rust load path.
- **Exports**: `fix_lists_bullets` (signature unchanged)
- New symbols: `test_fix_lists_bullets_keeps_indentation`, `trim_end`

In `fix_lists_bullets`, replace `line.trim().to_string()` by `line.trim_end().to_string()`. The bullet branch does not change. Add this test to the `tests` module of the same file:

```rust
    #[test]
    fn test_fix_lists_bullets_keeps_indentation() {
        let mut data = ZettelData::new();
        data.sections.push((
            "## Plan".to_string(),
            "- a\n  - b\n    detail  \n* c".to_string(),
        ));
        fix_lists_bullets(&mut data);
        assert_eq!(data.sections[0].1, "- a\n  - b\n    detail\n- c");
    }
```

Python runs the Rust code from the built extension module `_core`, an untracked shared library in `src/lib/buvis/pybase/zettel/`. Rebuild it after the Rust edit, or the reload assertion of the round-trip test below keeps failing on the old Rust code. Build a wheel with `python -m maturin build --manifest-path src/rust/Cargo.toml --interpreter <the venv python> --out <a scratch directory> --release --strip`, copy the `_core` shared library out of the wheel over the one in that directory, and on macOS sign the copy with `codesign -f -s -`. In the agent sandbox, set the cargo home and the cargo target directory (the environment variables CARGO_HOME and CARGO_TARGET_DIR) to scratch directories and add `~/.cargo/bin` to PATH, for the build and for `cargo test`.

### Module: section file reader
- **Location**: `src/tools/bim/note_write_cli.py`
- **Responsibility**: read one `--section` file; a bad home or a bad encoding names the file.
- **Exports**: none (module-private helper)
- New symbols: `_read_section_file`

Add this function below `_parse_create_options`:

```python
def _read_section_file(file: str) -> str:
    """Read one --section file as UTF-8; a bad home or encoding names the file."""
    try:
        return Path(file).expanduser().read_text(encoding="utf-8")
    except (RuntimeError, UnicodeError) as exc:
        msg = f"cannot read --section file {file}: {exc}"
        raise ValueError(msg) from exc
```

In `_parse_create_options`, replace `name: Path(file).expanduser().read_text(encoding="utf-8")` by `name: _read_section_file(file)`. An `OSError` (missing file, directory, no permission) passes through as today. In the `--no-link-contacts` option, replace the help string by `"Keep the body and section texts verbatim: do not wikilink known contacts"`.

### Module: fixer test
- **Location**: `tests/lib/zettel/entities/project/test_fix_lists_bullets.py`
- **Responsibility**: pin the indentation rule on the Python fixer.
- **Exports**: none
- New symbols: `test_keeps_indentation_and_strips_trailing_whitespace`

Add to `TestFixListsBullets`: sections `[("## Plan", "- a\n  - b\n    detail  \n* c")]` become `[("## Plan", "- a\n  - b\n    detail\n- c")]`.

### Module: create tests
- **Location**: `tests/tools/bim/test_create_note_sections.py`
- **Responsibility**: pin the indentation rule through a real create, load and save, and pin the file error through the real CLI.
- **Exports**: none
- New symbols: `test_project_section_keeps_indentation_through_save_and_reload`, `test_unreadable_section_file_fails_with_one_error_naming_the_file`

Add to `TestSectionPlacement`:

```python
    def test_project_section_keeps_indentation_through_save_and_reload(self, scratch_vault: ScratchVault) -> None:
        plan = "- [ ] Step one\n  - [ ] Nested step\n\n```python\ndef f():\n    return 1\n```"
        block = f"## Plan\n\n{plan}\n\n## Solution"

        result = project_command(scratch_vault, sections={"Plan": plan}).execute()

        assert block in saved_text(result)
        repo = scratch_vault[1]
        repo.save(repo.find_by_location(result.metadata["path"]))
        assert block in Path(result.metadata["path"]).read_text()
```

The first assertion binds the Python fixer (create). The second binds the Rust fixer: `find_by_location` loads through `_core`.

Add to `TestSectionOption`:

```python
    @pytest.mark.parametrize("as_json", [True, False])
    @pytest.mark.parametrize("file", ["~nosuchuserxyz/plan.md", "latin1.md"])
    def test_unreadable_section_file_fails_with_one_error_naming_the_file(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, file: str, as_json: bool
    ) -> None:
        (tmp_path / "latin1.md").write_bytes(b"caf\xe9 au lait")
        monkeypatch.chdir(tmp_path)
        message = f"cannot read --section file {file}: "
        args = ["-t", "project", "--title", "P", "--section", f"Plan={file}"]
        if as_json:
            args.append("--json")

        with patched_create(tmp_path) as (mock_cmd, _):
            result = runner.invoke(create_note, args, catch_exceptions=False)

        assert result.exit_code == 1
        if as_json:
            assert json.loads(result.output)["error"].startswith(message)
        else:
            assert message in " ".join(result.output.split())
        assert "Traceback" not in result.output
        mock_cmd.assert_not_called()
```

### Module: reference docs
- **Location**: `docs/source/tools/bim.rst`
- **Responsibility**: say where contact links land.
- **Exports**: none

Four word changes, re-wrapping the lines they touch:
- In the `--no-link-contacts` option bullet, replace "keep the body verbatim" by "keep the body and section texts verbatim".
- In "Daily log, contact links and articles", replace "the body's first occurrence of" by "the first occurrence, in the section texts (in the order given) and then in the body, of".
- In the same paragraph, replace "keeps the body verbatim" by "keeps the body and the section texts verbatim".
- In "Scripting contract (v1)", replace "(the wikilinks added to the body)" by "(the wikilinks added to the section texts and the body)".

### Module: agent skill
- **Location**: `src/tools/bim/SKILL.md`
- **Responsibility**: the same statement for agents.
- **Exports**: none

In the bullet that starts "Every create logs the note", replace "in the body: title, multi-word aliases" by "in the section texts and the body: title, multi-word aliases" and re-wrap the bullet.

### Module: changelog
- **Location**: `CHANGELOG.md`
- **Responsibility**: the two user-visible fixes.
- **Exports**: none

### Dependencies
- fixer test, create tests: No dependencies (foundation)
- python fixer, rust fixer: Depends on [fixer test, create tests]
- section file reader: Depends on [create tests]
- reference docs, agent skill, changelog: No dependencies

## Tasks

### Phase 0: Foundation
- [ ] Write the three tests as the "fixer test" and "create tests" Modules give them - Acceptance: `uv run pytest tests/lib/zettel/entities/project/test_fix_lists_bullets.py tests/tools/bim/test_create_note_sections.py -k "keeps_indentation or unreadable_section_file"` collects 6 tests and all 6 fail on today's code.

### Phase 1: Core
- [ ] Change both fixers as their Modules say, add the Rust test, rebuild `_core`, and add to `CHANGELOG.md` `[Unreleased]` `### Fixed` the line `- **bim**: a project note keeps the indentation of nested list items and code blocks; saving it no longer moves every line to the left margin` (depends on: Phase 0) - Acceptance: `uv run pytest tests/lib/zettel/entities/project/test_fix_lists_bullets.py tests/tools/bim/test_create_note_sections.py -k keeps_indentation` passes, and `cargo test --locked --manifest-path src/rust/Cargo.toml fix_lists_bullets` runs 2 tests and both pass. If an existing Rust or parity test asserts that a project section line loses its leading whitespace, change that expected value only and name the test in the build report.
- [ ] Add `_read_section_file`, use it in `_parse_create_options`, change the `--no-link-contacts` help, and add to `CHANGELOG.md` `[Unreleased]` `### Fixed` the line `- **bim**: \`bim create --section\` reports a file under an unknown home or in a wrong encoding as one error that names the file, instead of a traceback` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/bim/test_create_note_sections.py -k TestSectionOption` passes.
- [ ] Make the doc edits of the "reference docs" and "agent skill" Modules - Acceptance: `rg -U --count-matches "section\s+texts" docs/source/tools/bim.rst` prints 4, `rg -U --count-matches "section\s+texts\s+and\s+the\s+body" src/tools/bim/SKILL.md` prints 1, and `uv run sphinx-build -b html -q docs/source docs/build/html` exits 0.

## Success Criteria

- The six tests selected by `-k "keeps_indentation or unreadable_section_file"` and the Rust test `test_fix_lists_bullets_keeps_indentation` pass.
- `rg -n "keeps the indentation of nested list items" CHANGELOG.md` and `rg -n "unknown home or in a wrong encoding" CHANGELOG.md` each find one line under `[Unreleased]`.
- Full gate, once at the end: `uv run pytest -m "bim or lib"`, `uv run ruff check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass.
- Risk: a note that relies on the old flattening (an accidental leading space before a bullet) now keeps that space. Nothing in the repo does; record a user report as a new PRD.
