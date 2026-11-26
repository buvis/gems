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
