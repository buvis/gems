# Assumptions ledger: PRD 00210 v2 (BIM note safety cap recovery)

## 1: Preserve readable import aliases

- Ivan: the source-is-destination check takes priority over the "unreadable" and "already exists" warnings, as the path-equality check already did.

## 2: Keep in-place inputs in a forced batch

- Only inputs already at their own destination are protected. A vault file stored under a different name than its id can still be overwritten by another input, as before.
- Two ordinary inputs with the same id still overwrite each other under `--force`.
- Protection applies only to forced imports. Without `--force`, the "already exists" refusal covers the case.
- A refused input does not count toward `imported_count`, and `success` stays as before.
