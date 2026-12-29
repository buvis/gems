# Decision Audit Log: 00282-bim-create-error-output-markup-v1

PRD: `00282-bim-create-error-output-markup-v1.md`
Started: 2026-12-27T14:35:53Z
Completed: 2026-12-27T14:35:53Z
Autonomous: 4  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-27T14:35:53Z

**Decision**: Simplification: the two new tests are identical except for `args` (same chdir, four-path settings mock and asserts). Replace them with one test parametrized over the `--body-file` and `--section` argument lists; behavior is unchanged and there is still one case per site

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-27T14:35:53Z

**Decision**: Pre-existing and excluded by the task ("Do not touch other console.panic calls"): the unknown-answer panic still reads user text as markup. `bim create -t project -a 'k[/x]=1'` raises `MarkupError` (reproduced with mocked settings in a temp dir). The fix would be `escape(...)` on that message

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-27T14:35:53Z

**Decision**: R3: escape() leaves Rich emoji codes active in a file name

**Choice**: discarded

**Rationale**: single-voice; the PRD prescribes escape()

### [autonomous] 2026-12-27T14:35:53Z

**Decision**: R1, R2: duplicate tests; unknown --answer key printed as markup

**Choice**: queued in the tail sweep

**Rationale**: two reviewers each; R2 makes the CHANGELOG claim false and crashes with MarkupError
