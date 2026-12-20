---
head_sha: 55686604fc59353a2ced17523ea5c3556176b432
reviewers: alice,blake,bob,eve
---

Lane: fast-track, one card (00275-dot-run-root-unquoted-v1-c1). Gemini (carl) did not report: the copilot backend answered `Model "gemini-3.8-flash" is not available` twice. The codex CLI could not read any file in its sandbox, so Bob's lane was re-run as a general-purpose subagent reading with the Read tool. Report: `docs/dev/tmp/00275-dot-run-root-unquoted-v1-c1-fast-track-review.md` (untracked scratch).

## Alice

[ALICE] ✅ No issues found. R1-R13: pass.

## Blake

[BLAKE] 🟡 The alias body still goes through `os.path.expandvars` after quoting; a `$NAME` in the root expands inside the quotes. Out of this card (PRD 00276). | File: src/lib/buvis/pybase/adapters/shell/shell.py:129
[BLAKE] ⚪ Branch diff holds PRD 00160 follow-up work, out of this PRD's scope. | File: src/tools/dot/git/service.py
[BLAKE] ⚪ Plain-root alias pin asserts the unquoted form; correct, since shlex.quote leaves safe paths bare. | File: tests/tools/dot/test_run.py:20
B1-B19: pass.

## Bob

[BOB] ⚪ Metacharacter test has two redundant trailing asserts. | File: tests/tools/dot/test_run_root_quoting.py
[BOB] ⚪ Quoting expression duplicated with dot/git/service.py; reuse would start repo setup calls, so the copy is justified. | File: src/tools/dot/commands/run/run.py
[BOB] ⚪ `$NAME` in the root is still expanded by the shell adapter; card scopes it to PRD 00276. | File: src/lib/buvis/pybase/adapters/shell/shell.py
R1-R13: pass.
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Eve

FIX: [MEDIUM] PRD 00276 as written does not cover `CommandRun` (it names only DotGitService); `dot run` at a root containing `$NAME` still expands inside the quotes (probe created a file). Follow-up: extend PRD 00276 to pass `expand_env=False` from `CommandRun.__init__`.
FIX: [LOW] Metacharacter test: drop two redundant asserts, assert the result fails and names the root.
FIX: [LOW] Alias tests build expected strings from tmp_path; use the PRD literals.
VERIFY: full gate result at HEAD; done by the driver (below).
KNOWN: Windows quoting rule (cross-cutting, refuted for DotGitService in the 00160 review); empty DOTFILES_ROOT not defaulted (pre-existing); test leaks DOTFILES_ROOT (pre-existing); execute re-splits user arguments (PRD says unchanged); CHANGELOG wording "shell character" true once 00276 covers CommandRun.
A/B at base a2be9e25: 4 tests fail on the old code, 4 pass.
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: converged
Tests: 10576 passed, 0 failed, 16 skipped (fast-track batch suite, 1 xfailed, GIT_CONFIG_GLOBAL isolated)
codex_rung_guard: not fired
