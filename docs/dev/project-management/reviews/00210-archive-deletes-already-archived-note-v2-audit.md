# Decision Audit Log: 00210-archive-deletes-already-archived-note-v2

PRD: `00210-archive-deletes-already-archived-note-v2.md`
Started: 2026-12-25T14:38:02Z
Completed: 2026-12-25T14:38:02Z
Autonomous: 11  |  Deferred: 1  |  Doubts: 0

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: A forced batch can still overwrite a readable source and report it as left unchanged, when a sibling input with the same id is processed first. Only unreadable inputs are protected from a sibling's write

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: Carryover R10 is still open. The malformed-alias warning assertion is satisfied by the writer's protection warning alone

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: The bim import docs do not say that a source already at its destination is left unchanged even with --force

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: Same order dependence with a hard-link alias: the other input is written, removed, and then overwritten by the alias

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: The assumptions ledger is stale: it says two ordinary inputs with the same id still overwrite each other under --force, which b14b03d7 made false, and that without --force the "already exists" refusal covers the case, which now reports "already written by this import"

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: A forced batch can destroy a readable source that is another input's destination, and reports it as left unchanged

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: The pre-scan silently discards every OSError from samefile(). A one-shot identity failure lets an earlier same-id writer overwrite an in-place input

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: Cycle 3 left one HIGH (stale cached note) at the rework cap

**Choice**: Raised rework_cap to 4 for one bounded fix and one more review; stop if cycle 4 does not converge

**Rationale**: Reversible pause under standing authorization; the HIGH is a regression from cycle 2 rework with a small fix

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: Forced imports reuse note contents read before the first write. If a later source is replaced during the batch, --remove-original publishes its old contents and deletes the replacement

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: A listed input whose identity cannot be checked (symlink loop) refuses other inputs' writes, including to new destinations on Python 3.11 and 3.12, instead of continuing batch siblings

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T14:38:02Z

**Decision**: No test covers the re-raise branch of the resolve guard: an existing destination with a listed path that cannot be resolved must be refused; OSError is not exercised

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [deferred] 2026-12-25T14:38:02Z

**Decision**: A listed path that does not exist but equals another input's destination refuses that write

**Choice**: deferred

**Rationale**: deferred by review-close
