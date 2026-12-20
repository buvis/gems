---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: transcription only - exact workflow, script and test text given; a wrong edit fails the named test
---
# Run the BIM frontend tests in CI

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (design doc docs/dev/project-management/designs/00165-bim-naive-timezone-v1-design.md, "Risks & edge cases"). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

PRD 00165 added the BIM widget test `src/tools/bim/commands/serve/frontend/src/lib/components/widgets/date-widget.test.mjs`. It guards the serve date shown in the edit form. CI never runs it. The `frontend` job in `.github/workflows/test.yml` builds both frontends, but its "Test frontend" step carries `if: matrix.tool == 'postup'`, and the BIM `package.json` has no `test` script. So a change that breaks the date widget passes CI.

## Solution

Give the BIM frontend a `test` script that runs Node's built-in test runner over every `*.test.mjs` file under `src/`. The test needs no new dependency: it compiles the component with `svelte/compiler` and renders it with `svelte/server`, both from the existing `svelte` dev dependency. Drop the postup-only condition from the workflow step, so every frontend in the matrix runs `npm test`. Pin both facts with a Python test in `tests/dev/test_ci_workflow.py`, which the `lint` job already runs (`pytest tests/dev`). The glob is quoted so Node expands it, not `sh`; Node 26.13 (the CI version) supports test globs. Verified locally on 2026-11-29: `node --test "src/**/*.test.mjs"` runs both widget tests and passes.

No CHANGELOG entry: the change is CI and test tooling only, with no user-visible effect.

## Requirements

### Must have
- The BIM frontend `package.json` `scripts` gains exactly `"test": "node --test 'src/**/*.test.mjs'"`.
- The `frontend` job step named "Test frontend" has no `if:` key and runs `npm test` for every matrix entry.
- The stale comment above that step is removed.
- A test in `tests/dev/test_ci_workflow.py` fails when any frontend in the matrix lacks a `test` script or when the step is conditional again.

### Nice to have
- None.

## Implementation

### Module: bim-frontend-package
- **Location**: `src/tools/bim/commands/serve/frontend/package.json`
- **Responsibility**: Declare the frontend test command.
- **Exports**: npm script `test`

### Module: ci-workflow
- **Location**: `.github/workflows/test.yml`
- **Responsibility**: Run every frontend's tests in the `frontend` job.
- **Exports**: step "Test frontend"

### Module: ci-workflow-tests
- **Location**: `tests/dev/test_ci_workflow.py`
- **Responsibility**: Pin that every frontend in the matrix runs its test script.
- **Exports**: `TestFrontendJob`
New symbols: `TestFrontendJob`, `test_every_frontend_package_runs_npm_test`

### Dependencies
- bim-frontend-package: No dependencies (foundation)
- ci-workflow: Depends on [bim-frontend-package]
- ci-workflow-tests: Depends on [bim-frontend-package, ci-workflow]

## Tasks

### Phase 0: Foundation
- [ ] Add a class to the end of `tests/dev/test_ci_workflow.py`, using its existing `WORKFLOW`, `json` and `yaml` names - Acceptance: `uv run pytest tests/dev/test_ci_workflow.py -k test_every_frontend_package_runs_npm_test` fails on the current tree (step is conditional, BIM has no script). Exact text:

```python
class TestFrontendJob:
    def test_every_frontend_package_runs_npm_test(self):
        job = yaml.safe_load(WORKFLOW.read_text())["jobs"]["frontend"]
        step = next(step for step in job["steps"] if step.get("name") == "Test frontend")
        assert "if" not in step
        assert step["run"] == "npm test"
        root = WORKFLOW.parents[2]
        for entry in job["strategy"]["matrix"]["include"]:
            package = json.loads((root / entry["directory"] / "package.json").read_text())
            assert "test" in package["scripts"], entry["tool"]
```

### Phase 1: Core
- [ ] In `src/tools/bim/commands/serve/frontend/package.json`, add `"test": "node --test 'src/**/*.test.mjs'"` as the last entry of `scripts`, after `"preview": "vite preview"` (add the comma after the preview line). Change nothing else in the file; do not touch `package-lock.json`. (depends on: Phase 0) - Acceptance: `npm --prefix src/tools/bim/commands/serve/frontend test` reports `pass 2` and `fail 0` after `npm --prefix src/tools/bim/commands/serve/frontend ci`.
- [ ] In `.github/workflows/test.yml`, `frontend` job, replace the four lines starting at the comment `# BIM has no frontend test suite yet; postup's component tests use jsdom.` with exactly these two lines at the same indent (depends on: Phase 1 task 1) - Acceptance: `uv run pytest tests/dev/test_ci_workflow.py -k test_every_frontend_package_runs_npm_test` passes.

```yaml
      - name: Test frontend
        run: npm test
```

## Success Criteria

- `uv run pytest tests/dev/test_ci_workflow.py` passes, including `test_every_frontend_package_runs_npm_test`.
- `npm --prefix src/tools/bim/commands/serve/frontend test` runs `date_widget_shows_configured_calendar_date` and `date_widget_shows_utc_calendar_date_for_unlocalized_value`, and both pass.
- `rg -n "matrix.tool == 'postup'" .github/workflows/test.yml` finds nothing.
- Full gate at the end: `uv run pytest` and `uv run mypy src/lib/ src/tools/` pass.
