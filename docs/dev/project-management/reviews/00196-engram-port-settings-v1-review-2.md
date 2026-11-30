---
prd: docs/dev/project-management/prds/wip/00196-engram-port-settings-v1.md
review: 2
date: 2026-11-29
head_sha: fca44123d395aeda59e909a572a6929ac022a917
codex_thread_id: 01a227ae-cc84-7010-aee5-565ab05a4bfb
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 996ee0a1
  carl: 50b8b147
---

# Review: 00196-engram-port-settings-v1

Diff range: `a74f4c3dce3d846b55703e3c7d7441b6074a118e..fca44123d395aeda59e909a572a6929ac022a917` (incremental, rework since cycle 1)

codex_rung_guard: not fired

## Review Summary

Reviewed: 6 completed tasks (incremental: rework tasks 5 and 6)
PRDs checked: 00196-engram-port-settings-v1.md

### Agent Status
- Alice: ✅ Available (legacy consensus engine)
- Blake: ✅ Available
- Bob: ✅ Available (codex, inlined prompt of 170900 bytes, resumed thread 01a227ae)
- Carl: ✅ Available (backend=copilot model=gemini-3.8-flash)

Notes:
- pack: ok.
- Consolidation ran through `consolidate_findings.py` with the settled ledger. Two Blake rows were auto-dismissed by the ledger (below).
- The one `[MECH]` replay line (test_malformed_regex_in_error_patterns_raises_error_naming_pattern_and_config_key passes at base) matches R3; `mech-check` is added to its finders. It does not change the consensus count.
- Bob's VERIFY bucket is empty: no checks file is written this cycle.
- Prior findings: Alice confirms R1 (env pin vs merged shortlist) and R2 (`EngramSettingsError` in the regex test) of cycle 1 are resolved. Carl and Blake found no regression.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/4] | 🟡 | Both dispatch ledgers record two completion events each for Bob and Carl in cycle 1, with different elapsed times and only one queue event per dispatch | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:1442 | general | BOB |
| R2 | [1/4] | 🟡 | The new pin test covers the merged result. It leaves context restoration untested when the resolver raises before returning settings | tests/tools/engram/test_settings.py:226 | 5 | BOB |
| R3 | [1/4] | 🟡 | The tightened regex test passes against the base revision because it now requires the error type that production already raised | tests/tools/engram/test_transcripts.py:590 | 6 | BOB, mech-check |
| R4 | [1/4] | ⚪ | nudge silences the "buvis.pybase.configuration" logger, but mcp does not. A config-layer log record during mcp goes to the stderr last-resort handler, not stdout, so the JSON-RPC stream stays clean | src/tools/engram/cli.py:636 | 4 | BLAKE |
| R5 | [1/4] | ⚪ | The legacy detector looks for config.toml only under the resolved data_dir. If a user moves data_dir through env or non-Engram YAML while the old TOML sits at the default path, the preview won't fire. Consistent with "no Engram YAML applies"; an edge, not a defect | src/tools/engram/settings.py:182 | 4 | BLAKE |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ Tripwire cannot see stat-style access (exists, is_file, stat) under the real store | File: tests/tools/engram/conftest.py:27 — single-voice; a stat reads no content and changes nothing, CPython offers no hook for it, and the patched Path.home keeps defaults off the real store
- [BLAKE] ⚪ A TOML sub-table with an unknown key now fails the legacy preview with a one-line error | File: src/tools/engram/settings.py:250 — single-voice; deliberate (design review NB11: never print an empty preview)

## Alice

No issues. Cycle 1 R1 and R2 are resolved; the ContextVar that defers the pin check is reset in `finally`. 197 tests passed in the three touched test files; ruff and mypy clean.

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

## Blake

No spec violation. Four Low notes (two auto-dismissed by the ledger, R4 and R5 above). 234 tests passed across the four settings test files; live probes of harvest and mcp on a legacy-only home behaved as specified. CI matrix not verified.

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

Three Medium (R1, R2, R3). FIX: R1, R2. VERIFY: none. KNOWN: R3 (the test tightening is the fix; production already raised the type).

R1: fail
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

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

No issues found. He ran the engram tests, ruff, ruff format, and mypy.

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

Verdict: 5 findings
Tests: 9720 passed, 0 failed, 17 skipped (reused from last-verification.json at a19adce)

## Post-finalize triage of the 5 discarded findings (2026-11-30)

- dispatch-metrics.jsonl duplicate completion rows: out of scope. The dispatch recorder is in the autopilot plugin, not gems.
- Pin-check context restore untested on a resolver raise: fixed. `test_failed_resolve_does_not_leave_the_pin_check_off` fails when the `finally` reset in `resolve_settings` is removed.
- Regex test passes at base: rejected. Task 6 pinned existing behavior on purpose.
- mcp does not silence the config logger: rejected. The finding itself says stdout stays clean.
- Legacy detector looks only under the resolved data_dir: rejected. The finding itself calls it consistent with the spec.
