---
design: skip
default_model: sonnet
model_tier_rationale: transcription only - one regex in two twin files, each pinned by a named failing test; the one trap, a stale Rust extension, is named in its task
---

# zettel: a heading on the last line of the content is a heading

Source: a build note of PRD 00256 (`docs/dev/project-management/meta/assumptions.md`, task 1 notes: "the formatter writes two extra blank lines before `# P`"). It had no owner. The owner decided on 2026-12-13 to give it a PRD that runs from master, not on branch `feature/bim-source-links`. The bug is older than that branch: the branch does not change the parser.

## Problem

The section splitter only sees a heading when a newline follows it:

`src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py:64` (`HEADING_REGEX = r"(#{1,6} .+?)\n"`)

`src/rust/src/parser/sections.rs:4` (the same pattern)

`extract_reference` calls `rstrip()` on the content before the backmatter, so a heading on the last line before the `---` never has a newline after it. A file that ends without a final newline has the same problem. Reproduced on 2026-12-13 with `MarkdownZettelFileParser.parse` and `MarkdownZettelFormatter.format`:

1. A note with only a title and backmatter (`---\ntitle: P\n---\n# P\n---\n- us:: A\n`) parses as `[("", "\n# P")]`. The note is saved with three blank lines before `# P`, and its title heading is not a section.
2. An empty last section before the backmatter (`...Body.\n\n## Solution\n\n---\n\n- us:: A\n`) parses as one section, `("# P", "\nBody.\n\n## Solution")`. `## Solution` is text inside the title section, not a section of its own. The same happens to a last heading in a file with no final newline. The bundled project template ends with `## Solution`, so this hits a project note whose `## Solution` is empty.

No data is lost: the heading stays as text, and saving again gives the same file. But code that looks for a section by its heading does not find it.

## Solution

Accept the end of the content in place of the newline after a heading, in both parsers. Verified on 2026-12-13: with the Python pattern patched in memory to `r"(#{1,6} .+?)(?:\n|\Z)"`, case 1 parses as `[("# P", "")]` and is saved with one blank line before `# P`. Case 2 parses as `("# P", "\nBody.\n\n")`, `("## Solution", "")`, and is saved unchanged. A note with body text after its last heading parses as before. All six cases did not change on a second save.

Out of scope: the pattern is not anchored to the start of a line, so `a # b` inside a line can split a section. Text before the first heading is still dropped by both parsers. Neither one changes here.

## Requirements

### Must have
- A heading at the end of the content (no newline after it) is a section with empty text, in the Python parser and in the Rust parser.
- Case 1 above is saved as `---\ntitle: P\n---\n\n# P\n\n---\n\n- us:: A\n`.
- Case 2 above is saved unchanged, and parses to two sections.
- The Python parser and the Rust parser give the same sections for the same text.
- `CHANGELOG.md` `[Unreleased]` `### Fixed` gets the entry given in the Tasks section.

### Nice to have
- none

## Implementation

### Module: python parser
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`
- **Exports**: `HEADING_REGEX` (value changes), `split_content_into_sections` (unchanged)

Replace `HEADING_REGEX = r"(#{1,6} .+?)\n"` by `HEADING_REGEX = r"(#{1,6} .+?)(?:\n|\Z)"`.

### Module: rust parser
- **Location**: `src/rust/src/parser/sections.rs`
- New symbols: `test_split_heading_at_end_without_newline`

Replace the pattern `r"(#{1,6} .+?)\n"` by `r"(#{1,6} .+?)(?:\n|\z)"`. Add to the `tests` module:

```rust
    #[test]
    fn test_split_heading_at_end_without_newline() {
        let result = split_into_sections("# Title\nbody\n## Solution");
        assert_eq!(
            result,
            vec![
                ("# Title".to_string(), "body\n".to_string()),
                ("## Solution".to_string(), "".to_string()),
            ]
        );
    }
```

Rebuild the `_core` extension after the Rust edit (steps: the "Rust _core rebuild workflow" in the project memory, or PRD 00262's "rust fixer" module). Otherwise the parity test below fails on the old Rust code.

### Module: tests
- **Location**: `tests/lib/zettel/test_markdown_helpers.py` (the first two tests) and `tests/lib/zettel/parity/test_rust_python_parity.py` (the parity test).
- New symbols: `test_heading_on_last_line_is_a_section`, `test_title_only_note_with_backmatter_round_trips`, `test_last_heading_without_newline_parses_alike_in_python_and_rust`

- `test_heading_on_last_line_is_a_section`: `split_content_into_sections("# Title\nbody\n## Solution") == [("# Title", "body\n"), ("## Solution", "")]`.
- `test_title_only_note_with_backmatter_round_trips`: format the result of parsing case 1 and compare it with the saved text given in the Requirements. Format the result of parsing case 2 and compare it with the case 2 input.
- `test_last_heading_without_newline_parses_alike_in_python_and_rust`: the two parsers give the same sections for case 1 and for case 2. Use the existing parity test as the pattern.

## Tasks

### Phase 0: Foundation
- [ ] Write the three Python tests - Acceptance: they fail on today's code.

### Phase 1: Core
- [ ] Change both patterns, add the Rust test, rebuild `_core`, and add to `CHANGELOG.md` `[Unreleased]` `### Fixed` the line `- **bim**: a heading on the last line of a note, for example an empty \`## Solution\` before the backmatter, is read as a section; a note with only a title is no longer saved with extra blank lines` (depends on: Phase 0) - Acceptance: the three tests pass, and `cargo test --locked --manifest-path src/rust/Cargo.toml split_` passes. If an existing test expects a heading on the last line to stay text, name the test in the build report and change only its expected value.

## Success Criteria

- The three Python tests and `test_split_heading_at_end_without_newline` pass.
- Full gate, once at the end: `uv run pytest -m "bim or lib"`, `uv run ruff check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass.
- Risk: code that adds a section when its heading is missing (for example a log or body append on a project) may have added a second `## Solution` to notes that it did not recognize. This PRD does not clean up notes that were saved before. Record such a note as a new PRD.

## Resume notes (2026-12-25)

The work is on branch `fast-track/00263-zettel-last-heading-without-newline-v1-c1` (3 commits on `5ef7f2a7`). Do not rebuild it from scratch.

The pattern in "Implementation" loses data. The branch fixes two losses:
- A `# ` in the middle of the last line became a heading (`Written in C# and Go.`). A last-line heading must now start its line.
- Text before a lone last-line heading was dropped. It is now kept as a `""` section.

One HIGH loss is open. With title P, the body `## Call Bob about the invoice` is saved as `# P` only. The old code kept the line.

Fix to apply in both splitters (tried in Python only): keep the `""` section when the lone last-line heading is not an H1.
- Python: `if not sections and (head.strip() or not last.group().startswith("# ")):`
- Rust: `if sections.is_empty() && (!head.trim().is_empty() || !last.as_str().starts_with("# "))`
- Change the asserts for `### Only` and `\n## Solution`. Add a test that runs the consistency step and the formatter. Rebuild `_core`.

The parity test is in `tests/lib/zettel/parity/test_rust_python_parity_sections.py`, because the named file is at the 800-line limit.
