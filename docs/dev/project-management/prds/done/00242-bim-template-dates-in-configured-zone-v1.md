---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: transcription only - one replaced line and two import edits per template, exact test text given and checked fail-first
---
# bim create: date the meeting-minutes title and the project log line in the configured zone

Source: follow-up of PRD 00231-bim-save-dates-in-configured-zone-v1, review docs/dev/project-management/reviews/00231-bim-save-dates-in-configured-zone-v1-review-1.md (Bob's R3 row, verified 2026-11-30). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

PRD 00231 saves note dates in `id_naive_timezone` (default `Europe/Prague`), on any host. Two note templates still take today's date in the host zone and write it as text into the note:

src/lib/buvis/pybase/zettel/domain/templates/meeting_minutes.py:35

`now = datetime.now().astimezone().replace(microsecond=0)` - the title `YYYY-MM-DD | <Subject> meeting minutes` and the `# <title>` heading.

src/lib/buvis/pybase/zettel/domain/templates/project.py:28

`now = datetime.now().astimezone().replace(microsecond=0)` - the `## Log` line `- [ ] YYYY-MM-DD HH:MM - plan the next action ... 📅 YYYY-MM-DD`.

Both templates also store `now` as the note `date`. On a host in another zone, the saved `date` now shows the configured zone's day, but the title or log line shows the host's day. Measured 2026-11-30 on HEAD 735cf0b4 with host `TZ=UTC`, a clock frozen at 2026-11-30 23:30 UTC and the configured zone Prague: the meeting-minutes title starts `2026-11-30`, but the note date is 2026-12-01 00:30 in Prague, and `bim query` and `bim serve` show 2026-12-01. The main case is `bim serve` on a UTC server or container.

## Solution

Decision: the configured zone is canonical for template dates, the same as for read, display, save (00231) and the daily log (00234). In both templates, replace the host-zone clock with `to_naive_timezone(datetime.now(timezone.utc))`, the same call 00234 uses in `create_note.py`. The instant does not change, so the note `id` does not change.

Measured 2026-11-30 with patched copies of both templates under host `TZ=UTC`: the four new test cases below pass, and the same cases fail on the current templates (`2026-11-30T23:30:00+00:00` in the diff). The 15 existing tests in the two template test files derive their expectations from the template's own `date`, so they stay green.

CHANGELOG, under `### Fixed` in `[Unreleased]`: `- **bim**: date the meeting-minutes title and the project log line in the configured zone (id_naive_timezone) instead of the host zone, so they match the saved note date`

## Requirements

### Must have
- On a UTC host, the meeting-minutes title and the project `## Log` line use today's date in the configured zone, for Prague and for Chicago.
- The note `date` the two templates build is the same instant, shown in the configured zone.
- The new tests fail on the current code and pass after the fix.
- `docs/source/tools/bim.rst` states that the meeting-minutes title date is in `id_naive_timezone`.

### Nice to have
- None.

## Implementation

### Module: template-test-fixtures
- **Location**: `tests/lib/zettel/templates/conftest.py` (new file)
- **Responsibility**: A UTC host and a frozen clock for the template tests.
- **Exports**: fixtures `utc_host`, `frozen_clock`

### Module: template-tests
- **Location**: `tests/lib/zettel/templates/test_meeting_minutes_template.py`, `tests/lib/zettel/templates/test_project_template.py`
- **Responsibility**: Pin the zone of the title and log-line dates.
- **Exports**: one new method on `TestMeetingMinutesTemplate`, one on `TestProjectTemplate`

### Module: templates
- **Location**: `src/lib/buvis/pybase/zettel/domain/templates/meeting_minutes.py`, `src/lib/buvis/pybase/zettel/domain/templates/project.py`
- **Responsibility**: Take today's date in the configured zone.
- **Exports**: `MeetingMinutesTemplate`, `ProjectTemplate` (unchanged signatures)

### Module: docs
- **Location**: `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: State the rule for users.
- **Exports**: none

New symbols: `utc_host`, `frozen_clock`, `_FrozenClock`, `test_title_date_follows_the_configured_zone`, `test_log_line_dates_follow_the_configured_zone`

### Dependencies
- template-test-fixtures: No dependencies (foundation)
- template-tests: Depends on [template-test-fixtures]
- templates: Depends on [template-tests]
- docs: Depends on [templates]

## Tasks

### Phase 0: Foundation
- [ ] Create `tests/lib/zettel/templates/conftest.py` with this exact text. (no deps) - Acceptance: `uv run pytest tests/lib/zettel/templates` passes (the fixtures are not used yet). Exact text:

```python
from __future__ import annotations

import os
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

import pytest


class _FrozenClock(datetime):
    """``datetime`` whose ``now`` is 2026-11-30 23:30 UTC (2026-12-01 00:30 in Prague, 17:30 in Chicago)."""

    @classmethod
    def now(cls, tz: Any = None) -> datetime:
        instant = datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc)
        return instant.astimezone().replace(tzinfo=None) if tz is None else instant.astimezone(tz)


@pytest.fixture
def frozen_clock() -> type[datetime]:
    """The ``datetime`` class to patch into a template module."""
    return _FrozenClock


@pytest.fixture
def utc_host() -> Iterator[None]:
    """Run with the host zone set to UTC, so the host date differs from the configured zone's date."""
    if not hasattr(time, "tzset"):
        pytest.skip("Controlled system timezone requires time.tzset")
    original = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"
    time.tzset()
    try:
        yield
    finally:
        if original is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = original
        time.tzset()
