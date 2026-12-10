# Split note: 00165-bim-naive-timezone-v1.md
planned=11 prd_tasks=9 expansion=1.22 reasons=module_drift

## src/rust/src/parser (UNLISTED)

- 5 Rust front-matter localization and zone threading through the parser: src/rust/src/parser/front_matter.rs, src/rust/src/parser/mod.rs

## tests (UNLISTED)

- 4 Python naive_timezone module, export and restore fixture: tests/conftest.py

## tests/lib/zettel (UNLISTED)

- 4 Python naive_timezone module, export and restore fixture: tests/lib/zettel/test_naive_timezone.py

## tests/lib/zettel/parity (UNLISTED)

- 7 R6: cross-runtime naive id parity test: tests/lib/zettel/parity/test_rust_python_parity.py
- 8 Rust cache v6 with zone header: tests/lib/zettel/parity/test_cache_zone.py

## . (listed)

- 11 Docs and changelog for id_naive_timezone: CHANGELOG.md

## docs/source/tools (listed)

- 11 Docs and changelog for id_naive_timezone: docs/source/tools/bim.rst

## src/lib/buvis/pybase/zettel (listed)

- 1 Rust zone state, fold=0 localizer and PyO3 setter: src/lib/buvis/pybase/zettel/_core.pyi
- 4 Python naive_timezone module, export and restore fixture: src/lib/buvis/pybase/zettel/naive_timezone.py, src/lib/buvis/pybase/zettel/__init__.py

## src/lib/buvis/pybase/zettel/application/use_cases (listed)

- 10 Query and serve output in the configured zone, widget test: src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py

## src/lib/buvis/pybase/zettel/domain/entities/zettel/fixers (listed)

- 6 Python front-matter localization, ID fixer and formatter: src/lib/buvis/pybase/zettel/domain/entities/zettel/fixers/set_default_id.py

## src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter (listed)

- 6 Python front-matter localization, ID fixer and formatter: src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py

## src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers (listed)

- 2 R7: numeric filename seconds suffix with Unicode digits: src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/zettel_file_parser.py

## src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown (listed)

- 6 Python front-matter localization, ID fixer and formatter: src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py

## src/rust (listed)

- 1 Rust zone state, fold=0 localizer and PyO3 setter: src/rust/Cargo.toml, src/rust/Cargo.lock

## src/rust/src (listed)

- 1 Rust zone state, fold=0 localizer and PyO3 setter: src/rust/src/types.rs, src/rust/src/pybridge.rs, src/rust/src/lib.rs
- 5 Rust front-matter localization and zone threading through the parser: src/rust/src/types.rs, src/rust/src/scanner.rs, src/rust/src/pybridge.rs
- 8 Rust cache v6 with zone header: src/rust/src/scanner.rs

## src/tools/bim (listed)

- 9 BIM id_naive_timezone setting, CLI startup and refresh child: src/tools/bim/settings.py, src/tools/bim/cli.py

## src/tools/bim/commands/serve (listed)

- 10 Query and serve output in the configured zone, widget test: src/tools/bim/commands/serve/_routes.py

## src/tools/bim/commands/serve/frontend/src/lib/components/widgets (listed)

- 10 Query and serve output in the configured zone, widget test: src/tools/bim/commands/serve/frontend/src/lib/components/widgets/date-widget.test.mjs

## src/tools/bim/shared (listed)

- 9 BIM id_naive_timezone setting, CLI startup and refresh child: src/tools/bim/shared/query_presentation.py

## tests/lib/zettel/application (listed)

- 3 R8: prepare/execute safeguard regression tests: tests/lib/zettel/application/test_create_zettel_id_safeguards.py

## tests/lib/zettel/entities/zettel/fixers (listed)

- 6 Python front-matter localization, ID fixer and formatter: tests/lib/zettel/entities/zettel/fixers/test_set_default_id.py

## tests/lib/zettel/infrastructure (listed)

- 2 R7: numeric filename seconds suffix with Unicode digits: tests/lib/zettel/infrastructure/test_zettel_file_parser.py
- 6 Python front-matter localization, ID fixer and formatter: tests/lib/zettel/infrastructure/test_markdown_parser.py

## tests/lib/zettel/infrastructure/formatting/markdown (listed)

- 6 Python front-matter localization, ID fixer and formatter: tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py

## tests/tools/bim (listed)

- 9 BIM id_naive_timezone setting, CLI startup and refresh child: tests/tools/bim/test_settings.py, tests/tools/bim/test_cli.py
- 10 Query and serve output in the configured zone, widget test: tests/tools/bim/test_query.py, tests/tools/bim/test_serve_queries.py
- 11 Docs and changelog for id_naive_timezone: tests/tools/bim/test_settings.py
