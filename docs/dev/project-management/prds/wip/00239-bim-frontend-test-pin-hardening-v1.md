---
design: skip
default_model: sonnet
model_tier_rationale: one test-file edit with exact assertion text, pinned by a named test
---
# Pin that the BIM frontend test script runs real tests

Source: follow-up of PRD 00223-bim-frontend-tests-in-ci-v1, review docs/dev/project-management/reviews/00223-bim-frontend-tests-in-ci-v1-review-1.md (Eve's MEDIUM row, Bob's LOW row on the same gap). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

PRD 00223 made the `frontend` job run `npm test` for BIM, through the script `"test": "node --test 'src/**/*.test.mjs'"`. Its pin, `TestFrontendJob.test_every_frontend_package_runs_npm_test` in `tests/dev/test_ci_workflow.py`, only asserts that each matrix `package.json` has a `test` key. Two gaps stay open:

1. `node --test` over a glob that matches nothing prints `tests 0` and exits 0 (Eve ran it on Node 26.13.1). So renaming `date-widget.test.mjs` to `.test.js`, moving it out of `src/`, or a typo in the glob keeps CI and `pytest tests/dev` green while the widget test no longer runs, which is the failure PRD 00223 set out to close.
2. A no-op script such as `"test": "true"` also passes the pin. PRD 00223 Must-have 1 ("gains exactly ...") is unpinned.

## Solution

Add one test to `TestFrontendJob` that pins the BIM script's exact value and that its glob selects at least one file.

No CHANGELOG entry: test tooling only.

## Requirements

### Must have
- A test fails when the BIM frontend `scripts.test` is anything but `node --test 'src/**/*.test.mjs'`.
- The same test fails when no `*.test.mjs` file exists under `src/tools/bim/commands/serve/frontend/src`.

### Nice to have
- None.

## Tasks

### Phase 0: Foundation
- [ ] Add this method to the end of class `TestFrontendJob` in `tests/dev/test_ci_workflow.py` - Acceptance: `uv run pytest tests/dev/test_ci_workflow.py -k test_bim_test_script_selects_widget_tests` passes; changing the script value or the glob suffix in a scratch copy makes it fail. Exact text:

```python
    def test_bim_test_script_selects_widget_tests(self):
        frontend = WORKFLOW.parents[2] / "src/tools/bim/commands/serve/frontend"
        scripts = json.loads((frontend / "package.json").read_text())["scripts"]
        assert scripts["test"] == "node --test 'src/**/*.test.mjs'"
        assert list((frontend / "src").rglob("*.test.mjs")), "BIM npm test would run zero tests"
```

## Success Criteria

- `uv run pytest tests/dev/test_ci_workflow.py` passes.
- `uv run pytest tests/dev` and `uv run ruff check src tests` pass.
- After the PR to master opens, the `frontend (bim)` job log for step "Test frontend" shows `tests 2`, `pass 2`, `fail 0` (closes Eve's VERIFY row from the 00223 review: a green check alone does not prove tests ran).

## Risks

- Windows `cmd` passes the single quotes through, so the glob matches nothing there. Out of scope: the `frontend` job is ubuntu-only and no workflow runs `npm test` on Windows (Eve's KNOWN row).
