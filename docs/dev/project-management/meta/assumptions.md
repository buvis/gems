# Assumptions ledger (PRD 00153 bim tx ingest)

## 1: bim tx: source state, mirror scan, pending/move selection and the status pending line

- Tess: `pending_sources` equals len(pending) + len(deferred), the same p as the status line; the orchestrator fixed it to 0 when no roots are configured or the state is unreadable.
- Tess: `CommandTxStatus` passes its own `now` to `select_sources` for the settle window.
- Tess: status with an unreadable state file still returns `success=True`.
- Tess: an exactly 1 MiB file is within the limit ("over" the limit is skipped).
- Tess: the settle window compares age < settle_minutes*60 seconds without rounding.
- Ivan: ambiguous lists only files that reach step 3 with candidates, not recorded or settling peers.
- Ivan: unreadable state in status skips the scan; line "sources: state unreadable", `pending_sources` 0, warning "source state unreadable: <err>".
- Ivan: ambiguous warning text: "ambiguous move skipped: <citation> has no single gone source to move from; ingest it by PATH to take it as new".
- Ivan: `file_for_path` builds `rel` from the resolved file path and does not apply the hidden, suffix or size checks.
- Ivan: state JSON is written with indent=2, sorted keys and a trailing newline.
- Ivan: a symlink loop in a mirror is reported as an "unreadable" warning.
- Orchestrator: `bim tx status` in the CLI does not pass mirrors yet; task 8 wires it.

## 2: bim tx: work-tree gate, tx identity, per-vault lock and git read helpers

- Tess: `landed_commit` outside a work tree raises `GitCommitError`; `index_blobs` outside the repo raises `GitCommitError("git ls-files failed: ...")`.
- Tess: `tx_lock` creates the state dir; the lock file stays on disk after release (same inode), never unlinked.
- Tess: "landed" means reachable from HEAD; a commit on an unmerged side branch is not landed.
- Tess: a repo at the zettelkasten level (not the vault root) is refused by the gate (design anchors the gate at `vault_root`; review N3 suggested the folder).
- Ivan: `tx_state_dir` is imported from `paths`; `landed_commit` checks the work tree first so "outside" raises and "unborn HEAD" gives None.
- Ivan: the `git show --name-only` target-set check of `landed` is left to the staging caller (task 3).

## 3: bim tx: snapshots, write set, apply/commit with ownership-aware rollback and crash recovery

- Tess: staging tests live in `tests/tools/bim/tx/test_staging_safety.py` (test_run_safety.py would pass 800 lines).
- Tess: the manifest file is `manifest_dir(paths) / f"{tx_id}.json"` and stores vault-relative target paths.
- Tess/Ivan: a failed commit's `ApplyError` carries the git stderr and the rollback "left in place" lines.
- Tess: a symlinked note pointing outside the folder is skipped with no warning (iter_note_files drops it).
- Ivan: landed check passes the needle `"Tx-Id: <tx_id>"`; `ingested_at` is UTC ISO with whole seconds.
- Ivan: a malformed manifest raises `ApplyError` naming it and keeps it; a `GitCommitError` from `landed_commit` during the unwind becomes `RecoveryRequiredError`.
- Ivan: blob ids are SHA-1 of the raw bytes; clean filters or sha256 repos leave targets staged after an unwind.
- Orchestrator: the `git show --name-only` target-set check was not added (Tx-Id whole-line match is unique per transaction); `head_sha` added to git_commit.py to replace a private HEAD reader.
- Open LOW notes from Pat on task 3 (not fixed): `_undo` takes a precomputed flag; two inline byte-compare loops could share a helper; the error-class selection reads awkwardly; `RecordPendingError` after a landed commit replaces an original `KeyboardInterrupt`.

## 4: bim tx: strict ingest payload and note rendering (ids, drafts, edits, final validation)

- Tess: the closed vocabularies may be enforced by the payload or the render step (both raise `ValueError`).
- Tess: a doubt without a claim renders `claim: None`; the handle in `target.to` passes through render unchanged (the pipeline maps it to a path).
- Orchestrator: one test case was self-contradicting (the other list kept index 1); fixed in the test.
- Ivan: `concept_type` and doubt `mode` are the str-Enums `ConceptType`/`DoubtMode`; `NewNoteType` is a Literal copied from `NEW_NOTE_TYPES`.
- Ivan: `date`/`updated` are aware datetimes; `RenderedNote.text()` rewrites each aware top-level datetime line with its own offset because `serialize` writes local time.
- Ivan: `render_edit` drops forbidden and colon tags without a warning (no `warnings` parameter); it removes `claims` when the edit has none.
- Open LOW notes from Pat on task 4 (not fixed): `NewNoteType` can drift from `NEW_NOTE_TYPES`; the datetime regex rewrite in `text()` is fragile; dropped-tag warnings are appended before validation can still fail; edits drop tags silently.

## 5: bim tx: MOC resolution and member blocks, conflict shapes, corroborations and note handles

- Ivan: only conflicts drop on a rejected target; corroborations of a rejected note still get a `supports` link (design Q1 left open; klyreon behavior kept).
- Ivan: `apply_links` resolves draft doubt targets first (`resolve_target` + `require_claim`) and writes the target's vault path into the rendered doubt.
- Ivan/Tess: `note_handle` raises a plain `ValueError` for a path outside the folder; journal lines name vault-relative paths.
- Tess: conflict doubts append after existing doubts on both sides; a member counts as linked when the block already links its target.
- Orchestrator: split hygiene flags `CONFLICT_CASE_NAMES` as unused; kept for the task 10 qualification runner.
- Open LOW notes from Pat on task 5 (not fixed): rejected-target check reads the original note, not an earlier supersede in the same payload; duplicate aporia doubts are not deduped; `_apply_conflict` could split per shape; `_edit_index` assumes the body is a byte suffix of the raw text.

## 6: bim tx: shipped ingest prompt, voice loading and the tx-run journal note

