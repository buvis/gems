---
catchup: skip
design: skip
default_model: sonnet
model_tier_rationale: exact expressions, messages and test assertions are given; the one lib signature change is an additive keyword argument; a wrong build breaks named tests
---

# bim: write backmatter links from create and edit

Source: user report on 2026-12-08 against buvis-gems 0.21.0 (agent sessions that create notes from web pages, Teams messages and documents). Second of two PRDs on branch `feature/bim-source-links`; it builds on PRD 00249, which put the source-link rules into `src/tools/bim/SKILL.md`.

## Problem

Every note made from source material must link its original in backmatter (`- web:: URL`, `- teams:: URL` after the last `---`). Today only the `article` template writes backmatter (`src/lib/buvis/pybase/zettel/domain/templates/article.py:30-33`), so agents hand-write the `---` rule and the `- key:: value` lines into `--body-file`, and get it wrong. Worse:

1. `bim create -t note -a web=URL` exits 0 and drops the URL. `-a` keys that the template does not ask for are ignored (`src/tools/bim/commands/create_note/create_note.py:193-211`), and a `-a` value without `=` is dropped by the CLI (`src/tools/bim/note_write_cli.py:144`). The flag looks supported and does nothing.
2. `bim edit -s web=URL` writes `web: URL` into the frontmatter. The CLI cannot set backmatter after creation, although the update use case already writes backmatter for the `reference` target, and the serve `patch` action uses it:
   `src/lib/buvis/pybase/zettel/application/use_cases/update_zettel_use_case.py:35-36` (`target == "reference"`, `data.reference.update(changes)`).
3. `bim edit PATH -s key` (no `=`) drops the value, the same way `-a` does. With no other change flag the TUI opens and an agent hangs. The loop is at
   `src/tools/bim/shared/edit_helpers.py:18-21`.

## Solution

Add a repeatable `--backmatter key=value` option to `bim create` and `bim edit`. Create passes the pairs through `CreateNoteParams.backmatter` to `CreateZettelUseCase`, which merges them into `ZettelData.reference` after the template builds its data, so the formatter writes the rule and the lines in the style the `article` template already uses. Edit sends them to the existing `reference` target. Make `-a` fail on a key the template does not declare and on a value without `=`, and make `-s` fail on a value without `=`. Validate keys and values in one helper. Update SKILL.md, the Sphinx page and CHANGELOG.

Decisions (made with the user on 2026-12-08, recorded here so the build needs no input):

- The value is written verbatim: `--backmatter web=https://x` gives `- web:: https://x`. A caller that wants `[title](url)` passes it.
- On create, a `--backmatter` key replaces a template-built key of the same name (for example `web` on `article`) and keeps its position.
- An undeclared `-a` key is an error, not a warning: a warning on stderr still loses the URL when an agent ignores it.
- `bim edit --backmatter` cannot be combined with other edit flags in one call, because one save writes one target. The error says so.
- Removing a backmatter key is out of scope: an empty value is an error.
- The TUI and WebUI create forms get no backmatter field: they are human-driven, and the WebUI edit already reaches backmatter through the `patch` action with `target: reference`. The `create_note` API action forwards `backmatter`.

Amendments from the pre-build study on 2026-12-10 (made by the build agent, not with the user):

- Backmatter keys have no `_`. Both parsers turn `_` into `-` when they read a note (`as_note_field_name` in Python and in `src/rust/src/parser/key_normalizer.rs`). A `my_key` line would come back as `my-key`, and a later `--backmatter my_key=...` would add a second line and not replace the first.
- `bim edit -s` gets the same `=` check as `-a` (Problem 3), through the same helper.
- `tests/tools/bim/test_create_edit_round_trip.py` passes the same four answers to every bundled template. The undeclared-answer check fails all its cases, so the test must give each template only the answers it declares.

Amendment from the PRD 00249 review on 2026-12-10 (`docs/dev/project-management/reviews/00249-bim-skill-source-links-v1-review-1.md`, LOW rows 1 and 2): two 00249 skill tests pin too little. This PRD already edits `TestBimSkill`, so it tightens them (see "Module: tests").

## Requirements

### Must have

