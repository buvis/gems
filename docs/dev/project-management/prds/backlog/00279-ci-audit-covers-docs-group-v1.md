---
catchup: skip
design: skip
default_model: sonnet
model_tier_rationale: transcription only - exact workflow line, lock command and test text given
---

# CI audit covers the docs group

Source: `docs/dev/project-management/intake/processed/00279-ci-audit-covers-docs-group/discovery.md`
Scope: repo

## Problem

The `lint` job runs pip-audit on an environment without the `docs` dependency group, so CI never audits Sphinx, its theme or docutils. docutils 0.22.4 has CVE-2026-144963 (high) and CVE-2026-144966 (medium), public since 2026-12-04 and fixed in 0.23.1. CI did not report them. The docs deploy job installs these packages and has write access to the repository.

## Solution

Install the `docs` group in the `lint` job, so that the existing audit steps cover it. Upgrade docutils in `uv.lock` in the same change, because the audit fails without the upgrade.

## Requirements

### Must have
- The `lint` job installs the `docs` group before the step "Audit dependencies".
- On Python 3.15, `uv.lock` selects a docutils version of 0.23.1 or later.
- A test fails when the `docs` group is missing from the install step.

### Out of scope
- docutils on Python 3.11 and 3.12: the Sphinx versions for them require `docutils<0.23`. CI audits and deploys the docs on Python 3.15 only.
- The ignore entry for CVE-2026-137940 (Pillow). The staleness guard owns it.

## Implementation

### Repository Structure

```text
.github/workflows/test.yml       # lint job: install the docs group
uv.lock                          # docutils and sphinx-rtd-theme upgrade
tests/dev/test_ci_workflow.py    # test for the install step
```

### Module: lint job
- **Location**: `.github/workflows/test.yml`
- **Responsibility**: install the audited environment. The step "Install dependencies" of the `lint` job becomes `uv sync --locked --all-extras --group test --group dev --group docs`. No other job changes.

### Module: lock file
- **Location**: `uv.lock`
- **Responsibility**: select a fixed docutils. Change it with `uv lock --upgrade-package docutils --upgrade-package sphinx-rtd-theme` only. The theme must move too: 3.1.0 requires `docutils<0.23`.

### Module: workflow test
- **Location**: `tests/dev/test_ci_workflow.py`
- **Responsibility**: pin the audited groups
- **New symbols**: `TestDependencyAudit`, `test_lint_job_installs_every_dependency_group_before_the_audit`

### Dependencies
- lock file: No dependencies (foundation)
- lint job: Depends on [lock file]
- workflow test: Depends on [lint job]

## Tasks

### Phase 0: Foundation
- [ ] Upgrade docutils in `uv.lock` with the command of the lock file module. Premise: on Python 3.15, `uv.lock` still selects docutils below 0.23.1. Check it again first: when another change (for example the Renovate lock file maintenance PR) did the upgrade, skip this task and report it. Acceptance: `uv lock --check` exits 0 and `rg -A 1 '^name = "docutils"' uv.lock` shows a version of 0.23.1 or later.

### Phase 1: Core
- [ ] Add `--group docs` to the step "Install dependencies" of the `lint` job in `.github/workflows/test.yml` (depends on: Phase 0). Add class `TestDependencyAudit` to `tests/dev/test_ci_workflow.py` with the test `test_lint_job_installs_every_dependency_group_before_the_audit`. The test reads the group names from `[dependency-groups]` in `pyproject.toml` and asserts that the install step has `--group <name>` for each one, and that the install step comes before the step "Audit dependencies". Acceptance: `uv run pytest tests/dev/test_ci_workflow.py -k TestDependencyAudit` passes, and it fails when `--group docs` is removed.

## Success Criteria

- `uv export --locked --all-extras --group test --group dev --group docs --no-hashes --no-emit-project --output-file <temporary file>`, then `uv run pip-audit --no-deps --disable-pip -r <temporary file>` with the flags from `python tools/lib/check_audit_ignores.py --print-ignore-flags`, on Python 3.15: exit 0.
- `uv run sphinx-build -b html docs/source <temporary directory>` exits 0 with the new docutils and theme.
- `uv run pytest tests/dev` passes.
- No CHANGELOG entry: the change is CI and development dependencies only.
