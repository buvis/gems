# Decision Audit Log: 00272-bim-serve-patch-input-errors-v1

PRD: `00272-bim-serve-patch-input-errors-v1.md`
Started: 2026-12-20T21:11:36Z
Completed: 2026-12-20T21:11:36Z
Autonomous: 3  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-20T21:11:36Z

**Decision**: PRD 00272 intake found an unpinned missing-field requirement

**Choice**: Keep all five named test methods and add missing field within the missing-key test, with error text.

**Rationale**: The PRD requires missing field and missing value to return 422 and name the problem. Keep confinement precedence and explicit null for reference_delete.

### [autonomous] 2026-12-20T21:11:36Z

**Decision**: dict inference changed after using args.get

**Choice**: Declare changes as dict[str, Any].

**Rationale**: This preserves the original type across the metadata and validated backmatter branches; mypy accepts both assignments after the annotation.

### [autonomous] 2026-12-20T21:11:36Z

**Decision**: Additional malformed create backmatter shapes

**Choice**: Retain the PRD test for a null entry and probe two additional shapes through the route.

**Rationale**: The model-wide catch returned 422 and left the vault unchanged for a top-level list and a list with a non-string entry. The fast-track verification rule keeps medium findings out of rework.