- `bim create --backmatter key=value` (repeatable) writes `- key:: value` lines after a `---` rule, on every template, with `--dry-run` and `--json` too.
- `bim edit PATH --backmatter key=value` (repeatable) adds or replaces backmatter lines and leaves frontmatter untouched.
- `bim create -a key=value` fails with exit 1 when the template has no question `key`, and when the value has no `=`.
- `bim edit PATH -s key` (no `=`) fails with exit 1 and changes nothing.
- Backmatter keys match `[a-z0-9][a-z0-9-]*`; values are non-empty and on one line. Anything else fails with exit 1 and writes nothing.
- The `create_note` serve action forwards `backmatter`.
- SKILL.md, `docs/source/tools/bim.rst` and `CHANGELOG.md` describe the new behaviour.

### Nice to have

- None.

## Implementation

### Module: pair parsing

- **Location**: `src/tools/bim/shared/edit_helpers.py`
- **Responsibility**: turn repeated `key=value` options into a dict, and validate backmatter entries.
- **Exports**: `split_pairs()`, `check_backmatter()`
- New symbols: `split_pairs`, `check_backmatter`

Add (module-level `import re`):

```python
_BACKMATTER_KEY = re.compile(r"[a-z0-9][a-z0-9-]*")


def split_pairs(items: tuple[str, ...], option: str) -> dict[str, str]:
    """Split repeated ``key=value`` options; a value without ``=`` is an error."""
    pairs: dict[str, str] = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key.strip():
            raise ValueError(f"invalid {option} '{item}': use key=value")
        pairs[key.strip()] = value
    return pairs


def check_backmatter(entries: dict[str, str]) -> dict[str, str]:
    """Return ``entries`` with stripped values; reject a bad key or an empty or multi-line value."""
    checked: dict[str, str] = {}
    for key, value in entries.items():
        if not _BACKMATTER_KEY.fullmatch(key):
            raise ValueError(f"invalid backmatter key '{key}': use lowercase letters, digits and '-'")
        text = str(value).strip()
        if not text or "\n" in text or "\r" in text:
            raise ValueError(f"backmatter '{key}' needs a value on one line")
        checked[key] = text
    return checked
```

In `build_edit_changes`, replace the `for s in extra_sets:` loop with `changes.update(split_pairs(extra_sets, "--set"))`, so a `-s` value without `=` raises `ValueError`.

### Module: create use case

- **Location**: `src/lib/buvis/pybase/zettel/application/use_cases/create_zettel_use_case.py`
- **Responsibility**: merge caller backmatter into the built note.
- **Exports**: `CreateZettelUseCase.prepare()`, `CreateZettelUseCase.execute()` (new keyword `backmatter`)

`prepare` and `execute` gain `backmatter: dict[str, str] | None = None` after `body`, and pass it to `_build`. `_build` becomes:

```python
def _build(
    template: ZettelTemplate, answers: dict[str, Any], body: str | None, backmatter: dict[str, str] | None = None
) -> Zettel:
    data = template.build_data(answers)
    _append_body(data, template, answers, body)
    data.reference.update(backmatter or {})
    return ZettelFactory.create(Zettel(data))
```

### Module: create command

- **Location**: `src/tools/bim/params/create_note.py`, `src/tools/bim/commands/create_note/create_note.py`, `src/tools/bim/commands/serve/_actions.py`
- **Responsibility**: carry and validate backmatter; reject undeclared answers.
- **Exports**: `CreateNoteParams.backmatter`

- `CreateNoteParams`: add `backmatter: dict[str, str] | None = Field(None, description="Backmatter links as key=value pairs")` after `extra_answers`.
- `CommandCreateNote._execute`: add the dataclass field `backmatter: dict[str, str] = field(default_factory=dict)` to `_Plan` (after `original`); right after `plan = _Plan(...)`, set `plan.backmatter = check_backmatter(self.params.backmatter or {})` (import from `bim.shared.edit_helpers`); `_dry_run` and `_create` pass `backmatter=plan.backmatter` to `use_case.prepare` / `use_case.execute`.
- `CommandCreateNote._question_answers`: before the loop, add:

  ```python
  declared = {q.key for q in template.questions()}
  for key in self.extra_answers:
      if key not in declared:
          raise ValueError(
              f"template '{template.name}' has no question '{key}'; use --backmatter {key}=... for a backmatter link"
          )
  ```

