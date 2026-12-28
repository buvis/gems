---
head_sha: e480a92b
reviewers: fanout, blake, eve, bob
---

## Fanout

**00163-missing-input-stops-whole-batch-v1-c1**
[ALICE] ✅ No issues found (verdict APPROVE, engine workflow)
Advisory: fren slug raises a traceback for a path that cannot be stat'ed; no test proves puc strip processes the good file beside a missing one.

## Blake

**00163-missing-input-stops-whole-batch-v1-c1**
[BLAKE] 🟡 `p.exists()` / `path.is_file()` raise on a permission-denied parent or over-long name on Python 3.11-3.13 | File: src/tools/fren/commands/slug/slug.py | Task: 1
[BLAKE] 🟡 Rich markup is applied to path warnings; bracketed names print wrong and a closing tag raises MarkupError | File: src/tools/fren/cli.py | Task: 1
[BLAKE] ⚪ `click.Path()` is `readable=True`, so an unreadable file still stops the batch (spec gap) | File: src/tools/fren/cli.py | Task: general

## Eve

**00163-missing-input-stops-whole-batch-v1-c1**
Ran late, on 2026-12-28, as `autopilot:eve` on claude-fable-5-2, range `b1064e5d..e480a92b`, each finding checked again at c2cf9688. 4 FIX, 0 VERIFY, 1 KNOWN. D1-D5: pass.

[EVE] 🟡 FIX `exists()` and `is_file()` raise on Python 3.11 to 3.13 for a path in a folder that cannot be searched; `fren slug` then ended in a traceback after it had renamed part of the batch, a regression of this PRD (fixed in 5cda3a61, with tests) | File: src/tools/fren/commands/slug/slug.py:24, src/tools/morph/commands/pdf2png/pdf2png.py:29, src/tools/puc/commands/strip/strip.py:33 | Task: 1
[EVE] ⚪ FIX Click's default `readable=True` stops the batch with `Usage:` for an input without read permission (fixed in 5cda3a61, with tests; the review of that fix found that an unreadable `.eml` then got a wrong name, fixed in 4c1a8f95 with a test) | File: src/tools/fren/cli.py:18, src/tools/morph/cli.py:57, src/tools/puc/cli.py:19 | Task: 1
[EVE] ⚪ FIX no test pinned that `puc strip` goes on after a missing input (fixed in 5cda3a61) | File: tests/tools/puc/test_strip.py | Task: 1
[EVE] ⚪ FIX no test pinned that the `pdf2png` warning names the path as given (fixed in 5cda3a61) | File: tests/tools/morph/test_pdf2png.py | Task: 1
[EVE] ⚪ KNOWN `morph deblank` still stops at the first missing file, and `fren directorize`, `flatten` and `normalize` keep `click.Path(exists=True)`; the PRD puts them out of scope (dropped) | File: src/tools/morph/cli.py:39, src/tools/fren/cli.py:30 | Task: general

## Bob

**00163-missing-input-stops-whole-batch-v1-c1**
[BOB] 🟡 FIX The warning tests use normalized paths, so replacing `file_name` with `path` would still pass | File: tests/tools/morph/test_pdf2png.py:39 | Task: 1
[BOB] 🟡 FIX The directory test should assert the subprocess is not called | File: tests/tools/morph/test_pdf2png.py:80 | Task: 1
[BOB] ⚪ VERIFY new tests fail on the old code: checked, all seven failed before the fix | File: N/A | Task: 1
[BOB] ⚪ VERIFY the pytest gates: checked, all six passed | File: N/A | Task: general
R1: fail
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Missing lenses

Eve: did not run in the batch (Fable limit, Copilot quota); ran on 2026-12-28, see "Eve". Gemini: default model unavailable, retry hit the Copilot quota; not counted as a pass.

Verdict: 7 findings
Tests: 11820 passed, 0 failed, 16 skipped (fast-track batch suite)
codex_rung_guard: not fired
