# Assumptions ledger: PRD 00269 (bim archive without hard links, source edits)

## 1: bim archive: publish without hard links

Tess:
- The warning is `<name>: destination already exists: <dest>`.
- `publish_exclusive` passes the destination as the second positional argument of `os.link`, and the fallback goes through `_rename_exclusive`.
- "Complete note" means byte equality with what the hard-link move writes.
- Tests assume POSIX with symlinks and exclusive rename.

Ivan:
- The held staged handle is opened inside `_publish_copy`, on a stack that `_move_note` owns.
- A failure to open the staged file for that hold counts as a publication failure; the source is kept.

Orchestrator: two older unreleased CHANGELOG claims that archive needs hard links were removed, because this change makes them false. Pat ran as a native Sonnet agent (the Sonnet runner could not refresh OAuth) and left two LOWs for the PRD-level review, both in `test_archive_note_safety.py`: a misleading `os.link` patch target and dead `race` wrappers.

## 2: bim archive: keep source edits during removal

Tess:
- Temporary files are recognised by the `.bim-claim-*.tmp` pattern; faults are injected through `Path.rename`, `unlink`, `mkdir` and `rmdir`.
- A single note that ends in a rescue warning gives `success is False`.
- A failed rescue publication names the sibling and still contains the source path.

Ivan:
- A failed open of the source handle gets the `cannot remove` text.
- A failed hash in step 7 warns `cannot tell whether source changed`, keeps the archived copy and reports the note as not moved.
- The rescue sibling is created 0600, fsynced, then given the source mode; a partial one is deleted.
- A claim that disappears during restore counts as "source vanished".
- For a symlinked source, a late write is rescued to a regular file at the source path.
- No test covers a claim that disappears during the restore.

Orchestrator: Devon passed all tests with one wrong build (8 weak points); Tess strengthened 7, one is in-contract (destination state after a non-OSError is not pinned). Self-deslop: no slop. Pat ran as a native Sonnet agent: two LOWs left for the PRD-level review (nested `try` in `_remove_source`; `present` could be named `claim_found`). Nothing ran on Linux or Windows.

# Assumptions ledger: PRD 00264 (bim unreadable note, remaining read sites)

## 1: Skip an unreadable note in bim format, scripted import and sync

Tess:
- `jira_adapter_config={}` is enough to build `CommandSyncNote` in the tests.
- `get_formatter()` works for all three commands.
- Format content assertions check only the `title:` line.
- "No Jira call" is checked as `jira.method_calls == []`.
- `find_by_location` takes the path as its first argument.
- Import destinations are `tmp_path/zettelkasten/<id>.md`.
- The only-unreadable format case uses two bad files (`b.md`, `d.md`).
- Project notes use `type: project` with no other fields.

Ivan:
- The tests need the "not a project" warning to name the file with `a.md: `. He changed it to `f"{path.name}: note is not a project"`. The orchestrator reverted this (the task said to keep the body unchanged) and relaxed the two test asserts to `"a.md" in w and "is not a project" in w`.

Orchestrator: the style gate flagged `CommandFormatNote.execute` (52 lines) and `CommandImportNote.execute` (54 lines); one refactor commit (6fb59a73) moved the multi-path loop into `_format_many` and the project/tags step into `_prepare`, and the re-run is clean. Pat returned three LOWs, left for the PRD-level review: no docstring on `_format_many` and `_prepare`, `_prepare` mutates its argument, and the new test file repeats `_Batch`, `_BAD_BYTES`, `_NOTE` and the parser fixture instead of sharing them with `test_unreadable_note_batch.py` (Tess chose the sibling file; the existing file had only 123 lines, so the 800-line limit did not force it).

## 2: Report an unreadable note in interactive bim import

Tess:
- The destination note id is `202401151030`, from the frontmatter of the good note.
- For the `SystemExit` cases, `console.panic` gets `side_effect=SystemExit(1)`; the real `panic` is used only in the markup test.
- The CLI test patches `bim.note_write_cli.get_settings` with a `SimpleNamespace` of settings.
- The destination `failure` call is found by its `<dest name>:` prefix, because the earlier "already exists" failure call is allowed.

Ivan: none.

Orchestrator: Pat's three LOWs are left for the PRD-level review: the `try` in `resolve_output_path` also covers `console.print`, `_parser` in the test file can be `nullcontext()`/`patch`, and the bad-bytes destination case aims its `read_text` patch at a dummy path. Not changed here: the existing unescaped `console.panic(f"Can't import {path_note}")` at the end of the overwrite loop (a note path with `[brackets]` would render as markup; outside this PRD's sites).

## 3: Show a failure message for an unreadable note in the edit TUI launch and the query and kanban TUIs

