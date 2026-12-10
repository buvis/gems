# Decision Audit Log: 00227-rust-front-matter-trailing-empty-key-v1

PRD: `00227-rust-front-matter-trailing-empty-key-v1.md`
Started: 2026-11-30T11:01:31Z
Completed: 2026-11-30T11:01:31Z
Autonomous: 4  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-11-30T11:01:31Z

**Decision**: R1 [3/3] noyalib direct dependency enables default features (fast-int, fast-float, strict-deserialise) that unify into serde_yml's noyalib build and add itoa, ryu, serde_ignored to Cargo.lock

**Choice**: tail sweep fix: noyalib = { version = "=0.0.5", default-features = false, features = ["std"] }, refresh Cargo.lock

**Rationale**: cycle 1 converged (no CRITICAL/HIGH); medium with a clear mechanical fix raised by 3 reviewers; gate session confirmed cst is gated on std only (noyalib-0.0.5/src/lib.rs:453-454)

### [autonomous] 2026-11-30T11:01:31Z

**Decision**: R2-R7 single-voice low findings (R2 whitespace-only final block line, R3 spot-check note, R4 capsule wording, R5 keep-chomp, R6 fail-first evidence, R7 pre-existing colon scalar)

**Choice**: discard to the settled-decisions ledger, reason single-voice

**Rationale**: phase-review single-voice rule; gate session refuted R5 (Rust 'a' = PyYAML 'a'), confirmed R2 as a rare out-of-PRD-case divergence, R6 answered by Blake's 0-skip parity run, R7 pre-existing

### [autonomous] 2026-11-30T11:01:31Z

**Decision**: `noyalib = "=0.0.5"` is added with default features, so it turns on `fast-int`, `fast-float` and `strict-deserialise`. `serde_yml` pulls noyalib with `default-features = false` and only `std` and `compat-serde-yaml`. Cargo's feature unification now applies these to the parser every note goes through, and `itoa`, `ryu` and `serde_ignored` enter `Cargo.lock`. The PRD asks for the existing backend and no new dependency surface. Use `default-features = false` plus only what the `cst` module needs, and re-run `cargo test`. The full suite passes today, so this is a surface-area concern, not a failing behavior.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-30T11:01:31Z

**Decision**: Supplemental audit evidence for 00227 (controller-supplied)

**Choice**: recorded, no change

**Rationale**: Native Sonnet high Pat on task 1 at original SHA cd27055a ran separately: 4 low findings, none critical/high/medium; the default-features issue was fixed by the tail sweep, other low items dispositioned in cycle 1 and guards. Build proved five parity cases fail with original _core and pass with rebuilt signed _core (/tmp/gems-ordered-00227-build-parity-approved.jsonl). Review cleanup: 87 locked Rust tests, 46 parity/cache tests, 0 skips; full suite 9645 passed, 16 skipped, 1 xfail (recorded by build). Controller folded the CHANGELOG entry into unpushed fix commit bc7231f9; reviewed tree 2a1a990fd62d5525689c8046d75dc5818192df63 identical before and after the history-only correction. Known limitation preserved: build reported per-task sequencing limitation (tasks run orchestrator-direct without per-task Tess/Ivan/Pat dispatch).
