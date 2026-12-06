---
prd: docs/dev/project-management/prds/wip/00196-engram-port-settings-v1.md
review: 1
date: 2026-11-29
head_sha: a74f4c3dce3d846b55703e3c7d7441b6074a118e
codex_thread_id: 01a227ae-cc84-7010-aee5-565ab05a4bfb
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: b652d6dd
  carl: a5b3686c
---

# Review: 00196-engram-port-settings-v1

Diff range: `8bf055f6b1a0ee28e4c90db34600fa8b08fbcb0d..a74f4c3dce3d846b55703e3c7d7441b6074a118e`

codex_rung_guard: not fired

## Review Summary

Reviewed: 4 completed tasks
PRDs checked: 00196-engram-port-settings-v1.md

### Agent Status
- Alice: ✅ Available (legacy consensus engine)
- Blake: ✅ Available
- Bob: ✅ Available (codex, inlined prompt of 370713 bytes, first dispatch)
- Carl: ✅ Available (backend=copilot model=gemini-3.8-flash)

Notes:
- pack: failed (engram pack timed out after 300s). The prompts carried `(no pack available this cycle)`. The review is degraded, not invalid.
- Consolidation ran through `consolidate_findings.py` and gave 25 rows. Two pairs were then merged by hand, because the script keeps same-defect rows apart when the file or the wording differs: the environment pin rows (Bob at settings.py:158, Alice at configuration.rst:841) became R1, and the malformed-regex test rows (Alice at test_transcripts.py:589, Bob at :594) became R2. The table below has 23 rows.
- The four `[MECH]` lines match rows R2, R12, R13 and R14; `mech-check` is added to their finders. It does not change the consensus count.
- Blake's fourth note is reworded in the table (R20) because its original text held a pipe character inside an `rg` pattern.
- Bob's VERIFY bucket holds one item (the post-push CI matrix, R23). It names no runnable command, so it is not queued: no checks file is written this cycle.
- Carl ran `uv run pytest tests/tools/engram` with the real HOME during his review. The tripwire was armed and the run passed.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟠 | A valid `BUVIS_ENGRAM_PINNED_ID` for a custom YAML shortlist fails because the model checks the pin against the defaults before YAML merges. Alice confirmed it with a probe: the error reads "Configuration validation failed:; : Value error, pinned_id 'custom' is not in the embedding shortlist". A test in tests/tools/engram/test_settings.py pins the current behavior and docs/source/configuration.rst does not mention it | src/tools/engram/settings.py:158 | 1 | BOB, ALICE |
| R2 | [2/4] | 🟡 | `test_malformed_regex_in_error_patterns_raises_error_naming_pattern_and_config_key` was rewritten in this diff but still uses `pytest.raises(Exception)`, which accepts any exception that contains the expected text. The code now raises `EngramSettingsError`, so require that type | tests/tools/engram/test_transcripts.py:594 | 3 | ALICE, BOB, mech-check |
| R3 | [1/4] | 🟡 | `test_unknown_key_inside_pinned_is_named_not_dropped` hedges between two outcomes (try/except with an early return, plus an else branch). The code deterministically raises for `pinned.note`, so the else branch is dead and the test can pass on either path. Replace it with `pytest.raises(EngramSettingsError)` and assert the one-line message names `note` | tests/tools/engram/test_settings_migration.py:378 | 4 | ALICE |
| R4 | [1/4] | 🟡 | Corpus-only paths now validate the whole settings model. `load_corpus_settings` calls `load_settings`, which runs the embedding and pin validators. `Store.status` (src/tools/engram/store.py:630) and `symbols.enumerate` (src/tools/engram/symbols.py:78) therefore fail on an invalid `embedding` or `pinned_id` block, although they read only `code` and `transcripts`. A missing embedding block works because the defaults fill in. An invalid block does not. Design question Q1 was recorded but never resolved or tested. Either add a test and document the behavior, or read the corpus sections without embedding validation | src/tools/engram/settings.py:221 | 3 | ALICE |
| R5 | [1/4] | 🟡 | Invalid UTF-8 in `config.toml` raises an uncaught `UnicodeDecodeError` instead of the one-line migration error | src/tools/engram/settings.py:277 | 4 | BOB |
| R6 | [1/4] | 🟡 | A regex with an oversized repetition count raises `OverflowError` outside settings validation and can escape the operator gate | src/tools/engram/settings.py:80 | 1 | BOB |
| R7 | [1/4] | 🟡 | The disarmed tripwire test attempts an actual open inside the real store. The near-miss test also depends on the real home directory | tests/tools/engram/test_data_dir_routing.py:78 | 2 | BOB |
| R8 | [1/4] | 🟡 | The new removed-constant test puts `DEFAULT_DB_PATH` back under `tests`, so the required zero-match source check fails | tests/tools/engram/test_data_dir_routing.py:347 | 2 | BOB |
| R9 | [1/4] | 🟡 | Two error-pattern ordering tests exercise the same rule, and the import-identity tests constrain wiring already covered by the CLI and MCP behavior tests | tests/tools/engram/test_settings_consumers.py:80 | 3 | BOB |
| R10 | [1/4] | 🟡 | The migration docs say any Engram YAML value stops the preview. The accepted source rule keeps the preview active when environment variables override every Engram YAML field | docs/source/configuration.rst:188 | 4 | BOB |
| R11 | [1/4] | 🟡 | The moved redirect fixture is 82 lines and exceeds the 50-line limit | tests/tools/engram/test_client_redirect.py:28 | general | BOB |
| R12 | [1/4] | 🟡 | The unspawned-lease test only checks that `stop_served` returns. It would miss an unexpected process operation that succeeds | tests/tools/engram/test_client.py:567 | general | BOB, mech-check |
| R13 | [1/4] | 🟡 | The model-mismatch cleanup test passes against the base revision and covers existing process cleanup | tests/tools/engram/test_client.py:736 | general | BOB, mech-check |
| R14 | [1/4] | 🟡 | The redirect test passes against the base revision and covers the existing allowlist | tests/tools/engram/test_client_redirect.py:112 | general | BOB, mech-check |
| R15 | [1/4] | ⚪ | An empty `data_dir` (`BUVIS_ENGRAM_DATA_DIR=""` or `data_dir: ""`) or a relative one makes the DB, lock and rebuild staging paths depend on the current directory. An empty value resolves to `engram.db` in the cwd. Design question Q3 was recorded but not acted on. Require an absolute path after the `~` expansion | src/tools/engram/settings.py:128 | 1 | ALICE |
| R16 | [1/4] | ⚪ | `resolve_settings` keeps the "Configuration validation failed:;" header, so the one-line message starts with a stray `;`. The design allowed dropping the header. Strip it so operator, nudge and mcp messages read cleanly | src/tools/engram/settings.py:190 | 1 | ALICE |
| R17 | [1/4] | ⚪ | The `${...}` escape covers values only. The leading "not carried over" comment in `legacy_yaml` names unknown TOML keys unescaped, and the gems loader substitutes `${VAR}` over the whole file text including comments. A key such as `${FOO}` could make the saved preview fail to load. Apply `_escape_dollar_brace` to the comment text as well | src/tools/engram/settings.py:278 | 4 | ALICE |
| R18 | [1/4] | ⚪ | The tripwire patches `Path.home` to a fresh temp home and arms a `sys.addaudithook`. It blocks only audit events (open, remove, mkdir, rename, sqlite3.connect and similar). CPython has no audit event for stat, so `Path.exists()` and `is_file()` on the real store go undetected. The spec asked for "any filesystem access"; the hook is the closest available mechanism, and `Path.home` is patched, so the defaults land in the temp home anyway | tests/tools/engram/conftest.py | 1 | BLAKE |
| R19 | [1/4] | ⚪ | A legacy TOML whose only content is `[pinned] id=""` (or nothing carriable) gives the one-line error "no Engram setting to carry over" with exit 1, not a YAML preview. This fits "reject malformed input", but a reader might expect a preview | src/tools/engram/settings.py:247 | 4 | BLAKE |
| R20 | [1/4] | ⚪ | `load_config` sets `EngramConfig.config_path` from `canonical_config_path()`, which ignores `BUVIS_CONFIG_DIR`. The field is only informational. Several test helpers still pass `tmp_path / "config.toml"` as `config_path`. This is cosmetic and outside the acceptance scope of the tomllib and config.toml search in src/tools/engram | src/tools/engram/settings.py:215 | 3 | BLAKE |
| R21 | [1/4] | ⚪ | `_run_nudge` silences the `buvis.pybase.configuration` logger so config warnings cannot add stderr lines. This is not literally in the spec, but it enforces "at most one stderr line" for nudge. It is tested | src/tools/engram/cli.py:636 | 4 | BLAKE |
| R22 | [1/4] | ⚪ | Settings are re-resolved from disk on each `load_settings` call. One operator command does this several times: the gate, then `_db_path`, `load_config` and `open_store`. The cost is small and there is no correctness impact | src/tools/engram/cli.py:649 | 3 | BLAKE |
| R23 | [1/4] | ⚪ | The required post-push Engram CI matrix has no result in the review record | N/A | general | BOB |