- `handle_create_note`: add `backmatter=args.get("backmatter"),` after `extra_answers=args.get("extra_answers"),`.

### Module: CLI

- **Location**: `src/tools/bim/note_write_cli.py`
- **Responsibility**: the `--backmatter` options and `-a` parsing.
- **Exports**: none new.

- `create_note`: add `@click.option("--backmatter", "backmatter", multiple=True, help="Backmatter link as key=value, written as '- key:: value' (repeatable)")` after the `-a` option, and the `backmatter: tuple[str, ...]` parameter. Replace line 144 with a `try` that builds `extra_answers = split_pairs(answer, "--answer")` and `backmatter_pairs = split_pairs(backmatter, "--backmatter")`; on `ValueError as exc`, call `_fail_json(ctx, str(exc))` when `as_json`, else `console.panic(str(exc))`, then `return`. Pass `backmatter=backmatter_pairs or None` to `CreateNoteParams`. Add `bool(params.backmatter)` to the scripted-path tuple in `_dispatch_create` so `--backmatter` never opens the TUI.
- `edit_note`: add `@click.option("--backmatter", "backmatter", multiple=True, help="Backmatter link as key=value; not combinable with other changes (repeatable)")` after `-s`, and the `backmatter: tuple[str, ...]` parameter. Replace the `changes = build_edit_changes(...)` line with:

  ```python
  try:
      changes = build_edit_changes(kwargs, extra_sets)
      links = check_backmatter(split_pairs(backmatter, "--backmatter"))
  except ValueError as exc:
      console.panic(str(exc))
      return
  if links and changes:
      console.panic("--backmatter cannot be combined with other changes; run bim edit twice")
      return
  ```

  Treat `links` as a change in the TUI check (`if not changes and not links:`), and build `EditNoteParams(paths=resolved, changes=links, target="reference", **kwargs)` when `links` is set, else the current call.

### Module: docs

- **Location**: `src/tools/bim/SKILL.md`, `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: describe the flags.
- **Exports**: none.

- SKILL.md "Create": replace the "Backmatter" bullet that PRD 00249 added with:

  ```markdown
  - `--backmatter key=value` (repeatable) writes `- key:: value` after a `---`
    rule on any template: `--backmatter web=https://...` for a web page,
    `--backmatter teams=https://...` for a Teams message. The value is written
    as given. Never hand-write the rule into `--body-file`.
  ```

  and extend the `-a` bullet with: "A key the template does not ask for fails with `template '<name>' has no question '<key>'`."
- SKILL.md "Edit metadata": add the example line `bim edit PATH --backmatter web=https://example.com/post` to the code block, and after it the sentence "`--backmatter` adds or replaces backmatter lines; `-s` writes frontmatter. Run them as separate calls."
- `docs/source/tools/bim.rst`: in the `bim create` options list, after the `-a, --answer` line, add ``- ``--backmatter TEXT`` — backmatter link as ``key=value``, written as ``- key:: value`` (repeatable)``; after the `-s, --set` line of `bim edit`, add ``- ``--backmatter TEXT`` — add or replace a backmatter link as ``key=value`` (repeatable); not combinable with other changes``.
- `CHANGELOG.md` `[Unreleased]`: under `### Added`: `- **bim**: \`bim create --backmatter key=value\` and \`bim edit --backmatter key=value\` write source links such as \`- web:: URL\` into the note's backmatter`; under `### Fixed` (create the heading after `### Changed` if missing): `- **bim**: \`bim create -a\` fails on a key the template does not ask for, or on a value without \`=\`, instead of dropping it silently` and `- **bim**: \`bim edit -s\` fails on a value without \`=\` instead of dropping it silently`.

### Module: tests

