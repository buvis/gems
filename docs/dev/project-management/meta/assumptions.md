# Assumptions ledger: PRD 00270 (bim unreadable note guard gaps)

## 1: bim: guard note checks with note_file_problem and skip non-UTF-8 legacy notes

Tess:
- The migrate test uses three notes (good, Latin-1, good) to show that earlier moves are kept and later files are processed.
- The migrate reason's error is `str(UnicodeDecodeError)`; the warning's format is not asserted.
- For `sync`, "processed" means the second note's "is not a project" warning follows the skip.
- "One error" for the TUI launch means exit code 1, the text printed once, and the app not started.
- Non-`OSError` exceptions from `is_file` and an empty path list are not tested.

Ivan: none.
