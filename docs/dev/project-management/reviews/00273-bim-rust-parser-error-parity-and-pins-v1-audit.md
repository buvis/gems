# Decision Audit Log: 00273-bim-rust-parser-error-parity-and-pins-v1

PRD: `00273-bim-rust-parser-error-parity-and-pins-v1.md`
Started: 2026-12-23T07:41:09Z
Completed: 2026-12-23T07:41:09Z
Autonomous: 6  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-23T07:41:09Z

**Decision**: Unparseable references were treated as ordinary text.

**Choice**: Return a reference error and reject extra YAML documents and invalid field lists.

**Rationale**: Rust could drop later source links when saving a note. Tests reproduced the loss and both readers now refuse those inputs.

### [autonomous] 2026-12-23T07:41:09Z

**Decision**: Windows line endings bypassed both parser checks.

**Choice**: Normalize CRLF and lone CR on the Rust file read path.

**Rationale**: Python already normalizes newlines when opening a note in text mode.

### [autonomous] 2026-12-23T07:41:09Z

**Decision**: Rejecting every rule broke source imports.

**Choice**: Keep rules before a later blank-separated heading in sectioned notes until the first backmatter list starts.

**Rationale**: Two create tests failed at ec58b0e5. Both parsers need the same boundary. A heading within a list can be a YAML comment.

### [autonomous] 2026-12-23T07:41:09Z

**Decision**: The number shim handles unsigned integers through its signed predicate.

**Choice**: Use is_i64 before the general numeric arm.

**Rationale**: The shim exposes the same integer variant for both signs. The unsigned check was redundant.

### [autonomous] 2026-12-23T07:41:09Z

**Decision**: Some commands write the formatted text directly.

**Choice**: Check final Markdown in the formatter, including create previews.

**Rationale**: Prevents format, sync or import from writing a note the active reader cannot load or deleting the readable original.

### [autonomous] 2026-12-23T07:41:09Z

**Decision**: Bare URL and time bullets and comment-only blocks could disappear on save.

**Choice**: Preserve colons with no separator and reject comment-only backmatter.

**Rationale**: Scratch edits lost the text on 32f5d8c7. The regression tests check that the note stays byte-identical.