- **Location**: `tests/tools/bim/test_create_note_backmatter.py` (new), `tests/tools/bim/test_edit_note_backmatter.py` (new), `tests/lib/zettel/application/test_create_zettel_backmatter.py` (new), `tests/tools/bim/test_serve_actions.py`, `tests/tools/bim/test_cli.py`, `tests/tools/bim/test_edit_note.py`, `tests/tools/bim/test_create_edit_round_trip.py`
- **Responsibility**: pin each rule.
- **Exports**: none.
- New symbols: `test_create_note_backmatter.py`, `test_edit_note_backmatter.py`, `test_create_zettel_backmatter.py`, `test_backmatter_is_written_after_rule`, `test_backmatter_replaces_template_key_in_place`, `test_create_writes_backmatter_link`, `test_dry_run_shows_backmatter`, `test_undeclared_answer_fails_and_writes_nothing`, `test_bad_backmatter_key_fails`, `test_multiline_backmatter_value_fails`, `test_empty_backmatter_value_fails`, `test_answer_without_equals_fails`, `test_backmatter_option_reaches_params`, `test_edit_backmatter_adds_link_and_keeps_frontmatter`, `test_edit_backmatter_replaces_existing_link`, `test_edit_backmatter_with_set_fails`, `test_skill_teaches_backmatter_option`, `test_backmatter_key_with_underscore_fails`, `test_set_without_equals_fails`

New test files stay separate because `tests/lib/zettel/application/test_create_zettel_use_case.py` has 796 lines and `tests/tools/bim/test_create_note.py` has 727 (limit 800).

- `tests/lib/zettel/application/test_create_zettel_backmatter.py`, built like the existing use-case tests: `test_backmatter_is_written_after_rule` (execute with `backmatter={"web": "https://x"}`; the saved file ends with `---\n\n- web:: https://x\n`), `test_backmatter_replaces_template_key_in_place` (a template that builds `reference={"parent": "p", "web": "old"}`; `backmatter={"web": "new"}` gives `- parent:: p` then `- web:: new`).
- `tests/tools/bim/test_create_note_backmatter.py`, using `scratch_vault` and `create_command` from `tests/tools/bim/create_note_helpers.py`: `test_create_writes_backmatter_link`, `test_dry_run_shows_backmatter` (the `content` metadata contains `- web:: https://x`), `test_undeclared_answer_fails_and_writes_nothing` (`extra_answers={"web": "https://x"}` on `NoteTemplate()`: `success is False`, `error == "template 'note' has no question 'web'; use --backmatter web=... for a backmatter link"`, no `*.md` file in the vault), `test_bad_backmatter_key_fails` (`{"Web Link": "x"}`), `test_backmatter_key_with_underscore_fails` (`{"my_key": "x"}`), `test_multiline_backmatter_value_fails` (`{"web": "a\nb"}`), `test_empty_backmatter_value_fails` (`{"web": " "}`); and CLI tests through `CliRunner` on `create_note` with the command patched as in `tests/tools/bim/test_create_note_cli_wiring.py:98-138`: `test_answer_without_equals_fails` (`-a web --json` prints `{"error": "invalid --answer 'web': use key=value"}`, exit 1), `test_backmatter_option_reaches_params` (`--backmatter web=https://x` gives `params.backmatter == {"web": "https://x"}`).
- `tests/tools/bim/test_edit_note_backmatter.py`, on a real note in `tmp_path` through `CliRunner` on `edit_note`: `test_edit_backmatter_adds_link_and_keeps_frontmatter` (the file gains `- web:: https://x` after `---` and its frontmatter has no `web` key), `test_edit_backmatter_replaces_existing_link`, `test_edit_backmatter_with_set_fails` (`--backmatter web=x -s a=b`: exit 1, file unchanged).
- `tests/tools/bim/test_edit_note.py`, beside `test_edit_extra_set`: `test_set_without_equals_fails` (`edit PATH -s custom`: exit 1, the output contains `invalid --set 'custom': use key=value`, the file is unchanged and `EditNoteApp` is not called).
- `tests/tools/bim/test_create_edit_round_trip.py`: in `test_bundled_template_stays_clean_and_stable`, keep the four answers in one dict and pass only the keys that `templates[template_name].questions()` declares. The assertions do not change.
- `tests/tools/bim/test_serve_actions.py`: in `test_create_note_action_forwards_scripting_params_but_not_source` add `"backmatter": {"web": "https://x"}` to `args` and assert `params.backmatter == {"web": "https://x"}`.
- `tests/tools/bim/test_cli.py`, class `TestBimSkill`: `test_skill_teaches_backmatter_option`, with whitespace normalised as in PRD 00249: `"--backmatter web=https://..." in text` and `"Never hand-write the rule into `--body-file`" in text`.
- `tests/tools/bim/test_cli.py`, class `TestBimSkill` (00249 review LOW rows 1 and 2): in `test_skill_forbids_sources_section_in_body`, replace the two label assertions `'("go to")' in text` and `'("see more")' in text` with the full pairings `'use an inline Markdown link when the reader should go there now ("go to")' in text` and ``'a footnote (`[^1]`) when it is further reading ("see more")' in text``. In `test_skill_says_format_without_output_changes_nothing`, replace ``"`bim format` rewrites every note in place and ignores `-o`" in text`` with ``"With two or more notes (several paths, or a query that matches more than one) `bim format` rewrites every note in place and ignores `-o`" in text``. Each tightened assertion must fail when its qualifier is removed from SKILL.md.

