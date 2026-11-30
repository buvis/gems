# Assumptions ledger (00243-bim-expression-filters-and-lookups-in-zone-v1)

## 3: [D1] Tail sweep: query_zettels_use_case.py (lookup note in result rows)
- The two row-identity tests include the zoned day column rather than a separate test, so a fix cannot undo the zoned reads without failing them.
- In the list test, the match is `other.title.startswith(title)` with primary `proj`. That keeps `proj-1` and `proj-2` and drops `other-1`, which checks lookup order.

## 4: [D1] Tail sweep: test_query.py (documented age expression)
- The first `label: age_days` occurrence in the docs is the one to use.
- The docs expr is a double-quoted YAML scalar with no escapes, so stripping the outer quotes is enough.
