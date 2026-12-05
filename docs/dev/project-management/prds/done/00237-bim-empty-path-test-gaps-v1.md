---
design: skip
eligibility: "grep -q _reject_empty_path src/tools/bim/settings.py"
default_model: sonnet
model_tier_rationale: Tests only; every assert and its exact text is given, and each test fails loudly when the validator or the error path changes.
---
# Close two test gaps of the bim empty-path-setting fix

Source: review cycle 1 of PRD 00158, rows R2 and R3 (medium, one reviewer each, discarded at the decision gate), `docs/dev/project-management/reviews/00158-empty-path-setting-uses-cwd-v1-review-1.md`. This PRD is a follow-up of 00158 and runs on the branch `bugfix/empty-path-setting`. The eligibility check in the frontmatter keeps it out of every checkout that lacks the 00158 code.

## Problem

PRD 00158 added `_reject_empty_path` to `BimSettings`. Its tests leave two parts of the 00158 contract without a check:

- The contract says the rule holds for a direct `BimSettings(...)` call. No test builds `BimSettings` directly with an empty path.
- The contract says the CLI prints the line `  path_archive: Value error, must not be empty; give a directory, or unset BUVIS_BIM_PATH_ARCHIVE` under `Configuration validation failed:`. The CLI test checks only the two names `path_archive` and `BUVIS_BIM_PATH_ARCHIVE`, so it passes if the heading or the remedy text goes away. The YAML case is checked at the resolver only, not through the CLI (exit code, output, no traceback).

A later change to the validator or to the error formatter can break these parts and keep the suite green.

## Solution

Add two tests and two asserts to `tests/tools/bim/test_settings.py`, in the class `TestBimRejectsEmptyPath`. Change no production code. All new checks pass on the 00158 code; they are pins, not fail-first tests. Each test calls the existing helper `_isolate_env(tmp_path, monkeypatch)` first.

Observed output on the 00158 code (2026-11-29, `CliRunner`, temp HOME), which the asserts below copy:

- Env case: ` ✘ Configuration validation failed:` then `  path_archive: Value error, must not be empty; give a directory, or unset BUVIS_BIM_PATH_ARCHIVE`.
- YAML case with `--config <file>`: ` ✘ Configuration validation failed:` then `  path_daily (<file>): Value error, must not be empty; give a directory, or unset BUVIS_BIM_PATH_DAILY`. The line is not wrapped for a long temp path.
- Direct call `BimSettings(path_archive="  ")`: `pydantic.ValidationError` whose text holds `path_archive` and `must not be empty; give a directory, or unset BUVIS_BIM_PATH_ARCHIVE`.

## Requirements

### Must have
- `test_rejects_an_empty_path_in_direct_construction`: parametrized over the five fields `path_zettelkasten`, `path_archive`, `path_projects`, `path_daily`, `path_articles` and the values `""` and `"  "`. `BimSettings(**{field: value})` raises `pydantic.ValidationError`. The text of the error holds the field name, `must not be empty` and `BUVIS_BIM_<FIELD>` (field name in upper case).
- `test_empty_path_variable_stops_bim_before_the_command_runs` gains two asserts and loses none: `"Configuration validation failed:" in result.output`, and `"  path_archive: Value error, must not be empty; give a directory, or unset BUVIS_BIM_PATH_ARCHIVE" in result.output`.
- `test_empty_path_in_yaml_stops_bim_before_the_command_runs`: a vault directory with one note, a second empty directory as the working directory, and a config file in `tmp_path` with the two lines `path_zettelkasten: "<vault>"` and `path_daily: ""`. Run `CliRunner().invoke(cli, ["--config", str(config_file), "archive", str(note)])`. Assert `exit_code == 1`, the output holds `Configuration validation failed:`, `path_daily`, `str(config_file)` and `must not be empty; give a directory, or unset BUVIS_BIM_PATH_DAILY`, the output does not hold `Traceback`, the note still exists, and the working directory is still empty.
- No file under `src/` changes.

### Nice to have
- None.

## Implementation

### Module: bim empty-path tests
- **Location**: tests/tools/bim/test_settings.py
- **Responsibility**: Pin the direct-construction rule and the exact CLI diagnostics of the empty-path validator.
- **Exports**: none
- New symbols: `test_rejects_an_empty_path_in_direct_construction`, `test_empty_path_in_yaml_stops_bim_before_the_command_runs`

### Dependencies
- bim empty-path tests: No dependencies (foundation). The 00158 code must be present; the eligibility check enforces it.

## Tasks

### Phase 0: Tests
- [ ] Add `test_rejects_an_empty_path_in_direct_construction` to `TestBimRejectsEmptyPath` in `tests/tools/bim/test_settings.py` - Acceptance: `uv run pytest tests/tools/bim/test_settings.py -k "direct_construction"` passes and selects at least one test.
- [ ] Add the two asserts to `test_empty_path_variable_stops_bim_before_the_command_runs`. Premise: the test exists once in the file; re-check with `rg -c "def test_empty_path_variable_stops_bim_before_the_command_runs" tests/tools/bim/test_settings.py` (expected `1`); if the count differs, skip this task and report. Remove no existing assert - Acceptance: `rg -n "Configuration validation failed:" tests/tools/bim/test_settings.py` prints a match, and `uv run pytest tests/tools/bim/test_settings.py -k "empty_path_variable_stops"` passes.
- [ ] Add `test_empty_path_in_yaml_stops_bim_before_the_command_runs` to `TestBimRejectsEmptyPath` - Acceptance: `uv run pytest tests/tools/bim/test_settings.py -k "in_yaml_stops"` passes and selects at least one test.

## Success Criteria

- `uv run pytest tests/tools/bim/test_settings.py` passes; `git diff --stat` for this PRD names no file under `src/`; the project's full test gate (`uv run pytest`) passes.
