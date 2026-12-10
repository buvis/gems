---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: transcription only - two exact docs edits in one file, no code
---
# bim docs: daily-log zone wording and the archive folder zone

Source: follow-up of PRD 00234-bim-daily-log-in-configured-zone-v1, review `docs/dev/project-management/reviews/00234-bim-daily-log-in-configured-zone-v1-review-1.md` (rows R2 and R3, both from Bob, verified 2026-11-30 by reading `docs/source/tools/bim.rst`). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

PRD 00234 makes `bim create` pick the daily note, stamp the log line and pick the article archive folder in `id_naive_timezone`. Its docs line has two faults. Both are in one file:

docs/source/tools/bim.rst:228

1. The line marks the daily note's date as a literal, as if it were a front-matter key:

```rst
The daily-note ``date`` and the log time are the note's date in ``id_naive_timezone``, on any machine.
```

The front-matter key is the created note's `date`, the second "date" in the line. The line is also 103 characters long; the paragraph around it wraps near 78.

docs/source/tools/bim.rst:247

2. The article paragraph says the original goes to `<path_articles>/<YYYY>/<YYYYMM>00/<title>.md`, but not which zone picks the year and month. PRD 00234 (Must have, first item) puts the archive folder in the configured zone, so a user on a UTC host cannot learn the rule from the docs.

## Solution

Fix the wording of the existing line and add one sentence to the article paragraph. No code, test or CHANGELOG change: the CHANGELOG line of PRD 00234 already covers the behavior, and a docs-only change takes no CHANGELOG entry.

## Requirements

### Must have
- `docs/source/tools/bim.rst` marks the created note's `date` as the literal, not the daily note's date, and wraps the line at the paragraph's width.
- `docs/source/tools/bim.rst` states that the archive year and month folders follow the current date in `id_naive_timezone`.

### Nice to have
- None.

## Implementation

### Module: docs
- **Location**: `docs/source/tools/bim.rst`
- **Responsibility**: State the configured-zone rule for the daily log and the article archive folder correctly.
- **Exports**: none

### Dependencies
- docs: No dependencies (foundation)

## Tasks

### Phase 0: Foundation
- [ ] In `docs/source/tools/bim.rst`, section "Daily log, contact links and articles", make the two edits below and keep every other line. Premise: `rg -c "The daily-note ..date" docs/source/tools/bim.rst` prints 1 before the edit; if not, stop and report. - Acceptance: `rg -n "The daily-note ..date" docs/source/tools/bim.rst` prints nothing; `rg -n "the note's ..date.. in$" docs/source/tools/bim.rst` and `rg -n "folders follow the current date in$" docs/source/tools/bim.rst` each print one line; `rg -n "^..id_naive_timezone.., on any machine\.$" docs/source/tools/bim.rst` prints exactly two lines.

Edit 1. Replace this single line:

```rst
The daily-note ``date`` and the log time are the note's date in ``id_naive_timezone``, on any machine.
```

with these two lines:

```rst
The daily-note date and the log time are the note's ``date`` in
``id_naive_timezone``, on any machine.
```

Edit 2. Directly after this line, the last line of the paragraph that starts with "The original (":

```rst
in the JSON holds the archive path, and its ``content`` on a dry run.
```

add these two lines to the same paragraph (no blank line before them):

```rst
The ``<YYYY>`` and ``<YYYYMM>00`` folders follow the current date in
``id_naive_timezone``, on any machine.
```

## Success Criteria

- The `rg` checks in the task acceptance hold.
- `env CARGO_HOME=$PWD/docs/dev/tmp/ordered-autopilot/cargo-home BUVIS_SKIP_FRONTEND=1 uv run sphinx-build -b html docs/source docs/build/html` finishes with no new warning for `tools/bim.rst`.

## Risks

- **Line positions move**: the line numbers above are from HEAD 98bd1328. The task finds each line by its text, not its number.