Tess:
- The `runner` fixture comes from `tests/tools/conftest.py`; `bim.cli.cli` is the group.
- `QueryTuiApp.action_edit` uses the DataTable cursor row (`move_cursor(row=n)`); `KanbanTuiApp.action_edit` uses the focused card (`card.focus()`).
- `_on_edit_done` receives `{"file_path": str(path)}` or `None`.
- Query rows and kanban cards expose their values through `table.get_row_at(i)` and `card.row`.
- `app._notifications` (Textual's internal toast store) shows that the real `notify` surfaced the text without a `MarkupError`.

Ivan:
- The four `*_edit_on_unreadable_note_notifies_error_and_opens_no_screen` tests asserted `len(app.screen_stack) == 1` after `run_test` had exited, when Textual has torn the app down (`screen_stack` is `[]`). The orchestrator verified the failure and moved the two assertions inside the `async with` block (a44383b5); the implementation was not changed for it.

Orchestrator: the style gate flagged `edit_note` (51 lines); one refactor commit (966fdfbf) moved the TUI launch into `_run_edit_tui`, and the re-run is clean. Pat's two LOWs are left for the PRD-level review: the `EditScreen` try and the metadata-read try are repeated in both apps (the design pins a guard per method), and the query and kanban test classes are near copies.

## 4: Run the four PRD 00260 commands under the pure-Python parser in the unreadable-note tests

Ivan:
- The class-level `usefixtures("parser")` is also on the new `TestUnreadableNoteWhenReadRaises` class, so the raise tests run under both parsers (16 combinations per test from the stacked `command` and `exc` parametrizations).
- `from typing import Any` was added for the `_fail_on_b` helper (copied from `test_unreadable_note_batch_more.py` so the file stays self-contained).

Orchestrator: test-only task, so Tess, Devon, the red-check, self-deslop and Pat were skipped by rule; the new tests pass on today's code because the 00260 guards exist. Mutation check (the PRD's build-time check) was run for all seven commands at once on this task: `UnicodeError` removed from every guard in each command file in turn (format has two guards in one file, mutated together), with the files restored afterwards. Every mutation fails tests: edit 6, archive 6, delete 6, show 6, format 6, import 5, sync 6 failures (of 80, over `test_unreadable_note_batch.py` and `test_unreadable_note_batch_more.py`). The interactive-import, TUI and CLI guards (tasks 2 and 3) are not covered by this check.

# Assumptions ledger: PRD 00257 (bim create sections and resources)

## 1: Create use case: place section texts (sections keyword and _fill_sections)

Tess:
- The Log placeholder holds a date that is filled in when the note is built, so it is checked with a substring.
- The error message quotes the name exactly as given (`'plan'`, `'## Plan'`).
- A mixed known-plus-unknown `sections` dict raises the unknown-name error.
- `execute` with an unknown name creates no file and no vault folder.
- (strengthen) `NoteTemplate` with `{"title": "Alpha"}` needs no other answer; its only section name is `Alpha`.
- (strengthen) `execute` on a known name with a `MagicMock` writer leaves exactly one file in the vault folder.
- (strengthen) `test_two_sections_filled_in_one_call` was renamed `test_every_section_filled_in_one_call` (it now fills all five sections).

Ivan: none.

Orchestrator: Devon passed all 15 first tests with one wrong build carrying 8 faults (hardcoded template name and section list, last-key-only check, two-entry cap, ignored Log and title sections, `execute` applying sections only with a body, validation after the file reservation, dropped body-section text, mutated caller dict). Tess strengthened all 8 in one pass (26 cases); red-check 26 failed, then 210 passed with the two neighbour files. `_fill_sections` is the PRD's code word for word. Committed as `refactor(zettel)` with no CHANGELOG line; the user-visible option and its Added line land in task 3. Pat's one LOW is left for the PRD-level review: `HEADING_OF` in the test file is a dict comprehension where `dict(zip(...))` does, and `_template_text_kept` repeats expected texts some tests spell inline.

## 2: Pin a same-name config template that extends the bundled one

Ivan:
- `yaml.dump` sorts keys by default, so the new test passes `sort_keys=False`; the written file then holds `review` before `release`, as the PRD's recipe does.

Orchestrator: test-only task, so Tess, Devon, the red-check, self-deslop and Pat were skipped by rule. The premise held: the new test passes on today's code with no change under `src/` (10 passed). With sorted keys the first run failed on key order only (`release` before `review`); the order of the added keys follows the order in the YAML file.

## 3: bim create: add --section NAME=FILE and the resources key (params, create command, serve action, CLI)