### Dependencies

- pair parsing: No dependencies (foundation)
- create use case: No dependencies (foundation)
- create command: Depends on [pair parsing, create use case]
- CLI: Depends on [pair parsing, create command]
- docs: Depends on [CLI]; PRD 00249 must be done first (its SKILL.md bullet is replaced here)
- tests: Depends on [the module each test covers]

## Tasks

### Phase 0: Foundation

- [ ] Add `split_pairs` and `check_backmatter` to `src/tools/bim/shared/edit_helpers.py`, and make `build_edit_changes` use `split_pairs` for `-s` - covered by the Phase 1 tests; `uv run mypy src/tools/bim/shared/edit_helpers.py` passes.
- [ ] Add the `backmatter` keyword to `CreateZettelUseCase.prepare`, `execute` and `_build`, with `tests/lib/zettel/application/test_create_zettel_backmatter.py` - `uv run pytest tests/lib/zettel/application/test_create_zettel_backmatter.py` passes.

### Phase 1: Core

- [ ] Add `CreateNoteParams.backmatter`, the `CommandCreateNote` validation and plan wiring, the undeclared-answer check and the serve forward, with the command tests in `tests/tools/bim/test_create_note_backmatter.py` and the `tests/tools/bim/test_serve_actions.py` assertion, and the per-template answers in `tests/tools/bim/test_create_edit_round_trip.py` (depends on: Phase 0) - `uv run pytest tests/tools/bim/test_create_note_backmatter.py tests/tools/bim/test_serve_actions.py -k "backmatter or answer or forwards_scripting"` passes and `uv run pytest tests/tools/bim/test_create_edit_round_trip.py` passes.
- [ ] Add the `--backmatter` options, `-a` parsing and the `-s` error handling to `src/tools/bim/note_write_cli.py`, with the CLI tests in `tests/tools/bim/test_create_note_backmatter.py`, `tests/tools/bim/test_edit_note_backmatter.py` and `tests/tools/bim/test_edit_note.py` (depends on: Phase 0) - `uv run pytest tests/tools/bim/test_create_note_backmatter.py tests/tools/bim/test_edit_note_backmatter.py tests/tools/bim/test_edit_note.py` passes.

### Phase 2: Integration

- [ ] Premise: PRD 00249 is in `docs/dev/project-management/prds/done/` and `rg -n "Backmatter: on \`note\`" src/tools/bim/SKILL.md` finds its bullet; if not, skip this task and report. Apply the SKILL.md, `docs/source/tools/bim.rst` and `CHANGELOG.md` edits, with `test_skill_teaches_backmatter_option` and the two tightened 00249 skill assertions (depends on: Phase 1) - `uv run pytest tests/tools/bim/test_cli.py -k TestBimSkill` passes and `rg -n "Backmatter: on \`note\`" src/tools/bim/SKILL.md` exits 1.

## Success Criteria

- `bim create -t note --title T --backmatter web=https://x --dry-run` shows `- web:: https://x` after a `---` rule (pinned by `test_dry_run_shows_backmatter`).
- `bim create -t note --title T -a web=https://x` exits 1 and writes nothing (pinned by `test_undeclared_answer_fails_and_writes_nothing`).
- `bim edit PATH --backmatter web=https://x` changes the backmatter and not the frontmatter (pinned by `test_edit_backmatter_adds_link_and_keeps_frontmatter`).
- `uv run pytest -m "bim or lib"` and `uv run mypy src/lib/ src/tools/` pass (full gate, once, at the end).
