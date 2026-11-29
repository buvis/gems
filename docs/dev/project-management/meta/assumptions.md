# Assumptions ledger (PRD 00153 bim tx ingest)

## 1: bim tx: source state, mirror scan, pending/move selection and the status pending line

- Tess: `pending_sources` equals len(pending) + len(deferred), the same p as the status line; the orchestrator fixed it to 0 when no roots are configured or the state is unreadable.
- Tess: `CommandTxStatus` passes its own `now` to `select_sources` for the settle window.
- Tess: status with an unreadable state file still returns `success=True`.
- Tess: an exactly 1 MiB file is within the limit ("over" the limit is skipped).
- Tess: the settle window compares age < settle_minutes*60 seconds without rounding.
- Ivan: ambiguous lists only files that reach step 3 with candidates, not recorded or settling peers.
- Ivan: unreadable state in status skips the scan; line "sources: state unreadable", `pending_sources` 0, warning "source state unreadable: <err>".
- Ivan: ambiguous warning text: "ambiguous move skipped: <citation> has no single gone source to move from; ingest it by PATH to take it as new".
- Ivan: `file_for_path` builds `rel` from the resolved file path and does not apply the hidden, suffix or size checks.
- Ivan: state JSON is written with indent=2, sorted keys and a trailing newline.
- Ivan: a symlink loop in a mirror is reported as an "unreadable" warning.
- Orchestrator: `bim tx status` in the CLI does not pass mirrors yet; task 8 wires it.

## 2: bim tx: work-tree gate, tx identity, per-vault lock and git read helpers

- Tess: `landed_commit` outside a work tree raises `GitCommitError`; `index_blobs` outside the repo raises `GitCommitError("git ls-files failed: ...")`.
- Tess: `tx_lock` creates the state dir; the lock file stays on disk after release (same inode), never unlinked.
- Tess: "landed" means reachable from HEAD; a commit on an unmerged side branch is not landed.
- Tess: a repo at the zettelkasten level (not the vault root) is refused by the gate (design anchors the gate at `vault_root`; review N3 suggested the folder).
- Ivan: `tx_state_dir` is imported from `paths`; `landed_commit` checks the work tree first so "outside" raises and "unborn HEAD" gives None.
- Ivan: the `git show --name-only` target-set check of `landed` is left to the staging caller (task 3).
