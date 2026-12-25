# Discovery: CI audit covers the docs group

## Classification
Depth: minimal | Date: 2026-12-25

Source: `idea.md` beside this file.

## Problem

The dependency audit in CI does not see the packages of the `docs` group, because the `lint` job does not install that group. Two docutils CVEs, public since 2026-12-04, were found by hand on 2026-12-24 and not by CI. The docs deploy job installs these packages and has write access to the repository.

## Requirements

### Must have
- The `lint` job audits the packages of the `docs` group.
- The locked docutils version for the Python version of the `lint` job has no known CVE.
- A test fails when the `docs` group is removed from the audited environment.

### Out of scope
- docutils for Python 3.11 and 3.12. Sphinx 9.0.4 and 9.1.1, the versions that the new lock selects there, require `docutils<0.23`. No upgrade path exists. CI audits and deploys the docs on Python 3.15 only.
- The Pillow entry in `tools/lib/audit/pip-audit-ignores.toml` (CVE-2026-137940). The staleness guard owns it.
- An audit of the npm or Cargo dependencies.

## Success Criteria
- pip-audit on the CI install set plus the `docs` group reports no vulnerability that is not in the ignore file.

## Discovery Log

Input was sufficiently clear - no questions needed. Answers that the evidence gave:

- **Can docutils be upgraded?** Yes. Trial on 2026-12-25 on `73206bfe`: `uv lock --upgrade-package docutils --upgrade-package sphinx-rtd-theme` gives docutils 0.23.2 (Python 3.13 and later) and sphinx-rtd-theme 3.1.1. The theme upgrade is necessary, because 3.1.0 requires `docutils<0.23`.
- **Does that clear the audit?** Yes. pip-audit on Python 3.15, on the exported CI set plus `docs`: the old lock gives the two docutils CVEs, the new lock gives none.
- **Does an open PR do this?** Partly. The Renovate lock file maintenance PR (#367) brings the same docutils versions, but it does not add the group to the audit.
