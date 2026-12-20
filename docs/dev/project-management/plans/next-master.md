>>> 1. Finish worktree `bugfix/bim-note-safety` (`bugfix/bim-note-safety`)
2. Finish worktree `bugfix/dot-root-shell-quoting` (`bugfix/dot-root-shell-quoting`)
3. Finish worktree `feature/bim-source-links` (`feature/bim-source-links`)
4. Finish worktree `feature/merge-klyreon-to-bim` (`feature/merge-klyreon-to-bim`)
5. `release minor`
6a. Back up the BIM vault and close Obsidian
   Back up `~/bim` before the migration.
6b. Dry run the BIM ID migration and review its output
   PRDs 00161, 00162 and 00165 are done and merged in #306 (a4724231).
   Dry run: `uv run --directory ~/git/src/github.com/buvis/gems python docs/dev/project-management/spikes/bim-migrate-ids/migrate_ids.py --vault ~/bim`.
   Read the plan and skipped list. The dry run writes nothing.
   Use `--naive-timezone` when needed. Plain `uv run` from `~/bim` cannot import `buvis`.
6. Apply the BIM ID migration
   Apply: run the same command with `--apply`. Save the map path printed under `~/.local/state/bim/migrate-ids/`.
   If needed, undo with the same command plus `--undo <map-file>`.
7a. Complete Engram PRD 00198 build and rehearsal
   PRD 00198 is in `prds/backlog/` and depends on PRD 00197 and its successful CI. Complete its build and rehearsal before cutover.
   Follow the attended runbook in PRD 00198 and the resulting `docs/source/tools/engram.rst`. Its order matters because a gems upgrade can take ownership of the executable.
7b. Prepare the attended Engram cutover
   Pause sessions that index or harvest. Record tool ownership, data files and the database hash. Convert legacy settings to shared and machine-local YAML, retaining `config.toml`.
7c. Install gems and verify Engram executable ownership
   Uninstall standalone Engram, merge and release the cutover branch, then upgrade or install gems with the Engram extra. Verify executable ownership.
   Follow the PRD rollback procedure if needed.
7. Verify Engram status, pack and MCP
   Run portfolio status and compare the database hash. Test pack on a disposable store and MCP initialize. Do not rebuild the production database.
8. Record Engram cutover evidence and complete the QA checkpoint
   Apply the consumer documentation patches, record the cutover evidence and marker only after the required checks pass, run the QA checkpoint, and resume sessions.
   Archive the standalone repository only after the prerequisites in PRD 00198 are met.
