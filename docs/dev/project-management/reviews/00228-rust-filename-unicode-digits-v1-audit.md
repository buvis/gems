# Decision Audit Log: 00228-rust-filename-unicode-digits-v1

PRD: `00228-rust-filename-unicode-digits-v1.md`
Started: 2026-11-30T11:55:28Z
Completed: 2026-11-30T11:55:28Z
Autonomous: 7  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-11-30T11:55:28Z

**Decision**: Task 1 acceptance: rg -n "non-ASCII digits" CHANGELOG.md must find one line, but the 00165 Fixed entry already contains that phrase

**Choice**: Keep the PRD-mandated verbatim line; the check finds two lines (the new one is unique by its "in the Rust parser too" wording). Unreachable criterion, not a defect.

### [autonomous] 2026-11-30T11:55:28Z

**Decision**: Task 1 per-task review: sonnet-run.sh failed (OAuth session expired)

**Choice**: Ran Pat via authorized native Claude route: autopilot:worker-opus wrapper, model sonnet, same rendered Pat prompt, read-only

**Rationale**: User-authorized fallback for an expired Anthropic launcher, same model tier

### [autonomous] 2026-11-30T11:55:28Z

**Decision**: Final verification: 1 failure in tests/tools/bim/test_serve_app.py::TestRemoteTokenHandoff::test_sighup_stops_a_real_server_gracefully_without_traceback[127.0.0.1] (full suite PASS 9647 FAIL 1 SKIP 17)

**Choice**: Re-ran TestRemoteTokenHandoff in isolation: 8 passed. Not touched by this PRD (Rust file-name dates only).

**Rationale**: Real-server SIGHUP timing flake under full-suite load; unrelated to the diff

### [autonomous] 2026-11-30T11:55:28Z

**Decision**: Review cycle 1 R1 [3/3] low: CHANGELOG check rg 'non-ASCII digits' finds two lines, not one

**Choice**: discarded with verified reason (ledger)

**Rationale**: Cycle 1 decision gate: PRD requires the line word for word; the 00165 entry already uses the phrase; build already recorded it; no change possible

### [autonomous] 2026-11-30T11:55:28Z

**Decision**: Review cycle 1 R2 [2/3] low: test_invalid_unicode_digit_date_returns_none cannot fail first

**Choice**: discarded with verified reason (ledger)

**Rationale**: Cycle 1 decision gate: PRD-mandated replacement test; old parser returned None for every non-ASCII stem, so fail-first is impossible by design; test still pins no lenient normalization

### [autonomous] 2026-11-30T11:55:28Z

**Decision**: Review cycle 1 R3/R8: test gate red, 2 failures in test_sighup_stops_a_real_server_gracefully_without_traceback (server did not start)

**Choice**: discarded single-voice each (ledger); re-ran TestRemoteTokenHandoff alone at HEAD: PASS 8 FAIL 0

**Rationale**: Cycle 1 decision gate: pre-existing real-server start-up flake under full-suite load; diff does not touch bim serve; out of scope, recorded in the review file

### [autonomous] 2026-11-30T11:55:28Z

**Decision**: Review cycle 1 R4-R7, R9, R10: single-voice medium/low findings

**Choice**: discarded single-voice (ledger)

**Rationale**: Cycle 1 decision gate rule: single-voice medium or low is discarded, never a task; reasons per row in the 00228 ledger

## Supplemental evidence (controller, 2026-11-30)

- Earlier failures: two nested full runs failed the two `bim serve` SIGHUP server tests (server did not start under full-suite load). Both variants passed a targeted check at the same source in 0.55s and 0.41s. The diff does not touch `bim serve`.
- Clean full rerun at HEAD ffb4efeb, isolated env, `.venv/bin/python -m pytest -q -p no:cacheprovider -p inspect_serve_failure --durations=10`: exit 0, 9648 passed, 16 skipped, 1 xfailed in 420.30s. The scratch plugin only captures child output on exceptions at the two server tests and changes no tracked test or skip.
- Build log: Rust red check 1 fail, 1 pass (the intentional invalid-date guard passes before the fix); 5 `filename_date_utc` parity cases passed, none skipped; 88 Rust tests.
- Review ledger records the sporadic SIGHUP timeout. The verified green full run closes the gate.
