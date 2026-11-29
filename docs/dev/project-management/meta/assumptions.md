# Assumption ledger: 00152-bim-tiromex-mirrors-v1

## 1: Add bim mirror resolver and mirrors settings

- Tess: `check_root_path` returns the value unchanged (not expanded); `build_mirror_roots` does the expansion.
- Tess: a whitespace-only value counts as blank; the test pins only the `mirrors.git must be ` prefix.
- Tess: for a case variant (`Readwise/a.md`) the NB11 message may name the folder as written or casefolded.
- Tess: `MirrorRoots(...)` built from `Path` values behaves like `build_mirror_roots`.
- Tess: `root_path` returns `None` when the parent directory has no permissions (EACCES).
- Tess: an absolute `rel` passed straight to `MirrorCitation` counts as an escape in `resolve`.
- Tess (strengthen): a nested link out of the root expects the escape message, not the exporter-folder message; a nested link into readwise names the resolved first part ('readwise').
- Ivan: the NB11 refusal names the exporter folder as written on disk, not casefolded.
- Ivan: in `resolve()`, a `root.resolve()` failure also counts as an escape.
- Orchestrator: `build_mirror_roots` maps an unknown-user `~name/...` path to `None` (not on this host) instead of raising (review fix 050f0683).

## 2: Report mirror source availability in bim tx validate

- Tess: in `source-missing`, `{root!r}` is the root name, not its path; `{value}` is the raw `source::` value.
- Tess: in JSON mode `result.info` and `result.warnings` stay empty (Q5 applied to the CommandResult fields too).
- Tess: notice and escape rows carry `line: None`, like today's `source-shape` rows.
- Tess: `bim tx validate` reads `mirrors:` from `buvis-bim.yaml` in `BUVIS_CONFIG_DIR`.
- Ivan: "concept notes" means `note.kind is NoteKind.CONCEPT`; index, run and plain notes are skipped.
- Ivan: with mirrors given, JSON always has `notices` (empty list when none); with `mirrors=None` the key is absent.
- Pat LOW (not fixed): `validate.py` filters notices by the rule-name literals duplicated from `validator.py`.

## 3: Add exact-path git commit helper and crash-safe article archive writes

- Tess: `tracked_paths`/`dirty_paths` with empty `paths` return `frozenset()` and run no git; `unstage_paths([])` is a no-op.
- Tess: `work_tree_top` returns None for a path inside `.git`, a missing path, or when git is missing.
- Tess: `archive_rel_path` uses the date fields of `now` as given (no timezone conversion); month-boundary case pinned.
- Ivan: input paths are NFC-normalized too, so NFD and NFC names match.
- Ivan: `GIT_OPTIONAL_LOCKS=0` also applies to `rev-parse` reads.
- Ivan: `write_exclusive` does not fsync the parent directory after `os.link`.
- Ivan: `create_note.py` keeps the old parent-directory check at the call site until the mirror cutover.
- Ivan (fixed): BIM's Git subprocesses ignore caller pathspec settings so exact matching works with `GIT_LITERAL_PATHSPECS=1` and other Git pathspec modes.
- Ivan: `commit_paths` does not undo its own `add` on a failed commit; callers use `unstage_paths`.

## 4: Cut article creation over to the git mirror in every caller

- Tess: the collision error text is not pinned; tests assert failure, kept bytes, no note and no commit.
- Tess: `CreateNoteApp` passes its `mirrors` object through unchanged; the CLI builds roots from `settings.mirrors` by any means.
- Tess: `GIT_CEILING_DIRECTORIES=tmp_path` keeps git from finding a parent repo in the not-a-work-tree test.
- Tess: on a commit failure the daily log and `--source` trash must not run (they run after the commit).
- Ivan: gate order is `require_root`, `work_tree_top`, then `write_target`; `_create` calls `require_root` again before writing.
- Ivan: `_create_note_interactive` takes `mirrors`, `mirror_articles_root` and `params` keyword-only (ruff PLR0917).
- Ivan: cleanup after a commit failure runs unstage, unlink original, unlink note each in its own try; failures join the `; cleanup failed:` suffix in that order (review fix 6b4bfeb0).
- Pat LOW (not fixed): `_mount_frontend` extraction in `_app.py` was a style-limit split, not mirror work; the triple `is not None` guard in `_create` is redundant at runtime (kept for mypy).
- Pre-existing (not this PRD): `tests/tools/bim/tui/test_create_note.py::test_cancel_exits` has no assertion.

## 5: Add the article migration command (plan and execution)