- Orchestrator: journal headings are `name.replace("_", " ").capitalize()` in field order; a missing voice.md falls back to the default with a warning; a starter marker anywhere falls back; only the H1 is removed from a voice with front matter.
- Ivan: the journal title uses the wall clock of `created`'s own zone; the journal id is written unquoted (reads back as int; the validator uses `str()`).
- Ivan: the prompt keeps klyreon's extra rules (at most four H2 sections, claims of at most 40 words) that no code enforces.
- Open LOW notes from Pat on task 6 (not fixed): `fields(self)[3:]` slice in journal text; the voice front-matter regex misses CRLF and front-matter-only files; the H1 strip is not anchored to the body start.

## 7: bim tx: ingest pipeline and CommandTxIngest

- Ivan: tx_id is `<journal id><8 hex>-<n>`; the manifest is `manifest_dir(paths)/<tx_id>.json`.
- Ivan: journal entries: committed = citation; failed = `<citation>: <reason>`; moved = `<old> -> <new>`; apply_links and skip lines go to `skipped`.
- Ivan: an explicit PATH uses settle 0 and no cap; a unique move runs that move; an unchanged hash warns; every other case (ambiguous included) ingests the file.
- Ivan: dry-run lines: `would ingest:`, `move:`, `settling:`, `deferred:`, `ambiguous:`, or "nothing to ingest"; absent roots warn "mirror root not on this host: <name>".
- Ivan: a missing backend outside dry run fails with "ingest needs an LLM backend; only a dry run works without one".
- Tess: a recorded source whose mirror file is gone (no matching hash) is neither a failure nor a move.
- Open LOW notes from Pat on task 7 (not fixed): `_move_still_valid` rescans mirrors per move; `_ask_backend` returns a union; a `RecordPendingError` failure is not committed to the journal; `_with_source` can raise on a note without a source line; `_skip` mutates and returns.

## 8: bim tx ingest CLI, backend resolution and adapter smoke tests

- Ivan: a limit below 1 panics with "--max-sources must be at least 1, got N" (same for --timeout) before any path or backend work.
- Ivan: result warnings go to stderr; on failure the full per-source output prints before the error; `report_result` gets the result without warnings so nothing prints twice.
- Tess: `test_ingest.py -k cli` imports helpers from `test_ingest_cli.py` (cross-module test helpers).
- Tess: the `ollama` kind sends the schema only in the prompt (`format: json`); `openai` also sends it in `response_format`.
- Open LOW notes from Pat on task 8 (not fixed): `or` fallback for limits reads as if 0 were valid; two assignments on one line; the warnings-clearing workaround around `report_result`.

## 10: live qualification of both ingest backends

- User decision (2026-11-30): after Qwen3.8-27B failed 0/3, serve another local model and rerun the criterion unchanged. The passing run (2026-12-06) used unsloth/gemma-4-31B-it-GGUF:UD-Q4_K_XL on Homebrew llama.cpp b12774, behind the 8080 forwarder.
- The report records model id, build and backend settings, not the server's sampling flags. The passing gemma server ran with `--temp 0.1 --ctx-size 32768 --flash-attn on --cache-type-k q8_0 --cache-type-v q8_0 --jinja`.
- The head llama-server build (`~/.local/share/llama-cpp-head`) no longer starts: it links `openssl@3`, which Homebrew replaced with `openssl@4`.
- Code change found by the live run: the reply schema now encodes the per-concept-type claim rule (fd893f27), as a plain union because the Claude CLI's strict `--json-schema` rejects Pydantic's `discriminator` keyword (eb064acf).
- LOW notes from Pat on task 10, fixed 2026-12-09: the runner pins the full id `claude-sonnet-5-5` (not the alias `sonnet`), writes a `Limits:` line in the report, and probes the llama.cpp model again after the runs (a different model fails the provider). Not fixed: a swap and swap-back between two cases goes unseen. The PASS report of 2026-12-06 predates this change; the rerun that review-2 R8 asks for records the new lines.
- R8 rerun, 2026-12-10: at 1da07d95 claude failed 1/3 (two cases refused with `h1-exactly-one`: Sonnet repeated the title as a body H1, which render also writes). bf74579d drops that leading H1 and states the rule in the prompt; the rerun at bf74579d passed 3/3 on `claude-sonnet-5-5` (Claude Code 2.1.345) and on Gemma 4 31B (llama.cpp b12977). Report: `reviews/00153-bim-tx-backends.md`.

## 11: [D1] tx staging hardening (cycle 1 rework)

- Landed means the Tx-Id line plus every target in the commit's changed-file list; byte equality is not checked. A target whose new bytes equal its committed bytes is absent from the commit, so after a crash its commit counts as not landed and is unwound (no data loss, the source re-ingests).
- One index check, inside `commit_paths` right before its `git add`, covers every race moment; plan-time index entries are read right after `_check_plan`.
- A failed run-journal commit is retried once before the next source or move transaction (`retry_journal`); the `_move` call has no test of its own.
- `head_sha` still returns "" for an unborn HEAD; its GitCommitError path is wrapped but never raises today.
- A run-level OSError (lock or state dir) returns "cannot use the tx state dir: <OSError text>"; the OSError text names the path, so `lock.py` is unchanged.
- `load_voice` puts the exception text in its warning (cause pinned for UTF-8, permission and EIO; the directory case pins only the path).
- Open LOW notes from Pat on task 11 (not fixed): `landed_commit`'s `if not out or not paths` double test; `commit_paths` raises a bare KeyError when `expected` omits a path.
- Not covered by task 11: a run-level `GitCommitError` outside a source still escapes `CommandTxIngest.execute` (only OSError is caught there); left to the cycle 2 review.

## 12-14: [D1] micro-lane fixes (cycle 1 rework)

- 12: a `voice.md` symlink is never followed, live or dangling; the warning says "symlink". Only `voice.md` itself is checked, not a symlinked tiromex folder (the folder is configured by the owner).
- 13: a move is refused, not repaired, when a citing note has several `- source::` lines or any note cannot be read; the old record stays, so the move retries on the next run once the note is fixed. The several-lines check is a substring test on the raw line, so it may refuse a note that names a longer citation with `old` as a prefix (safe side).
- 14: `file_for_path` refuses a PATH over `MAX_SOURCE_BYTES` (1 MiB) before hashing. Open LOW from Pat (not fixed): the test's `Path.open` spy would not see an `os.open` read; the raised error already proves the order. Pat's CHANGELOG "1 MiB" LOW was rejected: the constant is 1_048_576.
- The micro lane commits for 12-14 also touch CHANGELOG.md (a third file) because the changelog rule requires it.
# Assumptions ledger: PRD 00248 bim-date-range-remaining-surfaces

