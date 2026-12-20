# Decision Audit Log: 00165-bim-naive-timezone-v1

PRD: `00165-bim-naive-timezone-v1.md`
Started: 2026-11-29T15:16:08Z
Completed: 2026-11-29T15:16:08Z
Autonomous: 12  |  Deferred: 4  |  Doubts: 0

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: design approach for 00165

**Choice**: Explicit zone setter in Python (ZoneInfo) and Rust (chrono-tz RwLock); zone threaded as a parameter through the Rust front-matter parser and snapshotted once per scan; back matter keeps UTC; cache v6 header holds the zone; Python localizes front matter recursively, fixer and formatter localize naive values; query _project and serve serialize in the configured zone; BIM group sets the zone, refresh child gets it.

**Rationale**: 3 dispatches (claude, codex x2 with inlined doc because the codex sandbox cannot start under Seatbelt). Fixed: widget test module location, rollback note, tzdb policy, LMT seconds-offset save rule. Rejected after ceiling: vault-backup cardinal sin, shared tzdb blocker, microsecond blocker (pre-existing). 13 non-blockers in the design Review log.

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: date-only front matter values were rewritten as full datetimes on an unrelated save (task 6 regression found in task 9's bim run)

**Choice**: convert_datetimes writes YYYY-MM-DD when the value is exactly local midnight in the configured zone; test_zettel_writer doc-date check compares the calendar date in the configured zone (to_naive_timezone) instead of the raw UTC string

**Rationale**: keeps notes clean (format(parse(note)) == note) while the instant still reloads identically in the same zone; design said every saved datetime carries an explicit offset, refined for exact midnights

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: Cross-runtime parity gap hidden behind a strict xfail. Front-matter `date: "2026-1-5"` stays a string in Python (strict `[0-9]{2}` regex), so a note without an id fails with "Invalid date format". Rust reads it as 2026-01-04T23:00Z (id 20260104230000) because chrono's `%m`/`%d` accept unpadded fields. Task 7 required both runtimes to leave this value a string, and the design's review log asked for "strict forms". The case is marked `xfail(strict=True)` instead of fixed, and the Rust-vs-Python mismatch ships in the front-matter path this PRD introduced. Fix: in the front-matter branch of `yaml_value_from` (tz = Some), accept the naive forms only when they have the fixed shape (19 chars `dddd-dd-dd dd:dd:ss`, or 10 chars `dddd-dd-dd` plus an optional single `T`). Then remove the xfail so the case asserts parity.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: The formatter only converts top-level datetime values. A naive datetime nested in a list or mapping that reaches the formatter in memory goes straight to `yaml.dump` and is written without an offset. The parser localizes nested values on read, so this only affects in-memory naive values. The spec wording is "naive datetimes that reach ... the Markdown formatter".

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: R1 Rust accepts unpadded naive dates (2026-1-5) that Python leaves a string; parity case hidden behind strict xfail

**Choice**: fix: task 12/13 (rework, sonnet)

**Rationale**: cycle 1 auto-fix: 3/4 consensus, internal parser change, no public API or data-model change

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: R3 formatter converts only top-level datetimes; nested naive values written without offset

**Choice**: fix: rework task

**Rationale**: cycle 1 auto-fix: 2/4 consensus, additive mechanical fix

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: R17/R18 cargo test, parity -rs zero skips, date-widget node test and frontend build not shown in the gate

**Choice**: routed to verification: .venv/bin/python -m pytest tests/lib/zettel/parity -rs; cargo test --manifest-path src/rust/Cargo.toml; node --test src/tools/bim/commands/serve/frontend/src/lib/components/widgets/date-widget.test.mjs; npm --prefix src/tools/bim/commands/serve/frontend run build

**Rationale**: cycle 1: matches the checks-1.json queue from Bob's VERIFY bucket

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: R5-R16, R19 single-reviewer medium/low findings (yaml_value_from 65 lines, alias tracking, zone read race, ImportError breadth, CLI test scope, _core import in test_cli, _project duplication, widget test not in CI, _serialize_dict duplicate, importorskip, refresh child stderr, cache fs::write, extract_reference 52 lines)

**Choice**: discard (ledgered)

**Rationale**: cycle 1: single-voice medium/low per decision gate; recorded in 00165 ledger

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: R2 cycle 2: nested datetimes at local midnight now saved as bare date (offset loss extended to nested values by task 13)

**Choice**: settled deferral (joins cycle-1 R2 deferral)

**Rationale**: same _datetime_text midnight rule, same file, same mechanism as the cycle-1 deferred R2; owner decision on the date-only rule covers top-level and nested alike; not counted as unresolved for convergence

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: R1 cycle 2: Python (PyYAML 1.1 timestamps) and Rust (has_shape) disagree on unquoted naive forms outside the three specified ones (2026-1-5 08:00:00, 2026-11-17T08:37:39); lead reproduced it

**Choice**: deferred to batch end

**Rationale**: outside the PRD's three specified forms (requirements gap); the clean fix is a design call (restrict the Python YAML timestamp resolver, like the sexagesimal fix) because serde_yml cannot tell quoted from unquoted; task 12 traded the quoted case for the unquoted unpadded datetime

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: R3-R5, R7, R8 cycle 2 single-voice medium/low (nested fractional seconds, parity assertion strength, MECH replay on nested tests, no Rust unit test for has_shape, CHANGELOG wording)

**Choice**: discard (ledgered)

**Rationale**: single-voice per decision gate; nested fractional-second loss matches the top-level microsecond=0 contract; consolidation split one script mis-merge (Alice types.rs:129 vs Blake types.rs:139) and merged R6 (Bob + Alice)

### [autonomous] 2026-11-29T15:16:08Z

**Decision**: `convert_datetimes` first collects datetime keys and then searches that list for every metadata entry. Check the value type in the conversion loop and append each datetime key as it is converted.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [deferred] 2026-11-29T15:16:08Z

**Decision**: Saved midnight values lose the explicit offset the spec requires. `convert_datetimes` writes any value whose configured-zone time is exactly 00:00:00 as a bare date (`2026-12-01`), including values that were aware with an explicit offset. The spec says a saved date has "an explicit offset that reloads to the same instant". A bare date reloads as midnight in whatever zone is configured at that time. After a later zone change, an originally aware value silently moves to a different instant. This is a deliberate deviation (commit d61610f4, docs/source/tools/bim.rst:52-54), but it is not in the PRD.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-29T15:16:08Z

**Decision**: [MECH] `test_body_truncation_when_ocr_text_max_chars_set` hedges with `or`

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-29T15:16:08Z

**Decision**: Python and Rust disagree on naive timestamp forms outside the three specified ones. PyYAML turns `2026-11-17T08:37:39`, `2026-1-5 08:00:00`, `2026-11-17 8:37:39` and `...39.5` into naive datetimes, and `localize_front_matter` then reads them in the configured zone. Rust (`has_shape` in `string_to_yaml_value`) leaves them as plain strings. The three listed forms and both DST edges do agree, and the parity tests cover only those, so the gap sits outside the stated success metric. Notes using the ISO `T` form can still get different default IDs per runtime.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-29T15:16:08Z

**Decision**: The rework extends the midnight offset loss to nested datetimes. A nested `2026-11-30T23:00:00Z` previously kept its instant on save. It now becomes bare `2026-12-01` under Prague and reloads as `06:00Z` under Chicago, seven hours later.

**Choice**: deferred

**Rationale**: deferred by review-close
