---
prd: docs/dev/project-management/prds/wip/00229-zettel-date-text-parity-v1.md
review: 1
date: 2026-11-30
head_sha: c9878b57ae902ff2a2e689cc205e14f1ada533c9
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 0aa3f0d6
  carl: c49745c7
---

# Review: 00229-zettel-date-text-parity-v1

Diff range: `dc931c47e5d0978d84deb39993fc1878d2300caf..c9878b57ae902ff2a2e689cc205e14f1ada533c9`

codex_rung_guard: not fired

## Review Summary

Reviewed: 8 completed tasks
PRDs checked: 00229-zettel-date-text-parity-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00229-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 41 test functions in 2 files, no `[MECH]` hit. Fail-first replay: 142 touched tests ran at base `dc931c47`, 55 failed there, 87 passed; the replay `[MECH]` line is absorbed into R7 (finder `mech-check`).

Mechanical facts: `parse_date_text` 32 lines, `localize_front_matter` 13 lines; the Rust files are not measured by the `ast` block (non-python).

Gate-session checks (same HEAD, same sandbox, test env as the gate command):
- `cargo test --manifest-path src/rust/Cargo.toml` (CARGO_HOME `docs/dev/tmp/ordered-autopilot/cargo-home`): 95 passed, 0 failed, 0 ignored, including the 7 `types::date_text_tests` tests and `parser::naive_front_matter_tests::back_matter_values_keep_their_text`. Closes R5.
- `python3 docs/dev/tmp/full_suite.py tests/lib/zettel/parity -rs`: `PASS 111 FAIL 0 SKIP 0 EXIT 0`; `_core` (built 13:17, after the last `types.rs` edit at 13:14) loaded. The gate log (`docs/dev/tmp/gate-4d48a10.log`) reads `9846 passed, 16 skipped, 1 xfailed`, so none of the 17 non-passes is a parity test, and the diff adds no `xfail` or `skip` marker. Closes R6.
- R9 verified (`docs/dev/tmp/check_00229_tagged.py`, `check_00241_cases.py`, zone Prague): `when: !!timestamp 2026-02-30` raises a raw `ValueError` in Python and stays `2026-02-30` in Rust; `!!timestamp 2026-11-17T08:37:39` and `!!timestamp 2026-1-5` are datetimes in Python and strings in Rust. Over the 64 `DATE_TEXT_CASES` texts tagged, 41 differ from the untagged Python result (27 raise). A text-only `!!timestamp` constructor on `_ZettelSafeLoader` makes all 64 match and gives Rust parity for the five probed texts; `mypy --strict` accepts the typed form. The PRD keeps the `date`/`datetime` branches for explicit tags, and the design doc records the divergence as out of scope, so the fix goes to follow-up PRD `docs/dev/project-management/prds/backlog/00241-zettel-timestamp-tag-follows-date-text-rule-v1.md`, added to the branch ship gate in the project capsule.
- R8: PRD Risks hands the string-`date` `set_default_id` case to backlog PRD `00230-zettel-string-date-leaves-id-unset-v1.md` (present in `prds/backlog/`).

Gate notes (decision gate, cycle 1): no Critical or High row; `autopilot gate --assert-constraint-met` exited 0, so the cycle converged. Every row is a single-voice Low, so all nine are discarded with verified reasons in `00229-zettel-date-text-parity-v1-ledger.json`, and `review-close --batch-id decision-gate` created no task. The tail sweep selects nothing and is skipped. R9 is owned by follow-up PRD 00241, R8 by 00230.

