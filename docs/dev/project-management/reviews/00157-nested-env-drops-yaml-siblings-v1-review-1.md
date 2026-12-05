---
prd: docs/dev/project-management/prds/wip/00157-nested-env-drops-yaml-siblings-v1.md
review: 1
date: 2026-12-05
head_sha: 31ddc1c45131d52ef13f7751a2160dd2d09a5bc3
codex_thread_id: 01a245fb-f729-7063-b418-6bc48709038b
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
  eve: disabled
dispatch_rows:
  bob: 70db0ea9
  carl: 5ef89963
---

# Review: 00157-nested-env-drops-yaml-siblings-v1

Diff range: `6eddd48b14a8bef0893eda720e9de99c45048235..31ddc1c45131d52ef13f7751a2160dd2d09a5bc3`

codex_rung_guard: not fired

Standalone run (no `state.json`): no autopilot tasks; findings are reported here, not written as tasks. Cycle 1, full review of one commit (`31ddc1c4`). Consensus engine: legacy. Doubt reviewer: codex (no Eve). Pack: ok. Staging errors: none.

Run notes (fail loud):

- Bob, first dispatch: complete. I misread its verdict block as missing `R5`, but the consensus rubric has no R5 (R1-R4, R6-R13). I sent a needless retry (dispatch row `b432fd35`) and stopped it. Before the stop landed, the retry wrote a second complete review. The first run is Bob's official output (`docs/dev/tmp/bob-output-c1-00157.txt`). The retry output is kept at `docs/dev/tmp/bob-output-c1-00157.retry.txt`. Row `70db0ea9` was closed `format-invalid` in error. The first output was valid.
- The retry raised two claims the first run did not: a `KeyError` when a mapping field has `Field(exclude=True)`, and lost state for settings subclasses with a custom `__init__`. I checked the shared configuration package and every tool `settings.py`: no `exclude=True`, `model_post_init`, `PrivateAttr` or custom `__init__`. Both claims are latent, with no live path. They are recorded here, not in the table.
- Carl: backend copilot, model gemini-3.8-flash, exit 0. He ran `sphinx-build` and left the tree clean.
- Consolidation: `consolidate_findings.py` (script, not model-side). Rows R5 and R8 are the same defect in different words; the script did not merge them.
- Mechanical checks absorbed: the `raises(Exception)` tautology line joins R2 (mech-check), and the fail-first replay line joins R7 and R9 (mech-check).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/4] | 🟡 | Untested spec branches in the overlay: the `None` fallback of `_overlay_env_leaves`, the non-mapping segment replaced by a mapping, whole-field plus nested variables set together, the nested-mapping variable (`ADAPTERS__JIRA='{...}'`) replacing `jira` while `other` stays, and a CLI override over an overlaid field | tests/lib/pybase/configuration/test_resolver.py:209 | general | ALICE, BLAKE, BOB |
| R2 | [2/4] | 🟡 | `test_settings_immutable_after_resolve` accepts any exception via `raises(Exception)`, so an unrelated failure can satisfy the test | tests/lib/pybase/configuration/test_resolver.py:329 | general | BOB, CARL, mech-check |
| R3 | [1/4] | 🟠 | Partial CLI mapping overrides can drop environment siblings: env adapters `{"jira":{"server":"x"}}` plus CLI adapters `{"other":{"k":"v"}}` kept both before, now keeps only `other` | src/lib/buvis/pybase/configuration/resolver.py:352 | general | BOB |
| R4 | [1/4] | 🟡 | `_merge_overrides` now validates every merge through `settings_class.__new__` plus `BaseModel.__init__`, not only nested ones; broad blast radius, documented deviation from PRD rule 4 | src/lib/buvis/pybase/configuration/resolver.py:354 | general | ALICE |
| R5 | [1/4] | 🟡 | `_find_key` calls `.lower()` on every key; a numeric YAML key in the mapping raises `AttributeError` during an overlay | src/lib/buvis/pybase/configuration/resolver.py:102 | general | BOB |
| R6 | [1/4] | 🟡 | `_env_nested_paths` builds the nested prefix twice (f-string check plus `+ 2` slice); name it once | src/lib/buvis/pybase/configuration/resolver.py:95 | general | BOB |
| R7 | [1/4] | 🟡 | `test_whole_field_env_still_replaces_the_yaml_value` passes on the base revision and does not exercise whole-field plus nested variables together | tests/lib/pybase/configuration/test_resolver.py:208 | general | BOB, mech-check |
| R8 | [1/4] | 🟡 | `_find_key` raises AttributeError on non-string mapping keys | src/lib/buvis/pybase/configuration/resolver.py:102 | 2 | CARL |
| R9 | [1/4] | ⚪ | `test_whole_field_env_still_replaces_the_yaml_value` passes against the pre-change code; the PRD says this is intended | tests/lib/pybase/configuration/test_resolver.py:231 | general | ALICE, mech-check |
| R10 | [1/4] | ⚪ | The early `return []` inside the scan loop of `_env_nested_paths` is easy to misread; add a one-line comment | src/lib/buvis/pybase/configuration/resolver.py:92 | general | ALICE |
| R11 | [1/4] | ⚪ | CLI override of a mapping field is no longer deep-merged with nested env keys (probed); agrees with "CLI wins" but no test pins it | src/lib/buvis/pybase/configuration/resolver.py:350 | general | BLAKE |

