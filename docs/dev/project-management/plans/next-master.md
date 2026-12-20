>>> 1. Finish worktree `bugfix/bim-note-safety` (`bugfix/bim-note-safety`)
2. Finish worktree `bugfix/dot-root-shell-quoting` (`bugfix/dot-root-shell-quoting`)
3. Finish worktree `feature/bim-source-links` (`feature/bim-source-links`)
4. Finish worktree `feature/merge-klyreon-to-bim` (`feature/merge-klyreon-to-bim`)
5. `release minor`
6. run fix of IDs in bim
   PRDs 00161, 00162 and 00165 are done and merged in #306 (a4724231).
   Back up `~/bim` and close Obsidian before the migration.
   Dry run: `uv run --directory ~/git/src/github.com/buvis/gems python docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py --vault ~/bim`.
   Read the plan and skipped list. The dry run writes nothing.
   Apply: run the same command with `--apply`. Save the map path printed under `~/.local/state/bim/migrate-ids/`.
   If needed, undo with the same command plus `--undo <map-file>`.
   Use `--naive-timezone` when needed. Run from gems with `uv run --directory`, since plain `uv run` from `~/bim` cannot import `buvis`.
7. switch to using engram shipped by gems
   PRD 00198 is in `prds/backlog/` and depends on PRD 00197 and its successful CI. Complete its build and rehearsal before cutover.
   Follow the attended runbook in PRD 00198 and the resulting `docs/source/tools/engram.rst`. Its order matters because a gems upgrade can take ownership of the executable.
   Pause sessions that index or harvest. Record tool ownership, data files and the database hash. Convert legacy settings to shared and machine-local YAML, retaining `config.toml`.
   Uninstall standalone Engram, merge and release the cutover branch, then upgrade or install gems with the Engram extra. Verify executable ownership.
   Run portfolio status and compare the database hash. Test pack on a disposable store and MCP initialize. Do not rebuild the production database.
   Apply the consumer documentation patches, record the cutover evidence and marker only after the required checks pass, run the QA checkpoint, and resume sessions.
   Follow the PRD rollback procedure if needed. Archive the standalone repository only after its stated prerequisites are met.
