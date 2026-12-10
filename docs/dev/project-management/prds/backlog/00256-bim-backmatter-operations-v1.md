---
eligibility: test -f docs/dev/project-management/prds/done/00250-bim-backmatter-flags-v1.md
design: skip
default_model: opus
model_tier_rationale: cross-cutting shape change - a backmatter value becomes a string or a list from the bim CLI through the lib use case to the formatter that writes every note, and the edits land on code that PRD 00250 builds, so the implementer must reconcile this text with what 00250 shipped
---

# bim: several backmatter values, add a value, delete a field

Source: a feature request that the user pasted on 2026-12-10, from a script that creates and updates project notes with `bim create -t project` and `bim edit` (buvis-gems 0.21.0). It builds on PRD 00250 (`--backmatter key=value` on create and edit). The frontmatter eligibility check waits until 00250 is done. PRD 00257 handles the rest of the same request.

## Overview

### Problem Statement

The request asks `bim create` and `bim edit` to write any backmatter field with four operations: add a field, replace its value, delete it, and extend a field that already has values (a second Jira story in `us::`) without repeating a value that is there. PRD 00250 covers add and replace. Three gaps stay:

1. A field cannot hold several values. `--backmatter us=A --backmatter us=B` keeps only `B`, because 00250's `split_pairs` builds a dict.
2. `bim edit` cannot add a value to a field or delete a field. 00250 recorded removal as out of scope on 2026-12-08; this request now asks for it.
3. Saving a note whose backmatter repeats a key corrupts it. Both parsers read `- us:: A` and `- us:: B` as the list `["A", "B"]`, and the formatter writes the list as one Python repr line, so `bim edit`, `bim format -o` and `bim archive` turn the two lines into `- us:: ['A', 'B']`. Measured on 2026-12-10 in a scratch vault; one note in the owner's vault has this shape today.
   - Python parser (`existing`): `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py:160-168`
   - Rust parser (`merge_reference_list`): `src/rust/src/parser/back_matter.rs:81-103`
   - formatter (`format_reference`): `src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:165-182`

