# Assumptions ledger: PRD 00174 (engram port Phase 1)

## 1: Add DEFERRED_SCRIPTS to check_tool_wiring

- Tess: `check` reads `DEFERRED_SCRIPTS` from module globals on each call, so `monkeypatch.setattr(_mod, ...)` takes effect.
- Tess: error order stays sorted tool dirs, script error before package error per tool; order-free comparison where order across tools is not part of the contract.
- Tess: the shipped map is pinned to exactly `{"engram"}`; the Phase 4 PRD must update that test on purpose.
- Ivan: kept a pre-existing uncommitted reformat of check_tool_wiring.py (overruled: orchestrator reverted the reflow and committed only the two contract edits).

## 2: Wire engram packaging

- Ivan: the extras table is not alphabetical, so `engram` went right after `dot` (the contract's slot) without reordering the table.

## 3: Port client, memory, store, corpora, migrate

- Ivan: sqlite rows are plain tuples (no `row_factory`), so `_row_to_hit(row: tuple[Any, ...])`.
- Ivan: `_parse_vector_item(item: object)`; the body already narrows it with isinstance.
- Ivan: `front` is cast to `dict[str, Any]` at each use in memory.py and migrate.py rather than annotating `_split_frontmatter` as returning `Any`.

## 4: Port chunker, findings, transcripts, symbols, diffmap, query, harvest, indexer

- Ivan: imports of type names needed by annotations and casts (`StructureItem`, `Span`, `StructureKind`, `Callable`) count as part of allowed edits 1 and 4; plain imports, not TYPE_CHECKING guards.
- Ivan: tree-sitter structure items are typed as the exported `tree_sitter_language_pack.StructureItem`, whose `span`/`kind`/`name` are Optional or unions, hence 11 rule-4 casts; `cast(str, item.name)` keeps the source's runtime None for anonymous items.
- Ivan: `content: object` (narrowed by existing isinstance checks) is concrete, not an `Any` parameter.

## 5: Port mcp_server, nudge, pack, cli

- Ivan: concrete parameter types come from the landed callee signatures (`store: Store`, `config: EngramConfig`, `embed` -> `list[Vector]`, `pack_budget: PackBudget`).
- Ivan: `Any` used where items are `list[Pointer] | list[str]` with matching render callables (`pack._cap_items`, the `sections` dicts); a TypeVar would be a new module-level name, outside the allowed edits.
- Orchestrator: string-quoted annotations count as annotation edits (needed in cli.py, which lacks `from __future__ import annotations`).

## 6: Windows-safe write lock

- Tess: msvcrt constants are read from the module, not hardcoded (a fake with distinct values pins it).
- Tess: a fresh fd is never seeked, so both msvcrt calls see file offset 0 (byte 0 is the lock region).
- Tess: a non-OSError from the lock call skips unlock and still closes the fd (extends the contract's busy rule, coordinator-requested).
- Tess: an `OSError` with no errno also counts as busy under the "any OSError" rule.
- Ivan: the guarded `import fcntl` sits after the first-party imports (ruff import order).

# Assumptions Ledger — 00140-library-warnings-lack-marker-v1

## 1: Add console-warning bridge for configuration package logging

- Tess: used a content-based/DOTALL regex match (`⚠.*?Retired config file.*?is ignored; move its values to`) rather than a strict single-line match, because the brief doesn't pin the console's terminal/wrap width and Rich may wrap a long temp-path message across lines; the regex still enforces "marker appears before message, exactly once" and the companion `count("Retired config file") == 1` check rules out any unmarked duplicate line.
- Tess: assumed `_ConsoleWarningHandler.emit` calls `console.warning(escape(message))` positionally (first positional arg), since the brief states it renders the message "through ... console.warning" but doesn't pin keyword-vs-positional calling convention. (Superseded by the real implementation: `console.console.print(console.format_warning(escape(message)), soft_wrap=True)`, to avoid Rich wrapping a long message across lines — see Ivan's note below. The orchestrator fixed the one test this broke, `test_handler_emit_dedupes_identical_message_but_not_distinct_ones`, to assert against the real call surface.)
- Tess: appending to `test_click_integration.py` per the explicit task instruction pushes the file past the general 800-line test-file size-limit guideline (now ~1345 lines); followed the task's explicit "append to the existing file; do not create a new test file" instruction as the more specific directive, flagging the conflict here rather than splitting silently.
- Tess: treated the file as having no internal importers (confirmed via `rg` — only docs/report/log files reference the module name in prose, not Python imports).
- Ivan: assumed the correct call target is the `ConsoleAdapter` singleton (`console.console` → `.console` attribute → raw rich `Console`, `.format_warning` → `ConsoleAdapter` method), mirroring the existing `ConfigurationError` handling two call sites below in the same file, since the design's literal `console.warning(...)` call produces Rich word-wrapping that breaks 2 of the 3 CliRunner tests on this environment's tmp_path length (the wrap landed exactly between "values" and "to").
- Ivan: did not touch `console.py` to add a module-level `warning` alias even though that would let `unittest.mock.patch("buvis.pybase.adapters.console.console.warning")` resolve cleanly, because `console.py` is outside this task's file allowlist; flagged the blocker instead of guessing. The orchestrator resolved it by fixing the test's patch target (`patch.object` on the live instance) rather than widening the implementation allowlist — the ambiguity was in the test's `unittest.mock` dotted-string resolution (it collides with the `buvis.pybase.adapters.console.console` *submodule*), not in the implementation.