- Tess: junk `.DS_Store` / `._*` skip with "hidden file; not moved"; a file in `.trash/` is not moved (no reason pinned).
- Tess: an untracked, non-ignored note may report "note is not tracked" or "note has uncommitted changes"; a gitignored note is pinned to "note is not tracked".
- Tess: output `m` counts COPY; `a` counts PRESENT plus ADOPT; the mirror commit message counts COPY plus ADOPT.
- Tess: `rewrite_lines` keeps CRLF and raises `ValueError` when `edit.old` does not match the named line.
- Tess: mirror-side confinement accepts a PremiseError or a per-source skip; no message is pinned.
- Ivan: the repointed line is `- article:: mirror:<root>/<rel>` with no Markdown label.
- Ivan: invented reason `f"destination changed since the plan: {destination}"` for NB2 in phase 3.
- Ivan: NB10 keeps a source when an unmatched link's decoded path ends with `/<path relative to legacy_root>`.
- Ivan: a failed copy (ENOSPC) leaves empty folders it created; only full rollbacks remove created folders.
- Ivan: an unstage error during rollback is suppressed and the commit error is reported.
- Ivan (fixed): the migration reports unreadable notes and directories in the vault or archive, migrates readable entries, and keeps all originals when a link could not be ruled out.
- Ivan: `__init__.py` has an empty `__all__`, not the design's `["CommandMigrateArticles", "MigrateArticlesServices"]`.
- Pat LOW (fixed): unreadable mirror destinations now skip only the affected article. Unreadable notes use the protection above.
- Pat LOW (not fixed): unguarded note restores in the vault rollback; empty folders left after a per-file copy failure; duplicated `article_lines` resolution in `_linked_sources` and `_note_edits`; `_skip_note` needs no `self`; `_unmatched_kept` is O(links x sources).
- Split hygiene: 3 UNUSED lines in `migrate_articles_helpers.py` are false positives (constants imported by sibling test files).

## 6: Wire bim migrate-articles through the CLI and the serve action registry

- Orchestrator: serve handlers return `CommandResult.to_dict()`, like every existing handler; Tess's first tests expected a `CommandResult` object and were corrected before implementation.
- Tess: the serve handler falls back to `"git"` for `mirror_name` and applies `expanduser()` (not `resolve()`) to `path_articles` from the app state.
- Tess: the event-loop test is behavioral (`asyncio.gather` + `threading.Event`); `asyncio.to_thread` would also pass.
- Ivan: the CLI and serve each resolved the archive path independently.
- Orchestrator review fix (LOW, data safety): an empty `path_articles` without `--from` now refuses with "path_articles is not configured; pass --from" instead of planning the working directory as the legacy archive.
- Pat LOW (fixed): the CLI and serve use the same archive-path resolver.

## 8: [D1] serve treats blank path_articles/path_archive as unset; migration reports a hidden legacy directory once

- Orchestrator: the micro lane overran (34 net lines, 5 files) and was reverted; the task ran the normal lane.
- Orchestrator: `handle_archive` also refuses a None `archive_directory` ("path_archive is not configured"), because `serve_cli` now passes None for a blank `path_archive` and the old code would have archived into a path named `None`.
- Tess: `.trashcan.md` (a regular dot-leading file) is not junk and migrates, like `.NET internals.md`.
- Ivan: the archive refusal runs before `confine_path`; a symlinked hidden directory keeps "symbolic link; not moved"; a junk-named directory such as `._x/` now reads "hidden directory; not moved".

# Assumptions ledger: PRD 00162 (bim id migration script)

## 1: Write plan_migration in the bim id migration script

Tess:
- Skip.path, already_utc, local_digit_mismatch and kept_attachments hold absolute paths under the resolved vault.
- Skips and hash values are compared as sets because their order is not specified.
- A MigrationError for a bad notes/ root has "notes" in its message.
- reference_count does not count a reference inside inline code.
- local_digit_mismatch has no fixed order, so the tests compare it sorted.
- A difference only in the seconds between the old id and the date counts as a mismatch.
- "Migrating old id" in the kept_attachments rule leaves out the old ids of skipped notes.
- A note whose frontmatter is not UTF-8 gets REASON_NOT_UTF8 even when its id and date lines are valid ASCII.

Orchestrator: the `Plan.hashes` keys are the absolute paths of the regular `.md` files under the resolved vault/notes. Symlink leaves have no key.

