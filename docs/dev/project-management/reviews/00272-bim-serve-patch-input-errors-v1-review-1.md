---
head_sha: 1e58bc40239db741f4bb046f74a89cb8dff60647
reviewers: alice, blake, eve, bob
---

## Alice

**00272-bim-serve-patch-input-errors-v1-c1**

Native Claude CLI, claude-sonnet-5-5, high. Session `6883b698-ce22-48a6-b7ff-f34b776900e3`.

[ALICE] ⚪ `handle_create_note` returns `str(exc)` from the pydantic `ValidationError` as the error text. That text is multi-line and includes the pydantic docs URL and the input echo, so it is noisy in the 422 body. It stays correct and in scope, so this is optional polish. | File: src/tools/bim/commands/serve/_actions.py:108 | Task: general
[ALICE] ⚪ I could not run the tests or the fail-first replay, because Bash is disabled in this session. The static check agrees: `check_backmatter` (src/tools/bim/shared/edit_helpers.py:49) rejects empty, whitespace-only and multi-line items, and `_check_key` rejects `Us`, `-us`, `u s` and `""`. The new tests should pass. I did not run the three that the PRD says fail on old code. | File: tests/tools/bim/test_serve_actions.py:400 | Task: general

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

**00272-bim-serve-patch-input-errors-v1-c1**

Native Claude CLI, claude-sonnet-5-5, high. Session `856e58ab-051c-49b2-819b-79f5ec9da699`.

[BLAKE] ⚪ `ValidationError` text goes to the client verbatim (`str(exc)`, multi-line, includes the rejected input value). The spec only asks for `success: false` and a 422, so this is acceptable and minor. | File: src/tools/bim/commands/serve/_actions.py:108 | Task: general
[BLAKE] ⚪ A `reference_delete` patch with no `value` key is now rejected. The spec's guard demands this, but it changes behaviour for delete callers that omit `value`. Existing tests always send `value`. | File: src/tools/bim/commands/serve/_actions.py:40 | Task: general
[BLAKE] ⚪ I did not run the pytest, ruff, or mypy gates. I judged compliance by reading the code and tests only. | File: N/A | Task: general

Spec check, read from the code:
- **Patch guard:** `handle_patch` uses `args.get("field")` and `args.get("value")`. It returns a failure envelope when `field` is not a string or `"value"` is absent. The error text matches the prescribed one.
- **Create guard:** `handle_create_note` wraps `CreateNoteParams(...)` in `try`/`except ValidationError`. It returns `CommandResult(success=False, ...)`, and `from pydantic import ValidationError` is imported.
- **Tests:** `TestPatchInputErrors` has exactly the five named methods, and the helpers are copied, not subclassed.
  - **Missing value:** `test_rejects_missing_value_key` covers both a missing `value` and a missing `field`, and asserts the guard error.
  - **Non-string field:** `test_rejects_non_string_field` asserts the same guard error.
  - **Create note:** the null-backmatter test compares directory listings before and after.
- **Duplicate removal:** `test_patch_action_extends_backmatter` is gone, and `test_accepts_valid_extend_and_delete` remains.
- **Changelog:** the entry is under Unreleased, Fixed, with the exact text, once.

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

## Eve

**00272-bim-serve-patch-input-errors-v1-c1**

Native Claude CLI, claude-fable-5, xhigh. Session `fb08e806-824a-4d6e-a872-f01c1e45a23f`.

Review complete. I verified the diff against the live code, traced the 422 path (`_routes.py:34` maps the `success: false` envelope to 422), confirmed `CreateNoteParams.backmatter: dict[str, str | list[str]] | None` makes `{"us": None}` raise `ValidationError`, confirmed `_check_key`/`check_backmatter` reject every key and list-item case the new tests send, confirmed the duplicate test is gone while `test_accepts_valid_extend_and_delete` remains, and confirmed the changelog entry and the 120-char ruff limit. The implementation matches the PRD's exact edits, all five named tests exist, the three Phase-0 tests genuinely fail on pre-change code (on old code the TestClient re-raises the `TypeError`/`KeyError`/`ValidationError`), and the byte-identity and no-new-file assertions bind to intent. I could not execute the gates: the Bash tool is disabled in this session, so those runs go to VERIFY.