Verification-check queue: none written. No Eve lane ran. Bob's fallback emitted a VERIFY bucket with two items. Neither is one runnable project command: the first carries a `CARGO_HOME=$PWD/...` prefix (variable expansion), the second has a `...` placeholder and needs a `_core` rebuild first (not queued: command shape). The gate session ran both checks above.

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a codex controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt; the only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00229-c1-20261130.md`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal (backend would have been copilot, `mise which copilot` resolves; none was selected). Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`0aa3f0d6` bob, `c49745c7` carl) were ended by hand with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | ⚪ | The statement `result.astimezone(timezone.utc)` discards its value and is used only to raise `OverflowError` for the range check. A one-line comment saying so would stop a reader mistaking it for dead code. | src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py:129 | 4 | ALICE |
| R2 | [1/3] | ⚪ | `DATE_TEXT_RE` is a private `static` in `src/rust/src/types.rs`, not an exported symbol. The PRD lists it under Exports. Nothing outside `types.rs` uses it, so this has no effect on behavior. | src/rust/src/types.rs:131 | 1 | BLAKE |
| R3 | [1/3] | ⚪ | The new `bim.rst` paragraph lists only `Z` or `+HH:MM` offsets. The rule also reads `+HHMM` and `HH:MM` with a leading space, which is accepted but undocumented. This matches the PRD's own docs wording, so it is not a defect. | docs/source/tools/bim.rst:52 | 12 | BLAKE |
| R4 | [1/3] | ⚪ | The `_normalize_datetime` docstring is now stale. It says the naive branch "remains only for back-matter and in-memory values", but after this PRD back matter never yields a datetime in either runtime. | tests/lib/zettel/parity/test_rust_python_parity.py:154 | 7 | BOB |
| R5 | [1/3] | ⚪ | The supplied gate is pytest only (9846 passed, 17 skipped). No `cargo test` result is in evidence, but the PRD exit criteria for Phase 0 and Phase 2 require it. | src/rust/src/types.rs | 1 | BOB |
| R6 | [1/3] | ⚪ | The gate reports 17 skips, and nothing shows that none of them is a parity test. The parity tests skip when `_core` is missing, and the PRD says a parity skip counts as a failure. | tests/lib/zettel/parity/test_rust_python_parity.py | 7 | BOB |
| R7 | [1/3] | ⚪ | Fail-first replay: 87 touched parametrized cases pass against the pre-change code. They are accepted padded forms and rejects that were already strings, so they pin preserved behavior on purpose. Every new test function also has cases that fail at base. | tests/lib/zettel/infrastructure/test_markdown_parser.py | 4 | BOB, mech-check |
| R8 | [1/3] | ⚪ | More Python front-matter `date` values now stay strings, for example unquoted `2026-11-17T08:37:39`. When such a note has no stored id, Python `set_default_id` raises `Invalid date format`, while Rust leaves the id unset. | src/lib/buvis/pybase/zettel/domain/entities/zettel/fixers/set_default_id.py:25 | general | BOB |
| R9 | [1/3] | ⚪ | An explicit `!!timestamp` tag still skips the shared rule in Python. The `date` and `datetime` branches have no year or calendar gate, while Rust reads the tagged text through `DATE_TEXT_RE`. | src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py:92 | 4 | BOB |

## Alice

No Critical, High or Medium findings. One low note (R1, the discarded `astimezone` result in `parse_date_text` deserves a comment). All twelve consensus rules pass.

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

No behavioral defects. Two low notes (R2 `DATE_TEXT_RE` is private though listed under Exports, R3 the docs paragraph omits the `+HHMM` and space-offset spellings, as the PRD's own wording does). Blake confirmed both pattern bodies equal the PRD pattern, the Rust and Python conversion order, the removed helpers, the back-matter text rule, every required test and `NAIVE_ID_CASES` entry with no xfail, `CACHE_VERSION` 6 against master 5, and the two `rg` doc checks. Ran `cargo test date_text` 7 passed, the three parity selections 69 passed with no skip, `test_markdown_parser.py` 166 passed.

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

Claude fallback (see Agent Status). Six low findings (R4 stale `_normalize_datetime` docstring, R5 no cargo evidence, R6 skip evidence, R7 replay passes at base by design, R8 string `date` with no id, R9 tagged `!!timestamp`). FIX: R4. VERIFY: R5 and R6 (not queued: command shape; the gate session checked both, see Review Summary). KNOWN: R7, R8 (owned by 00230), R9 (verified in the gate session, owned by follow-up 00241).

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

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Not run: `gemini-run.sh` exit 3 (nested-dispatch guard, `CODEX_SESSION_ID` set). No backend or model was selected.

Verdict: 9 findings
Tests: 9846 passed, 0 failed, 17 skipped (reused from last-verification.json at 4d48a10)