Ivan:
- local_digit_mismatch covers every note whose date resolved, before the shared-stem and suffix steps.
- The shared-stem check applies only to renaming notes. A note already on UTC is never skipped as shared.
- A note already on UTC whose date line changes goes in both changes (with new_id == old_id) and already_utc.
- Plan.skips is sorted by path.
- The skip checks run in this order: type block, type document, non-UTF-8, then date or old id, then shared stem.
- The link-target scan for occupied_stems uses `\[\[([^\[\]|#\n]*)` without a closing `]]`. It can block a few extra ids, which is safe.
- In `_from_old_id`, an OverflowError from a year 1 or 9999 old id is not handled.
- The header imports `argparse`, `json`, `os`, `sys` and `atomic_write_bytes` stay unused until tasks 2 and 3 use them.

## 2: Write apply_migration and undo_migration in the bim id migration script

Tess:
- `outside_references` and the `UndoReport` tuples may hold absolute or vault-relative paths. The tests accept both, and accept the old or the new path of a renamed note.
- An undo that stops on a write error raises MigrationError.
- The map text equals `json.dumps(data, indent=2, sort_keys=True)`. The tests sort `files` by `old_path`.
- A quoted id line keeps its quotes and comment when the id changes.
- A fresh module loaded under a new name stands in for a fresh process in the undo tests.

Orchestrator:
- Task 2 tests are in a sibling file, `test_migrate_ids_apply.py`, so that neither test file passes 800 lines.
- The undo skip fixpoint now checks only skipped files for links to new stems, not unchanged files. This is a design fix, and test commit 32e9db10 covers it.
- Pat's MEDIUM on `_check_record` was rejected: `rec[key] if ok else None` stops checking at the first bad path. Test commit b9319d01 pins this.
- sonnet-run.sh could not authenticate (OAuth expired), so the per-task reviews ran on the native autopilot:pat agent (sonnet).

Ivan:
- The undo reverse map also holds moved entries classified as "unchanged", that is, entries an earlier stopped undo already restored.
- The blocked-chain check applies only to moved entries.
- UndoReport lists restored and unchanged entries by old path, and skipped entries by new path.
- Warnings about links in files outside notes/ go to stderr.
- A MigrationError from undo carries the map file.

## 3: Add the argparse entry point to the bim id migration script

Tess:
- The repo root is `Path(__file__).resolve().parents[5]`. The dispatch said `parents[4]`, which was wrong.
- The dry-run count labels may use any wording. The tests pin each count next to "migrat", "reference" or "UTC".
- The outside-reference check cannot catch a `main` that drops `outside_references`, because `apply_migration` already warns on stderr.

Ivan:
- `--apply` prints only the backup line before it applies, not the dry-run table.
- The zone check sits in the CLI layer, so `plan_migration` with a bad zone still raises ZoneInfoNotFoundError.
- The file was compacted to exactly 800 lines: the blank lines after section headers were removed and a few helpers reflowed (20 hunks). Pat's LOW on this churn is accepted.

## 4: [D1] Fix the eight high review findings (review cycle 1 rework)

Tess:
- Leftover-scan refusal messages name the linking file; a refusal before the map leaves `MigrationError.map_file` None.
- `UndoReport.unchanged` lists a mapped entry whose old path already holds its before bytes (from the rerun case in test_migrate_ids_apply.py).
- A stray `.migrating` file from another run id is left untouched by apply.
- `type: !tag` with no value, `type: &x note` and `type: !!str document` are REASON_TYPE_UNKNOWN skips.
- A `~~~` fence nested in a blockquote is not tested.

Ivan:
- Finding 2 ("another entry moves onto this old path") counts only entries with `old != new`. A second run of a finished undo on a rename chain would report the shadowed link as skipped (no write); no test covers it.
- Finding 3 scans what `_read_notes` returns, so symlinked `.md` files are not scanned.
- migrate_ids_text.py is loaded fresh on every import of migrate_ids, never reused from `sys.modules`.
- The text helpers moved to the sibling module migrate_ids_text.py to stay under 800 lines (migrate_ids.py 758 lines); reflow tripwire flagged 20 hunks in migrate_ids.py from the move.

## 5: [D2] Rewrite inbox links (review cycle 2 rework, owner decision C')

