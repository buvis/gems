# Split note: 00287-waypoint-serve-access-v1.md
planned=10 prd_tasks=8 expansion=1.25 reasons=module_drift

## . (UNLISTED)

- 3 Add the extra waypoint-web: pyproject.toml, uv.lock, README.md, AGENTS.md
- 9 Write CommandServe and wire waypoint serve and waypoint token: CHANGELOG.md

## src/tools/waypoint/adapters (UNLISTED)

- 1 Write the sandbox rule in adapters/sandbox.py: src/tools/waypoint/adapters/sandbox.py
- 4 Write the token file and the token command classes: src/tools/waypoint/adapters/token_file.py
- 9 Write CommandServe and wire waypoint serve and waypoint token: src/tools/waypoint/adapters/cli.py

## src/tools/waypoint/params (UNLISTED)

- 9 Write CommandServe and wire waypoint serve and waypoint token: src/tools/waypoint/params/serve.py, src/tools/waypoint/params/__init__.py

## docs/source/tools (listed)

- 10 Document the server, the login and the settings: docs/source/tools/waypoint.rst

## src/tools/waypoint (listed)

- 2 Add the four serve settings to WaypointSettings: src/tools/waypoint/settings.py
- 4 Write the token file and the token command classes: src/tools/waypoint/dependencies.py
- 9 Write CommandServe and wire waypoint serve and waypoint token: src/tools/waypoint/dependencies.py, src/tools/waypoint/manifest.toml

## src/tools/waypoint/adapters/web (listed)

- 5 Write the web app with login, session and login gate: src/tools/waypoint/adapters/web/__init__.py, src/tools/waypoint/adapters/web/app.py, src/tools/waypoint/adapters/web/_auth.py
- 6 Write the host rule, the origin rule and the response headers: src/tools/waypoint/adapters/web/_security.py, src/tools/waypoint/adapters/web/app.py
- 7 Serve the app files with a confined fallback: src/tools/waypoint/adapters/web/app.py, src/tools/waypoint/adapters/web/placeholder.html
- 8 Bound the connections with BoundedProtocol: src/tools/waypoint/adapters/web/_protocol.py

## src/tools/waypoint/commands/serve (listed)

- 9 Write CommandServe and wire waypoint serve and waypoint token: src/tools/waypoint/commands/serve/__init__.py, src/tools/waypoint/commands/serve/serve.py

## src/tools/waypoint/commands/token (listed)

- 4 Write the token file and the token command classes: src/tools/waypoint/commands/token/__init__.py, src/tools/waypoint/commands/token/token.py

## tests/tools/waypoint (listed)

- 2 Add the four serve settings to WaypointSettings: tests/tools/waypoint/test_settings.py

## tests/tools/waypoint/adapters (listed)

- 1 Write the sandbox rule in adapters/sandbox.py: tests/tools/waypoint/adapters/test_sandbox.py
- 9 Write CommandServe and wire waypoint serve and waypoint token: tests/tools/waypoint/adapters/test_cli_serve.py

## tests/tools/waypoint/adapters/web (listed)

- 5 Write the web app with login, session and login gate: tests/tools/waypoint/adapters/web/__init__.py, tests/tools/waypoint/adapters/web/conftest.py, tests/tools/waypoint/adapters/web/test_auth.py
- 6 Write the host rule, the origin rule and the response headers: tests/tools/waypoint/adapters/web/test_security.py
- 7 Serve the app files with a confined fallback: tests/tools/waypoint/adapters/web/test_static.py
- 8 Bound the connections with BoundedProtocol: tests/tools/waypoint/adapters/web/test_protocol.py

## tests/tools/waypoint/commands (listed)

- 4 Write the token file and the token command classes: tests/tools/waypoint/commands/test_token.py
- 9 Write CommandServe and wire waypoint serve and waypoint token: tests/tools/waypoint/commands/test_serve.py
