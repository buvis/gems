# CI audit covers the docs group

Status: processed, specced as PRD 00279. Recorded 2026-12-25.

## Idea (follow-up item of the PR 374 and PR 375 session)

docutils 0.22.4 has two CVEs in the `docs` group, which CI does not audit. No issue records this gap yet.

Points found in that session (2026-12-24 and 2026-12-25):

- The `lint` job installs `--all-extras --group test --group dev`, then runs pip-audit on that environment. The `docs` group is not installed, so its packages are never audited.
- docutils 0.22.4 has CVE-2026-144963 (high, LaTeX writer) and CVE-2026-144966 (medium, HTML writer). Both are fixed in 0.23.1.
- Only Sphinx and sphinx-rtd-theme pull docutils in, and only the `docs` group uses them.
