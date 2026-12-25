---
catchup: skip
design: skip
lane: solo
default_model: sonnet
model_tier_rationale: docs and test transcription - exact skill text and test assertions are given; no production code changes
---

# bim skill: source links belong in backmatter

Source: user feedback on 2026-12-08 from agent sessions that drive `bim` through `bim --skill` (buvis-gems 0.21.0). First of two PRDs on branch `feature/bim-source-links`; PRD 00250 adds the CLI flags.

## Problem

Agents that read `src/tools/bim/SKILL.md` make three avoidable mistakes when they create notes from web pages, Teams messages and documents:

1. They do not always link the original material. The skill says a web note "keeps the URL in `web::`, not only in the body" (`src/tools/bim/SKILL.md:266-267`), but it never says that every note made from source material must link its original, that supplied files must be kept as vault assets, or that the agent must ask for a missing permalink.
2. They add a "Sources" section to the body. The skill does not forbid it, and it does not describe the two allowed in-text forms: an inline link ("go to") and a footnote ("see more").
3. They believe `bim format PATH` rewrites the note. `src/tools/bim/SKILL.md:160-163` says "run `bim format PATH` to normalise frontmatter and spacing", but the command only prints the formatted note (`src/tools/bim/note_read_cli.py:27-63`); it writes only with `-o`. `docs/source/tools/bim.rst:378` says `-o` writes "instead of in-place", which suggests the default is in place.
   A run on two or more notes is different: it rewrites each note in place and ignores `-o`. Neither document says so. The code is at
   `src/tools/bim/commands/format_note/format_note.py:34-48`
   and `test_batch_formats_all` pins it (amended 2026-12-10, pre-build study).

## Solution

Change the skill text and the Sphinx page only. Add a source-link rule to "Note anatomy" and a pointer to it in "Rules", forbid the body "Sources" section and name the two in-text forms, document the one backmatter workaround that works today (`--body-file` that ends with backmatter, on `note`), and correct every `bim format` statement. Pin each new rule with a test on `bim --skill` output, and pin the `-o PATH` same-file rewrite with a command test.

## Requirements

### Must have

- SKILL.md states that every note made from source material links its original in backmatter, and names `web::`, `teams::` and `article::`.
- SKILL.md tells the agent to ask the user for a missing permalink, and to keep a supplied file under `resources/<category>/` with a backmatter link to it.
- SKILL.md forbids a `Sources`, `References` or `Links` section in the body, and describes the inline-link ("go to") and footnote ("see more") forms.
- SKILL.md and `docs/source/tools/bim.rst` say that `bim format PATH` only prints, that `bim format PATH -o PATH` rewrites the note, and that a run on two or more notes rewrites every note in place.
- Tests on `bim --skill` output pin each of these statements.

### Nice to have

- None.

## Implementation

### Module: skill text

- **Location**: `src/tools/bim/SKILL.md`
- **Responsibility**: the agent-facing contract printed by `bim --skill`.
- **Exports**: none (Markdown).

Exact edits (wrap lines at about 78 characters like the rest of the file; wrapping is free, the words are not):

1. In "Create", after the `-a key=value` bullet (`src/tools/bim/SKILL.md:96-97`), add this bullet:

   ```markdown
   - Backmatter: on `note`, end the `--body-file` with a line `---`, a blank
     line, then one `- key:: value` line per link (`- web:: https://...`).
     bim keeps it as the note's backmatter. `-a web=...` works only on
     `article`; other templates have no `web` answer.
   ```

2. In "Edit metadata", replace the paragraph at `src/tools/bim/SKILL.md:160-163` with:

   ```markdown
   Without a change flag `bim edit PATH` opens a TUI. Edit the body with your file
   tools, then run `bim format PATH -o PATH` to normalise frontmatter and spacing
   in place. `bim format PATH` alone only prints the formatted note and changes
   nothing; `bim format PATH -d` shows the diff. With two or more notes (several
   paths, or a query that matches more than one) `bim format` rewrites every note
   in place and ignores `-o`. Formatting keeps tags in place and in order, and
   keeps the keys after `processed` in the note's own order.
   ```

3. In "Note anatomy", in the backmatter bullet, delete the sentence "A note that comes from a web page keeps the URL in `web::`, not only in the body." (`src/tools/bim/SKILL.md:266-267`) and add these two bullets directly after the backmatter bullet:

   ```markdown
   - Every note made from source material links its original in the backmatter:
     `web::` for a web page, `teams::` for a Teams message, `article::` for an
     archived article, or another common key that fits. When you do not have the
     permalink, ask the user for it before you create the note. Put a file the
     user supplies (a PDF, a screenshot, a cover) in the matching
     `resources/<category>/` folder and link it from the backmatter.
   - Never add a `Sources`, `References` or `Links` section to the body: sources
     belong in the backmatter. When the text refers to a source, use an inline
     Markdown link when the reader should go there now ("go to"), or a footnote
     (`[^1]`) when it is further reading ("see more").
   ```

4. In "Rules", add this bullet after the "Do not invent ids" bullet:

   ```markdown
   - Every note made from source material links its original in the
     backmatter; see "Note anatomy".
   ```

### Module: Sphinx page

- **Location**: `docs/source/tools/bim.rst`
- **Responsibility**: user documentation of `bim format`.
- **Exports**: none (reStructuredText).

Exact edits:

1. Replace `Format a note's metadata and content.` (`docs/source/tools/bim.rst:365`) with `Print a note with normalised metadata and spacing. Without ``-o`` the file does not change. With two or more notes (several paths, or a query that matches more than one), ``bim format`` rewrites every note in place and ignores ``-o``.`
2. Replace the example line `bim format ~/bim/notes/my-note.md -o formatted.md` (`docs/source/tools/bim.rst:372`) with two lines: `bim format ~/bim/notes/my-note.md -o formatted.md` and `bim format ~/bim/notes/my-note.md -o ~/bim/notes/my-note.md   # rewrite in place`.
3. Replace ``- ``-o, --output FILE`` — write to file instead of in-place`` (`docs/source/tools/bim.rst:378`) with ``- ``-o, --output FILE`` — write the formatted note to FILE; give the note's own path to rewrite it in place``.