Decisions (made by the agent on 2026-12-10 under the user's standing authorization; reversible before the build):

- The new flags follow 00250's `--backmatter`: `--backmatter-add` and `--backmatter-del`, not the `--ref-*` names the request suggested.
- Several values are repeated lines (`- us:: A`, `- us:: B`). Both parsers already read that form as a list, and the one note in the vault with several `us::` values uses it. Three vault notes join plain values on one line with a space, for example `- psd:: 800328 800329` (measured 2026-12-10). bim keeps such a line as one value and does not split on spaces, because link text has spaces. `--backmatter-add` adds a new line beside a joined line, and a value inside the joined line counts as new.
- `--backmatter` sets a field: its values become exactly the values given. `--backmatter-add` extends. Values compare as stripped text. An empty slot (`- us::`) counts as no value.
- `bim create` gets no `--backmatter-add` or `--backmatter-del`. A repeated `--backmatter` covers extend there, and the request's script keeps the template's fields.
- One `bim edit` call makes one kind of change, as 00250 already rules for `--backmatter` (one save writes one target).
- The TUI and WebUI get no new controls, as in 00250. The API reaches both operations through the `patch` action, which passes `target` through.

### Target Users

Scripts and agents that keep project notes in step with tickets: they create a note, then add Jira stories, PSD links and transport numbers as they appear, and drop fields that do not apply.

### Success Metrics

- A note with a repeated backmatter key survives a bim save unchanged (pinned by `test_repeated_reference_key_round_trips_as_lines`).
- `bim edit PATH --backmatter-add us=B` on `- us:: A` gives `- us:: A` then `- us:: B`, and a second run changes nothing (pinned by `test_backmatter_add_appends_once`).
- `bim edit PATH --backmatter-del psd` removes the `psd::` line and keeps the others (pinned by `test_backmatter_del_removes_field`).

## Functional Decomposition

### Capability: Multi-value backmatter

#### Feature: Write a list as one line per value
- **Description**: the formatter writes a list value as one `- key:: value` line per item, in order.
- **Inputs**: `ZettelData.reference` values: a string, `None`, another scalar, or a list of them.
- **Outputs**: backmatter lines; a value that is not a list is written exactly as today.
- **Behavior**: an empty list or an empty item writes `- key::`. Parse then format is stable for every shape the parsers produce.

#### Feature: Repeat a key on create and set
- **Description**: `--backmatter key=value` given more than once for one key gives that key several values, on `bim create` and on `bim edit`.
- **Inputs**: repeated `--backmatter` options.
- **Outputs**: a repeated key maps to a list, a single key to a string.
- **Behavior**: values are stripped and each is kept once; one value stays a string. On edit, the existing `reference` target replaces all values of the key.

### Capability: Backmatter edit operations

#### Feature: Add a value
- **Description**: `bim edit PATH --backmatter-add key=value` (repeatable) appends each value that the field does not hold yet.
- **Inputs**: `key=value` pairs under the 00250 key and value rules.
- **Outputs**: the field holds its old values, then the new ones; a missing field is created at the end of the backmatter.
- **Behavior**: an empty slot is dropped when a value arrives; one value stays a string; a value already there is skipped.

#### Feature: Delete a field
- **Description**: `bim edit PATH --backmatter-del key` (repeatable) removes the field and all its values.
- **Inputs**: keys under the 00250 key rule.
- **Outputs**: the note without that field. A key the note does not have is not an error. When the last field goes, the formatter writes no `---` rule.
- **Behavior**: an invalid key fails with exit 1 and changes nothing.

#### Feature: One kind of change per call
- **Description**: `bim edit` takes one of `--backmatter`, `--backmatter-add`, `--backmatter-del` or the frontmatter flags per call.
- **Inputs**: the edit options.
- **Outputs**: exit 1 and `use one kind of change per call: --backmatter, --backmatter-add, --backmatter-del or the frontmatter flags` when two kinds are given; no file is read or written.
- **Behavior**: replaces 00250's two-kind check.

### Capability: The same operations through the API

#### Feature: Patch targets
- **Description**: `UpdateZettelUseCase.execute` accepts the targets `reference_extend` and `reference_delete`.
- **Inputs**: `changes` maps a key to a value or a list (extend), or names keys (delete).
- **Outputs**: one save of the note.
- **Behavior**: the serve `patch` action already forwards `target`, so `{"field": "us", "value": "B", "target": "reference_extend"}` works without a change to `src/tools/bim/commands/serve/_actions.py`.

## Structural Decomposition

### Repository Structure

```
src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py   # Maps to: Write a list as one line per value
src/lib/buvis/pybase/zettel/application/use_cases/update_zettel_use_case.py                 # Maps to: Add a value, Delete a field, Patch targets
src/lib/buvis/pybase/zettel/application/use_cases/create_zettel_use_case.py                 # Maps to: Repeat a key on create (annotation)
src/tools/bim/shared/edit_helpers.py                                                         # Maps to: Repeat a key, Add a value, Delete a field
src/tools/bim/params/create_note.py                                                          # Maps to: Repeat a key on create
src/tools/bim/commands/create_note/create_note.py                                            # Maps to: Repeat a key on create
src/tools/bim/note_write_cli.py                                                              # Maps to: Add a value, Delete a field, One kind per call
src/tools/bim/SKILL.md                                                                       # Maps to: agent docs
docs/source/tools/bim.rst                                                                    # Maps to: user docs
CHANGELOG.md
tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py
tests/lib/zettel/application/test_update_zettel_use_case.py
tests/tools/bim/test_create_note_backmatter.py                                               # created by PRD 00250
tests/tools/bim/test_edit_note_backmatter.py                                                 # created by PRD 00250
tests/tools/bim/test_serve_actions.py
tests/tools/bim/test_cli.py
```

### Module: formatter
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py`
- **Maps to capability**: Multi-value backmatter
- **Responsibility**: write backmatter lines.
- **Exports**: `format_reference()` (signature unchanged)

In `format_reference`, replace the `for key, value in reference.items():` loop with the code below, and add to its docstring: "A list value is written as one line per item, the form both parsers read back as a list."

```python
    for key, value in reference.items():
        for item in value if isinstance(value, list) and value else [value]:
            if item:
                formatted_reference += f"- {key}:: {str(item).lstrip()}\n"
            else:
                formatted_reference += f"- {key}::\n"
```

### Module: update use case
- **Location**: `src/lib/buvis/pybase/zettel/application/use_cases/update_zettel_use_case.py`
- **Maps to capability**: Backmatter edit operations; The same operations through the API
- **Responsibility**: apply one kind of change to a note and save it once.
- **Exports**: `UpdateZettelUseCase.execute()` (new `target` values `reference_extend`, `reference_delete`)
- New symbols: `_extend`, `reference_extend`, `reference_delete`

Add two branches after `elif target == "reference":` and a module function:

```python
        elif target == "reference_extend":
            for key, value in changes.items():
                data.reference[key] = _extend(data.reference.get(key), value)
        elif target == "reference_delete":
            for key in changes:
                data.reference.pop(key, None)
```

```python
def _extend(current: Any, added: Any) -> Any:
    """Append each value of ``added`` that ``current`` does not hold; empty slots drop, one value stays a scalar."""
    values = [v for v in (current if isinstance(current, list) else [current]) if v not in (None, "")]
    for value in added if isinstance(added, list) else [added]:
        if str(value).strip() not in {str(v).strip() for v in values}:
            values.append(value)
    if not values:
        return ""
    return values[0] if len(values) == 1 else values
```

### Module: pair parsing
- **Location**: `src/tools/bim/shared/edit_helpers.py`
- **Maps to capability**: Multi-value backmatter; Backmatter edit operations
- **Responsibility**: parse repeated `key=value` options and check backmatter entries.
- **Exports**: `split_pairs()`, `collect_pairs()`, `check_backmatter()`, `build_backmatter_edits()`
- New symbols: `split_pairs`, `check_backmatter`, `collect_pairs`, `build_backmatter_edits`, `_split_pair`, `_check_key`, `_BACKMATTER_KEY`

`split_pairs`, `check_backmatter` and `_BACKMATTER_KEY` come from PRD 00250. Replace 00250's `split_pairs` and `check_backmatter` with this code. It keeps 00250's messages and the last-wins rule of `split_pairs`:

```python
def _split_pair(item: str, option: str) -> tuple[str, str]:
    key, sep, value = item.partition("=")
    if not sep or not key.strip():
        raise ValueError(f"invalid {option} '{item}': use key=value")
    return key.strip(), value


def split_pairs(items: tuple[str, ...], option: str) -> dict[str, str]:
    """Split repeated ``key=value`` options; a value without ``=`` is an error, a repeated key keeps its last value."""
    return dict(_split_pair(item, option) for item in items)


def collect_pairs(items: tuple[str, ...], option: str) -> dict[str, str | list[str]]:
    """Split repeated ``key=value`` options; a repeated key collects its values in order."""
    collected: dict[str, list[str]] = {}
    for item in items:
        key, value = _split_pair(item, option)
        collected.setdefault(key, []).append(value)
    return {key: values[0] if len(values) == 1 else values for key, values in collected.items()}


def _check_key(key: str) -> str:
    if not _BACKMATTER_KEY.fullmatch(key):
        raise ValueError(f"invalid backmatter key '{key}': use lowercase letters, digits and '-'")
    return key


def check_backmatter(entries: dict[str, str | list[str]]) -> dict[str, str | list[str]]:
    """Return ``entries`` with stripped values, each kept once; one value stays a string.

    A bad key, or an empty or multi-line value, is an error.
    """
    checked: dict[str, str | list[str]] = {}
    for key, value in entries.items():
        _check_key(key)
        values: list[str] = []
        for item in value if isinstance(value, list) else [value]:
            text = str(item).strip()
            if not text or "\n" in text or "\r" in text:
                raise ValueError(f"backmatter '{key}' needs a value on one line")
            if text not in values:
                values.append(text)
        if not values:
            raise ValueError(f"backmatter '{key}' needs a value on one line")
        checked[key] = values[0] if len(values) == 1 else values
    return checked


def build_backmatter_edits(
    backmatter: tuple[str, ...], backmatter_add: tuple[str, ...], backmatter_del: tuple[str, ...]
) -> list[tuple[str, dict[str, Any]]]:
    """Return ``(target, changes)`` for each backmatter option in use, as ``UpdateZettelUseCase`` takes them."""
    edits: list[tuple[str, dict[str, Any]]] = [
        ("reference", check_backmatter(collect_pairs(backmatter, "--backmatter"))),
        ("reference_extend", check_backmatter(collect_pairs(backmatter_add, "--backmatter-add"))),
        ("reference_delete", dict.fromkeys(_check_key(key) for key in backmatter_del)),
    ]
    return [(target, changes) for target, changes in edits if changes]
```

### Module: create command
- **Location**: `src/tools/bim/params/create_note.py`, `src/tools/bim/commands/create_note/create_note.py`, `src/lib/buvis/pybase/zettel/application/use_cases/create_zettel_use_case.py`
- **Maps to capability**: Multi-value backmatter
- **Responsibility**: carry list values from the CLI and the API to the use case.
- **Exports**: `CreateNoteParams.backmatter` (wider type)

- `CreateNoteParams.backmatter` (added by 00250): type `dict[str, str | list[str]] | None`, description `"Backmatter fields as key=value pairs; a list gives several values"`.
- `_Plan.backmatter` (added by 00250): type `dict[str, str | list[str]]`.
- `CreateZettelUseCase.prepare`, `execute` and `_build`: the `backmatter` annotation becomes `dict[str, str | list[str]] | None`. No logic changes: `data.reference.update(backmatter or {})` already stores lists.

### Module: CLI
- **Location**: `src/tools/bim/note_write_cli.py`
- **Maps to capability**: Repeat a key on create and set; Backmatter edit operations
- **Responsibility**: the new edit options and the one-kind rule.
- **Exports**: none new.

- `create_note`: in the `try` block that 00250 added, replace `split_pairs(backmatter, "--backmatter")` with `collect_pairs(backmatter, "--backmatter")`, and set the `--backmatter` help to `"Backmatter field as key=value, written as '- key:: value'; repeat a key for several values"`.
- `edit_note`: set the `--backmatter` help to `"Set a backmatter field as key=value; repeat a key for several values"`. After that option add `@click.option("--backmatter-add", "backmatter_add", multiple=True, help="Add a value to a backmatter field as key=value; a value already there is skipped (repeatable)")` and `@click.option("--backmatter-del", "backmatter_del", multiple=True, help="Delete a backmatter field by key (repeatable)")`, and the parameters `backmatter_add: tuple[str, ...]` and `backmatter_del: tuple[str, ...]` after `backmatter`. Replace the block 00250 added (from its `try:` through its `--backmatter cannot be combined` check) with the code below. Then change the TUI condition to `if not changes and not edits:`, and build the params with `target, entries = edits[0] if edits else ("metadata", changes)` and `EditNoteParams(paths=resolved, changes=entries, target=target, **kwargs)`. Import `build_backmatter_edits` beside `build_edit_changes` and drop the imports this orphans.

```python
    try:
        changes = build_edit_changes(kwargs, extra_sets)
        edits = build_backmatter_edits(backmatter, backmatter_add, backmatter_del)
    except ValueError as exc:
        console.panic(str(exc))
        return
    if len(edits) + bool(changes) > 1:
        console.panic(
            "use one kind of change per call: --backmatter, --backmatter-add, --backmatter-del or the frontmatter flags"
        )
        return
```

### Module: docs
- **Location**: `src/tools/bim/SKILL.md`, `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Maps to capability**: all
- **Responsibility**: describe the operations.
- **Exports**: none.

- SKILL.md "Create", in the `--backmatter` bullet that 00250 wrote, insert after "The value is written as given.": "Repeat a key for several values; each gets its own `- key:: value` line."
- SKILL.md "Edit metadata": add `bim edit PATH --backmatter-add us=PROJ-2` and `bim edit PATH --backmatter-del psd` to the code block after 00250's `--backmatter` example. Replace 00250's sentence "`--backmatter` adds or replaces backmatter lines; `-s` writes frontmatter. Run them as separate calls." with: "`--backmatter key=value` sets a backmatter field and replaces its values. `--backmatter-add key=value` adds a value that the field does not hold yet. `--backmatter-del key` removes the field. `-s` writes frontmatter. Use one kind of change per call."
- `docs/source/tools/bim.rst`, `bim create` options: append "; a repeated key writes one line per value" to 00250's `--backmatter TEXT` line. `bim edit` options: replace 00250's `--backmatter TEXT` line with these three lines, and add after the list the paragraph "One call makes one kind of change: ``--backmatter``, ``--backmatter-add``, ``--backmatter-del`` or the frontmatter options."
  - ``- ``--backmatter TEXT`` — set a backmatter field as ``key=value`` and replace its values; repeat a key for several values``
  - ``- ``--backmatter-add TEXT`` — add a value to a backmatter field as ``key=value``; a value the field already holds is skipped``
  - ``- ``--backmatter-del TEXT`` — remove a backmatter field by key (repeatable)``
- `CHANGELOG.md` `[Unreleased]`, `### Added`: `- **bim**: \`bim edit --backmatter-add key=value\` adds a value to a backmatter field without repeating one it holds, \`bim edit --backmatter-del key\` removes a field, and a repeated \`--backmatter key=...\` writes one line per value`. `### Fixed`: `- **bim**: saving a note whose backmatter repeats a key (two \`- us::\` lines) no longer rewrites it as \`- us:: ['A', 'B']\`; each value keeps its own line`.

### Module: tests
- **Location**: the six test files in the Repository Structure.
- **Maps to capability**: all
- **Responsibility**: pin each rule.
- **Exports**: none.
- New symbols: `test_repeated_reference_key_round_trips_as_lines`, `test_extend_fills_an_empty_field`, `test_extend_appends_only_new_values`, `test_delete_removes_fields_and_ignores_missing_ones`, `test_repeated_backmatter_key_writes_one_line_per_value`, `test_repeated_backmatter_option_collects_values`, `test_backmatter_add_appends_once`, `test_backmatter_add_fills_empty_field`, `test_backmatter_del_removes_field`, `test_backmatter_set_repeated_key_writes_lines`, `test_two_kinds_of_change_fail`, `test_invalid_del_key_fails`, `test_patch_action_extends_backmatter`, `test_skill_teaches_backmatter_add_and_del`, `test_create_note_backmatter.py`, `test_edit_note_backmatter.py`, `test_skill_teaches_backmatter_option`

- `test_markdown_zettel_formatter.py`, class `TestFormat`, after `test_multiple_references_round_trip`: `test_repeated_reference_key_round_trips_as_lines`. Parse `"---\ntitle: P\n---\n\n# P\n\n---\n\n- us:: A\n- us:: B\n- psd::\n"` with `MarkdownZettelFileParser.parse`, format it with `MarkdownZettelFormatter.format`, and assert `parsed.reference["us"] == ["A", "B"]`, `"\n---\n\n- us:: A\n- us:: B\n- psd::" in formatted` and `"['A', 'B']" not in formatted`.
- `test_update_zettel_use_case.py`, class `TestUpdateZettelUseCase` (set `zettel.get_data().reference` after `make_zettel()`): `test_extend_fills_an_empty_field` (`{"us": None, "psd": None}` + `{"us": "A"}` gives `{"us": "A", "psd": None}`, one save); `test_extend_appends_only_new_values` (`{"us": "A"}` + `{"us": ["A", " A ", "B"], "ticket": "T"}` gives `{"us": ["A", "B"], "ticket": "T"}` with keys in that order); `test_delete_removes_fields_and_ignores_missing_ones` (`{"parent": "p", "psd": None}` + `{"psd": None, "absent": None}` gives `{"parent": "p"}`).
- `test_create_note_backmatter.py`, built like 00250's tests in that file: `test_repeated_backmatter_key_writes_one_line_per_value` (`backmatter={"us": ["A", "B", "A"]}` on `NoteTemplate()`; the file contains `"---\n\n- us:: A\n- us:: B"` and `"- us:: A"` once); `test_repeated_backmatter_option_collects_values` (CLI `--backmatter us=A --backmatter us=B` gives `params.backmatter == {"us": ["A", "B"]}`).
- `test_edit_note_backmatter.py`, built like 00250's tests in that file, on a note written as `"---\ntitle: P\ntype: note\n---\n\n# P\n\nBody.\n\n---\n\n- us:: A\n- psd::\n"`: `test_backmatter_add_appends_once` (run `--backmatter-add us=B` twice; both exit 0; the file contains `"- us:: A\n- us:: B\n- psd::"` and `"- us:: B"` once); `test_backmatter_add_fills_empty_field` (`--backmatter-add psd=PSD-1` gives `"- psd:: PSD-1"` and no `"- psd::\n"`); `test_backmatter_del_removes_field` (`--backmatter-del psd`: no `psd::`, `"- us:: A"` stays); `test_backmatter_set_repeated_key_writes_lines` (`--backmatter us=X --backmatter us=Y` gives `"- us:: X\n- us:: Y"` and no `"- us:: A"`); `test_two_kinds_of_change_fail` (`--backmatter-add us=B --backmatter-del psd`: exit 1, file unchanged, output contains `use one kind of change per call`); `test_invalid_del_key_fails` (`--backmatter-del Psd`: exit 1, file unchanged, output contains `invalid backmatter key 'Psd'`).
- `test_serve_actions.py`, beside `test_patch_action_success_returns_200`: `test_patch_action_extends_backmatter`. Write the edit test note (backmatter `- us:: A` only) to `tmp_path / "zettels" / "note.md"`, post `{"field": "us", "value": "B", "target": "reference_extend"}` to `/api/actions/patch` with the token as that test does, and assert status 200 and `"- us:: A\n- us:: B"` in the file. No mocks.
- 00250's own assertions of the text that this PRD replaces change to the new text; no other 00250 assertion changes. In `tests/tools/bim/test_edit_note_backmatter.py`, replace `--backmatter cannot be combined with other changes; run bim edit twice` with `use one kind of change per call: --backmatter, --backmatter-add, --backmatter-del or the frontmatter flags` on each line that `rg -n "cannot be combined with other changes" tests/tools/bim/test_edit_note_backmatter.py` prints. In `test_skill_teaches_backmatter_option` of `tests/tools/bim/test_cli.py`, replace the assertion of "`--backmatter` adds or replaces backmatter lines; `-s` writes frontmatter. Run them as separate calls." with an assertion of "`--backmatter key=value` sets a backmatter field and replaces its values.". When 00250 shipped without such an assertion, there is nothing to change.
- `test_cli.py`, class `TestBimSkill`, whitespace normalised as in PRD 00249: `test_skill_teaches_backmatter_add_and_del` asserts `"`--backmatter-add key=value` adds a value that the field does not hold yet" in text`, `"`--backmatter-del key` removes the field" in text` and `"Use one kind of change per call" in text`.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **formatter**: list values as lines.
- **update use case**: the `reference_extend` and `reference_delete` targets.

### Core Layer (Phase 1)
- **pair parsing**: Depends on [PRD 00250]
- **create command**: Depends on [pair parsing, PRD 00250]
- **CLI**: Depends on [pair parsing, update use case, formatter]

### Integration Layer (Phase 2)
- **docs**: Depends on [CLI]
- **tests** (serve, skill): Depends on [update use case, docs]

## Implementation Phases

### Phase 0: Foundation
**Goal**: the lib reads and writes several values and applies extend and delete.

**Tasks**:
- [ ] Write `test_repeated_reference_key_round_trips_as_lines` first and watch it fail on the current formatter (it writes `['A', 'B']`), then change `format_reference` (no deps) - Acceptance: `uv run pytest tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py` passes.
- [ ] Add the `reference_extend` and `reference_delete` targets and `_extend` with their three tests (no deps) - Acceptance: `uv run pytest tests/lib/zettel/application/test_update_zettel_use_case.py` passes.

**Exit Criteria**: both lib test files pass.

### Phase 1: Core
**Goal**: the CLI sets, extends and deletes backmatter.

**Tasks**:
- [ ] Premise: PRD 00250 is in `docs/dev/project-management/prds/done/`, `rg -n "def split_pairs|def check_backmatter" src/tools/bim/shared/edit_helpers.py` finds both functions and `rg -n "backmatter" src/tools/bim/note_write_cli.py` finds the create and edit options. If not, stop and report. Apply the pair-parsing, create-command and CLI changes, with the create and edit tests in `tests/tools/bim/test_create_note_backmatter.py` and `tests/tools/bim/test_edit_note_backmatter.py`, and change 00250's two-kind message assertions as Module: tests says (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/bim/test_create_note_backmatter.py tests/tools/bim/test_edit_note_backmatter.py tests/tools/bim/test_edit_note.py` passes, `uv run mypy src/tools/bim/shared/edit_helpers.py src/tools/bim/note_write_cli.py` passes, and `rg -n "cannot be combined with other changes" src/tools/bim/note_write_cli.py tests/tools/bim/test_edit_note_backmatter.py` exits 1.

**Exit Criteria**: every 00250 test in the two backmatter test files still passes beside the new ones; the only 00250 assertions that changed are those of the old two-kind message.

### Phase 2: Integration
**Goal**: the API is pinned and the docs teach the operations.

**Tasks**:
- [ ] Add `test_patch_action_extends_backmatter` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/bim/test_serve_actions.py -k patch` passes.
- [ ] Apply the SKILL.md, `docs/source/tools/bim.rst` and `CHANGELOG.md` edits with `test_skill_teaches_backmatter_add_and_del`, and change 00250's sentence assertion in `test_skill_teaches_backmatter_option` as Module: tests says (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/bim/test_cli.py -k TestBimSkill` passes and `rg -n "Run them as separate calls" src/tools/bim/SKILL.md tests/tools/bim/test_cli.py` exits 1.

**Exit Criteria**: full gate, once: `uv run pytest -m "bim or lib"`, `uv run ruff check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: `--backmatter-add us=B` on `- us:: A` → Expected: `- us:: A`, `- us:: B`; a second run changes nothing.
- **Happy path**: `--backmatter-del psd` → Expected: the `psd::` line is gone, the others stay in order.
- **Edge case**: `--backmatter-add psd=X` on an empty `- psd::` → Expected: `- psd:: X`, no empty `psd::` line.
- **Edge case**: a note with two `- us::` lines gets `bim edit -s a=b` → Expected: both `us::` lines unchanged.
- **Error case**: `--backmatter-add us=B --backmatter-del psd` → Expected: exit 1, the note unchanged.
- **Error case**: `--backmatter-del Psd` → Expected: exit 1 with `invalid backmatter key 'Psd'`.

## Risks

- **00250 ships names or shapes that differ from its spec**: the Phase 1 premise stops the build. A resumed build maps the names and keeps this PRD's behavior and messages.
- **A list value reaches code that expects a string** (Jira sync of `us`, query columns, the WebUI field editor): the parsers produce lists already, so this PRD does not create the case. It is out of scope; record any failure found as a new backlog PRD.
