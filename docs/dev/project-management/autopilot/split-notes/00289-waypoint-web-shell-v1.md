# Split note: 00289-waypoint-web-shell-v1.md
planned=8 prd_tasks=8 expansion=1.00 reasons=module_drift

## . (UNLISTED)

- 1 Make the waypoint frontend package with the page frame and the style base: .gitignore
- 5 Wire the waypoint frontend into the wheel and the CI: hatch_build.py, pyproject.toml
- 8 Write the documents: architecture, tool page, agent guide and changelog: AGENTS.md, CHANGELOG.md

## src/tools/waypoint/adapters/web/frontend/src/routes (UNLISTED)

- 1 Make the waypoint frontend package with the page frame and the style base: src/tools/waypoint/adapters/web/frontend/src/routes/+layout.ts, src/tools/waypoint/adapters/web/frontend/src/routes/+page.svelte
- 3 Write PageHeader, Busy, the session check in the layout, the error page and the login page: src/tools/waypoint/adapters/web/frontend/src/routes/+layout.svelte, src/tools/waypoint/adapters/web/frontend/src/routes/+page.svelte, src/tools/waypoint/adapters/web/frontend/src/routes/+error.svelte

## .github/workflows (listed)

- 5 Wire the waypoint frontend into the wheel and the CI: .github/workflows/test.yml
- 7 Write the layout test in WebKit and run it in the CI: .github/workflows/test.yml

## docs/dev/architecture (listed)

- 8 Write the documents: architecture, tool page, agent guide and changelog: docs/dev/architecture/all-interface-architecture.md

## docs/source/tools (listed)

- 8 Write the documents: architecture, tool page, agent guide and changelog: docs/source/tools/waypoint.rst

## src/tools/waypoint (listed)

- 5 Wire the waypoint frontend into the wheel and the CI: src/tools/waypoint/manifest.toml

## src/tools/waypoint/adapters/web/frontend (listed)

- 1 Make the waypoint frontend package with the page frame and the style base: src/tools/waypoint/adapters/web/frontend/package.json, src/tools/waypoint/adapters/web/frontend/package-lock.json, src/tools/waypoint/adapters/web/frontend/tsconfig.json, src/tools/waypoint/adapters/web/frontend/vite.config.ts
- 7 Write the layout test in WebKit and run it in the CI: src/tools/waypoint/adapters/web/frontend/playwright.config.ts

## src/tools/waypoint/adapters/web/frontend/e2e (listed)

- 7 Write the layout test in WebKit and run it in the CI: src/tools/waypoint/adapters/web/frontend/e2e/layout.ts, src/tools/waypoint/adapters/web/frontend/e2e/layout.spec.ts

## src/tools/waypoint/adapters/web/frontend/src (listed)

- 1 Make the waypoint frontend package with the page frame and the style base: src/tools/waypoint/adapters/web/frontend/src/app.html, src/tools/waypoint/adapters/web/frontend/src/app.css

## src/tools/waypoint/adapters/web/frontend/src/lib (listed)

- 2 Write the API client lib/api.ts: src/tools/waypoint/adapters/web/frontend/src/lib/api.ts
- 4 Write the tap rule lib/touch-targets.ts: src/tools/waypoint/adapters/web/frontend/src/lib/touch-targets.ts

## src/tools/waypoint/adapters/web/frontend/src/lib/components (listed)

- 3 Write PageHeader, Busy, the session check in the layout, the error page and the login page: src/tools/waypoint/adapters/web/frontend/src/lib/components/PageHeader.svelte, src/tools/waypoint/adapters/web/frontend/src/lib/components/Busy.svelte

## src/tools/waypoint/adapters/web/frontend/src/routes/login (listed)

- 3 Write PageHeader, Busy, the session check in the layout, the error page and the login page: src/tools/waypoint/adapters/web/frontend/src/routes/login/+page.svelte

## src/tools/waypoint/adapters/web/frontend/static (listed)

- 6 Write the web manifest and the icon generator, and make the three icons: src/tools/waypoint/adapters/web/frontend/static/manifest.webmanifest, src/tools/waypoint/adapters/web/frontend/static/icon-192.png, src/tools/waypoint/adapters/web/frontend/static/icon-512.png, src/tools/waypoint/adapters/web/frontend/static/apple-touch-icon.png

## tests/dev (listed)

- 5 Wire the waypoint frontend into the wheel and the CI: tests/dev/test_hatch_build.py

## tools/lib (listed)

- 6 Write the web manifest and the icon generator, and make the three icons: tools/lib/gen_waypoint_icons.py
