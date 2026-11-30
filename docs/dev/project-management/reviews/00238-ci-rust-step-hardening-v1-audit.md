# Decision Audit Log: 00238-ci-rust-step-hardening-v1

PRD: `00238-ci-rust-step-hardening-v1.md`
Started: 2026-11-30T16:04:41Z
Completed: 2026-11-30T16:04:41Z
Autonomous: 7  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-11-30T16:04:41Z

**Decision**: R1: cargo fmt ban matches only the literal substring (merged with the [MECH] fail-first replay line for the same test)

**Choice**: discard (verified reason)

**Rationale**: cycle 1: [MECH] part is a computed fact, not a defect: a ban on a compliant tree passes at base by design, and the coordinator base-file replay shows the widened scan is pinned (cargo fmt in publish.yml and a new extra.yaml pass the old test and fail the new one). Substring part is out of spec: the PRD must-have names cargo fmt literally, a missed variant still turns CI red on the existing drift, and a bare rustfmt match would false-positive on rustup component add rustfmt; Bob files it KNOWN, Blake calls it within spec

### [autonomous] 2026-11-30T16:04:41Z

**Decision**: R2: pin test does not reject job-level or workflow-level defaults.run (shell, working-directory) on lint

**Choice**: tail sweep (fix)

**Rationale**: cycle 1: two voices (Alice, Bob FIX); verified: lint and the workflow carry no defaults today and nothing pins that; defaults.run.shell echo {0} neuters the step silently, the same mutation as Problem item 2 shell echo {0} by another route; additive test-only change

### [autonomous] 2026-11-30T16:04:41Z

**Decision**: R4: Linux CI success criterion not run

**Choice**: discard (single-voice)

**Rationale**: cycle 1: single voice (Blake); true but it is the outer controller's post-push item by design; expected count corrected to 104 (R3)

### [autonomous] 2026-11-30T16:04:41Z

**Decision**: R5: first-position cargo step hides later lint results when it fails

**Choice**: discard (single-voice)

**Rationale**: cycle 1: single voice (Bob, who files it KNOWN); the PRD requires this placement so --locked sees the committed lock; the Linux link risk is already in the PRD Risks with a new-PRD owner

### [autonomous] 2026-11-30T16:04:41Z

**Decision**: R3: PRD success criterion expects 81 passed, the crate has 104 tests

**Choice**: routed to verification

**Rationale**: cycle 1: matches the checks-1.json entry (source bob); command: cargo test --locked --manifest-path src/rust/Cargo.toml with the scratch CARGO_HOME and CARGO_TARGET_DIR under docs/dev/tmp/ordered-autopilot; coordinator run at d76abbd1 gave 104 passed, 0 failed; the post-push Linux CI check must expect 104, not 81

### [autonomous] 2026-11-30T16:04:41Z

**Decision**: The pin test blocks job-level `if` and `continue-on-error` on `lint`, but not `defaults.run.shell` or `defaults.run.working-directory`, `env`, or `container`. Any of these can neuter the step without touching the step dict. This goes beyond the listed Problem item 2 mutations and the PRD's Must-have, so it is optional.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-30T16:04:41Z

**Decision**: Tail sweep task 3 per-task review lane: sonnet-run.sh exit 1, OAuth session expired

**Choice**: native autopilot:pat at model sonnet

**Rationale**: cycle 1: operator-authorized native Claude route for the same tier when an expired Anthropic launcher blocks a required reviewer; Pat reply passed parse_review.py (CLOSURE resolved, NO FINDINGS); dispatch rows 4546d573 (error) and d7ccd35b (ok)
