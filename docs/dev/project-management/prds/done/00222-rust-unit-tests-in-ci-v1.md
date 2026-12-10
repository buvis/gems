---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: transcription only - exact workflow step and test text given; a wrong edit fails the named test
---
# Run the Rust unit tests in CI

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (design doc docs/dev/project-management/designs/00165-bim-naive-timezone-v1-design.md, "Risks & edge cases"; the zone and cache tests of 00165 live in the Rust crate). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

The Rust crate `src/rust` (the `_core` extension) has 81 unit tests, among them the zone tests (`parser::naive_front_matter_tests`) and the cache tests (`scanner::cache_zone_tests`) that PRD 00165 added. No workflow runs them. `.github/workflows/test.yml` installs the Rust toolchain in `lint`, `lib` and `tools`, but only so that `uv sync` can build `_core` through maturin; no step runs `cargo test`. `publish.yml`, `deploy-docs.yml` and `update-snapshots.yml` do not either. So a change that breaks a Rust unit test passes CI, as long as the Python parity tests do not happen to cover the same case.

## Solution

Add one step, `Run Rust unit tests`, as the last step of the `lint` job. Reasons for that job: it runs once on `ubuntu-latest` (no 10-cell matrix, no macOS queue), it runs on every push and pull request whatever paths changed, and it already has both things `cargo test` needs: the `dtolnay/rust-toolchain` step, and `actions/setup-python` (the `pyo3-ffi` build script asks a Python interpreter for its config). A failure there turns `lint` red, and the `test` gate already fails on a red `lint`, so no gate change is needed. A separate job would add a gate input and new `TestGate` cases for no gain. `--locked` makes the step fail when `src/rust/Cargo.lock` is out of date, instead of resolving new versions in CI. `cargo fmt --check` is NOT added: the crate has older fmt drift (scanner.rs, fixers.rs, migration), so it is no gate.

Evidence, 2026-11-29: `cargo test --locked --manifest-path src/rust/Cargo.toml` on a clean export of HEAD runs 81 tests, all pass, in about 4 s of build plus 0.01 s of tests (macOS, warm registry). `nm -u` on the test binary lists no `Py*` symbol: the tests reference no Python API, so the binary links although the `extension-module` feature does not link libpython.

Pin the step with a Python test in `tests/dev/test_ci_workflow.py`, which `lint` already runs (`pytest tests/dev`). No CHANGELOG entry: CI-only change, no user-visible effect.

## Requirements

### Must have
- The `lint` job in `.github/workflows/test.yml` ends with a step named `Run Rust unit tests` that runs exactly `cargo test --locked --manifest-path src/rust/Cargo.toml`, with no `if:` key, after the Rust toolchain and the Python setup steps.
- No workflow step runs `cargo fmt`.
- A test in `tests/dev/test_ci_workflow.py` fails when the step is missing, changed, conditional or placed before the toolchain or Python setup.

### Nice to have
- None.

## Implementation

### Module: ci-workflow
- **Location**: `.github/workflows/test.yml`
- **Responsibility**: Run the Rust unit tests once per CI run.
- **Exports**: step "Run Rust unit tests" in job `lint`

### Module: ci-workflow-tests
- **Location**: `tests/dev/test_ci_workflow.py`
- **Responsibility**: Pin that the `lint` job runs the Rust unit tests.
- **Exports**: `TestRustUnitTests`
New symbols: `TestRustUnitTests`, `test_lint_job_runs_cargo_test_after_toolchain_and_python`

### Dependencies
- ci-workflow-tests: No dependencies (foundation)
- ci-workflow: Depends on [ci-workflow-tests]

## Tasks

### Phase 0: Foundation
- [ ] Add the class below to the end of `tests/dev/test_ci_workflow.py`, using its existing `WORKFLOW` and `yaml` names - Acceptance: `uv run pytest tests/dev/test_ci_workflow.py -k test_lint_job_runs_cargo_test_after_toolchain_and_python` fails on the current tree (no such step, `StopIteration`).

```python
class TestRustUnitTests:
    def test_lint_job_runs_cargo_test_after_toolchain_and_python(self):
        jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]
        steps = jobs["lint"]["steps"]
        uses = [step.get("uses", "") for step in steps]
        toolchain = next(i for i, use in enumerate(uses) if use.startswith("dtolnay/rust-toolchain@"))
        python = next(i for i, use in enumerate(uses) if use.startswith("actions/setup-python@"))
        index, step = next((i, step) for i, step in enumerate(steps) if step.get("name") == "Run Rust unit tests")
        assert step["run"] == "cargo test --locked --manifest-path src/rust/Cargo.toml"
        assert "if" not in step
        assert index > max(toolchain, python)
        assert (WORKFLOW.parents[2] / "src/rust/Cargo.lock").is_file()
        runs = [step.get("run", "") for job in jobs.values() for step in job.get("steps", [])]
        assert not any("cargo fmt" in run for run in runs)
```

### Phase 1: Core
- [ ] In `.github/workflows/test.yml`, `lint` job, add these lines after the `Run development tooling tests` step (after the line `        run: uv run --no-sync pytest tests/dev`), with one blank line before them, at the same indent as the other `lint` steps. Change nothing else in the file. (depends on: Phase 0) - Acceptance: `uv run pytest tests/dev/test_ci_workflow.py` passes, and `python3 docs/dev/tmp/cargo_run.py test --locked --manifest-path src/rust/Cargo.toml` reports `test result: ok` when `docs/dev/tmp/cargo_run.py` exists (local Seatbelt runner; without it run `cargo test --locked --manifest-path src/rust/Cargo.toml` directly).

```yaml
      - name: Run Rust unit tests
        run: cargo test --locked --manifest-path src/rust/Cargo.toml
```

## Success Criteria

- `uv run pytest tests/dev/test_ci_workflow.py` passes, including `test_lint_job_runs_cargo_test_after_toolchain_and_python`.
- `rg -n "cargo test --locked --manifest-path src/rust/Cargo.toml" .github/workflows/test.yml` prints one line, and `rg -n "cargo fmt" .github/workflows` prints nothing.
- `cargo test --locked --manifest-path src/rust/Cargo.toml` passes locally.
- Full gate at the end: `uv run pytest tests/dev` and `uv run ruff check src tests` pass.

## Risks

- **Same test file as the sibling draft `00223-bim-frontend-tests-in-ci-v1.md`**: both append one class to the end of `tests/dev/test_ci_workflow.py` and both edit `.github/workflows/test.yml` (that draft the `frontend` job, this one the `lint` job). The hunks do not overlap in the workflow. In the test file the second PRD to run meets an append-at-end conflict: keep both classes. Either order works; neither class reads the other's job.
- **Linux link not proven locally**: the evidence above is from macOS (no Docker in the sandbox). The test binary references no `Py*` symbol there, and Linux links with section garbage collection the same way, so the link is expected to work. If the first CI run fails to link with undefined `Py*` symbols, the fix belongs in a new PRD (make `extension-module` an optional default feature that maturin enables), not in this one.
- **The step goes red on any failing Rust test**: on 2026-11-29 the working tree of this branch held an uncommitted edit of `src/rust/src/types.rs` under which 12 `parser::naive_front_matter_tests` fail; committed HEAD passes all 81. That is the point of the step, but the first run after it lands shows whatever state the crate is in.
- **CI time**: a cold debug build of the crate and its dependencies adds about one minute to `lint` (estimate; no cache step is added, to keep the change small).
