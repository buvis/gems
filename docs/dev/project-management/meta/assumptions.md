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
