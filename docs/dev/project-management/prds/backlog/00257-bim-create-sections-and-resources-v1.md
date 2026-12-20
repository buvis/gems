---
eligibility: test -f docs/dev/project-management/prds/done/00256-bim-backmatter-operations-v1.md
design: skip
default_model: sonnet
model_tier_rationale: additive - one create option, one JSON key and doc text, each with exact code and named tests; the one changed signature (_link_contacts) is private to one class and its body-only behavior is pinned by the existing contact-link tests
---

# bim create: fill named sections and report the resources folder

Source: the same feature request as PRD 00256, pasted by the user on 2026-12-10 (a script that creates project notes with `bim create -t project`, buvis-gems 0.21.0). The frontmatter eligibility check waits for 00256, because both PRDs edit the same create code.

## Overview

### Problem Statement

After PRDs 00250 and 00256, a script still edits the note file after `bim create`, for two reasons:

1. `--body-file` appends only to the template's body section, `## Solution` for a project. A project needs its `## Description` and `## Plan` filled, and those keep their template placeholder text.
   - `_append_body`: `src/lib/buvis/pybase/zettel/application/use_cases/create_zettel_use_case.py:124-138`
2. `--json` does not report the resources folder. The hook computes the folder but writes only the frontmatter link, and the create report lists only id, type, title, tags, path, relative_path and wikilink.
   - `_create_project_dir`: `src/lib/buvis/pybase/zettel/infrastructure/persistence/template_loader.py:79-91`
   - `_metadata`: `src/tools/bim/commands/create_note/create_note.py:240-251`

The request also asked for seven empty transport fields in the project template footer. They do not go into the bundled template: this repository is public, and the field names belong to the owner's work systems. A config template already does it. A file `project.yaml` with `name: project`, `extends: project` and a `reference:` mapping keeps the bundled template and appends the fields after `psd::` (verified on 2026-12-10 in a scratch vault). This PRD documents that recipe and pins it with a test.

