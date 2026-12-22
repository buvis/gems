---
catchup: skip
design: skip
default_model: sonnet
---

# BIM 0.22.0 note safety cap recovery

The 00210 release integration includes the isolated 00265 malformed front matter and 00266 archive collision protections. The build passed the full release gate. Two fresh three-lens review cycles ran. The second cycle parked the release at the configured cap after all three reviewers reproduced a reachable loss of a readable source through an alias.

Prior requirement, test, and review evidence is in the held v1 PRD and its two reviews. This v2 is the documented cap-regression recovery for one remaining release blocker. The release tree starts from the reviewed v1 implementation on current origin/master. The source feature branch is out of scope.

## Requirements

- Scripted import, including the shared CLI and API action, refuses to write or remove a readable source when the output would refer to the same file. Detect resolved equality and filesystem identity. Preserve both the source bytes and any alias directory entry, report the existing same-destination warning, and continue batch siblings.
- Interactive import uses the same file identity rule before overwrite or removal confirmation. Both direct paths and aliases must preserve the original bytes.
- Preserve forced replacement of a distinct readable destination, malformed-input protection in both orders, and existing warning and exception contracts. Case-variant coverage runs where the filesystem accepts the alias. Portable hard-link coverage runs elsewhere.
- Fold the unreadable-alias wording into the existing unreleased import preservation entry. Do not duplicate changelog claims.
- The full Python suite, Rust tests, Rust/Python parity, Ruff, mypy, and pre-commit all-files pass. Reuse existing fixture-only Git config to avoid user signing configuration. Preserve the fresh review boundary and run all three lenses.

## Implementation

- `src/tools/bim/commands/import_note/import_note.py` already reads the output stat for malformed-input protection. Reuse it to check the readable source device and inode.
- `src/tools/bim/shared/import_helpers.py` checks the same identity before confirmations.
- Extend `tests/tools/bim/test_import_note_preservation.py` and tighten the malformed alias diagnostic assertion if needed. Reuse the alias fixtures in `tests/tools/bim/test_import_note_identity.py`.

## Tasks

- [ ] Prove the readable case alias loses data before the repair, then fix both import paths. Run the existing and new tests for both parsers, run the full release gate, and hand off to fresh completion review.

## Success Criteria

- A real case-alias reproduction preserves the original and refuses the destructive import. The portable alias checks pass.
- Existing archive and undo protections, exact refusal messages, and parser safety remain covered by the full suite.
- A fresh review evaluates the recovery patch and checks the v1 carryover. Keep the candidate local until the outer coordinator pushes and opens the PR. Do not select another PRD, merge, or release.

Unresolved questions: none.