```
FIX:
- (none)
VERIFY:
- The PRD gates were not executed in this review session (Bash disabled) — run exactly: `uv run pytest tests/tools/bim/test_serve_actions.py`, `uv run ruff check src/tools/bim/commands/serve tests/tools/bim/test_serve_actions.py`, `uv run mypy src/tools/`, `uv run pytest -m bim` (with the local-env vars from project memory), and confirm `uv run pytest tests/tools/bim/test_serve_actions.py -k TestPatchInputErrors` collects 5 tests
- The manual mutation gate leaves no artifact — re-run it: restore `field, value = args["field"], args["value"]` at src/tools/bim/commands/serve/_actions.py:39-41, run `uv run pytest tests/tools/bim/test_serve_actions.py -k test_rejects_non_string_field` and confirm it fails, then revert
KNOWN:
- An explicit `"value": null` (key present) with target `metadata` still reaches CommandEditNote as `{field: None}` (src/tools/bim/commands/serve/_actions.py:42) — pre-existing behavior; the PRD's rows name only missing keys and a non-string `field`, and reference targets already reject None at line 50
- `error=str(exc)` on ValidationError returns pydantic's multi-line text including the errors.pydantic.dev URL in the API error field — the PRD's "Exact edits" section mandates this literal except-clause; cosmetic, out of scope
```

