# Split note: 00154-bim-tiromex-maintenance-v1.md
planned=14 prd_tasks=5 expansion=2.80 reasons=module_drift

## src/tools/bim/commands/query (UNLISTED)

- 12 Serve actions and bundled tx query spec: src/tools/bim/commands/query/tx.yaml

## src/tools/bim/commands/serve (UNLISTED)

- 12 Serve actions and bundled tx query spec: src/tools/bim/commands/serve/_actions.py, src/tools/bim/commands/serve/_app.py, src/tools/bim/commands/serve/_security.py

## . (listed)

- 14 Docs, manifest, SKILL and changelog for tx maintain and schedule: CHANGELOG.md

## docs/source/tools (listed)

- 14 Docs, manifest, SKILL and changelog for tx maintain and schedule: docs/source/tools/bim.rst

## src/tools/bim (listed)

- 11 Shared command composition and CLI wiring: src/tools/bim/dependencies.py, src/tools/bim/tx_cli.py
- 14 Docs, manifest, SKILL and changelog for tx maintain and schedule: src/tools/bim/SKILL.md, src/tools/bim/manifest.toml

## src/tools/bim/commands/tx (listed)

- 7 status: reuse find_candidates for the prune count: src/tools/bim/commands/tx/status.py
- 8 Maintain sweep and CommandTxMaintain: src/tools/bim/commands/tx/maintain.py
- 10 Schedule installer and schedule commands: src/tools/bim/commands/tx/schedule.py

## src/tools/bim/commands/tx/shared (listed)

- 1 Staging: WriteSet delete support (None = delete): src/tools/bim/commands/tx/shared/staging.py
- 2 Maintenance graph: TxGraph over tiromex notes: src/tools/bim/commands/tx/shared/graph.py
- 3 Maintenance rules: lifecycle and assent planners: src/tools/bim/commands/tx/shared/rules.py
- 4 Maintain journal note and last_maintain state writer: src/tools/bim/commands/tx/shared/journal.py, src/tools/bim/commands/tx/shared/state.py
- 5 MOC member-block sync planner: src/tools/bim/commands/tx/shared/moc_sync.py
- 6 Prune: candidates, reference index and grouped prune transaction: src/tools/bim/commands/tx/shared/prune.py
- 8 Maintain sweep and CommandTxMaintain: src/tools/bim/commands/tx/shared/sweep.py
- 9 Schedule artifact renderers (launchd, cron): src/tools/bim/commands/tx/shared/schedule/__init__.py, src/tools/bim/commands/tx/shared/schedule/launchd.py, src/tools/bim/commands/tx/shared/schedule/cron.py
- 10 Schedule installer and schedule commands: src/tools/bim/commands/tx/shared/schedule/installer.py

## src/tools/bim/tui (listed)

- 13 TUI: TxScreen and query app binding: src/tools/bim/tui/tx.py, src/tools/bim/tui/query.py
