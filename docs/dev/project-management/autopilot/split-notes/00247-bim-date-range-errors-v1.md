# Split note: 00247-bim-date-range-errors-v1.md
planned=4 prd_tasks=4 expansion=1.00 reasons=module_drift

## src/tools/bim/commands/edit_note (UNLISTED)

- 3 Keep note bytes on an out-of-range save and report the error from CommandEditNote: src/tools/bim/commands/edit_note/edit_note.py

## tests/tools/bim (UNLISTED)

- 2 Map the date-range ValueError to a failed CommandResult in bim query and HTTP 422 in serve reads: tests/tools/bim/test_query.py, tests/tools/bim/test_serve_queries.py, tests/tools/bim/test_serve_zettels.py
- 3 Keep note bytes on an out-of-range save and report the error from CommandEditNote: tests/tools/bim/test_edit_note.py

## . (listed)

- 4 Document the configured-zone date-range error in bim.rst and CHANGELOG: CHANGELOG.md

## docs/source/tools (listed)

- 4 Document the configured-zone date-range error in bim.rst and CHANGELOG: docs/source/tools/bim.rst

## src/lib/buvis/pybase/zettel (listed)

- 1 Report zone conversion overflow as a contextual ValueError in to_naive_timezone: src/lib/buvis/pybase/zettel/naive_timezone.py

## src/tools/bim/commands/query (listed)

- 2 Map the date-range ValueError to a failed CommandResult in bim query and HTTP 422 in serve reads: src/tools/bim/commands/query/query.py

## src/tools/bim/commands/serve (listed)

- 2 Map the date-range ValueError to a failed CommandResult in bim query and HTTP 422 in serve reads: src/tools/bim/commands/serve/_routes.py

## tests/lib/zettel (listed)

- 1 Report zone conversion overflow as a contextual ValueError in to_naive_timezone: tests/lib/zettel/test_naive_timezone.py

## tests/lib/zettel/infrastructure/persistence (listed)

- 3 Keep note bytes on an out-of-range save and report the error from CommandEditNote: tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_writer.py
