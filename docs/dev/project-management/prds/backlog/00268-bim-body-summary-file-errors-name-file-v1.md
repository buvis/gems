---
catchup: skip
design: skip
rework_cap: 2
eligibility: rg -q _read_section_file src/tools/bim/note_write_cli.py
default_model: sonnet
model_tier_rationale: transcription only - exact final text given for every edit, additive tests that fail on today's code
---

# bim create: --body-file and --summary-file errors name the file

Source: `docs/dev/project-management/reviews/00262-bim-project-indentation-and-section-file-errors-v1-review-1.md` (finding R3), draft `docs/dev/tmp/discovery-body-summary-file-errors-name-file.md`
Scope: worktree feature/bim-source-links

## Problem

PRD 00262 made `bim create --section Name=file` report a file under an unknown home or in a wrong encoding as one error that names the file. `--body-file` and `--summary-file` read their file through `_read_create_input` (`src/tools/bim/note_write_cli.py`), which has the same two failures with no file name. A Latin-1 file gives `'utf-8' codec can't decode byte 0xe9 in position 3: invalid continuation byte`. A path like `~nosuchuserxyz/body.md` gives `Could not determine home directory.`. The caller prints one error line, so there is no traceback, but the user cannot tell which of the two files failed. A missing file or a directory already names the file, because `OSError` text carries the path.

## Solution

Give the 00262 reader an `option` argument so that it words the error for any file option, and make `_read_create_input` use it. The `--body-file -` (stdin) path and the `OSError` pass-through stay as they are.

## Requirements

### Must have

- `bim create --body-file F` and `bim create --summary-file F`, where `F` is not UTF-8 text or starts with an unknown `~user`, fail with exit code 1 and one error that starts with `cannot read --body-file F: ` or `cannot read --summary-file F: `. In `--json` mode the error is the `error` value of the one JSON object. No traceback, and the create command is not run.
- `bim create --section` keeps the message `cannot read --section file F: `.
- A missing file, a directory or a file without permission keeps its current `OSError` text.
- `--body-file -` still reads stdin.

### Nice to have

- None.

## Implementation

### Module: bim create input reader

- **Location**: `src/tools/bim/note_write_cli.py`
- **Responsibility**: read the `--section`, `--body-file` and `--summary-file` files, and word a read error so that it names the option and the file.
- **Exports**: `_read_section_file(file, option="--section file")`, `_read_create_input(path, *, stdin=False, option="--body-file")`

Premise: `_read_section_file` today has the signature `_read_section_file(file: str) -> str`, and its message is built as `f"cannot read --section file {file}: {exc}"`; `_read_create_input` today ends in `Path(path).expanduser().read_text(encoding="utf-8") if path is not None else None`, and `_dispatch_create` catches `(OSError, UnicodeError, RuntimeError)` around the two calls. Re-check these three facts with `rg -n "_read_section_file|_read_create_input|except \(OSError" src/tools/bim/note_write_cli.py` before editing. A fact that no longer holds means skip the edit and report it.

Exact edits:

- `_read_section_file`: change the signature to `def _read_section_file(file: str, option: str = "--section file") -> str:` and the message to `msg = f"cannot read {option} {file}: {exc}"`. Change the docstring first line to `"""Read one option file as UTF-8; a bad home or encoding names the option and the file."""`. The `--section` message stays byte-identical (`cannot read --section file F: `) because `option` defaults to `--section file`. The two new callers pass `--body-file` and `--summary-file`, so their messages read `cannot read --body-file F: ` and `cannot read --summary-file F: `.
- `_read_create_input`: replace its body by

```python
def _read_create_input(path: str | None, *, stdin: bool = False, option: str = "--body-file") -> str | None:
    if path is None:
        return None
    if stdin and path == "-":
        return sys.stdin.read()
    return _read_section_file(path, option)
```

- In `_dispatch_create`, call `_read_create_input(body_file, stdin=True, option="--body-file")` and `_read_create_input(summary_file, option="--summary-file")`, and change the `except (OSError, UnicodeError, RuntimeError) as exc:` line to `except (OSError, ValueError, RuntimeError) as exc:`. `ValueError` is the type `_read_section_file` raises, and `UnicodeError` is a subclass of it, so no case is lost.

New symbols: none.

### Module: create tests

- **Location**: `tests/tools/bim/test_create_note_sections.py`
- **Responsibility**: pin the new error text.
- **Exports**: `TestInputFileErrors`

New symbols: `TestInputFileErrors`

Add to the end of the file, using the helpers the file already imports and defines (`CliRunner`, `create_note`, `patched_create`, `json`, `pytest`, `Path`):

```python
class TestInputFileErrors:
    @pytest.mark.parametrize("as_json", [True, False])
    @pytest.mark.parametrize("file", ["~nosuchuserxyz/in.md", "latin1.md"])
    @pytest.mark.parametrize("option", ["--body-file", "--summary-file"])
    def test_unreadable_input_file_fails_with_one_error_naming_the_file(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, option: str, file: str, as_json: bool
    ) -> None:
        (tmp_path / "latin1.md").write_bytes(b"caf\xe9 au lait")
        monkeypatch.chdir(tmp_path)
        message = f"cannot read {option} {file}: "
        args = ["-t", "article", "--title", "A", option, file]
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

### Module: changelog

- **Location**: `CHANGELOG.md`
- **Responsibility**: record the fix.
- **Exports**: none

Add under `## [Unreleased]` `### Fixed` the line: ``- **bim**: `bim create --body-file` and `--summary-file` report a file under an unknown home or in a wrong encoding as one error that names the file``

### Dependencies

- bim create input reader: no dependencies (foundation)
- create tests: depends on [bim create input reader]
- changelog: no dependencies

## Tasks

### Phase 0: Tests first

- [ ] Add the new test class to `tests/tools/bim/test_create_note_sections.py` exactly as given - `uv run pytest tests/tools/bim/test_create_note_sections.py -k test_unreadable_input_file_fails_with_one_error_naming_the_file` collects 8 tests and all 8 fail on today's code.

### Phase 1: Core

- [ ] Make the three edits of "Module: bim create input reader" and add the changelog line (depends on: Phase 0) - `uv run pytest tests/tools/bim/test_create_note_sections.py -k "test_unreadable_input_file_fails_with_one_error_naming_the_file or test_unreadable_section_file_fails_with_one_error_naming_the_file"` passes, 12 tests.

## Success Criteria

- `uv run pytest tests/tools/bim/test_create_note_sections.py` passes.
- `uv run ruff check src/tools/bim/note_write_cli.py tests/tools/bim/test_create_note_sections.py` and `uv run mypy src/tools/` exit 0.
- `rg -c "cannot read" src/tools/bim/note_write_cli.py` prints 1.