## Open items for the PRD review (recorded 2026-12-10, build session)

Each needs a disposition in the review: fix, backlog PRD (follow-ups gate ship), or reject.

**Closed 2026-12-10 (review cycle 1).** Each item has a disposition in `docs/dev/project-management/reviews/00248-bim-date-range-remaining-surfaces-v1-review-1.md`, section "Build open items". Items 1 and 8 (the cancel tests) are fixed. The others are rejected or accepted with a reason. No backlog PRD was made. One question stays with the owner: the exit status 0 of a failed `-Q`/`-q` selection (item 4).

- Out of scope, real bug: `resolve_query_paths` does not catch `FileNotFoundError` from `resolve_query_file` (`src/tools/bim/shared/query_paths.py:50`), so `bim show -Q missing-query` prints a traceback (design Review log).
- Observation: an imported note dated `9999-12-31T22:59:59+00:00` gets the file name `99991231225959.md`, the UTC wall clock, not Prague local time (task 5 Tess). Likely intended under the UTC-ids branch; confirm.
- Design decision to confirm: every guard catches any `ValueError` from the format/query call, not only the date-range one (C0); an unrelated query `ValueError` shows its own text.
- Design question: `-Q`/`-q` range error exits 0 after `console.failure`, while an invalid query uses `panic` (design Review log).
- Design note: `console.failure`/`console.warning` interpret Rich markup; `f"{path.name}: {exc}"` could carry `[` (PRD 00216 territory).
- Test cleanups (Pat LOW, tasks 1, 2, 7): `_LATE`/`_NEAR`/`_PRAGUE_RANGE_MESSAGE`/`_note` repeated across test files; `_write_dated_note` in test_format_note and test_import_note; the dense `[ValueError(...), probe][-count:]` at test_format_note.py:328; `_execute_failing_for`/`_preview_text` in both TUI test files.
- Code duplication (Pat LOW, task 7): the preview guard sits in both `EditNoteApp._update_preview` and `EditScreen._update_preview` (the classes were already full duplicates; the design pins a guard per method).
- Pre-existing, out of scope: `test_cancel_exits` in tests/tools/bim/tui/test_edit_note.py and test_create_note.py has no assertion; Pyright flags `console.info` at `src/tools/bim/shared/query_presentation.py:180`.

## 1: Guard CommandShowNote and CommandArchiveNote against the date-range ValueError

- Tess: show output includes the note title, so a title string identifies which note was shown.
- Tess: single-failure warnings follow path order.
- Tess: an `OSError` or `KeyboardInterrupt` from save happens before the source is deleted, so the source bytes stay.
- Tess: the formatter method is `format`, as in the existing show tests.
- Tess (strengthen): `DATE_RANGE` stays unchanged (four other test files use it); the Tokyo case lives in a new `DATE_RANGE_THREE_ZONES`.
- Tess (strengthen): the Tokyo near-miss value 9999-12-31T14:00Z (23:00 in Tokyo) is her choice.
- Tess (strengthen): the undo test creates `tmp_path/zettelkasten` before the run; undo does not create it.
- Tess (strengthen): the delete-escape test does not assert an empty archive folder, because save already wrote the archive copy before delete raises; the contract is silent on that copy.
- Ivan: none.

## 2: Guard CommandFormatNote and CommandImportNote against the date-range ValueError

- Tess: import messages for one path come "Imported ..." first, then "Removed ...", joined with a newline (current behavior).
- Tess: the imported note's output file name is not pinned; tests read it from the zettelkasten directory.
- Tess: a failed single-path format result specifies only `success` and `error`.
- Tess: the multi-path good file is compared with the single-path `output` of an identical copy.
- Tess (strengthen): the `UnicodeEncodeError` write case covers only multi-path format; single-path `path_output` already maps it to a failed result.
- Tess (strengthen): a loader `ValueError` in a multi-path run leaves on the first note.
- Tess (strengthen): APFS `st_mtime_ns` resolution is fine enough to show an in-place rewrite.
- Ivan: none.
- Orchestrator: moved the single-path `path_output` write into module helper `_write_output` so `execute` stays within ruff PLR0911 (6 returns).

## 3: Add the date-range Jira pre-flight to CommandSyncNote

- Tess: a real project note keeps `us` in the back-matter reference list (`- us:: <link>`), not front matter (checked with a real load; the dispatch had it wrong).
- Tess: the multi-path test takes the missing-path warning and the success message from a baseline run instead of hard-coding them.
- Tess: the ignored-project warning is exactly `Project is set to ignore Jira`, with no path prefix.
- Tess: no test asserts how the adapter is constructed; the zone switch and the path name in the warning cover plumbing.
- Tess (strengthen): `get_naive_timezone()` returns a `ZoneInfo`; tests compare `.key`.
- Tess (strengthen): the pre-flight never calls `atomic_write_text`, so patching it in the module tests only the real note write.
- Tess (strengthen): `atomic_write_text` leaves no temp file, so an exact directory listing is safe.
- Ivan: none. The create path now formats the note twice (pre-flight and write), as the design asks.

## 4: Prove the serve format, archive and import actions answer 422 for an out-of-range note

- Ivan: the `minimal_zettel` note id never yields the file name `inbox-note.md`, so import's 422 is the date error, not "already exists" (the message assertion guards this).
- Ivan: "error contains the expected text" is a substring check, as the brief said.
- Orchestrator: replaced an `exists() or empty` hedge with `glob("*") == []` after the tautology detector flagged it.

## 5: Guard interactive_import and _suggest_tags against the date-range ValueError

- Tess: near-miss and other-zone imports assert success with `assert_any_call`, because a True remove answer adds a second `success` ("... was removed").
- Tess: added the load-`ValueError` propagation test (C0, load stays outside the guard) and `OSError`/`KeyboardInterrupt`/`KeyError`/`AttributeError`/`ZeroDivisionError` propagation cases.
- Tess: on the second-format error path, console output before the guard (side-by-side, tag prompts) is legitimate; "only one `console.failure`" applies after the last tag prompt.
- Tess: the test derives the expected id and formatted text with the real `ReadZettelUseCase(get_repo())` and `PrintZettelUseCase(get_formatter())`.
- Tess (observation, not asserted): the near-miss import `9999-12-31T22:59:59+00:00` writes `99991231225959.md`, the UTC wall clock, not Prague local time. Recorded for the PRD review.
- Ivan: none.

