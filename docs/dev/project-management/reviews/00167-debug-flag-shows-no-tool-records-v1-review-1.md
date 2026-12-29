---
head_sha: c7a20511781a98579777c57cdaa5eaa0fc320b0a
reviewers: alice, blake, eve, bob
---

Eve did not run in the batch (Fable limit); ran on 2026-12-28, see "Eve". Gemini did not run (model not offered, then Copilot monthly quota). The doubt lens ran inside Bob's codex prompt.

## Alice

**00167-debug-flag-shows-no-tool-records-v1-c1**
- Medium: `_log_command` duplicates the alias match of `_expand_alias` (shell.py:144)
- Medium: `_layer_label` restates the loader's layer rule (resolver.py:226)
- Low: the silence test passes against the old code (test_click_integration.py:300)
- Low: the `dot` TUI drops the command records, from code, not run (CHANGELOG.md:28)
- Low: ESC bytes in records reach the terminal under `--debug` (shell.py:148)
- Low: `wrapper` over 50 lines; test file over 800 lines; duplicate test isolation

## Blake

**00167-debug-flag-shows-no-tool-records-v1-c1**
- Medium: `dot --debug setup` logs a remote URL with its embedded token (shell.py:148); recorded as a deferred follow-up
- Low: ESC bytes in command records reach the terminal (shell.py:148)

## Eve

**00167-debug-flag-shows-no-tool-records-v1-c1**
Ran late, on 2026-12-28, as `autopilot:eve` on claude-fable-5-2, range `a4f6ada7^..c7a20511`, each finding checked again at c2cf9688. 5 FIX, 1 VERIFY, 2 KNOWN. D1-D5: pass.

- High, FIX: six new CLI tests delete `BUVIS_DEV_MODE` in `_isolate_config`, so they ran the real updater: a package index query per run, and an upgrade of the dev venv when the index is ahead. No upgrade happened: the index and the checkout are both 0.21.0 (test_click_integration.py:266; fixed in cf339a51, with a test)
- Low, FIX: no test pins that `interact` logs before it runs the command (test_shell_adapter.py:627; fixed in cf339a51)
- Low, FIX: no test pins the label of a relative config dir (test_resolver.py:621; fixed in cf339a51)
- Low, FIX: no test pins DEBUG against INFO for the config-file records (test_click_integration.py:317; fixed in cf339a51)
- Low, FIX: `_squash` and its comment are stale since 00168 (test_click_integration.py:276; removed in cf339a51)
- Low, VERIFY: does a test outside `tests/lib/pybase/configuration` reach the updater? Settled on 2026-12-28: no. The full suite ran with a tripwire on `detect_installer`: 11937 passed, 0 failed, 16 skipped, 1 xfailed
- Low, KNOWN: a `BUVIS_CONFIG_DIR` equal to a home layer lists its file twice; the loader did that before (dropped)
- Low, KNOWN: `--config mine.yaml` is logged as typed, as the PRD says (dropped)

## Bob

**00167-debug-flag-shows-no-tool-records-v1-c1**
- Medium: a relative cwd is logged unresolved (shell.py:60)
- Medium: `_log_command` duplicates alias matching (shell.py:139)
- Medium: `files_read` is read twice (click_integration.py:457)
- Medium: the silence test passes against the old code (test_click_integration.py:300)
- Medium: config tests do not pin DEBUG against INFO (test_click_integration.py:264)
- Medium: duplicate test isolation (test_click_integration.py:248)
- Low: functions over 50 lines and test file over 800 lines, both already were

Verdict: 11 findings
Tests: 11848 passed, 0 failed, 16 skipped (fast-track batch suite)
codex_rung_guard: not fired
