# Assumptions ledger (00246-bim-primary-note-data-variable-in-zone-v1)

## 1: Zone the primary note `data` expression variable

Tess:
- `note.get_data()` returns the same object on every call; the identity asserts depend on it.
- `_deadline_note(..., title=..., id=...)` lets the extra arguments override the title and id.
- The `expr: data` column returns the evaluated variable object without further conversion.
- "Lookup match expression" means the primary note's `data` used inside `lookups[].match`.
- The "one day earlier" negatives are `instant - 1 day`; their zone day differs from the instant's in both zones.

Ivan:
- The one-line comprehension in `_zoned_variables` fits the ruff line length (ruff format wrapped it; pre-commit passed).
- Docs lines 667-669 needed no edit because they already describe lookup notes consistently.