## 6: Guard resolve_query_paths and _finish_refresh against the date-range ValueError

- Tess: the `get_repo` check computes the expected `extensions` from `parse_query_string(QUERY)` at run time.
- Tess: C0 "the try body is exactly the query call" means the refresh error is caught inside the status block, so the test asserts the status context manager exits with `(None, None, None)`.
- Tess: an empty refresh summary is whitespace-only stdout (`b"  \n"`).
- Tess (strengthen): any `ValueError` raised by the query call is caught by design (C0), so an unrelated query `ValueError` is reported with its own text rather than propagating; a `ValueError` from `get_repo` or a `UnicodeDecodeError` from stdout decoding is outside the guard and propagates.
- Ivan: none.
- Orchestrator: applied Pat's LOW (redundant `stale = False` branch) as a follow-up refactor commit.
- Noted, out of scope: Pyright flags `console.info` at `query_presentation.py:180` (pre-existing, not touched by this PRD).

## 7: Guard the edit and create TUI previews against the date-range ValueError

- Tess: Textual 8.2.8 `Static` has `.content` but no `.renderable`; tests read preview text with `str(static.render())`.
- Tess: `run_test` re-raises the app's exception on exit, which the propagate tests rely on.
- Tess: the existing edit tests patch `bim.tui.edit_note.get_repo`, not `_load_zettel` as the dispatch said; the new tests patch neither.
- Tess: in the create test, `build_data` is stubbed to echo the typed title, and the real `Zettel`/`ZettelFactory.create` path runs.
- Tess (strengthen): the edit and screen propagate tests use the same four error types as the create test; form checks also cover the processed/publish checkboxes and ancestor-aware `is_disabled`; save-click tests patch `bim.dependencies.get_repo`.
- Orchestrator: Devon's eighth exploit (a deferred exit timer) was not tested; nothing realistic adds one.
- Ivan: none.
- Pat LOW, deferred to the PRD review: the preview guard is duplicated in `EditNoteApp` and `EditScreen` (the two classes were already full duplicates; the design pins a guard per method), and `_execute_failing_for`/`_preview_text` are duplicated across the two TUI test files.
- Noted, out of scope: the pre-existing `test_cancel_exits` tests in both TUI test files have no assertion (tautology detector).

## 8: Document the date-range error surfaces in bim.rst and finalize the CHANGELOG entry

- Orchestrator (docs-only, written in-session): the "Dates and ids" paragraph names show, format, archive, import and sync (note unchanged; sync stops before Jira), `-Q`/`-q` and the query refresh, the TUI previews, and the web UI actions (HTTP 422). The existing `**bim**:` CHANGELOG line gained the web UI actions; no second line.
- Exit gate: full suite PASS 10553 FAIL 0 SKIP 17 EXIT 0 at 582e54f0 (`autopilot verify`, isolated env runner); mypy clean on 599 files; pre-commit clean over 4624b935..HEAD.

# Assumptions ledger: PRD 00247 bim-date-range-errors

## 1: Report zone conversion overflow as a contextual ValueError in to_naive_timezone

- Tess: near-miss instants just inside the range give the same result as stdlib `astimezone(ZoneInfo(zone))` (follows from "successful return value unchanged").
- Tess: in the CalendarDate guard, `calendar_date` is built after setting each zone, so the input is local midnight in that zone.
- Tess: the `{zone IANA name}` in the message equals the name passed to `set_naive_timezone`.
- Tess (strengthen): a chained `OverflowError` that the module itself raised has a non-None `__traceback__`.
- Tess (strengthen): `prague_day` is made before `set_naive_timezone("UTC")` and relies on the conftest autouse reset to Europe/Prague.
- Ivan: none.

## 2: Map the date-range ValueError to a failed CommandResult in bim query and HTTP 422 in serve reads

- Tess: the serve query regression also covers the ad-hoc route (`/api/queries/_adhoc`), because `exec_adhoc` must also answer 422.
- Tess: created `tests/tools/bim/date_range_cases.py` (shared cases) and moved the query test to `tests/tools/bim/test_query_date_range.py` to keep `test_query.py` under 800 lines.
- Tess: near misses are Prague 9999-12-31T22:00Z and Chicago 0001-01-01T12:00Z; each boundary instant is in range in the other zone.
- Tess: the real-use-case source uses `QuerySpec(source=QuerySource(directory=None))` so the route fills the vault default, with `get_evaluator` patched to `python_eval`.
- Tess (strengthen): `CommandResult.warnings` exists and is falsy on a failed result; use-case rows may come back in any order, so rows are compared by title.
- Ivan: none.

## 3: Keep note bytes on an out-of-range save and report the error from CommandEditNote

- Tess: `output` lists each updated note by `path.name`; only membership is asserted.
- Tess: a one-path failure leaves `warnings` exactly `[f"{path.name}: {msg}"]`.
- Tess (strengthen): the join test compares warnings with `sorted()` (order unpinned) but requires `error == "\n".join(warnings)` exactly.
- Tess (strengthen): a failed result keeps default `output` and `metadata` (asserted falsy, no truthy `updated_count`).
- Tess (strengthen): propagation tests patch `MarkdownZettelRepository` methods with `patch.object`.
- Ivan: none.

## 4: Document the configured-zone date-range error in bim.rst and CHANGELOG

- Ivan: zone names written as RST literals, like the other literals in the section.
- Orchestrator: the CHANGELOG entry landed with task 1's fix commit (9f0719cd) so every `fix` commit carried it; task 4 only added the docs paragraph.

# Assumptions ledger (00246-bim-primary-note-data-variable-in-zone-v1)

## 1: Zone the primary note `data` expression variable

Tess:
- `note.get_data()` returns the same object on every call; the identity asserts depend on it.
- `_deadline_note(..., title=..., id=...)` lets the extra arguments override the title and id.
- The `expr: data` column returns the evaluated variable object without further conversion.
- "Lookup match expression" means the primary note's `data` used inside `lookups[].match`.
- The "one day earlier" negatives are `instant - 1 day`; their zone day differs from the instant's in both zones.

