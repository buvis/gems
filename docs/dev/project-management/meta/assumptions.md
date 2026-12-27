# Assumptions ledger: PRD 00282 (bim create error messages read square brackets as markup)

## 1: Print bim create plain-mode error messages literally

- Only the two error paths the PRD names and the tests exercise need escaping.
- The PRD's `_parse_create_options_or_fail` is `_split_create_pairs` in the current code.
- Other unescaped `console.panic` calls in `note_write_cli.py` (`_check_interactive_answers`, `_dispatch_create`, `_parse_edit_changes`) are outside this task.
