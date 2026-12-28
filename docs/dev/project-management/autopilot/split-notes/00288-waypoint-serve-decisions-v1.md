# Split note: 00288-waypoint-serve-decisions-v1.md
planned=6 prd_tasks=5 expansion=1.20 reasons=module_drift

## src/tools/waypoint (UNLISTED)

- 3 Add CommandInbox, CommandShowDecision and waypoint inbox: src/tools/waypoint/dependencies.py, src/tools/waypoint/manifest.toml
- 5 Send change events to connected clients (_sse.py): src/tools/waypoint/dependencies.py

## src/tools/waypoint/params (UNLISTED)

- 3 Add CommandInbox, CommandShowDecision and waypoint inbox: src/tools/waypoint/params/inbox.py, src/tools/waypoint/params/__init__.py

## tests/tools/waypoint/adapters (UNLISTED)

- 2 Describe the project of a folder (gitrepo.describe): tests/tools/waypoint/adapters/test_gitrepo.py
- 3 Add CommandInbox, CommandShowDecision and waypoint inbox: tests/tools/waypoint/adapters/test_cli_inbox.py
- 5 Send change events to connected clients (_sse.py): tests/tools/waypoint/adapters/test_cli_serve.py

## . (listed)

- 3 Add CommandInbox, CommandShowDecision and waypoint inbox: CHANGELOG.md
- 4 Serve the inbox, one decision and the two actions over HTTP: CHANGELOG.md
- 5 Send change events to connected clients (_sse.py): CHANGELOG.md
- 6 Document the inbox, the routes, the actions and the event: CHANGELOG.md

## docs/source/tools (listed)

- 6 Document the inbox, the routes, the actions and the event: docs/source/tools/waypoint.rst

## src/tools/waypoint/adapters (listed)

- 2 Describe the project of a folder (gitrepo.describe): src/tools/waypoint/adapters/gitrepo.py
- 3 Add CommandInbox, CommandShowDecision and waypoint inbox: src/tools/waypoint/adapters/cli.py

## src/tools/waypoint/adapters/web (listed)

- 4 Serve the inbox, one decision and the two actions over HTTP: src/tools/waypoint/adapters/web/_routes.py, src/tools/waypoint/adapters/web/_actions.py, src/tools/waypoint/adapters/web/_security.py, src/tools/waypoint/adapters/web/_auth.py, src/tools/waypoint/adapters/web/app.py
- 5 Send change events to connected clients (_sse.py): src/tools/waypoint/adapters/web/_sse.py, src/tools/waypoint/adapters/web/_actions.py, src/tools/waypoint/adapters/web/_auth.py, src/tools/waypoint/adapters/web/_protocol.py, src/tools/waypoint/adapters/web/app.py

## src/tools/waypoint/commands/inbox (listed)

- 3 Add CommandInbox, CommandShowDecision and waypoint inbox: src/tools/waypoint/commands/inbox/__init__.py, src/tools/waypoint/commands/inbox/inbox.py

## src/tools/waypoint/domain (listed)

- 1 Write the pure grouping of the inbox (domain/inbox.py): src/tools/waypoint/domain/inbox.py

## tests/tools/waypoint/adapters/web (listed)

- 4 Serve the inbox, one decision and the two actions over HTTP: tests/tools/waypoint/adapters/web/test_routes.py, tests/tools/waypoint/adapters/web/test_actions.py, tests/tools/waypoint/adapters/web/conftest.py
- 5 Send change events to connected clients (_sse.py): tests/tools/waypoint/adapters/web/test_sse.py

## tests/tools/waypoint/commands (listed)

- 3 Add CommandInbox, CommandShowDecision and waypoint inbox: tests/tools/waypoint/commands/test_inbox.py

## tests/tools/waypoint/domain (listed)

- 1 Write the pure grouping of the inbox (domain/inbox.py): tests/tools/waypoint/domain/test_inbox.py