## Dispositions (reviewer-session verification)

- R1: valid, in scope. PRD rule 4 names the nested-mapping case explicitly, and rules 2 and 3 name the fallback and the non-mapping replacement. Add four small tests in `test_resolver.py`.
- R2: pre-existing test, not touched by this diff. Out of scope; KNOWN per Bob.
- R3: real behaviour change, but unreachable today. The only CLI overrides are the scalars `debug` and `log_level` (`click_integration.py:428`, `resolver.py:248`). The result agrees with "CLI wins". Downgrade to ⚪; pin it with a test (shared with R11).
- R4: accepted deviation, documented in the PRD implementation notes. No settings class in `src` overrides `__init__`, `settings_customise_sources` or `model_post_init`. A docstring note on the risk is enough.
- R5 and R8: one defect, confirmed live. Carl ran `_find_key({8080: True}, '8080')` and got `AttributeError: 'int' object has no attribute 'lower'`. Valid, in scope: compare only `str` keys, with a regression test.
- R6: style nit, optional.
- R7 and R9: the PRD calls the test a kept-rule guard; the replay result is by design. The whole-field-plus-nested case belongs in R1's tests.
- R10: optional comment.
- R11: see R3.

## User decisions (2026-12-05)

1. Rework the defects in a fresh work session on this branch, then run a cycle 2 review in another fresh session.
2. R3/R11: accept "CLI replaces the whole field"; pin it with a test. No deep-merge.
3. R4: keep the single `BaseModel.__init__` path; add a docstring note on its limit (custom `__init__`, `model_post_init`, excluded fields).
4. R6/R10: fold both into the rework.
5. R2: fix in the rework: expect `ValidationError`, and add a YAML-merged case so the new path is checked as frozen.
6. Bob's dispatch row `70db0ea9`: corrected in place to `outcome ok`.

Settled calls are in `00157-nested-env-drops-yaml-siblings-v1-ledger.json`.

Rework scope (fresh session):

- R5/R8: `_find_key` compares only `str` keys; regression test with a number key beside the matched key.
- R1: tests for the nested-mapping variable (`ADAPTERS__JIRA` JSON drops YAML `jira.token`, keeps `adapters.other`), the missing-path `None` fallback (env value wins), the non-mapping YAML segment replaced by a mapping, and whole-field plus nested variables set together (whole field wins).
- R3/R11: test that a CLI mapping override replaces the field even when a nested env variable is set.
- R4: docstring note in `_merge_overrides`.
- R6: name the nested prefix once in `_env_nested_paths`; R10: one-line comment on the early return.
- R2: `pytest.raises(ValidationError)` plus a YAML-merged frozen case.

## Alice

Findings: R1, R4, R9, R10 (see table).

R1: fail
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

Findings: R1, R11 (see table). He verified both new functions against PRD rules 1-3, `_track_sources` unchanged, the CHANGELOG line, and the docs paragraph. A narrow run passed 602 tests. A scratch-HOME probe confirmed that key spelling, the non-mapping replacement, sibling keep, and deeper-over-shallower all work.

B1-B19: pass (all 19 lines in `docs/dev/tmp/blake-output-c1-00157.txt`).

## Bob

Findings: R1, R2, R3, R5, R6, R7 (see table).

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
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Backend copilot, model gemini-3.8-flash. Findings: R2, R8 (see table). He confirmed the `_find_key` crash live, and mypy and the Sphinx build ran.

R1-R4, R6-R13: pass.

Verdict: 11 findings
Tests: 9492 passed, 0 failed, 17 skipped (suite run this cycle)
