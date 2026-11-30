# Decision Audit Log: 00196-engram-port-settings-v1

PRD: `00196-engram-port-settings-v1.md`
Started: 2026-11-30T11:15:18Z
Completed: 2026-11-30T11:15:18Z
Autonomous: 5  |  Deferred: 9  |  Doubts: 0

### [autonomous] 2026-11-30T11:15:18Z

**Decision**: design: how to move engram from config.toml to gems settings

**Choice**: new engram/settings.py owns EngramSettings(GlobalSettings, BUVIS_ENGRAM_), load_settings/load_config/load_corpus_settings and legacy TOML detection/preview; DEFAULT_DB_PATH deleted, paths resolve at call time from data_dir; autouse conftest patches Path.home and arms an audit-hook tripwire on the real store; operator-command legacy gate in cli.main; nudge/mcp contracts kept via one-line ValueError subclasses

**Rationale**: import-time path constants are the R7 bug class; call-time resolution lets one Path.home patch isolate tests and makes stale DEFAULT_DB_PATH patches fail loudly. codex dispatch failed (sandbox_apply EPERM), Claude fallback used. 17 non-blockers and 5 questions carried to planning in the design Review log (NB8 masked pack errors, NB10 wrong-shape TOML, NB11 legacy-gate loop, NB12 nudge stderr logging, NB13 data_dir ~ expansion, NB14 one db resolve per command, NB16 test seams)

### [autonomous] 2026-11-30T11:15:18Z

**Decision**: A valid `BUVIS_ENGRAM_PINNED_ID` for a custom YAML shortlist fails because the model checks the pin against the defaults before YAML merges. Alice confirmed it with a probe: the error reads "Configuration validation failed:; : Value error, pinned_id 'custom' is not in the embedding shortlist". A test in tests/tools/engram/test_settings.py pins the current behavior and docs/source/configuration.rst does not mention it

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-30T11:15:18Z

**Decision**: `test_malformed_regex_in_error_patterns_raises_error_naming_pattern_and_config_key` was rewritten in this diff but still uses `pytest.raises(Exception)`, which accepts any exception that contains the expected text. The code now raises `EngramSettingsError`, so require that type

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-30T11:15:18Z

**Decision**: review cycle 1: R1 (high, 2/4) env pin rejected for a custom YAML shortlist; R2 (medium, 2/4) malformed-regex test accepts any exception

**Choice**: auto-fix: rework tasks 5 and 6 created by review-close (decision-gate), tier sonnet, same-cycle rework then cycle 2 review

**Rationale**: both are multi-voice and verified against src/tools/engram/settings.py; no CRITICAL, so no rework design; cycle 1 is below rework_cap 2

### [autonomous] 2026-11-30T11:15:18Z

**Decision**: review cycle 1: 21 single-voice medium/low rows (R3-R23)

**Choice**: deferred R3 R4 R5 R6 R7 R10 R15 R16 R17 to batch end; discarded R8 R9 R11 R12 R13 R14 R18 R19 R20 R21 R22 R23 with per-row reasons in the ledger

**Rationale**: review-close refuses a task for a single-voice medium/low row (single_voice_fix); the gate read the code and judged the nine deferred rows real (uncaught UnicodeDecodeError and OverflowError, a test that opens a path in the real store, hedged test, docs gaps, relative data_dir), so they are deferred, not dropped

### [deferred] 2026-11-30T11:15:18Z

**Decision**: `test_unknown_key_inside_pinned_is_named_not_dropped` hedges between two outcomes (try/except with an early return, plus an else branch). The code deterministically raises for `pinned.note`, so the else branch is dead and the test can pass on either path. Replace it with `pytest.raises(EngramSettingsError)` and assert the one-line message names `note`

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T11:15:18Z

**Decision**: Corpus-only paths now validate the whole settings model. `load_corpus_settings` calls `load_settings`, which runs the embedding and pin validators. `Store.status` (src/tools/engram/store.py:630) and `symbols.enumerate` (src/tools/engram/symbols.py:78) therefore fail on an invalid `embedding` or `pinned_id` block, although they read only `code` and `transcripts`. A missing embedding block works because the defaults fill in. An invalid block does not. Design question Q1 was recorded but never resolved or tested. Either add a test and document the behavior, or read the corpus sections without embedding validation

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T11:15:18Z

**Decision**: Invalid UTF-8 in `config.toml` raises an uncaught `UnicodeDecodeError` instead of the one-line migration error

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T11:15:18Z

**Decision**: A regex with an oversized repetition count raises `OverflowError` outside settings validation and can escape the operator gate

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T11:15:18Z

**Decision**: The disarmed tripwire test attempts an actual open inside the real store. The near-miss test also depends on the real home directory

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T11:15:18Z

**Decision**: The migration docs say any Engram YAML value stops the preview. The accepted source rule keeps the preview active when environment variables override every Engram YAML field

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T11:15:18Z

**Decision**: An empty `data_dir` (`BUVIS_ENGRAM_DATA_DIR=""` or `data_dir: ""`) or a relative one makes the DB, lock and rebuild staging paths depend on the current directory. An empty value resolves to `engram.db` in the cwd. Design question Q3 was recorded but not acted on. Require an absolute path after the `~` expansion

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T11:15:18Z

**Decision**: `resolve_settings` keeps the "Configuration validation failed:;" header, so the one-line message starts with a stray `;`. The design allowed dropping the header. Strip it so operator, nudge and mcp messages read cleanly

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T11:15:18Z

**Decision**: The `${...}` escape covers values only. The leading "not carried over" comment in `legacy_yaml` names unknown TOML keys unescaped, and the gems loader substitutes `${VAR}` over the whole file text including comments. A key such as `${FOO}` could make the saved preview fail to load. Apply `_escape_dollar_brace` to the comment text as well

**Choice**: deferred

**Rationale**: deferred by review-close