Ivan:
- The one-line comprehension in `_zoned_variables` fits the ruff line length (ruff format wrapped it; pre-commit passed).
- Docs lines 667-669 needed no edit because they already describe lookup notes consistently.

# Assumptions ledger: PRD 00237 (bim empty-path test gaps)

## 3: Add test_empty_path_in_yaml_stops_bim_before_the_command_runs

- Ivan: the config file is named `buvis-bim.yaml`; the spec only said "a config file in `tmp_path`".
- Ivan: the hint is checked as one substring, `must not be empty; give a directory, or unset BUVIS_BIM_PATH_DAILY`.

Tasks 1 and 2: `ASSUMPTIONS: none`.

# Assumptions ledger: PRD 00158 (empty path setting uses cwd)

## 1: Reject an empty bim path setting (validator + regression tests)

- Tess: `BUVIS_CONFIG_DIR` points at an empty directory `tmp_path/"config"`.
- Tess: the CLI test note is a minimal markdown file with `id` and `title` frontmatter; not confirmed against a successful archive, since the test only asserts the failure path.
- Tess: the ConfigurationError message holds the pydantic field line with the YAML file path, as the contract describes.
- Tess: `BUVIS_DEV_MODE=1` is set in every new test through `_isolate_env`, not only the CLI test.
- Tess: a non-empty value with surrounding spaces is accepted and returned unchanged (added `test_accepts_a_path_variable_that_is_not_empty` as the near-miss accept case).
- Ivan: `str(info.field_name).upper()` because `ValidationInfo.field_name` is typed `str | None`.

# Assumptions ledger: PRD 00196 (Engram port Phase 2: gems settings)

## 1: Add EngramSettings and settings loader (settings.py)

Tess:
- EngramConfig's other fields have defaults, so the five contract keyword arguments build the expected value; exclude_globs compares as the settings tuple.
- PackBudget takes the five cap names as keyword arguments.
- EmbeddingEntry's ValueError text is embedded unchanged in the settings error.
- Zero and negative in_flight_seconds only need an error naming the field (pydantic gt=0).
- Through resolve_settings, a zero pack cap uses the NB8 message, not pydantic's gt message.
- ConfigResolver deep-merges layers, so code.exclude_globs from ~/.config/buvis survives a machine-local layer that sets only pinned_id.
- BUVIS_ENGRAM_DATA_DIR sets data_dir.
- [::1] is rejected, because EmbeddingEntry's loopback set is {127.0.0.1, localhost}.
- A bare ~ as data_dir expands to Path.home() itself.
- The resolver JSON-decodes BUVIS_ENGRAM_CODE for a model-typed field.
- Endpoints and paths in generated test YAML are single-quoted ([::1] is a YAML syntax error unquoted).

Ivan:
- resolve_settings keeps the leading "Configuration validation failed:" segment in the one-line message.
- The PackSettings before-validator raises on the first bad cap only, in field order.
- PackSettings and TranscriptSettings keep PositiveInt (gt=0); before-validators own the bool/str/float messages.
- The data_dir validator expands only a first part exactly "~" through Path.home(); "~user" is not handled.

Orchestrator: Pat's MEDIUM (nested env int overrides such as BUVIS_ENGRAM_PACK__HARD_CAP_TOKENS=5000 arrive as strings and are rejected) is by design: the design keeps the standalone's strict ints, the PRD needs no nested env overrides, and task 4 documents it in configuration.rst. Pat's two LOWs (duplicated int check, `data.get(name, 1)` sentinel) are left for the PRD-level review.

## 2: Add live-store tripwire and route DB/lock/rebuild paths through settings (R7)

Tess:
- Routing tests create data_dir before calling open_store, _run_harvest or _run_rebuild; whether production creates the parent is left open.
- cli._db_path() propagates settings errors (a misspelled `data_dirr:` raises EngramSettingsError).
- open_store may receive db positionally or by keyword.
- _preserve_findings gets config as positional arg 1 and db as positional arg 2; while it runs the staging file exists and the final db does not.
- _run_rebuild uses the real open_store for staging; only load_config, index and _preserve_findings are faked.
- ~/.local/share/engram-other does not exist on the host (near-miss test expects FileNotFoundError).
- The store is the first positional argument of engram.cli.index.
- _preserve_findings works with a real EngramConfig and only engram.cli.embed faked.

Ivan:
- In _run_harvest, `db = _db_path()` sits before the try, so an EngramSettingsError propagates instead of being caught as StoreBusyError.

