# Decision Audit Log: 00265-bim-malformed-front-matter-note-rewritten-v1

PRD: `00265-bim-malformed-front-matter-note-rewritten-v1.md`
Started: 2026-12-17T07:10:31Z
Completed: 2026-12-17T07:10:31Z
Autonomous: 1  |  Deferred: 2  |  Doubts: 0

### [autonomous] 2026-12-17T07:10:31Z

**Decision**: test_accepts_empty_front_matter_block_in_both_parsers has no assertion, so it only shows that nothing raises. Assert the outcome instead, for example that both parsers return empty metadata and that the body text is kept.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [deferred] 2026-12-17T07:10:31Z

**Decision**: F1. A valid import can still overwrite a malformed note that the same batch skips if the valid note’s ID resolves to the skipped file and `--force` is set. The branch already tracks this collision in PRD 00267.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-17T07:10:31Z

**Decision**: yaml_to_map labels every integer front matter block "float" (is_f64 arm matches integers); only the pinned prefix matters, nothing breaks. Single voice; deferred as a follow-up.

**Choice**: deferred

**Rationale**: deferred by review-close