```

- [ ] Append the method below to `TestMeetingMinutesTemplate` in `tests/lib/zettel/templates/test_meeting_minutes_template.py`, after `test_empty_subject_is_rejected`. Add to the import block: `from datetime import datetime`, `from unittest.mock import patch`, `from buvis.pybase.zettel.naive_timezone import set_naive_timezone`. Do not edit any existing test. (depends on: Phase 0 task 1) - Acceptance: `uv run pytest tests/lib/zettel/templates/test_meeting_minutes_template.py -k configured_zone` reports 2 failed on the current template, with `2026-11-30T23:30:00+00:00` in the diff. Exact text:

```python
    @pytest.mark.usefixtures("utc_host")
    @pytest.mark.parametrize(
        ("zone", "stamp"),
        [("Europe/Prague", "2026-12-01T00:30:00+01:00"), ("America/Chicago", "2026-11-30T17:30:00-06:00")],
    )
    def test_title_date_follows_the_configured_zone(self, frozen_clock: type[datetime], zone: str, stamp: str) -> None:
        set_naive_timezone(zone)
        with patch("buvis.pybase.zettel.domain.templates.meeting_minutes.datetime", frozen_clock):
            data = MeetingMinutesTemplate().build_data({"title": "Retro", "location": "teams"})

        assert data.metadata["date"].isoformat() == stamp
        assert data.metadata["title"] == f"{stamp[:10]} | Retro meeting minutes"
```

- [ ] Append the method below to `TestProjectTemplate` in `tests/lib/zettel/templates/test_project_template.py`, after `test_hooks_set_parent_then_create_resources_folder`. Add to the import block: `import pytest`, `from unittest.mock import patch`, `from buvis.pybase.zettel.naive_timezone import set_naive_timezone`. Do not edit any existing test. (depends on: Phase 0 task 1) - Acceptance: `uv run pytest tests/lib/zettel/templates/test_project_template.py -k configured_zone` reports 2 failed on the current template, with `2026-11-30T23:30:00+00:00` in the diff. Exact text:

```python
    @pytest.mark.usefixtures("utc_host")
    @pytest.mark.parametrize(
        ("zone", "stamp"),
        [("Europe/Prague", "2026-12-01T00:30:00+01:00"), ("America/Chicago", "2026-11-30T17:30:00-06:00")],
    )
    def test_log_line_dates_follow_the_configured_zone(
        self, frozen_clock: type[datetime], zone: str, stamp: str
    ) -> None:
        set_naive_timezone(zone)
        with patch("buvis.pybase.zettel.domain.templates.project.datetime", frozen_clock):
            data = ProjectTemplate().build_data({"title": "Probe", "deliverable": "fix"})

        assert data.metadata["date"].isoformat() == stamp
        assert data.sections[2][1] == (
            f"- [ ] {stamp[:10]} {stamp[11:16]} - plan the next action to move this project forward"
            f" | #gtd/act/now 📅 {stamp[:10]}"
        )
```

Then run `uv run ruff check --fix tests/lib/zettel/templates` and `uv run ruff format tests/lib/zettel/templates`.

### Phase 1: Core
- [ ] In both `src/lib/buvis/pybase/zettel/domain/templates/meeting_minutes.py` and `src/lib/buvis/pybase/zettel/domain/templates/project.py`: change `from datetime import datetime` to `from datetime import datetime, timezone`; add `from buvis.pybase.zettel.naive_timezone import to_naive_timezone` after the `zettel_data` import; replace `now = datetime.now().astimezone().replace(microsecond=0)` with `now = to_naive_timezone(datetime.now(timezone.utc)).replace(microsecond=0)`. Premise: `rg -c "now = datetime.now\(\).astimezone\(\).replace\(microsecond=0\)"` prints 1 for each file; if not, stop and report. (depends on: Phase 0) - Acceptance: `uv run pytest tests/lib/zettel/templates` passes, and `rg -n "astimezone\(\)" src/lib/buvis/pybase/zettel/domain/templates` prints nothing.

### Phase 2: Integration
- [ ] In `docs/source/tools/bim.rst`, row `meeting-minutes` of the templates table, replace the first text below with the second, and keep the line wrapping of the row readable. Add the CHANGELOG line from the Solution section under `[Unreleased]` `### Fixed`. (depends on: Phase 1) - Acceptance: `rg -n "today's date in" docs/source/tools/bim.rst` and `rg -n "date the meeting-minutes title and the project log line" CHANGELOG.md` each print one line.

```rst
title ``YYYY-MM-DD | <Subject> meeting minutes`` (a
```

```rst
title ``YYYY-MM-DD | <Subject> meeting minutes`` (today's date in
       ``id_naive_timezone``; a
```

## Success Criteria

- The 4 new test cases pass, and the same 4 failed before Phase 1.
- `rg -n "astimezone\(\)" src/lib/buvis/pybase/zettel/domain/templates` prints nothing.
- Full gate at the end: `uv run pytest tests/lib/zettel tests/tools/bim`, `uv run mypy src/lib/ src/tools/` and `uv run ruff check src tests` pass.

## Risks

- **Other host-zone clocks stay**: `src/tools/bim/commands/create_note/create_note.py` (owned by 00234), the `ingested_at` stamps in `src/tools/bim/commands/doc/shared/pipeline.py` and the `sync_note` timestamp (`tzlocal`). They are not template text and are out of scope here.
- **Ordering**: 00234 edits `create_note.py`, a different file; either order works. Both add one `CHANGELOG.md` line under `### Fixed`, so the second one rebases a one-line conflict at most.
