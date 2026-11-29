# Decision Audit Log: 00152-bim-tiromex-mirrors-v1

PRD: `00152-bim-tiromex-mirrors-v1.md`
Started: 2026-11-29T13:26:45Z
Completed: 2026-11-29T13:26:45Z
Autonomous: 11  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: argument 00152 matched two backlog PRDs, and 00152's eligibility line requires 86b758d9 as an ancestor of master and HEAD, which never holds because PR #275 was squash-merged as c570e042

**Choice**: selected 00152-bim-tiromex-mirrors-v1.md (this branch's tiromex series); proceeded because c570e042 is in HEAD and the 00122 machine-local loader exists in configuration/loader.py

**Rationale**: the eligibility intent (00122 loader merged into master and this checkout) is met; the archive bug PRD came from the master merge

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: design 00152: approach and review outcome

**Choice**: chose shared stdlib mirrors.py (MirrorRoots, parse_citation, write_target), new shared/git_commit.py (exact-path, single-call --pathspec-from-file commits under bim identity), article creation into the git mirror via CommandCreateNote, and a three-phase CommandMigrateArticles (copy+mirror commit, repoint+vault commit, remove originals) with kept_links protecting originals linked from archived or skipped notes. 3 dispatches, 5 blockers fixed, 0 open; NB1-NB22 and Q1-Q6 left in the Review log for the planner

**Rationale**: codex could not start under the Seatbelt profile (sandbox_apply refused), so dispatches 2 and 3 used Claude fallback reviewers per the skill

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: Blank `path_articles` or `path_archive` reaches the serve migrate action as the server's cwd: `serve_cli` turns "" into "." (`str(Path("").expanduser())`) and into the resolved cwd, so the `handle_migrate_articles` "path_articles is not configured" guard and the "empty path_archive is unreadable, never ." rule never fire; a `dry_run=false` request would walk cwd and copy every regular file into the mirror. The CLI handler checks the raw string and is safe. Pass None for a blank value in `serve_cli` (or check blank in the handler) and add a test.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: Either-or hedge assertion `reasons[str(s.note("untracked.md"))] in {"note is not tracked", "note has uncommitted changes"}`: `_note_skip` returns "note is not tracked" deterministically for an untracked note, so the hedge lets a wrong reason pass. Pin the single reason.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: A dot-directory under the legacy root (e.g. `.Trash`) makes `_entry_skip` skip every contained file individually, adding one "hidden file; not moved" line per file to the report; prune such directories once instead.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: The `[Unreleased]` "Fixed" entries "Git reads and commits keep exact path matching..." and "article migration skips unreadable mirror destinations..." describe defects in code that is itself unreleased in the same section; fold them into the Added/Changed entries.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: GIT_OPTIONAL_LOCKS not excluded in _run, leaking read-only override to git commit and repo hooks

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: isolated_env does not unset GIT_OPTIONAL_LOCKS, causing test git status to skip refreshing index stat data

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: review cycle 1: 22 consolidated findings, 3 high (R1 serve blank paths, R5/R6 GIT_OPTIONAL_LOCKS leak)

**Choice**: auto-fix R1-R6 via decision-gate tasks 8-11 (sonnet); discarded 16 single-voice medium/low rows to the ledger

**Rationale**: R1 confirmed at serve_cli.py:39,47; R5 confirmed: _run strips no inherited GIT_OPTIONAL_LOCKS for writes. Highs are never single-voiced away; fixes are additive. Bob ran as Claude fallback (codex cannot start under Seatbelt).

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: review cycle 1 R13 (single-voice, ledger-discarded): migrate-articles shows a raw traceback for an unknown ~user in --from, path_zettelkasten or path_archive

**Choice**: fixed out of band before cycle 2 at the user's request: e803d802 (test-first, 3 parametrized cases failed before the fix); cycle 2 reviews it in its --since a962e2f2 range

**Rationale**: AGENTS.md forbids raw exceptions reaching the user; cheap fix; user chose to fix it now instead of a follow-up PRD

### [autonomous] 2026-11-29T13:26:45Z

**Decision**: Cycle 2: six single-voice white findings (R1-R6 of review-2)

**Choice**: discarded to ledger; tail sweep skipped (no finding raised by 2+ reviewers)

**Rationale**: single-voice rule; R6 (blank path_archive in bim archive/query) is covered by backlog PRD 00158-empty-path-setting-uses-cwd-v1
