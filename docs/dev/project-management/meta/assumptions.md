# Assumptions ledger: PRD 00250 (bim backmatter flags)

## 1: Add split_pairs and check_backmatter to bim's edit helpers, and make build_edit_changes reject a -s value without '='

Tess:
- A `-s` value with an empty value (`web=`) is valid for `split_pairs` and returns `""`; only a missing `=` or an empty key is rejected.
- Keys `9` and `a-` are accepted by `check_backmatter` (they full-match `[a-z0-9][a-z0-9-]*`).
- A key with a trailing newline (`web\n`) and the non-ASCII key `wéb` are rejected ("lowercase letters" read as ASCII only).
- A value like `"x\n"` is accepted and stripped to `"x"`, because the newline check runs after stripping.

Ivan (qwen): none. The Claude Sonnet review-fix dispatch: none.

Orchestrator: qwen implemented the behaviour but not the PRD's exact code (`flag` instead of `option`, an inline regex, `value.strip()`). Pat raised four LOWs; one Claude Sonnet fix dispatch aligned the code with the contract, and Pat's delta re-run closed all four.

## 2: Add a backmatter keyword to CreateZettelUseCase so caller links are merged into the built note

Tess:
- With several reference entries, the writer puts one `- key:: value` line per entry after the last `---` line (only the one-entry ending was given exactly).
- Passing `backmatter` by position raises `TypeError`, from the `*` in the signature.
- The body text sits before the backmatter rule in the saved file.
- `prepare` returns the same path `execute` writes to, `tmp_path/<id>.md`, and creates no file.
- The hook runner is called once as `(template.hooks(), zettel.get_data(), zettelkasten_path)`; the test template returns a non-empty hooks list.
- An empty backmatter value is written as `- web::` (checked against `format_reference`: it writes `- key::` for an empty value).
- A plain file at the base id path forces the first suffixed id, `20231026120060.md`.
- The writer's frontmatter does not contain the substring `web`.

Ivan:
- `ZettelData.reference` is always a dict after `build_data`, so there is no None guard.
- `ZettelFactory.create` and the markdown writer keep the reference dict order.

Orchestrator: Devon broke the first 11 tests with 8 weak points (hook runner, collision path, positional `execute`, entry count, case and spaces, empty value, metadata leak, caller dict mutation). Tess strengthened all 8 in one pass (18 tests). Ivan merges with `data.reference = {**data.reference, **backmatter}` instead of the contract's `data.reference.update(backmatter or {})`: same order and result, and it follows the repo's no-mutation rule. Pat's three LOWs are left for the PRD-level review: `_build`'s `backmatter` has no `= None` default (every caller passes it), the rebind form differs from the contract text, and the `prepare` docstring does not name `backmatter`.

## 3: Carry and validate backmatter in CommandCreateNote, reject undeclared -a answers, and forward backmatter from the serve create_note action

Tess:
- Backmatter keys are not stripped before validation, so `"web "` is an invalid key and the message quotes it with the trailing space.
- An empty key `""` fails with the key message `invalid backmatter key '': ...`.
- With `NoteTemplate`, the block after the last `---` holds only the given `- key:: value` lines.
- With backmatter None or {}, the note holds no `::` text at all.
- The undeclared-answer message uses `template.name` (proved with a template named `project` registered under `note`).
- Invalid backmatter and undeclared answers fail in dry run with the same messages.
- Tab padding counts as whitespace that `strip` removes.

Ivan:
- The contract's one-line error f-string was split into two adjacent f-strings to fit the 120-column limit; the message is unchanged.

Orchestrator: Devon broke the first 68 tests with 8 weak points (last-entry-only validation and stripping, reversed order, a key blacklist, checks skipped in dry run, other template names, partial serve forwarding). Tess strengthened all 8 in one pass. The full `tests/tools/bim` run (1740 tests) found no existing test that passed an undeclared answer, beyond the round-trip test this task fixed. CHANGELOG entries moved forward from task 5: this commit ships user-visible behavior (the `-a` check and serve `backmatter`), so the repo's blocking changelog rule puts the Added line for serve and the Fixed line for `-a` here; tasks 4 and 5 extend and verify them. Pat's four LOWs are left for the PRD-level review: duplicate no-write asserts in two tests, `template.questions()` called twice in `_question_answers`, and a suggestion to file the `-a` entry under Changed instead of the PRD's Fixed (kept as the PRD says).

## 4: Add --backmatter to bim create and bim edit, fail -a and -s values without '=', and never open the TUI for --backmatter

Tess:
- The real repository writes the backmatter rule as a `\n---\n` line after the body, so a note with backmatter holds exactly two `\n---\n` matches.
- The repository may normalize frontmatter on write (id, date), so edit tests check only that link keys are absent and that title and tags stay.
- Console messages are compared after collapsing whitespace, because Rich may wrap them.
- Every `edit --backmatter` check (pair, key, value, combine) runs before any file is written, so a bad item leaves every path byte-identical.
- With no `-t`/`--title` and with `--json`, a bad `-a` item still prints the one JSON error line, because the pair check runs before the scripted/TUI choice.

Ivan:
- `backmatter` in `edit_note` is keyword-only (`*,`) to clear ruff PLR0917; Click passes options by keyword, so runtime behavior is unchanged.
- The style fix moved the pair parsing into `_split_create_pairs` and `_parse_edit_changes`; messages, exit codes and lazy imports are unchanged.

Orchestrator: Devon passed the first 102 tests with 6 weak points (first path only, key blacklist, no `\r` check, `-s` empty key, `-a` split on the last `=`, `-a` checked only on the scripted path). Tess strengthened all 6 in one pass; Devon's suggestion that `--backmatter =x` should give the key message was corrected to the pair message, because `split_pairs` rejects an empty key first. Self-deslop found nothing. The style gate flagged `create_note` (51 lines) and `edit_note` (53 lines); one fix dispatch moved the pair parsing into two helpers (2578e303), and the re-run is clean. CHANGELOG now carries the PRD's Added line and both Fixed lines. Pat's three LOWs are left for the PRD-level review: the two-path test inlines the `edit()` helper, a redundant `dict(expected)` assert, and the `*,` in `edit_note` (rejected: it clears ruff PLR0917, which fails pre-commit without it).

## 5: Teach --backmatter, strict -a and bim edit --backmatter in the bim skill, and pin the skill text with tests

Tess:
- The first-bullet assertion stops at "on any template"; the `web` example is a separate assertion, so the colon and the line wrap between them are not pinned.
- The `-a` sentence is pinned with its closing full stop, as the PRD writes it.

Orchestrator: the codex batch probe was unhealthy (codex's own `sandbox-exec` cannot start inside this session's Seatbelt sandbox: `sandbox_apply: Operation not permitted`), so task 5 ran on Claude Sonnet. Quality-gate retry 1 fixed a test that wrapped the `bim edit` example in backticks (the line sits in a code block, so a correct SKILL.md failed it) and added a `not in` check for the old "other templates have no `web` answer" sentence. CHANGELOG.md was verify-only: all three lines were present. Pat's one LOW (the new test pins ten contract phrases, not two) is left for the PRD-level review; every pinned phrase is verbatim PRD contract text.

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