Tess:
- "Every .md file under <vault>/inbox" is recursive at any depth.
- An inbox `.md` with no rewritten reference gets no map record and is not in the undo report.
- Drift covers every `.md` under inbox, including files with no link to an old stem.
- A non-`.md` inbox file is never rewritten, counted or listed in outside_references.
- When undo keeps a renamed note, the mapped inbox file that links it is also skipped and keeps the new stem.
- outside_references lists any `.md` outside notes/ and inbox/ at any depth, vault root included (`inboxes/` and `archive/inbox/` count as outside).
- An inbox file with id/date frontmatter keeps its frontmatter; only its links change.
- A "non-migrating 14-digit stem" is a stem with no note.
- An inbox file that already links a new id is accepted either way: apply refuses it, or the plan picks another id and undo restores the vault byte for byte (the current script does the second, because a linked stem is occupied).

Ivan:
- A map record is an inbox record when its old_path or new_path resolves under vault/inbox; it must have a null temp_path and old_path == new_path. Null id/date fields are not checked.
- The undo code moved to migrate_ids_undo.py (migrate_ids.py 751 -> 606 lines). The sibling binds to the loading module through a `_m` global set before exec, and binds its helpers at load time; `atomic_write_bytes` and `os.rename` stay the patch points through `_execute`.
- A symlinked `inbox/` root raises MigrationError "<path> is a symlink" in plan, apply and undo; no test checks the message.

Orchestrator:
- sonnet-run.sh failed auth again (no CLAUDE_CODE_OAUTH_TOKEN in this session), so Pat ran as the native autopilot:pat agent (sonnet). Pat resolved all three findings and raised one LOW (the notes+inbox read merge appears three times); noted, not fixed.
- Pat's first render was 55.9K (over the 50K budget) because the undo move showed as delete plus add; the dispatched prompt used a move-aware diff (40K).
# Assumptions ledger: PRD 00174 (engram port Phase 1)

## 1: Add DEFERRED_SCRIPTS to check_tool_wiring

- Tess: `check` reads `DEFERRED_SCRIPTS` from module globals on each call, so `monkeypatch.setattr(_mod, ...)` takes effect.
- Tess: error order stays sorted tool dirs, script error before package error per tool; order-free comparison where order across tools is not part of the contract.
- Tess: the shipped map is pinned to exactly `{"engram"}`; the Phase 4 PRD must update that test on purpose.
- Ivan: kept a pre-existing uncommitted reformat of check_tool_wiring.py (overruled: orchestrator reverted the reflow and committed only the two contract edits).

## 2: Wire engram packaging

- Ivan: the extras table is not alphabetical, so `engram` went right after `dot` (the contract's slot) without reordering the table.

## 3: Port client, memory, store, corpora, migrate

- Ivan: sqlite rows are plain tuples (no `row_factory`), so `_row_to_hit(row: tuple[Any, ...])`.
- Ivan: `_parse_vector_item(item: object)`; the body already narrows it with isinstance.
- Ivan: `front` is cast to `dict[str, Any]` at each use in memory.py and migrate.py rather than annotating `_split_frontmatter` as returning `Any`.

## 4: Port chunker, findings, transcripts, symbols, diffmap, query, harvest, indexer

- Ivan: imports of type names needed by annotations and casts (`StructureItem`, `Span`, `StructureKind`, `Callable`) count as part of allowed edits 1 and 4; plain imports, not TYPE_CHECKING guards.
- Ivan: tree-sitter structure items are typed as the exported `tree_sitter_language_pack.StructureItem`, whose `span`/`kind`/`name` are Optional or unions, hence 11 rule-4 casts; `cast(str, item.name)` keeps the source's runtime None for anonymous items.
- Ivan: `content: object` (narrowed by existing isinstance checks) is concrete, not an `Any` parameter.

## 5: Port mcp_server, nudge, pack, cli

- Ivan: concrete parameter types come from the landed callee signatures (`store: Store`, `config: EngramConfig`, `embed` -> `list[Vector]`, `pack_budget: PackBudget`).
- Ivan: `Any` used where items are `list[Pointer] | list[str]` with matching render callables (`pack._cap_items`, the `sections` dicts); a TypeVar would be a new module-level name, outside the allowed edits.
- Orchestrator: string-quoted annotations count as annotation edits (needed in cli.py, which lacks `from __future__ import annotations`).

## 6: Windows-safe write lock

- Tess: msvcrt constants are read from the module, not hardcoded (a fake with distinct values pins it).
- Tess: a fresh fd is never seeked, so both msvcrt calls see file offset 0 (byte 0 is the lock region).
- Tess: a non-OSError from the lock call skips unlock and still closes the fd (extends the contract's busy rule, coordinator-requested).
- Tess: an `OSError` with no errno also counts as busy under the "any OSError" rule.
- Ivan: the guarded `import fcntl` sits after the first-party imports (ruff import order).
