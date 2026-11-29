# Split note: 00152-bim-tiromex-mirrors-v1.md
planned=7 prd_tasks=4 expansion=1.75 reasons=module_drift

## src/tools/bim (UNLISTED)

- 1 Add bim mirror resolver and mirrors settings: src/tools/bim/settings.py
- 2 Report mirror source availability in bim tx validate: src/tools/bim/tx_cli.py, src/tools/bim/dependencies.py
- 4 Cut article creation over to the git mirror in every caller: src/tools/bim/note_write_cli.py, src/tools/bim/serve_cli.py
- 6 Wire bim migrate-articles through the CLI and the serve action registry: src/tools/bim/note_write_cli.py, src/tools/bim/manifest.toml
- 7 Document mirror roots, the article cutover and migrate-articles: src/tools/bim/SKILL.md

## src/tools/bim/commands/tx/shared (UNLISTED)

- 2 Report mirror source availability in bim tx validate: src/tools/bim/commands/tx/shared/validator.py, src/tools/bim/commands/tx/shared/format.py

## src/tools/bim/shared (UNLISTED)

- 1 Add bim mirror resolver and mirrors settings: src/tools/bim/shared/mirrors.py
- 3 Add exact-path git commit helper and crash-safe article archive writes: src/tools/bim/shared/git_commit.py, src/tools/bim/shared/article_archive.py
- 4 Cut article creation over to the git mirror in every caller: src/tools/bim/shared/article_archive.py

## . (listed)

- 7 Document mirror roots, the article cutover and migrate-articles: CHANGELOG.md

## docs/source/tools (listed)

- 7 Document mirror roots, the article cutover and migrate-articles: docs/source/tools/bim.rst

## src/tools/bim/commands/create_note (listed)

- 4 Cut article creation over to the git mirror in every caller: src/tools/bim/commands/create_note/create_note.py

## src/tools/bim/commands/migrate_articles (listed)

- 5 Add the article migration command (plan and execution): src/tools/bim/commands/migrate_articles/__init__.py, src/tools/bim/commands/migrate_articles/plan.py, src/tools/bim/commands/migrate_articles/migrate_articles.py

## src/tools/bim/commands/serve (listed)

- 4 Cut article creation over to the git mirror in every caller: src/tools/bim/commands/serve/serve.py, src/tools/bim/commands/serve/_app.py, src/tools/bim/commands/serve/_security.py, src/tools/bim/commands/serve/_actions.py
- 6 Wire bim migrate-articles through the CLI and the serve action registry: src/tools/bim/commands/serve/_actions.py

## src/tools/bim/commands/tx (listed)

- 2 Report mirror source availability in bim tx validate: src/tools/bim/commands/tx/validate.py

## src/tools/bim/params (listed)

- 4 Cut article creation over to the git mirror in every caller: src/tools/bim/params/serve.py

## src/tools/bim/tui (listed)

- 4 Cut article creation over to the git mirror in every caller: src/tools/bim/tui/create_note.py

## tests/tools/bim (listed)

- 3 Add exact-path git commit helper and crash-safe article archive writes: tests/tools/bim/create_note_helpers.py
- 4 Cut article creation over to the git mirror in every caller: tests/tools/bim/test_create_note_vault.py, tests/tools/bim/test_create_note_cli_wiring.py, tests/tools/bim/test_note_write_cli.py, tests/tools/bim/test_note_write_cli_exit_code.py, tests/tools/bim/tui/test_create_note.py, tests/tools/bim/test_serve_actions.py, tests/tools/bim/test_bim_cli_handlers.py, tests/tools/bim/test_create_edit_round_trip.py, tests/tools/bim/test_serve_app.py