### Module: tests

- **Location**: `tests/tools/bim/test_cli.py`, `tests/tools/bim/test_format_note.py`
- **Responsibility**: pin the skill statements and the same-path rewrite.
- **Exports**: none.
- New symbols: `test_skill_requires_source_link_in_backmatter`, `test_skill_forbids_sources_section_in_body`, `test_skill_says_format_without_output_changes_nothing`, `test_output_to_same_path_rewrites_note_in_place`

In `tests/tools/bim/test_cli.py`, class `TestBimSkill`, add three tests. Each one runs `runner.invoke(cli, ["--skill"])`, asserts `exit_code == 0`, and normalises whitespace with `text = " ".join(result.output.split())` before the assertions, so line wrapping cannot break them:

- `test_skill_requires_source_link_in_backmatter`: `"Every note made from source material links its original in the backmatter" in text`, `"ask the user for it before you create the note" in text`, ``"`resources/<category>/` folder and link it from the backmatter" in text`` (the bare path is already in the "Layout" table, so it alone pins nothing).
- `test_skill_forbids_sources_section_in_body`: `"Never add a `Sources`, `References` or `Links` section to the body" in text`, `'("go to")' in text`, `'("see more")' in text`, and `"not only in the body" not in text`.
- `test_skill_says_format_without_output_changes_nothing`: `"`bim format PATH -o PATH`" in text`, `"`bim format PATH` alone only prints the formatted note and changes nothing" in text`, ``"`bim format` rewrites every note in place and ignores `-o`" in text``, and `"run `bim format PATH` to normalise" not in text`.

In `tests/tools/bim/test_format_note.py`, class `TestCommandFormatNote`, add `test_output_to_same_path_rewrites_note_in_place`, modelled on `test_writes_to_output_file` (`tests/tools/bim/test_format_note.py:54-70`): pass `path_output=zettel_file` and assert `result.success is True`, `result.metadata["written_to"] == str(zettel_file)` and `zettel_file.read_text(encoding="utf-8") == "formatted content"`.

### Dependencies

- skill text: No dependencies (foundation)
- Sphinx page: No dependencies (foundation)
- tests: Depends on [skill text]

## Tasks

### Phase 0: Foundation

- [ ] Apply the four SKILL.md edits in "Module: skill text" - `uv run pytest tests/tools/bim/test_cli.py -k TestBimSkill` passes once the Phase 1 tests exist; `rg -c "not only in the body" src/tools/bim/SKILL.md` prints nothing (exit 1).
- [ ] Apply the three `docs/source/tools/bim.rst` edits in "Module: Sphinx page" - `rg -n "instead of in-place" docs/source/tools/bim.rst` exits 1, `rg -n "rewrite it in place" docs/source/tools/bim.rst` finds one line and `rg -n "rewrites every note in place" docs/source/tools/bim.rst` finds one line.

### Phase 1: Core

- [ ] Add the three `TestBimSkill` tests and `test_output_to_same_path_rewrites_note_in_place` (depends on: Phase 0) - `uv run pytest tests/tools/bim/test_cli.py tests/tools/bim/test_format_note.py -k "requires_source_link or forbids_sources_section or format_without_output or same_path_rewrites"` passes with 4 tests selected; each SKILL.md test fails when its Phase 0 edit is reverted.

## Success Criteria

- `uv run pytest tests/tools/bim/test_cli.py tests/tools/bim/test_format_note.py` passes.
- `uv run pytest -m bim` passes (full gate, once, at the end).
- `uv run sphinx-build -b html docs/source docs/build/html` completes without a new warning for `tools/bim.rst`.
