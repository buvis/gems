# 00238 build replay record

Scratch copies only; the tracked workflow was not mutated. Script: `docs/dev/tmp/replay_00238.py` and `replay_00238_extra.py` (untracked). Each run copies the committed `tests/dev/test_ci_workflow.py` plus a mutated `test.yml` into a temp dir and runs `pytest -k TestRustUnitTests`.

## Problem item 2 mutations (all five fail the pin test)

| Mutation | Result |
|---|---|
| step `continue-on-error: true` | exit 1, 1 failed, 1 passed |
| step `working-directory: docs` | exit 1, 1 failed, 1 passed |
| step `shell: echo {0}` | exit 1, 1 failed, 1 passed |
| job `lint` `if: false` | exit 1, 1 failed, 1 passed |
| job `lint` `continue-on-error: true` | exit 1, 1 failed, 1 passed |
| unmutated control | exit 0, 2 passed |

## Ordering and fmt coverage

- Step moved after `Install dependencies`: `test_lint_job_runs_cargo_test_after_toolchain_and_python_before_install` fails.
- `cargo fmt --check` step in a second workflow file: `test_no_workflow_runs_cargo_fmt_while_the_crate_has_fmt_drift` fails.
- Fail-first on the real tree: with tests committed (d3c8d8de) and workflow unmoved, the order assert failed (`9 < 4`); after cb923bd8 the file passes 30/30.

## Verification

- `uv run pytest tests/dev`: 91 passed.
- `uv run ruff check src tests`: passed.
- Linux CI `Run Rust unit tests` (`81 passed`): post-push item for the outer controller; not run here.
- Not run: full pytest suite (PRD scope is `tests/dev`).
- Gates skipped by rule: Tess (test-only/config-only), Devon (sonnet/haiku tier), per-task review (test-only; haiku), deslop (test-only/trivial).