## Alice

No Critical or High issue. Four Medium and three Low findings (R1 as Medium, R2, R3, R4, R15, R16, R17). She probed settings with a temporary HOME only and did not rerun the suite. The replay shows 26 of 28 touched tests failed at base; the two that passed are moved or unchanged tests.

R1: pass
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

No spec violation found. Settings, consumers, legacy preview and live-store isolation behave as specified. Five Low notes (R18 to R22). He ran a live probe with a temporary HOME and a copy of the production `config.toml`: correct YAML on stdout, one stderr line, exit 1, no file created. The four new test files gave 233 passed.

B1: pass
B2: pass
B3: pass
B4: pass
B5: pass
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

One High (R1), eleven Medium (R2, R5 to R14) and one Low (R23). His buckets: FIX holds R1, R5, R6, R7, R8, R9, R10 and R2. VERIFY holds the CI matrix (R23). KNOWN holds R11, R12, R13 and R14 (pre-existing or moved-unchanged tests).

R1: fail
R2: fail
R3: pass
R4: fail
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: fail
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

No issues found. He ran the engram tests, ruff, mypy, the tool-wiring check and a coverage run of `engram.settings`.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

Verdict: 23 findings
Tests: 9719 passed, 0 failed, 17 skipped (reused from last-verification.json at a74f4c3)
