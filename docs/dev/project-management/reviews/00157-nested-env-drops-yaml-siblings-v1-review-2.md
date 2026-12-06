---
prd: docs/dev/project-management/prds/wip/00157-nested-env-drops-yaml-siblings-v1.md
review: 2
date: 2026-12-05
head_sha: e5e448858295ac0cad1b79380bfa64f8bbdc0249
codex_thread_id: 01a245fb-f729-7063-b418-6bc48709038b
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
  eve: disabled
dispatch_rows:
  bob: 5110ca44
  carl: e80582ed
---

# Review: 00157-nested-env-drops-yaml-siblings-v1

Diff range: `31ddc1c45131d52ef13f7751a2160dd2d09a5bc3..e5e448858295ac0cad1b79380bfa64f8bbdc0249`

codex_rung_guard: not fired

Standalone run (no `state.json`): no autopilot tasks; findings are reported here, not written as tasks. Cycle 2, incremental review of the cycle 1 rework (`e5e44885`). Consensus engine: legacy. Doubt reviewer: codex (no Eve). Pack: ok. Staging errors: none.

Run notes:

- `review-stage` opened no dispatch rows on a standalone run; rows `5110ca44` (Bob) and `e80582ed` (Carl) were opened and closed `ok` by hand.
- Bob resumed his cycle 1 codex thread (`--resume-thread`), exit 0, complete output.
- Carl: backend copilot, model gemini-3.8-flash, exit 0. He ran mypy on the test file and saw 5 errors (3 untyped helpers at :46/:57/:66 that predate this PRD, and 2 `read-only property` errors at :408/:419 that are the frozen-assignment lines the tests expect to fail). The project's mypy gate covers `src/` only and passed. Not raised by him; noted here.
- Consolidation: `consolidate_findings.py` (script). Bob's FIX/KNOWN bullets parse as prose; they restate R1-R3 and add no rows. Two Blake rows were auto-dismissed by the ledger (below).
- Mechanical checks: no tautological shapes; the fail-first replay line (7 of 8 touched tests pass at `31ddc1c4`) joins R3 as `mech-check`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/4] | 🟡 | `_record_yaml_sources` converts numeric keys to strings. YAML keys `8080` and `"8080"` are distinct, but both write to the same source entry. The later key can overwrite the file attribution for the earlier one. | src/lib/buvis/pybase/configuration/resolver.py:204 | general | BOB |
| R2 | [1/4] | 🟡 | The YAML immutability test deletes only uppercase `BUVIS_FOO_DEBUG`. An inherited `buvis_foo_debug=true` can satisfy the value assertion and let the test pass through the environment-only path. | tests/lib/pybase/configuration/test_resolver.py:411 | general | BOB |
| R3 | [1/4] | 🟡 | Seven of eight touched tests pass on the cycle-1 revision. Those seven cover existing precedence and immutability rules. The numeric-key regression is the one test that fails before this rework. | tests/lib/pybase/configuration/test_resolver.py:209 | general | BOB, mech-check |
| R4 | [1/4] | ⚪ | `_record_yaml_sources` now accepts non-string YAML keys (`str(key)`), outside the Solution text; follows from the cycle-1 R5/R8 rework. Not treated as creep. | src/lib/buvis/pybase/configuration/resolver.py:204 | general | BLAKE |
| R5 | [1/4] | ⚪ | A YAML mapping with a non-string key under `adapters.*`, such as `jira: {8080: p}`, fails validation with "Input should be a valid string" because of `dict[str, Any]` typing in `GlobalSettings`. Predates the change. | src/lib/buvis/pybase/configuration/settings.py:51 | general | BLAKE |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 CLI mapping override no longer deep-merges with env values for the same field (probe: nested env `ADAPTERS__JIRA__SERVER` plus CLI `adapters={"z":{"q":1}}` gives `{"z":{"q":1}}`); asks to record it as an accepted deviation. | File: src/lib/buvis/pybase/configuration/resolver.py:360 — user decision 2026-12-05: same call as the CLI-mapping row; the rework adds the pinning test.
- [BLAKE] ⚪ The merge path skips `BaseSettings.__init__` for every tool; custom `__init__`, `model_post_init` or `exclude=True` would break. | File: src/lib/buvis/pybase/configuration/resolver.py:331 — user decision 2026-12-05: keep one validation path; documented limit; no settings class in src has these.

## Dispositions (reviewer-session verification)

All five rows are closed without rework. No row is a live defect on any path the PRD covers.

- R1: discarded, nit. `_yaml_sources` feeds only `_format_validation_errors` (`resolver.py:424`), to name the file behind a validation error. A wrong name needs an int key and its string twin in one mapping plus a validation error under them. Keeping key types would widen the provenance tuple type across the module for that case. Not worth it.
- R2: discarded. The leak needs a lowercase `buvis_foo_debug` in the test process. `BUVIS_FOO_` is a test-only prefix that no tool reads, and the test passes an explicit `config_path`. The `settings.debug is True` assertion already fails if YAML is not applied and no env variable is set.
- R3: discarded, by design. Cycle 1 (R1, R3/R11, R2) asked for coverage of behaviour already present at `31ddc1c4`; such tests must pass there. The one rework fix (numeric key) fails first, as required. Bob lists this as KNOWN himself.
- R4: accepted. Required by the cycle 1 R5/R8 fix; Blake does not call it creep.
- R5: pre-existing, out of scope. It belongs with the non-string-key loader follow-up recorded in the PRD Implementation notes.

Settled calls are appended to `00157-nested-env-drops-yaml-siblings-v1-ledger.json` (cycle 2 entries).

Prior cycle 1 findings, checked by Alice and Blake: R1, R2, R4, R5/R8, R6, R10 resolved; R3/R11 settled and pinned (`test_resolver.py:285`); R7/R9 settled by design.

## Alice

[ALICE] ✅ No issues found. She verified every cycle 1 finding as resolved or settled and re-ran `test_resolver.py` plus `test_config_errors.py` (116 passed) and mypy on `resolver.py` (clean).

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

Findings: R4, R5 (see table), plus two ledger-dismissed rows. Scratch-HOME probes matched all three evidence cases and every rule: whole-field JSON, nested JSON on one adapter, whole-field plus nested, scalar segment, list value, key spelling kept, `_track_sources` ENV, scalar precedence. Narrow run 118 passed.

B1-B19: pass (all 19 lines in `docs/dev/tmp/blake-output-c2-00157.txt`).

## Bob

Findings: R1, R2, R3 (see table).

R1: fail
R2: fail
R3: pass
R4: fail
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

Backend copilot, model gemini-3.8-flash. [CARL] ✅ No issues found. He ran the resolver, configuration and fctracker settings tests, mypy on `src/`, and the Sphinx build, and left the tree clean.

R1-R4, R6-R13: pass.

Verdict: 5 findings
Tests: 9499 passed, 0 failed, 17 skipped (suite run this cycle)
