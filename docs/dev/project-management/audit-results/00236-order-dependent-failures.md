# 00236 - order-dependent failures in the full suite

Measured 2026-12-27 at d3e31104 (macOS, Seatbelt agent session).

**Result:** the dot errors are not order-dependent: they come from commit signing through 1Password, which fails intermittently. The engram failures were not reproduced in three runs, so their order dependence is undetermined. Engram code and tests (`edc2ab97`) and the shared `tests/conftest.py` (`8464768c`) changed after the 2026-11-29 observation at 24cf33fc, so that leak may be fixed or only hidden.

Environment of every command: `CARGO_HOME=<scratch>/cargo-home BUVIS_SKIP_FRONTEND=1 BUVIS_DEV_MODE=1`, `GIT_AUTHOR_*`/`GIT_COMMITTER_*` unset, `XDG_STATE_HOME` scratch, `BUVIS_CONFIG_DIR` scratch holding `buvis-postup.yaml` with `roots: []`. Also `DOTFILES_ROOT` unset (it points at the real dotfiles). The session's `GIT_CONFIG_*` entries (SSH signing with `ssh-keygen`) stay set.

`pytest` below means `.venv/bin/python -m pytest -p no:cacheprovider --tb=long -l`.

## Full-suite runs

- 1: `pytest -q` - `11880 passed, 16 skipped, 1 xfailed, 10 errors in 1076.13s (0:17:56)` - errored: the 10 dot node ids under `## dot`; no engram target failed.
- 2: `pytest -q --durations=15` - `11880 passed, 16 skipped, 1 xfailed, 10 errors in 1079.79s (0:17:59)` - errored: the same 10 dot node ids; no engram target failed.
- 3: `pytest -q` - `11890 passed, 16 skipped, 1 xfailed in 788.27s (0:13:08)` - no target failed.

## engram

Victim: none today. Observed 2026-11-29: `tests/tools/engram/test_cli.py::test_harvest_dispatches_through_main_and_calls_harvest_entry_point_with_paths`, `::test_harvest_prints_tab_separated_line_per_result`, `::test_harvest_appends_error_suffix_when_result_has_error`, `::test_harvest_exit_code_reflects_report_any_failed[upserted-0]`, and `tests/tools/engram/test_harvest.py::test_harvest_via_cli_then_source_deleted_finding_still_queryable_via_cli_query`.
Polluter: none found
Bisection command: `pytest -q tests/dev tests/lib/pybase/adapters/test_outlook_local_adapter.py tests/lib/pybase/configuration/test_click_import_side_effects.py tests/lib/zettel/entities/zettel/fixers/test_set_default_date.py tests/lib/zettel/test_naive_timezone.py tests/tools/bim/test_cli.py tests/tools/bim/doc tests/tools/braid/test_engine.py tests/tools/dot/test_localize.py tests/tools/engram/test_cli.py tests/tools/engram/test_harvest.py`
Bisection output:

```
1379 passed in 59.78s
```

Leaked state: not determined

No single file reproduces the failure because the target did not fail in any of the three full-suite runs, so there was no failing prefix to halve. The command above runs many `sys.modules`/`reload` candidates before the victims; it is not the full candidate list of `rg -ln "sys.modules|importlib.reload" tests`.

## dot

Victim: all in `tests/tools/dot/test_pull_divergence_two_hosts.py`: `TestUpstreamWinsAndPatchRebuildsEdit::test_conflicting_edit_is_saved_then_reset[text]`, `[binary]`, `[crlf]`, `::test_dirty_path_untouched_upstream_is_kept_and_not_saved`, `::test_unpushed_local_commit_is_never_selected`; `TestMixedStateStopsPull::test_staged_and_unstaged_path_stops_before_any_reset[worktree-C]`, `[worktree-head]`; `TestUntrackedKeptFileStopsPull::test_rm_cached_file_upstream_changed_keeps_disk_bytes`; `TestRescuedTargetIsExcluded::test_localized_dirty_target_keeps_b_bytes_at_source`; `TestSaveFailureKeepsEdit::test_read_only_divergence_dir_stops_pull_with_edit_intact`.
Polluter: none found
Bisection command: `pytest -q tests/tools/dot/test_pull_divergence_two_hosts.py`
Bisection output:

```
E               subprocess.CalledProcessError: Command ['git', 'commit', '-m', 'Initial commit'] returned non-zero exit status 128.
stderr     = 'error: 1Password: agent returned an error\n\nfatal: failed to write commit object\n'
10 errors in 14.57s
```

Leaked state: not determined (no earlier file is involved)

No earlier file is needed: the target file errors when run alone. Git's stderr for the exit 128 is `error: 1Password: agent returned an error` / `fatal: failed to write commit object`.

Cause, inside the target file itself:

- `~/.gitconfig` sets `commit.gpgsign=true` with `gpg.ssh.program=op-ssh-sign` (1Password).
- The agent session overrides the signer with three `GIT_CONFIG_*` entries (`GIT_CONFIG_COUNT=3`).
- The `no_autocrlf` fixture (lines 22-26) sets `GIT_CONFIG_COUNT=1` and reuses `KEY_0`. That drops the session override, so the fixture's commits go to 1Password.
- Control: the same file with `GIT_CONFIG_GLOBAL` pointing at a file holding `[commit] gpgsign = false` gave `10 passed in 91.43s`.
- 1Password sometimes answers, which explains run 3 and the passing run alone on 2026-11-29.

Input for the fix PRD: the test repositories should not depend on the user's signing setup (isolate `GIT_CONFIG_GLOBAL`, or append to `GIT_CONFIG_*` instead of replacing it), and `_run` should report git's stderr.