Decisions (made by the agent on 2026-12-10 under the user's standing authorization; reversible before the build):

- `--section NAME=FILE` replaces the section's template text. NAME is the heading without its `#` marks, matched exactly. An unknown NAME fails and lists the template's sections. A repeated NAME keeps the last file, like `-a`.
- `--body-file` still appends to the body section, after any `--section` text for that section.
- Section text is cleaned like the article summary (`_clean`: CRLF to LF, leading blank lines and trailing whitespace dropped) and gets contact links. Each contact is linked once, at its first mention across the `--section` texts in the order given, then the body.
- `--section` is on `bim create` only. Agents change the body of an existing note with their file tools (SKILL.md "Edit metadata").
- `resources` is the folder path, not the Markdown link. It appears only after a real create whose note links a folder; a dry run runs no hooks, so it has none.
- The `create_note` API action forwards `sections` as text, like `body`. The TUI create form gets no section field (human-driven, as in 00250).
- The JSON gets no `backmatter` key, which the request named as optional. `--dry-run` already shows the rendered backmatter in `content`, and a backmatter value that YAML reads as a date would need its own JSON encoding. Reopen when a script needs it.

### Target Users

Scripts and agents that create project notes with `bim create -t project ... --json` and then put files in the project's resources folder.

### Success Metrics

- `--section Description=d.md --section Plan=p.md` writes both texts in place of the placeholders (pinned by `test_section_replaces_template_text`).
- A project create with `--json` reports `resources` as `<path_projects>/<id>-<slug>` (pinned by `test_json_reports_resources_folder`).
- The documented `extends: project` recipe adds backmatter fields after `psd` and keeps the project hooks (pinned by `test_same_name_config_template_extends_bundled_one`).

## Functional Decomposition

### Capability: Fill named sections

#### Feature: Section option
- **Description**: `bim create --section NAME=FILE` (repeatable) reads FILE as the text of the section headed NAME.
- **Inputs**: `NAME=FILE` pairs; FILE is a path, `~` expanded.
- **Outputs**: `CreateNoteParams.sections`, a dict from NAME to text.
- **Behavior**: a pair without `=` or an unreadable file fails with exit 1 (`{"error": ...}` with `--json`) before anything is written. The option makes the run scripted, so it never opens the TUI.

#### Feature: Section placement
- **Description**: the create use case replaces each named section's text before the body is appended.
- **Inputs**: the built `ZettelData`, the template, the sections dict.
- **Outputs**: the note's sections with the given texts.
- **Behavior**: an unknown NAME raises `ValueError("template '<template>' has no section '<NAME>'; choose from <names>")`, where `<names>` are the section names joined by `, `. The command turns it into a failed result, and no file is written.

#### Feature: Contact links in section text
- **Description**: section texts get the contact links the body gets.
- **Inputs**: the cleaned section texts in option order, then the body.
- **Outputs**: linked texts; `linked_contacts` in the report lists every link once.
- **Behavior**: a contact linked in one text is not linked again in a later one. With no `--section`, the body is linked exactly as today.

### Capability: Report the resources folder

#### Feature: Resources key
- **Description**: the create report carries `resources`, the folder path that the note's `resources` link points to.
- **Inputs**: the saved note's frontmatter `resources` value, for example `[project resources](file:///.../10-projects/<id>-<slug>)`.
- **Outputs**: `"resources": "/.../10-projects/<id>-<slug>"` in the JSON.
- **Behavior**: no `file://` link means no key. The key is present also when the root is missing (the hook's warning says the folder was not created).

### Capability: Extend a bundled template from config

#### Feature: Documented recipe
- **Description**: SKILL.md and the Sphinx page show a config template that extends a bundled one under the same name.
- **Inputs**: none.
- **Outputs**: doc text and a test that loads such a file through `discover_yaml_templates`.
- **Behavior**: the extended template keeps the bundled questions, hooks and backmatter, and appends the new `reference` keys.

## Structural Decomposition

### Repository Structure

```
src/lib/buvis/pybase/zettel/application/use_cases/create_zettel_use_case.py   # Maps to: Section placement
src/tools/bim/params/create_note.py                                            # Maps to: Section option
src/tools/bim/commands/create_note/create_note.py                              # Maps to: Contact links in section text, Resources key
src/tools/bim/note_write_cli.py                                                # Maps to: Section option
src/tools/bim/commands/serve/_actions.py                                       # Maps to: Section option (API)
src/tools/bim/SKILL.md                                                         # Maps to: all (agent docs)
docs/source/tools/bim.rst                                                      # Maps to: all (user docs)
CHANGELOG.md
tests/lib/zettel/application/test_create_zettel_sections.py                    # new
tests/lib/zettel/templates/test_discovery.py
tests/tools/bim/test_create_note_sections.py                                   # new
tests/tools/bim/test_serve_actions.py
tests/tools/bim/test_cli.py
```

### Module: create use case
- **Location**: `src/lib/buvis/pybase/zettel/application/use_cases/create_zettel_use_case.py`
- **Maps to capability**: Fill named sections
- **Responsibility**: place section texts in the built note.
- **Exports**: `CreateZettelUseCase.prepare()`, `CreateZettelUseCase.execute()` (new keyword `sections`)
- New symbols: `_fill_sections`

`prepare` and `execute` gain `sections: dict[str, str] | None = None` after `backmatter` and pass `sections=sections` to `_build`. `_build` gains the same parameter and calls `_fill_sections(data, template, sections or {})` right after `template.build_data(answers)`, before `_append_body`. Add:

```python
def _fill_sections(data: ZettelData, template: ZettelTemplate, sections: dict[str, str]) -> None:
    """Replace the text of each named section; a name is the heading without its ``#`` marks."""
    names = [heading.lstrip("#").strip() for heading, _ in data.sections]
    for name, text in sections.items():
        if name not in names:
            raise ValueError(f"template '{template.name}' has no section '{name}'; choose from {', '.join(names)}")
        index = names.index(name)
        data.sections[index] = (data.sections[index][0], text)
```

### Module: create command
- **Location**: `src/tools/bim/params/create_note.py`, `src/tools/bim/commands/create_note/create_note.py`, `src/tools/bim/commands/serve/_actions.py`
- **Maps to capability**: Fill named sections; Report the resources folder
- **Responsibility**: carry, clean and link section texts; report the resources folder.
- **Exports**: `CreateNoteParams.sections`
- New symbols: `CreateNoteParams.sections`, `_Plan.sections`, `_parse_resources_dir`

- `CreateNoteParams`: add `sections: dict[str, str] | None = Field(None, description="Section texts by heading name, without the # marks")` after `backmatter`.
- `_Plan`: add `sections: dict[str, str] = field(default_factory=dict)` after `backmatter`.
- `_execute`: replace `plan.body, plan.linked = self._link_contacts(template, plan.body)` with:

  ```python
  plan.sections = {name: _clean(text) for name, text in (self.params.sections or {}).items()}
  texts, plan.linked = self._link_contacts(template, [*plan.sections.values(), plan.body or ""])
  plan.sections = dict(zip(plan.sections, texts[:-1], strict=True))
  plan.body = texts[-1] if plan.body is not None else None
  ```

- `_link_contacts` becomes:

  ```python
  def _link_contacts(self, template: Any, texts: list[str]) -> tuple[list[str], list[str]]:
      """Wikilink each known contact once, at its first mention across ``texts`` in order."""
      if not self.params.link_contacts or getattr(template, "folder", "") == "contact" or not any(texts):
          return texts, []
      names = contact_names(self.path_zettelkasten / "contact")
      prefix = f"{self.path_zettelkasten.name}/contact"
      linked: list[str] = []
      result: list[str] = []
      for text in texts:
          text, links = link_contacts(text, names, prefix)
          linked += links
          done = {link.removeprefix(f"[[{prefix}/").split("|", 1)[0] for link in links}
          names = {name: slug for name, slug in names.items() if slug not in done}
          result.append(text)
      return result, linked
  ```

- `_dry_run` and `_create`: pass `sections=plan.sections` to `use_case.prepare` / `use_case.execute`.
- `_metadata`: build the dict in a variable, then before `return` add:

  ```python
  resources = _parse_resources_dir(zettel.get_data().metadata.get("resources"))
  if resources is not None:
      metadata["resources"] = str(resources)
  ```

  and add the module function (import `unquote` and `urlparse` beside `quote` from `urllib.parse`):

  ```python
  def _parse_resources_dir(link: Any) -> Path | None:
      """Return the folder that a ``[label](file://...)`` resources link points to."""
      match = re.search(r"\]\((file://[^)\s]+)\)", str(link or ""))
      return Path(unquote(urlparse(match.group(1)).path)) if match else None
  ```

- `handle_create_note`: add `sections=args.get("sections"),` after `backmatter=args.get("backmatter"),`.

### Module: CLI
- **Location**: `src/tools/bim/note_write_cli.py`
- **Maps to capability**: Section option
- **Responsibility**: the `--section` option and its file reads.
- **Exports**: none new.
- New symbols: `_parse_create_options`

- `create_note`: add `@click.option("--section", "section", multiple=True, help="Replace a template section's text with a file, as NAME=FILE; NAME is the heading without # (repeatable)")` after `--body-file`, and the parameter `section: tuple[str, ...]`. Replace the `try` block that 00250 added and 00256 changed with the code below. Widen its `except` to `(ValueError, OSError, UnicodeError)` and keep its body. Pass `sections=sections or None` to `CreateNoteParams`. Drop the imports this orphans.

  ```python
  try:
      extra_answers, backmatter_pairs, sections = _parse_create_options(answer, backmatter, section)
  ```

- Add the module function:

  ```python
  def _parse_create_options(
      answer: tuple[str, ...], backmatter: tuple[str, ...], section: tuple[str, ...]
  ) -> tuple[dict[str, str], dict[str, str | list[str]], dict[str, str]]:
      """Parse the repeated key=value options and read each --section file."""
      from bim.shared.edit_helpers import collect_pairs, split_pairs

      sections = {
          name: Path(file).expanduser().read_text(encoding="utf-8")
          for name, file in split_pairs(section, "--section").items()
      }
      return split_pairs(answer, "--answer"), collect_pairs(backmatter, "--backmatter"), sections
  ```

- `_dispatch_create`: add `bool(params.sections)` to the scripted-path tuple.

### Module: docs
- **Location**: `src/tools/bim/SKILL.md`, `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Maps to capability**: all
- **Responsibility**: describe the option, the key and the recipe.
- **Exports**: none.

- SKILL.md "Create": after the `--body-file` bullet add:

  ```markdown
  - `--section NAME=FILE` (repeatable) replaces the template text of the section
    headed NAME (without `#`): `-t project ... --section Description=desc.md
    --section Plan=plan.md`. A NAME the template does not have fails and lists
    the sections. `--body-file` still appends to the body section.
  ```

- SKILL.md project bullet: after "the note is still written." add "The JSON reports the folder path as `resources`."
- SKILL.md, after "A YAML file in `~/.config/buvis/templates/` with the same `name` overrides a bundled template.": add "Add `extends: <name>` to keep the bundled template and add to it, for example backmatter fields under `reference:`."
- `docs/source/tools/bim.rst`: after the `--body-file PATH` option add ``- ``--section NAME=FILE`` — replace the text of the template section headed NAME (without ``#``) with the file (repeatable); an unknown NAME fails and lists the sections``. Add ``--section`` after ``--body-file`` in the "Any scripting flag (...)" sentence. In the `project` row, append "``--json`` reports its path as ``resources``." after "reported as a warning otherwise.". In the scripting contract list of extra keys, after the ``archive`` entry, add "``resources`` (the project's resources folder path, after a real create)". After the sentence that ends "may use ``{slug}`` wherever ``{title}`` works.", add:

  ```rst
  A config template with the same ``name`` and ``extends`` set to that name
  keeps the bundled template and adds to it. This
  ``~/.local/.config/buvis/templates/project.yaml`` adds two empty backmatter
  fields after ``psd``:

  .. code-block:: yaml

      name: project
      extends: project
      reference:
        review: ""
        release: ""
  ```

- `CHANGELOG.md` `[Unreleased]`, `### Added`: `- **bim**: \`bim create --section NAME=FILE\` fills a named template section, for example a project's \`## Description\` and \`## Plan\`` and `- **bim**: \`bim create --json\` reports a project's resources folder as \`resources\``.

### Module: tests
- **Location**: the five test files in the Repository Structure.
- **Maps to capability**: all
- **Responsibility**: pin each rule.
- **Exports**: none.
- New symbols: `test_create_zettel_sections.py`, `test_create_note_sections.py`, `test_section_text_replaces_template_text`, `test_body_appends_after_section_text`, `test_unknown_section_fails`, `test_same_name_config_template_extends_bundled_one`, `test_section_replaces_template_text`, `test_unknown_section_fails_and_writes_nothing`, `test_section_text_links_each_contact_once`, `test_dry_run_shows_section_text_without_resources`, `test_json_reports_resources_folder`, `test_section_option_reads_file_into_params`, `test_missing_section_file_fails_with_json_error`, `test_skill_teaches_section_option_and_resources`

- `tests/lib/zettel/application/test_create_zettel_sections.py`, on `ProjectTemplate()` through `CreateZettelUseCase(tmp_path, MagicMock()).prepare(...)` with answers `{"title": "P", "deliverable": "fix"}`: `test_section_text_replaces_template_text` (`sections={"Plan": "Step one."}`: the `## Plan` text is `"Step one."`, `## Description` keeps its placeholder); `test_body_appends_after_section_text` (`sections={"Solution": "Fixed."}`, `body="More."`: `## Solution` is `"Fixed.\n\nMore."`); `test_unknown_section_fails` (`sections={"Notes": "x"}` raises `ValueError` with the exact message `template 'project' has no section 'Notes'; choose from P, Description, Log, Plan, Solution`; match it with `re.escape`).
- `tests/lib/zettel/templates/test_discovery.py`, beside `test_extends_resolves`: `test_same_name_config_template_extends_bundled_one`. Write `templates/project.yaml` (`name: project`, `extends: project`, `reference: {review: "", release: ""}`) under `tmp_path`, set `BUVIS_CONFIG_DIR` and `HOME` as that test does, call `discover_yaml_templates({"project": ProjectTemplate()}, python_eval)`, and assert the built reference keys for `{"title": "P", "deliverable": "fix"}` are `["parent", "us", "psd", "review", "release"]` and the hook names are `["set_parent_reference", "create_project_dir"]`.
- `tests/tools/bim/test_create_note_sections.py`, with the `scratch_vault` fixture and `write_contact` from `tests/tools/bim/create_note_helpers.py`, a `CommandCreateNote` built with `templates={"project": ProjectTemplate()}`, `extra_answers={"deliverable": "fix"}`, title `Probe` and `daily_log=False`:
  - `test_section_replaces_template_text`: `sections={"Description": "\n\nWhy it exists.\n", "Plan": "- [ ] Step"}`; the file contains `"## Description\n\nWhy it exists.\n\n## Log"` and `"## Plan\n\n- [ ] Step\n\n## Solution"`, and no `One paragraph summarizing`.
  - `test_unknown_section_fails_and_writes_nothing`: `sections={"Notes": "x"}`; `success is False`, the error is `template 'project' has no section 'Notes'; choose from Probe, Description, Log, Plan, Solution`, and the vault has no `*.md` file.
  - `test_section_text_links_each_contact_once`: `write_contact(notes, "ada-lovelace", "Ada Lovelace")`, `sections={"Description": "Ask Ada Lovelace."}`, `body="Ada Lovelace agreed."`; the file contains `"Ask [[notes/contact/ada-lovelace|Ada Lovelace]]."` and `"Ada Lovelace agreed."`, and `linked_contacts == ["[[notes/contact/ada-lovelace|Ada Lovelace]]"]`.
  - `test_dry_run_shows_section_text_without_resources`: `dry_run=True`, `sections={"Plan": "Step one."}`; `content` contains `"## Plan\n\nStep one."` and the metadata has no `resources` key.
  - `test_json_reports_resources_folder`: `projects = tmp_path / "projects"` created, `hook_runner=functools.partial(run_template_hooks, path_projects=projects)`; `metadata["resources"] == str(projects.absolute() / f"{metadata['id']}-probe")` and that folder exists.
  - CLI, through `CliRunner` on `create_note` with the command patched as in `tests/tools/bim/test_create_note_cli_wiring.py:98-138`: `test_section_option_reads_file_into_params` (a file holding `Why.` passed as `--section Description=<file>` gives `params.sections == {"Description": "Why."}`); `test_missing_section_file_fails_with_json_error` (`--section Plan=<missing> --json`: exit 1, the JSON `error` contains the missing path, the command class is never called).
- `tests/tools/bim/test_serve_actions.py`: in `test_create_note_action_forwards_scripting_params_but_not_source` add `"sections": {"Plan": "p"}` to `args` and assert `params.sections == {"Plan": "p"}`. Add lines only.
- `tests/tools/bim/test_cli.py`, class `TestBimSkill`, whitespace normalised as in PRD 00249: `test_skill_teaches_section_option_and_resources` asserts `"`--section NAME=FILE` (repeatable) replaces the template text of the section" in text`, `"The JSON reports the folder path as `resources`." in text` and `"Add `extends: <name>` to keep the bundled template" in text`.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **create use case**: section placement.
- **recipe test**: pins the config-template behavior that exists today.

### Core Layer (Phase 1)
- **create command**: Depends on [create use case, PRD 00256]
- **CLI**: Depends on [create command, PRD 00256]

### Integration Layer (Phase 2)
- **docs**: Depends on [CLI]

## Implementation Phases

### Phase 0: Foundation
**Goal**: the lib places section texts, and the config recipe is pinned.

**Tasks**:
- [ ] Add `_fill_sections` and the `sections` keyword with `tests/lib/zettel/application/test_create_zettel_sections.py` (no deps) - Acceptance: `uv run pytest tests/lib/zettel/application/test_create_zettel_sections.py` passes.
- [ ] Add `test_same_name_config_template_extends_bundled_one` (no deps; it passes on today's code) - Acceptance: `uv run pytest tests/lib/zettel/templates/test_discovery.py` passes.

**Exit Criteria**: both lib test files pass.

### Phase 1: Core
**Goal**: `bim create` takes `--section` and reports `resources`.

**Tasks**:
- [ ] Premise: PRD 00256 is in `docs/dev/project-management/prds/done/` and `rg -n "collect_pairs" src/tools/bim/note_write_cli.py` finds the create option parsing. If not, stop and report. Apply the create-command, serve and CLI changes with `tests/tools/bim/test_create_note_sections.py` and the `tests/tools/bim/test_serve_actions.py` lines (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/bim/test_create_note_sections.py tests/tools/bim/test_serve_actions.py tests/tools/bim/test_create_note.py tests/tools/bim/test_create_note_vault.py tests/tools/bim/test_create_note_cli_wiring.py` passes.

**Exit Criteria**: the existing create and contact-link tests pass unchanged beside the new ones.

### Phase 2: Integration
**Goal**: the docs teach the option, the key and the recipe.

**Tasks**:
- [ ] Apply the SKILL.md, `docs/source/tools/bim.rst` and `CHANGELOG.md` edits with `test_skill_teaches_section_option_and_resources` (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/bim/test_cli.py -k TestBimSkill` passes, and `rg -c "section NAME=FILE" docs/source/tools/bim.rst` prints 1.

**Exit Criteria**: full gate, once: `uv run pytest -m "bim or lib"`, `uv run ruff check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: a project with `--section Description=d.md --section Plan=p.md --json` → Expected: both texts in place, placeholders gone, `resources` in the JSON.
- **Edge case**: `--section Solution=a.md --body-file b.md` → Expected: `## Solution` holds a, a blank line, then b.
- **Edge case**: a contact named in Description and in the body → Expected: linked once, in Description.
- **Error case**: `--section Notes=x.md` on a project → Expected: exit 1 with the list of sections, no file written.
- **Error case**: `--section Plan=missing.md --json` → Expected: exit 1, `{"error": ...}` naming the file, no file written.

## Risks

- **00256 or 00250 ship a different create parse block**: the Phase 1 premise stops the build. A resumed build keeps this PRD's option, messages and helper and fits them to the shipped block.
- **A section heading that repeats in one template** (two `## Notes`): `_fill_sections` fills the first. No bundled template repeats a heading; record a user report as a new PRD.