Tess:
- The three `resources` tests failed before the implementation for the missing key; she did not see their failure lines in her first run, so that cause was inferred (the red-check later showed it).
- (strengthen) The `NoteTemplate` tests fill the `Details` section, not `Content`: the saved note's first heading is the title (`# Probe`), so `Content` is not a section name in the saved note.
- (strengthen) `CreateNoteParams(zettel_type="note", title="Probe", daily_log=False)` with no `extra_answers` is a valid create for the helper `NoteTemplate`.
- (strengthen) The no-sections resources test leaves `sections` out (the default), it does not pass `{}`.

Ivan: none.

Orchestrator: Devon passed all 58 first tests with one wrong build carrying 8 faults (serve action forwarding only the first section, cleaning that deleted inner blank lines, body not contact-linked when sections are given, `resources` built from the hook runner's `path_projects` with a hardcoded `-probe` slug and only with sections, a silent or meaningless error for a `--section` value without `=`, a NAME=FILE split on the last `=`). Tess strengthened all 8 in one pass; red-check 28 failed and 34 passed, then 173 passed with the three neighbour create files. The four source changes are the PRD's code word for word, fitted into the shipped helper `_split_create_pairs`. Self-deslop found nothing; Pat returned NO FINDINGS (both passes ran for under 10 seconds, so the PRD-level review is the real second look at this diff). Noted, out of scope (measured on the code before this task): a project note is saved with the leading spaces of every section line removed, with `--section` text and equally with `--body-file` text, so a nested list in a project's `## Plan` is flattened (`- a\n  - b` is saved as `- a\n- b`). A note of type `note` keeps its indentation. The likely source is `src/lib/buvis/pybase/zettel/domain/entities/project/fixers/fix_lists_bullets.py:33` (`line.strip()` on every line). PRD 00257 does not own the project fixers; the review decides between a fix, a backlog PRD, and a rejection.

## 4: bim docs: teach --section, the resources key and the extends template recipe

Ivan: none.

Orchestrator: docs task, so Tess, Devon and the red-check were skipped by rule. The diff holds one test file, so self-deslop (nothing found), the style gate, split hygiene and Pat (NO FINDINGS) ran. Every added sentence is the PRD's text; `rg -c "section NAME=FILE" docs/source/tools/bim.rst` prints 1 and the 9 `TestBimSkill` tests pass. Not run: the Sphinx build. The new `extends` paragraph in `bim.rst` names `~/.local/.config/buvis/templates/project.yaml`, and the sentence above it names `~/.config/buvis/templates/`; both are PRD text and both are right: `get_config_dirs` (`src/lib/buvis/pybase/configuration/loader.py:578`) searches both folders, and the template loader scans `templates/` in each (checked 2026-12-13).

# Assumptions ledger: PRD 00256 (bim backmatter operations)

## 1: Write a list backmatter value as one line per item in format_reference

Tess:
- The pinned round-trip test also asserts that a second parse and format gives the same text ("parse then format is stable").
- `- psd::` covers the empty-value case; no separate empty-list case in the pinned test.
- (strengthen) The parser reads `- n:: 2` as the integer 2, and keeps `it's`, `say "hi"` and `a', 'b` unchanged when they repeat a key.
- (strengthen) A plain `None` value writes `- plain::` and a plain 7 writes `- num:: 7` (current behavior, kept).
- (strengthen) A one-item list cannot come from the parser (one line gives a plain value), so that case builds `ZettelData` directly.

Ivan: the CHANGELOG bullet goes at the end of the existing `### Fixed` list.

Orchestrator: Devon passed all 36 tests with 8 wrong versions (key-name check, two-item lists only, sorting, dedup, list keys first, empty list or `None` item, a fixed return string, slicing the printed list). Tess strengthened all 8 in one pass (two parametrized tests, 13 cases); red-check 11 failed, then 49 passed. Pat's one LOW is left for the PRD-level review: `if item:` treats `0` and `False` as empty, so `- n:: 0` is written back as `- n::`; scalars already did this, and the PRD contract pins this code. Noted, out of scope (Tess): the formatter writes two extra blank lines before `# P` for a note with no blank line after the frontmatter; stable across round trips.

Disposition (owner, 2026-12-13): backlog PRD 00263-zettel-last-heading-without-newline-v1.md, run from master after the PR, not on this branch. Reproduced: the cause is the parser, not the formatter. A heading on the last line before the backmatter (or at the end of a file without a final newline) is not split as a section, in the Python and the Rust parser. The bug is older than the branch.

## 2: Add reference_extend and reference_delete targets to UpdateZettelUseCase

Tess:
- `zettel.get_data()` returns the same `ZettelData` on each call, so setting `.reference` on it is what the use case sees.
- A field with two or more values compares as a Python list, in order.
- (strengthen) A list added to a missing key is stored as a list in its order (`["T", "U"]`).
- (strengthen) An empty slot that `changes` does not name stays `None`.
- (strengthen) Delete keeps the order of the fields it does not remove (the contract does not say this for delete).
- (strengthen) Whether a stored value keeps surrounding spaces is not tested; the contract says only how values compare.

Ivan: none.

Orchestrator: Devon passed all 8 tests with 5 wrong versions (9 weak points: hardcoded results, existing values dropped, a single value overwriting a filled field, delete of empty slots only, metadata replaced, caller list mutated, unnamed filled fields dropped). Tess strengthened all 9 in one pass (two parametrized tests, 11 cases); red-check 14 failed, then 19 passed. Committed as `refactor(zettel)` with no CHANGELOG line, as 00250 task 2 was: the user-visible flags and the Added line land in task 3. Pat: no findings.

## 3: Repeat a backmatter key on create, add --backmatter-add and --backmatter-del to bim edit, one kind of change per call

Tess:
- A value that `--backmatter-add` adds to an existing field goes right after that field's last value, before later fields.
- `--backmatter` with a repeated key replaces the key's lines in place and de-duplicates stripped values, as on create.
- A field left alone may be written back with trailing whitespace, so the tests compare right-stripped backmatter lines.
- Deleting `us` leaves the empty `- psd::` line in place.
- The create CLI passes repeated values in command-line order; the tests use no duplicate values there.
- A combined-flags error is checked through unchanged file bytes, not by proving no file is read.
- (strengthen) In a dry run, each value of a repeated key is stripped and kept once, as on save.

Ivan:
- `"metadata"` is the default `EditNoteParams.target`.
- The CHANGELOG line goes at the end of the existing `### Added` list.

Orchestrator: Tess's first draft compared the whole frontmatter with `{title, type}`; the real repository adds `id`, `date`, `tags`, `publish` and `processed` on save (measured on a scratch note), so one quality-gate retry changed those asserts to the 00250 style. Devon passed all 125 tests with one build carrying 8 faults (sorted and capped repeated values, unchecked list items, weak del-key and add-value checks, only the tested kind pairs conflicting, first path only, first value only in a dry run). Tess strengthened all 8 in one pass; red-check 59 failed, 98 passed, then 242 passed with the neighbour files. The Ivan prompt rendered at 67 KB with both test files inlined, so the render was trimmed once to a pointer list (29 KB). Self-deslop: no slop. Pat: no findings.

## 4: Pin the serve patch action extending backmatter through reference_extend

Ivan: the request `json=` dict is split over several lines to stay within 120 columns (the `ruff format` layout).

Orchestrator: test-only task, so Tess, Devon, the red-check, self-deslop and Pat were skipped by rule. The premise held (`handle_patch` already forwards `args["target"]`); the new test passed on its first run with no change under `src/`.

## 5: Teach --backmatter-add, --backmatter-del and repeated --backmatter in SKILL.md and bim.rst

Ivan:
- New SKILL.md sentences are wrapped as Markdown prose; the test normalises whitespace.
- The bim.rst paragraph follows the option list after a blank line; option lines stay long and unwrapped.

Orchestrator: the PRD did not name the 00250 assertion in `test_skill_teaches_backmatter_option` that pins the replaced sentence; Ivan changed only that assertion (the old text is gone by contract). Tess, Devon and the red-check were skipped (docs task). The Sonnet runner failed twice (keychain refresh from a tool shell), so Pat ran as the `autopilot:pat` agent instead: no findings. Tracked-tree note: one malformed shell command of mine briefly started a stray full-screen program (backticks inside a double-quoted string); I stopped it, and the tree showed no change from it. I could not tell which command it ran.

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

# Assumptions ledger: PRD 00248 bim-date-range-remaining-surfaces
# Assumptions ledger: PRD 00210 v2 (BIM note safety cap recovery)

## 1: Preserve readable import aliases

- Ivan: the source-is-destination check takes priority over the "unreadable" and "already exists" warnings, as the path-equality check already did.

## 2: Keep in-place inputs in a forced batch

- A refused input does not count toward `imported_count`, and `success` stays as before.
- A forced import never writes over another listed input (user decision, 2026-12-24). This replaces the earlier rule that protected only inputs at their own destination.
- The second of two inputs with the same id is refused, with or without `--force`, with "was already written by this import".

## 5: Never write over a listed input

- A listed path that does not exist still blocks a write to that exact path. This fails safe.
- A forced run reads each input again when it imports it; the pre-scan only finds unreadable inputs.
- A listed input whose identity cannot be checked (for example a symlink loop) refuses every overwrite of an existing file in that run.
