# Assumptions ledger: PRD 00210 v2 (BIM note safety cap recovery)

## 1: Preserve readable import aliases

- Ivan: the source-is-destination check takes priority over the "unreadable" and "already exists" warnings, as the path-equality check already did.

## 2: Keep in-place inputs in a forced batch

- A refused input does not count toward `imported_count`, and `success` stays as before.
- A forced import never writes over another listed input (user decision, 2026-12-24). This replaces the earlier rule that protected only inputs at their own destination.
- The second of two inputs with the same id is refused, with or without `--force`, with "was already written by this import".

## 5: Never write over a listed input

- A listed path that does not exist still blocks a write to that exact path. This fails safe.
- A forced run reads each input again when it imports it; the pre-scan only finds unreadable inputs.
- A listed input whose identity cannot be checked (for example a symlink loop) refuses every overwrite of an existing file in that run.
