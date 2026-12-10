---
design: skip
default_model: sonnet
model_tier_rationale: two small edits to one workflow and one test file, each pinned by a named test
---
# Harden the CI Rust unit-test step

Source: follow-up of PRD 00222-rust-unit-tests-in-ci-v1, review docs/dev/project-management/reviews/00222-rust-unit-tests-in-ci-v1-review-1.md (rows R1, R2, R3, R5; Eve's doubt lens and Bob). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

PRD 00222 added `cargo test --locked --manifest-path src/rust/Cargo.toml` as the last step of the `lint` job in `.github/workflows/test.yml`, pinned by `TestRustUnitTests` in `tests/dev/test_ci_workflow.py`. The review found three gaps:

1. **`--locked` catches nothing there.** The earlier `Install dependencies` step (`uv sync`) runs the hatch build hook. Its maturin call (`hatch_build.py:42-55`) has no `--locked`, so it rewrites a stale `src/rust/Cargo.lock` in place before the cargo step runs. Eve replayed it: on a crate copy with a stale lock, `cargo test --locked` exits 101; after the hook's exact maturin argv, the same command exits 0. So PRD 00222's claim that `--locked` "makes the step fail when Cargo.lock is out of date" does not hold.
2. **The pin test passes when the step is neutered.** These mutations still pass it: step-level `continue-on-error: true`, `working-directory: docs`, `shell: echo {0}`, and job-level `if: false` or `continue-on-error: true` on `lint`.
3. **The `cargo fmt` ban is narrow and silent.** It sits in a test named for another rule, reads only `test.yml` (requirement was "no workflow step"), and gives no reason when it fails.

## Solution

- Move the `Run Rust unit tests` step to directly after the `actions/setup-python` step, before `Install dependencies`. Then `--locked` sees the committed lock before maturin can rewrite it. The pin test already accepts that position (`index > max(toolchain, python)`).
- In `TestRustUnitTests`, replace the `run` and `if` asserts with `assert step == {"name": "Run Rust unit tests", "run": "cargo test --locked --manifest-path src/rust/Cargo.toml"}`, and add `assert not {"if", "continue-on-error"} & jobs["lint"].keys()`.
- Move the `cargo fmt` lines into their own test, `test_no_workflow_runs_cargo_fmt_while_the_crate_has_fmt_drift`, which reads every `.github/workflows/*.yml` and whose assert message names the drift (scanner.rs, fixers.rs, migration).

Rejected alternative: add `--locked` to the maturin call in `hatch_build.py`. That fixes every build path, but it changes local `uv sync` and the publish wheel build too, so it needs its own PRD if wanted.

No CHANGELOG entry: CI-only change.

## Requirements

### Must have
- In job `lint`, step `Run Rust unit tests` comes after the `dtolnay/rust-toolchain` and `actions/setup-python` steps and before the step named `Install dependencies`.
- The pin test fails when the step dict has any key besides `name` and `run`, or when job `lint` has an `if` or `continue-on-error` key.
- A separate test fails when any `.github/workflows/*.yml` step runs `cargo fmt`, with a message naming the fmt drift.
- A test fails when the step comes after `Install dependencies`.

### Nice to have
- None.

## Success Criteria

- `uv run pytest tests/dev/test_ci_workflow.py` passes.
- Each mutation listed in Problem item 2, applied to a scratch copy of the workflow, makes the pin test fail.
- `uv run pytest tests/dev` and `uv run ruff check src tests` pass.
- After the first push of the branch, the `lint` job's `Run Rust unit tests` step reports that all Rust unit tests pass on ubuntu-latest (also closes the Linux-link VERIFY item from the 00222 review).

## Risks

- **Linux link still unproven** until the first CI run (see PRD 00222 Risks). A link failure with undefined `Py*` symbols goes to a new PRD.
