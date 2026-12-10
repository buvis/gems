# Decision Audit Log: 00225-zettel-extract-reference-split-v1

PRD: `00225-zettel-extract-reference-split-v1.md`
Started: 2026-11-29T21:24:00Z
Completed: 2026-11-29T21:24:00Z
Autonomous: 4  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-11-29T21:24:00Z

**Decision**: Task 2 build pipeline deviations: Devon round, Pat route, red-check

**Choice**: Devon not dispatched; Pat ran via native autopilot:pat (sonnet) after sonnet-run.sh OAuth failure, 1 LOW (param annotation) left unchanged; red_check skipped

**Rationale**: PRD 00225 pins exact test text and forbids other test edits, Devon would overwrite the live helper; PRD pins the helper signature; refactor tests are green at base by design, equivalence proven by 22 tests green before and after

### [autonomous] 2026-11-29T21:24:00Z

**Decision**: R1: new error-path tests pass at base (fail-first replay)

**Choice**: discarded (single-voice), ledgered

**Rationale**: PRD 00225 requires both tests to pass before and after the behavior-preserving split

### [autonomous] 2026-11-29T21:24:00Z

**Decision**: R2 and R3: list[dict] annotation contradicts the list guard; non-string back-matter key raises AttributeError and stops the Python find_all scan

**Choice**: discarded for 00225 (single-voice), ledgered; follow-up PRD 00240-zettel-reference-non-string-key-v1 created in backlog and added to the branch ship gate

**Rationale**: R3 verified pre-existing (AttributeError on '- 1: x'); PRD 00225 forbids behavior change and fixes the helper text verbatim

### [autonomous] 2026-11-29T21:24:00Z

**Decision**: Review cycle 1 reviewer routing: codex-run.sh and gemini-run.sh exit 3 (nested-dispatch guard, CODEX_SESSION_ID set)

**Choice**: Bob ran as Claude fallback (autopilot:worker-opus, opus, high) on his exact inlined prompt; Carl recorded unavailable, not latched

**Rationale**: SKILL.md step 5 exit-3 fallback and operator instruction; exit 3 is a guard refusal, not exit 4
