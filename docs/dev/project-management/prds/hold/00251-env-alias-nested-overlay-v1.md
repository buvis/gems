---
design: skip
default_model: opus
model_tier_rationale: Env naming for aliased fields spans the shared resolver's env scan and pydantic-settings' own lookup; a wrong key spelling silently drops YAML or env values for every tool.
---
# An aliased settings field ignores nested environment variables

Source: review of master commit `7b4949f0` (fix(config): build merged settings by alias), follow-up 2 of the 2026-12-08 review. Reproduced on Python 3.11 in this session with a settings class whose field `adapters` has `alias="conns"`.

## Problem

pydantic-settings names the environment variable for an aliased field after the alias. `_env_set_fields` and `_env_nested_paths` in `src/lib/buvis/pybase/configuration/resolver.py` use the field name. The two disagree, so nested environment variables for an aliased field go wrong in both directions:

- `BUVIS_FOO_CONNS__JIRA__SERVER=http://127.0.0.1:2` (alias name): pydantic-settings reads the value. The resolver does not see the field as env-set, so the YAML value wins. The environment value is lost with no warning.
- `BUVIS_FOO_ADAPTERS__JIRA__SERVER=http://127.0.0.1:2` (field name): pydantic-settings ignores it. The resolver sees the field as env-set, cannot overlay, and drops the YAML value. The result is `{}`. The only signal is the log line "environment sets keys of 'adapters' that the settings model lacks", which names the wrong cause.

YAML keys already use the field name. An alias key in YAML is rejected as an unknown key, so the environment is the only place the alias name matters.

## Solution

Make the resolver read environment names the way pydantic-settings does: the field's alias when it has one, otherwise the field name.

Exact rules, all in `src/lib/buvis/pybase/configuration/resolver.py`:

1. Add a helper that maps each settings field to its environment name: `field.alias or name`, compared case-insensitively.
2. `_env_set_fields` and `_env_nested_paths` take that name, not the field name. `_merge_overrides` and `_track_sources` look up fields by the same name.
3. Keep the YAML key rule: YAML uses the field name. Do not accept alias keys in YAML.
4. Fix the warning in the overlay's `else` branch. Name the environment variable's field in the message. Say that the variable does not match the field's environment name, when that is the cause. Log names only, never values.
5. Nothing else changes. Whole-field and nested precedence rules from PRD 00157 stay as they are.

## Requirements

### Must have
- `BUVIS_FOO_CONNS__JIRA__SERVER` overrides only `jira.server` for an aliased field `adapters` (alias `conns`). YAML `jira.token` and `other` are kept.
- `BUVIS_FOO_ADAPTERS__JIRA__SERVER` for the same field no longer drops YAML values silently. It logs a warning that names the expected variable (`BUVIS_FOO_CONNS`).
- A whole-field variable for the alias (`BUVIS_FOO_CONNS` as JSON) replaces the YAML value of that field.
- Existing tests in `tests/lib/pybase/configuration/test_resolver.py` pass without edits, except new tests added here.
- `docs/source/configuration.rst` states that an aliased field uses its alias in environment variable names.
- `CHANGELOG.md` `[Unreleased]` `### Fixed`: `- **config**: an environment variable for a settings field with an alias now uses the alias name, as pydantic-settings does. Nested variables for that field no longer lose their value or drop YAML values.`

### Nice to have
- None.

## Implementation

### Module: resolver env naming
- **Location**: `src/lib/buvis/pybase/configuration/resolver.py`, `tests/lib/pybase/configuration/test_resolver.py`, `docs/source/configuration.rst`, `CHANGELOG.md`
- **Responsibility**: match env names to pydantic-settings for aliased fields.
- **Exports**: none (module-private helpers)
- New symbols: `_env_name`, `test_alias_nested_env_overrides_only_its_key`, `test_field_name_env_for_aliased_field_warns_with_alias_name`, `test_whole_alias_env_replaces_yaml_value`

- **Risk**: A field with an alias that also has a field-name variable set by a user now gets the warning, not a silent drop. The change touches every tool that uses `alias=`. Check which settings classes use aliases before the change (`rg -n "alias=" src/tools src/lib`).

### Dependencies
- resolver env naming: No dependencies (foundation)

## Test Strategy

Regression checks. Each test isolates `HOME`, deletes every `BUVIS_*` variable, and passes the YAML as `config_path` to `ConfigResolver().resolve(...)`.

- `test_alias_nested_env_overrides_only_its_key`: settings class with `adapters` (alias `conns`), `env_prefix="BUVIS_FOO_"`, `env_nested_delimiter="__"`. YAML `adapters: {jira: {server: https://yaml.example, token: T}, other: {k: v}}`. Env `BUVIS_FOO_CONNS__JIRA__SERVER=http://127.0.0.1:2`. Expect `jira.server` overridden, `jira.token` and `other` kept. Fails before the change.
- `test_field_name_env_for_aliased_field_warns_with_alias_name`: same settings, env `BUVIS_FOO_ADAPTERS__JIRA__SERVER`. Expect a warning that names `BUVIS_FOO_CONNS`, and no value in the log.
- `test_whole_alias_env_replaces_yaml_value`: env `BUVIS_FOO_CONNS={"jira": {"server": "x"}}`. Expect `adapters == {"jira": {"server": "x"}}`. Passes before and after; guards the kept rule.

Fail-first: run the first test against the current code and paste the failing output before the fix.

## Tasks

### Phase 0: Fix
- [ ] Add the three tests above; watch the first one fail on the current code - Acceptance: `uv run pytest tests/lib/pybase/configuration/test_resolver.py -k "alias"` fails on the unmodified code for the first test.
- [ ] Add `_env_name` and use it in `_env_set_fields`, `_env_nested_paths`, `_merge_overrides` and `_track_sources` (depends on: previous task) - Acceptance: `uv run pytest tests/lib/pybase/configuration/` passes.
- [ ] Fix the warning text in the `else` branch of `_merge_overrides` (depends on: previous task) - Acceptance: the second test passes.
- [ ] Add the docs paragraph and the CHANGELOG line - Acceptance: `rg -n "alias" docs/source/configuration.rst` prints a match and `rg -n "settings field with an alias" CHANGELOG.md` prints a match.
- [ ] Run the lib and tool suites that load configuration (`uv run pytest -m lib`, `uv run pytest -m "not bim"`) and `uv run mypy src/lib/ src/tools/` - Acceptance: both pass; report the counts.

## Success Criteria

- The three resolver tests pass.
- `uv run pytest -m lib` and `uv run mypy src/lib/ src/tools/` pass.
- No settings class loses a YAML value without a warning that names the correct variable.

## Open questions

- None. YAML keeps field names (decided in this PRD). Accepting alias keys in YAML is a separate change and is out of scope.

## Blocked 2026-12-27: the premise is false

Probed with pydantic-settings 2.16.4. `env_prefix` does not apply to an alias (default `env_prefix_target="variable"`). For field `adapters` with alias `conns`, it reads `CONNS__JIRA__SERVER`. It does not read `BUVIS_FOO_CONNS__JIRA__SERVER`. The Problem section and the tests above are wrong for such a class. Implementing rules 1-2 as written would drop YAML values when `BUVIS_FOO_CONNS...` is set.

No shipped settings class declares an alias (every aliased field is on a plain `BaseModel`), so no user is affected today.

To rescope, pick one: (a) `_env_name` returns the full variable name pydantic-settings reads, honouring `env_prefix_target`; (b) drop this PRD.
