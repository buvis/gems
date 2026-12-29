---
design: skip
default_model: opus
model_tier_rationale: order of external writes decides whether a second run creates a duplicate issue
---

# bim sync writes the Jira link as soon as the issue exists

Source: QA run agoge 2026-12-27, findings 11, 27, 28 and 42.

## Problem

`bim sync` creates a Jira issue, reads it back, updates two fields, and only then writes the link into the note. When a step after the creation fails, the note has no link, and the next run creates a second issue. In a batch, the error also hides the issues that were already created. The Jira client has no time limit, so a server that does not answer blocks bim, and its default of three retries repeats each request. The log line in the note uses the zone of the computer and not the zone that bim is configured for.

## Solution

Split the creation in two: create the issue, write its link into the note, then set the fields that Jira does not accept on creation. Report each created issue also when a later step fails. Give the client a time limit and no automatic retry.

## Requirements

### Must have
- The note has the link and the log line directly after Jira returned the key, before any other request.
- When a later request for this issue fails, the note keeps the link, and the result fails and names the issue key and the fields that are not set.
- A second run on that note creates no issue.
- When one note of a batch fails, the output still lists each issue that the run created or updated.
- When the note cannot be written after the creation, the error names the new issue and its link, so that the user can add it by hand.
- Each request ends after 30 seconds. The client does not repeat a request by itself.
- The log line uses the configured zone.
- No message contains the Jira token, as today.

### Nice to have
- None.

## Implementation

### Module: Jira adapter
- **Location**: `src/lib/buvis/pybase/adapters/jira/jira.py`
- **Responsibility**: `create` returns the issue directly after `create_issue`. `set_post_creation_fields` sets the feature and the region. The client gets `timeout=30` and `max_retries=0`.
- **Exports**: `JiraAdapter`
- New symbols: `set_post_creation_fields`

### Module: Project adapter
- **Location**: `src/tools/bim/integrations/jira_adapter.py`
- **Responsibility**: `create_from_project` creates the issue, and a second call sets the remaining fields.
- **Exports**: `ZettelJiraAdapter`

### Module: Sync command
- **Location**: `src/tools/bim/commands/sync_note/sync_note.py`
- **Responsibility**: `_create_issue` writes the note between the two calls. The error results keep the messages of the notes before. The time comes from `to_naive_timezone`.
- **Exports**: `CommandSyncNote`

### Module: Tests and changelog
- **Location**: `tests/lib/pybase/adapters/test_jira_adapter.py`, `tests/tools/bim/test_sync_note.py`, `CHANGELOG.md`
- **Responsibility**: Prove the order of the requests and of the write.
- **Exports**: none
- New symbols: `test_create_returns_before_the_field_updates`, `test_client_has_a_time_limit_and_no_retry`, `test_note_has_the_link_when_a_field_update_fails`, `test_second_run_creates_no_issue`, `test_failed_batch_lists_the_created_issues`, `test_failed_note_write_names_the_issue`, `test_log_line_uses_the_configured_zone`

### Dependencies
- Jira adapter: no dependencies (foundation)
- Project adapter: depends on [Jira adapter]
- Sync command: depends on [Project adapter]
- Tests and changelog: depends on [Sync command]

## Tasks

### Phase 0: Foundation
- [ ] Split `JiraAdapter.create`, and set the time limit and the retries - `test_create_returns_before_the_field_updates` and `test_client_has_a_time_limit_and_no_retry` pass in `tests/lib/pybase/adapters/test_jira_adapter.py`. Other callers of `create` in `src/` set the fields too; list them with `rg -n '\.create\(' src/lib/buvis/pybase/adapters/jira src/tools/bim/integrations`

### Phase 1: Core
- [ ] Write the link between the two calls (depends on: Phase 0) - `test_note_has_the_link_when_a_field_update_fails` passes, `test_second_run_creates_no_issue` passes, and both fail on the code before this PRD
- [ ] Keep the messages of a batch (depends on: Phase 0) - `test_failed_batch_lists_the_created_issues` passes
- [ ] Name the issue when the note write fails (depends on: Phase 0) - `test_failed_note_write_names_the_issue` passes
- [ ] Use the configured zone, and add the Fixed lines to `CHANGELOG.md` (depends on: Phase 0) - `test_log_line_uses_the_configured_zone` passes with a zone that differs from the zone of the computer

## Success Criteria

- Each named test passes.
- The full test suite, ruff and mypy pass once at the end.