```
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

Notes per lens: under doubt, every "must have" row is pinned by a test that fails on the old code or pins real validation behavior; under de-slop, the copied helper bodies in `TestPatchInputErrors` and the `changes: dict[str, Any]` annotation are PRD-mandated or mypy-driven, not slop, and no dead code or speculative generality was introduced.

## Bob

**00272-bim-serve-patch-input-errors-v1-c1**

Native Codex agent, gpt-6.3-astra, high. Session `/root/bob_review`.

[BOB] 🟡 The create route test covers only a null value. A null-only guard could pass while other rejected backmatter shapes return 500. Exercise a non-mapping and a list containing a non-string in the same test. | File: tests/tools/bim/test_serve_actions.py:465 | Task: 1
[BOB] ⚪ Two new route tests exercise existing validation and therefore pass against the pre-change code. The PRD explicitly requires these coverage tests. | File: tests/tools/bim/test_serve_actions.py:450 | Task: 1
[BOB] ⚪ Cannot statically verify: fail-first results, guard mutation, pytest, Ruff and mypy gates | File: N/A | Task: general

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

FIX:
- Only null backmatter is tested for create — tests/tools/bim/test_serve_actions.py:465 — Loop over `{"us": None}`, `["us"]` and `{"us": ["A", 5]}` with the same response and vault assertions.
VERIFY:
- Cannot statically verify runtime gates — Check the Phase 0 replay for three failures and two passes, and the guard mutation for failure of `test_rejects_non_string_field`. Confirm `uv run pytest tests/tools/bim/test_serve_actions.py`, `uv run ruff check src/tools/bim/commands/serve tests/tools/bim/test_serve_actions.py`, `uv run mypy src/tools/` and `uv run pytest -m bim` exit 0.
KNOWN:
- The bad-key and invalid-list tests at tests/tools/bim/test_serve_actions.py:450 and :458 pass against the old implementation — PRD 00272 requires coverage of behavior already implemented by 00261. Removing those tests to satisfy literal R2 would violate the PRD.

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | ⚪ | `handle_create_note` returns `str(exc)` from the pydantic `ValidationError` as the error text. That text is multi-line and includes the pydantic docs URL and the input echo, so it is noisy in the 422 body. It stays correct and in scope, so this is optional polish. | src/tools/bim/commands/serve/_actions.py:108 | general | CONSENSUS, BLIND |
| R2 | [1/4] | 🟡 | The create route test covers only a null value. A null-only guard could pass while other rejected backmatter shapes return 500. Exercise a non-mapping and a list containing a non-string in the same test. | tests/tools/bim/test_serve_actions.py:465 | 1 | CODEX |
| R3 | [1/4] | ⚪ | I could not run the tests or the fail-first replay, because Bash is disabled in this session. The static check agrees: `check_backmatter` (src/tools/bim/shared/edit_helpers.py:49) rejects empty, whitespace-only and multi-line items, and `_check_key` rejects `Us`, `-us`, `u s` and `""`. The new tests should pass. I did not run the three that the PRD says fail on old code. | tests/tools/bim/test_serve_actions.py:400 | general | CONSENSUS |
| R4 | [1/4] | ⚪ | A `reference_delete` patch with no `value` key is now rejected. The spec's guard demands this, but it changes behaviour for delete callers that omit `value`. Existing tests always send `value`. | src/tools/bim/commands/serve/_actions.py:40 | general | BLIND |
| R5 | [1/4] | ⚪ | I did not run the pytest, ruff, or mypy gates. I judged compliance by reading the code and tests only. | N/A | general | BLIND |
| R6 | [1/4] | ⚪ | Two new route tests exercise existing validation and therefore pass against the pre-change code. The PRD explicitly requires these coverage tests. | tests/tools/bim/test_serve_actions.py:450 | 1 | CODEX |
| R7 | [1/4] | ⚪ | Cannot statically verify: fail-first results, guard mutation, pytest, Ruff and mypy gates | N/A | general | CODEX |

## Dispositions

- R1. The PRD specifies the exact validation error conversion, including use of the exception text.
- R2. Both suggested additional shapes returned 422 with `success: false`, unchanged anchor bytes and no new file. The generic catch covers these shapes. The committed test pins the required null case.
- R3, R5, R7 and Eve's VERIFY rows. The coordinator ran the red baseline, mutation and each PRD gate.
- R4. The missing value previously raised KeyError. The PRD requires 422. Reference delete still accepts an explicitly supplied null.
- R6. The PRD requires coverage of the two existing key and value validation cases.
- Eve's metadata-null observation is existing behavior outside this PRD.

## Verification

- Regression baseline had three expected failures and two passes across five named tests. Removing only the string guard made the non-string regression fail. The guard was restored.
- Input tests passed 5/5, patch validation tests passed 12/12, and the complete route file passed 46/46. Ruff and mypy exited 0.
- The BIM suite passed 2,740 tests with 8,719 deselected by marker. Pytest exited 0.
- The first repository suite exposed ten Dot fixture setup errors when the temporary repositories inherited the local Git signing config. All 16 affected two-host tests passed with a temporary global Git config for the test process. The full retry used that config, with no deselections. Pytest exited 0. The verification wrapper exited 3 because its summary parser requires a separate PASS/FAIL/SKIP/EXIT line. Counts below come from pytest's log.
- The CLI declined nested dispatch for Bob and Carl. Bob ran through the documented native Codex fallback. Optional Carl was unavailable. The Workflow tool was unavailable, so Alice ran through the consensus fallback.
- The intake review covered the raw PRD and verified the starting premises. Tess and Ivan ran in separate native Claude CLI sessions using claude-sonnet-5-5 at medium effort. The dispatch ledger records their sessions.
- Pydantic documents the existing model-construction exception behavior used by the create handler. [Pydantic model error handling](https://pydantic.dev/docs/validation/2.12/concepts/models/#error-handling)

Verdict: converged
Tests: 11442 passed, 0 failed, 16 skipped, 1 xfailed (fast-track batch suite)
codex_rung_guard: not fired