Orchestrator: store.py and symbols.py also switched their `load_corpus_settings` import to engram.settings (task 3's contract) because the armed tripwire caught Store.status and symbols.enumerate reading the real config.toml. Pat's LOW (settings errors from `_db_path()` reach the user as a traceback) is closed by task 4's operator-command gate in cli.main, which resolves settings first and maps EngramSettingsError to one stderr line and exit 1.

## 3: Replace TOML reads at call sites with EngramSettings

Tess:
- A kept tool_result record shows up as a chunk covering its 1-indexed JSONL line.
- The tool_result record shape copies the existing traceback test.
- EngramConfig exposes pinned_id and embeddings (entries with .id).
- Endpoints http://127.0.0.1:9131/v1 and :9132/v1 pass the loopback validator.
- A YAML with a `transcripts:` key counts as "YAML applies", so a legacy TOML beside it raises no LegacyConfigError.
- cli._run_query returns 0 and prints nothing when query returns no hits.

Ivan:
- The YAML form of the old TOML "empty shortlist" is `embedding: []` (omitting the key now means the default shortlist).
- An empty TOML pinned id becomes `pinned_id` left out of the YAML.
- "Writes no file" means no regular file anywhere under Path.home(), before and after loading.

Orchestrator: test_client.py stays at 1123 lines (1244 before), over the 800-line test-file limit; the size predates this PRD (ported file). Pat's four LOWs (duplicate error-pattern tests between test_settings_consumers.py and test_transcripts.py, the redundant tomllib-identity test, removed-name pins) are left for the PRD-level review.

## 4: Add legacy config.toml preview, operator gate, docs and changelog

Tess:
- The order of names in the unknown-keys comment is unspecified; fixtures use names whose document order equals sorted order.
- The comment line ends with "\n" and the safe_dump body follows directly.
- Inner key order inside transcripts and pack follows the TOML order.
- NB11 messages need not start with "{path}: invalid legacy config"; only one line naming ~/.config/buvis/buvis-engram.yaml.
- A pin not in the shortlist, `[pack] hard_cap_tokens = 10` and a non-loopback endpoint are NB10 one-line errors.
- legacy_yaml on a missing file raises EngramSettingsError (the OSError branch).
- BUVIS_ENGRAM_DATA_DIR is a non-YAML source, so legacy_only stays True and the preview reads <that dir>/config.toml.
- The NB12 subprocess env drops BUVIS_*, ENGRAM_* and XDG_* and sets HOME to a temp home.
- The gems `$${` escape works for list items and nested values.

Ivan:
- An unknown key inside `[pinned]` is rejected with a one-line error (`unknown key pinned.note`), matching extra="forbid" elsewhere.
- Unknown top-level keys are listed in TOML file order.
- The empty-mapping error reads `{path}: no Engram setting to carry over into ~/.config/buvis/buvis-engram.yaml`.
- An [[embedding]] entry is copied in its TOML key order.
- The docs "Engram" heading uses the `~` underline, the same level as "Tool-Specific Configuration Files" (the file has no deeper level).

Orchestrator: the self-deslop pass removed an unreachable TypeError/KeyError handler in settings._legacy_mapping (it probed 27 wrong shapes; all raise ValidationError). Pat's LOW (a quoted TOML key containing a newline would break the one-line comment) is left for the PRD-level review.

# Assumptions ledger: PRD 00254 (bim tx ingest recovery hardening)

## 1: Add ok_codes and the three-step HEAD probe _has_head; use it in landed_commit and unstage_paths

- Tess: `landed_commit(root, "", needle)` searches all of HEAD and returns the matching sha; with `since` it returns a commit after `since` (both read from `test_run_safety.py`).
- Tess: the empty-ref message is pinned as the exact prefix plus one non-space character; the `<git error>` text is not pinned.
- Tess: the lost-branch test checks two `since` values (the base commit and the needle commit); the brief named only the base.
- Tess: the probe tests pass `since=""`, so the `since` rule cannot make them pass by accident.
- Tess (after the adversary round): a `blob-id-ref` case was added (a ref that holds a blob id raises `HEAD names an object that is not a commit`); every git call except `commit` must get `GIT_TIMEOUT_SECONDS`, and the lost-branch test checks that `symbolic-ref` ran.
- Ivan: the inline comment on `top = _toplevel(root)` was shortened to `# outside a work tree this raises` (the old text named the removed unborn-HEAD check).
- Orchestrator: Devon named 8 weak points; 2 were strengthened, 6 are outside this task or bound by `test_run_safety.py` (Tess's answers are in the attempt record). Not bound by any test and outside this PRD: `head_sha` (returns "" for every input would pass), `commit_paths(expected=...)` in this test file, `dirty_paths` past 200 paths.
- Orchestrator: every `fix(bim)` commit of this PRD carries its own CHANGELOG line (changelog rule); task 11 then checks the list against the design's seven statements.
- Orchestrator: the Sonnet reviewer runner (`sonnet-run.sh`) failed on OAuth refresh ("can't save to the Keychain"); Pat ran through the native route (worker-opus wrapper, model sonnet) with the same rendered prompt.
- Open LOW note from Pat on task 1 (not fixed): two timeout tests hardcode "120s" in the expected text while they compare the timeout to `GIT_TIMEOUT_SECONDS`.

## 2: Raise GitCommitError from landed_commit for a commit that lacks a changed path

- Tess: the error lists each missing path as `str()` of the path the caller gave, in the order given, joined by ", " (read from the contract code).
- Tess: a subdirectory of the work tree is a supported `root` (the contract joins `diff-tree` names to the work-tree top).
- Tess (after the adversary round): the strengthened tests were checked against the contract body through a scratch pytest plugin, not against real code; `tmp_path` is taken as already resolved.
- Ivan: the error names the paths as given, not in resolved form (the contract code and the tests agree).
- Orchestrator: Devon named 8 weak points; 6 were strengthened (which commit is checked, one path, no needle commit with paths, NFC, resolved paths, newest of two needle commits), 2 are bound by `test_run_safety.py` (whole-line needle, `since` bounds the range).
- Orchestrator: between this task and task 3, `tests/tools/bim/tx/test_staging_hardening.py` holds cases that expect the old "partial commit means not landed" result; task 3 moves them. The file was not run in this task.
- Pat on task 2: no findings.

## 3: Pass only the changed targets to the landed check in apply_and_commit and recover_interrupted

- Tess: in the recovery partial test, the apply raises `RecoveryRequiredError` during setup (pinned apply-path behavior); the test then rebuilds the SIGKILL state, so recovery is tested on its own.
- Tess: the `lacks:` part of the message is matched on file names (`a.md`, `n.md`, `c.md`), not on full paths.
- Tess: the reject rows of the unchanged-write test (changed bytes of the same length, whitespace only, dropped final newline, new empty file) are her addition; the brief names only the unchanged case.
- Tess: the unchanged-write test also checks the recovery path (rebuilt manifest), because the task changes both paths.
- Tess (after the adversary round): an extra write's file sits at `notes/tiromex/<name>`; a landed apply with `record=None` and a KeyboardInterrupt re-raises the interrupt and stores no record; "another writer puts the file back" means deletion for a new file.
- Tess (quality gate): the recovery test of `TestLandedNeedsEveryTarget` got a `near-miss-tx-id` case, so its not-landed branch still runs after the partial cases moved.
- Ivan: the added `Raises` text wraps over two lines in each docstring; the wording is the contract's.
- Ivan (style fix): `apply_and_commit` was 51 lines after the change (limit 50); the header dict now takes 2 lines in place of 5 (commit 7ce16dcd), with no behavior change.
- Orchestrator: Devon named 6 weak points; all 6 were strengthened as parameter rows of `test_unchanged_write_does_not_make_a_landed_commit_partial`.
- Orchestrator: the CHANGELOG line of this task says that recovery keeps a landed commit when a note was written with the same bytes.
- Open LOW notes from Pat on task 3 (not fixed, for the PRD-level review): `test_unchanged_write_does_not_make_a_landed_commit_partial` holds three flows and its name does not fit the changed-bytes rows; `_assert_partial_commit_kept` repeats the HEAD and byte asserts at its end; its name loop repeats a name when `lacking` is one of the three fixed names; the name `test_recovery_treats_a_tx_id_commit_missing_a_target_as_not_landed` no longer fits its cases (the PRD names the test, so it was kept).

## 4: Read the index baseline before the plan check in _begin and map a target read error to ApplyError

- Tess: the unreadable-target test checks the exact type (`type(...) is ApplyError`), her reading of the contract snippet.
- Tess: the staging test holds one accept row (`our-own-bytes-pin`); it passed on the old code until the order assert was added.
- Tess: `_check_plan` may run more than once per apply, so the wrapper stages only on the first call.
- Tess (after the adversary round): `index_blobs` and `head_sha` take positional arguments only; the order assert expects exactly one `index_blobs` call and no `head_sha` call before the plan check; the forbidden undo helpers call `pytest.fail` (a `BaseException`).
- Ivan: none.
- Orchestrator: Devon named 5 weak points; all 5 were strengthened. For the "index reset on a read error" point the test forbids the undo helpers; it does not stage a target first, because a staged target makes the plan check itself refuse the apply.
- Orchestrator: the `Raises` line of `_begin` now names the target read ("Git, a target read or the manifest write failed"); the contract gave only the first docstring line.
- Orchestrator: before this task, an `OSError` from a target read was caught by the ingest command as `cannot use the tx state dir: <os error>` and stopped the whole run. The CHANGELOG line says so.
- Orchestrator: the test file has 785 lines (limit 800). The brief to Tess gave 765, then 785 for the strengthening round.
- Open LOW notes from Pat on task 4 (not fixed, for the PRD-level review): the test file is 785 lines, over the first 765 budget; `test_entry_staged_right_after_the_plan_check_is_refused_and_kept` holds one accept row behind an early return, and its chained assert is hard to read; `test_unreadable_target_fails_only_that_source` and the CHANGELOG line say that the run continues with the next source, but the test stops at `ApplyError` from the staging call (the continue step lives in the ingest pipeline, which already fails one source on `ApplyError`).

## 5: Add the documented index limit paragraph to the commit_paths docstring

- Ivan: the code spans of the contract paragraph (`expected`, `git commit`, `paths`) use double backticks, as the other docstrings of the file do; the words are the contract's.
- Ivan: the paragraph wraps at about 110 characters (the file already has lines of about 117).
- Ivan: the paragraph sits after the `expected` paragraph, so "the `expected` check above" points at it.
- Orchestrator: docs-only task: no Tess, no Devon, no red-check, no Pat. Verify: `rg -c "index lock"` printed 1 and `tests/tools/bim/test_git_commit.py` gave 48 passed.

## 6: Stop the run after a journal retry that needs recovery, in _commit_source and _move

- Tess: the backend is called once per source, in citation order (a, b, c); the fake backend fails the first call by count.
- Tess: the warning `run journal not committed: <error>` holds `str(exc)`; a `RecoveryRequiredError` on the retry adds the same warning.
- Tess: a move whose `apply_and_commit` raises before the real call leaves the note files untouched; only the notes of move 2 are checked byte for byte.
- Tess: she used no helper from `test_staging_hardening.py` or `test_git_commit.py` (the plan listed them as reusable); the new file imports only from `fixtures/ingest.py`.
- Tess (after the adversary round): `result.metadata["failed"]` and `["moved"]` are checked by substring; in the stop tests the list of not-committed warnings is exactly the two journal failures.
- Tess (after the adversary round): in the pin test, a third `run journal not committed: git commit failed: ` warning appears before the third source. It is current behavior, not a contract, so the test checks membership of the two expected warnings only.
- Ivan: none.
- Orchestrator: Devon named 8 weak points; all 8 were strengthened.
- Orchestrator: the spurious third warning is a defect outside this PRD (`journal_pending` is never cleared after the journal rides a source commit). It is recorded as an `out-of-scope-finding` row (severity low) in `docs/dev/project-management/autopilot/deferred/202611291200-deferred.json`, for the follow-up PRD.
- Pat on task 6: no findings.

## 7: Add read_source and use it in _move_still_valid and _ask_backend, hash check before decode

- Tess: the journal note holds the literal text `mirror:git/a.md: changed during the run`; `result.error` is exactly `1 source(s) failed`.
- Tess: the edge (file exactly at the cap), empty and missing-file cases of `read_source` come from the contract, not from the test detail of the task.
- Tess (after the adversary round): `result.metadata["failed"]` holds the plain line `<citation>: <reason>`; after a move commits, the record moves from the old citation to the new one. A run with the contract code patched in memory confirmed both (73 passed).
- Tess (after the adversary round): the move test blocks `Path.read_bytes` for the new path in all three rows (the brief asked for one row); the read-error row uses `PermissionError("source locked by the mirror")`.
- Ivan: none.
- Orchestrator: Devon named 8 weak points; all 8 were strengthened. The tests now wrap `pipeline.read_source`, so they bind the import line of the contract.
- Orchestrator: the implementor's prompt held `test_ingest_stops.py` whole and only the `TestReadSource` class of `test_sources.py` (prompt size).
- Open LOW notes from Pat on task 7 (not fixed, for the PRD-level review): `test_sources.py` grew by 35 lines against the 25 of the first brief (the `Path.open` spy is kept on purpose: it kills two of Devon's wrong versions); the walrus in `spy_open` (`calls.append((size, len(data := handle.read(size))))`) is hard to read; `TestSourceReads` holds four tests and five helpers where the task named one test (kept on purpose after the adversary round).

## 8: Raise SourcePathError for an unreadable explicit PATH in file_for_path

- Tess: the `<os error>` part of the message is `str(exc)` of the real `PermissionError`; the test asserts `__cause__` because the contract says `raise ... from exc`.
- Tess (after the adversary round): the existing `file_for_path` tests stay "without an edit", so the three pins (path under a file, dangling symlink, NUL byte) went into a new test; all lock rows use the `scans` root; in the `Path.stat` patch every path other than the target calls `os.stat`.
- Tess (after the adversary round): she did not build the wrong version "probe only the direct parent"; the grandparent row is there to catch it, but she did not see that version fail.
- Ivan: none.
- Orchestrator: Devon named 6 weak points; all 6 were strengthened. A run with the contract code patched in memory gave 73 passed.
- Orchestrator: `tests/tools/bim/tx/test_sources.py` has 794 lines (hard limit 800). No later task of this plan edits it.
- Open LOW notes from Pat on task 8 (not fixed, for the PRD-level review): the file grew by about 65 lines against the 30 of the first brief and has 6 lines of headroom (the extra rows are kept on purpose after the adversary round; a later change to this file must split it first); `test_path_under_a_file_dangling_link_or_nul_byte_is_not_a_source` branches on its parameter for the symlink setup.

## 9: Match whole citations in the several-lines guard of move_writes

- Tess: the longer-citation test adds a second note that cites the old path on one line, so the test checks the real output of the move (one rewrite); the brief does not say what `move_writes` returns when no note cites the old path.
- Tess: both tests are parametrized on the place of the line; the second note uses the synthetic id `20260304090000`.
- Tess (after the adversary round): a row whose note parses but whose parsed list does not hold the old path was dropped, not turned into a "does not block" row, because that would pin the quote handling of the parser.
- Tess (after the adversary round): the front-longer citation `mirror:scans/mirror:git/a.md` uses the root `scans`; the parser accepted it as one entry.
- Ivan: none.
- Orchestrator: Devon named 7 weak points; 6 were strengthened. Point 5 (single quotes) cannot be closed: the parser keeps single quotes on a citation, so `'mirror:git/a.md'` is not a citation of the old path in the parsed list and the contract guard does not refuse it. A quoted entry in a comma list is either unparseable or one entry. Both are recorded as one `out-of-scope-finding` row (low) in `deferred/202611291200-deferred.json` for the follow-up PRD.
- Orchestrator: a run with the contract guard patched in memory gave 25 passed; the red check gave 15 failed, 10 passed; after the implementation `tests/tools/bim/tx` gave 1415 passed, 1 skipped.
- Pat on task 9: no findings.

## 10: Tighten two existing staging tests: exact error class with a rule name (R14) and a scoped root skip (R12)

- Ivan: he kept the one-line signature of the renamed test that `ruff format` produced.
- Orchestrator: test-only task, so no test author, no adversary, no red check and no per-task review ran. The premise held (the root skip count printed 1 before the edit). The file has 787 lines (hard limit 800); 61 passed. Nobody ran the file as root, so the scoped root skip itself was not exercised.

## 11: Document the stops, limits and refusals of bim tx ingest in bim.rst and add the CHANGELOG entries

- Ivan: the docs give an exit code only for the partial-commit stop (the contract says "exits 1" only there); for `source unreadable` the text says "stops with", as the CHANGELOG does.
- Ivan: the lead sentence of "Recovery stops" ("ingest stops with an error when it cannot tell what a transaction left in git") is his own summary of the three stops.
- Ivan: the voice statement is a new "Voice:" paragraph after "Backend:"; the section did not mention `voice.md` before.
- Ivan: for the branch-ref stop the docs say "the text after `git symbolic-ref failed:`"; the contract says "after the colon", but the exact message has two colons before the git error.
- Ivan: he left the older CHANGELOG line that also mentions staged notes and `voice.md` unchanged, because it states separate effects.
- Orchestrator: CHANGELOG.md needed no edit in this task. Tasks 1 to 9 each added their line in their own `fix` commit, and all seven effects of the contract have a line (effect 1 has three lines, for three separate defects). Docs-only task, so no test author, no adversary, no red check and no per-task review ran.

# Assumptions ledger: PRD 00154 (bim tiromex maintenance v1), review cycle 1 rework

## 6: Harden the tx schedule installer (R6-R9)

- Orchestrator: Pat found one unresolved closure (cron re-read ran before the manifest publish, not right before the crontab replace). Fixed by the orchestrator in 87c7018d with a regression test (`test_install_refuses_when_crontab_changes_during_manifest_publication`); Pat did not re-review it.
- Orchestrator: `sonnet-run.sh` failed on the OAuth refresh ("can't save to the Keychain"); Pat ran through the native `autopilot:pat` agent with the same rendered prompt.

## 7: Protect tx prune from late, committed and malformed backlinks (R2-R4)

- Ivan: the HEAD and index scan lives in `prune.py` (`_outside_references`), not in `external_inbound`, because `test_prune_sweep.py` expects a work-tree-only rescan there.
- Ivan: a failed git call (no repo, no HEAD) counts as no committed references and does not block the prune.
- Ivan: `_BARE_ID` ignores an id directly after `[[` or before `]]`; blobs decode with `errors="replace"`.
- Open LOW notes from Pat (not fixed, for the next review): git failure fails open; one `git show` per markdown file, twice, and the scan runs twice per prune; a third `TxGraph` is built only to find the skipped notes; the skip message is formatted twice.

## 8: Verify delete targets and ignore dirty supporters (R1, R5)

- Ivan: the delete guard re-reads the target and compares it with the plan-time bytes right before `unlink`; this is not a rename-aside, so a write in the instant between the re-read and the unlink can still be lost.
- Ivan: a dirty concept is excluded only as a supporter (`TxGraph.dirty`, set by `_converge` each round); a dirty subject was already skipped. Untracked supporters are not covered.
- Tess: a refused delete in a multi-delete set undoes the earlier unraced delete too.
- Open LOW notes from Pat (not fixed, for the next review): rename-aside for the delete; `graph.dirty` is hidden state set by mutation inside `_converge`.

## 9: Refuse tx schedule install under a selected config (R10)

- Orchestrator: the PRD finding allowed "preserve or reject"; rejecting was chosen (the scheduled job cannot carry `--config` or `--config-dir`). When both options are given, the error names `--config` only.
- Orchestrator: `CommandTxScheduleInstall.__init__` now has six keyword arguments, so `schedule.py` joined the `PLR0913` per-file ignores in `pyproject.toml`, as `status.py` and `maintain.py` did.
