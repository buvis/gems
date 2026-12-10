---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: transcription only - exact replacement lines and test text given; edits to existing tests pinned by an rg -c premise
---
# bim create: daily log and article archive in the configured zone

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (draft `00231-bim-save-dates-in-configured-zone-v1.md`, "Risks", item "Daily log still uses the host zone"). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

PRD 00165 makes `id_naive_timezone` (default `Europe/Prague`) the zone in which bim reads and shows dates. `bim create` (CLI, TUI and serve all run `CommandCreateNote`) still uses the host zone for three values. All three are in one file:

src/tools/bim/commands/create_note/create_note.py:86

`now = datetime.now().astimezone().replace(microsecond=0)` - the article archive folder (`<YYYY>/<YYYYMM>00`) and the fallback log date.

src/tools/bim/commands/create_note/create_note.py:110

`entry = daily_log_entry((zettel.date or plan.now).astimezone(), metadata["wikilink"])` - the dry-run log line.

src/tools/bim/commands/create_note/create_note.py:133

`self._after_save(metadata, (saved.date or plan.now).astimezone(), plan.source)` - the daily-note file name `<YYYY-MM-DD>.md` and the `_DD.MM.YYYY HH:MM:SS_` stamp of the log line.

Example, measured on this branch on 2026-11-29 with host `TZ=UTC` and the configured zone Prague: a note dated 2026-12-01 23:30 UTC is 2026-12-02 00:30 in Prague, and `bim query` and `bim serve` show 2026-12-02. `bim create` looks for `2026-12-01.md`, so the entry goes to the previous day's note (or is skipped), stamped `_01.12.2026 23:30:00_`. Every log line made on such a host is off by the zone difference. The main case is `bim serve` on a UTC server or container for a vault whose user lives in Prague.

## Solution

Decision: the configured zone is canonical for the daily log and the archive folder, the same as for read, display and (per the sibling draft `00231-bim-save-dates-in-configured-zone-v1.md`) save. Why: Obsidian creates the daily notes on the user's device, which runs in the vault's home zone. QuickAdd stamps its captures in that zone too. A log line from `bim serve` on a UTC host must match them. Replace the three host-zone conversions with `to_naive_timezone` from `buvis.pybase.zettel.naive_timezone`. It already converts any instant to the configured zone and localizes a naive value first. The note `id` and the saved instant do not change. `vault_links.py` stays as it is; it formats the datetime that it gets.

## Requirements

### Must have
- The daily-note file name, the log-line stamp (dry run and real run) and the article archive folder use the configured zone. The host `TZ` has no effect.
- Tests fail on the current code under a UTC host and pass after the fix, for Prague and for a zone west of UTC (Chicago).
- The four host-zone expectations in `tests/tools/bim/test_create_note_vault.py` follow the configured zone, so the suite stays green on a UTC CI runner.
- `CHANGELOG.md` `[Unreleased]` `### Fixed` gains exactly: `- **bim**: pick the daily note and stamp the create log line in the configured zone (id_naive_timezone) instead of the host zone, so bim serve on a UTC host logs to the right day`.
- `docs/source/tools/bim.rst` states the rule.

### Nice to have
- None.

## Implementation

### Module: create-note-command
- **Location**: `src/tools/bim/commands/create_note/create_note.py`
- **Responsibility**: Convert the note date and the clock time to the configured zone before the daily log and the archive path use them.
- **Exports**: `CommandCreateNote` (unchanged signature)

### Module: create-note-vault-tests
- **Location**: `tests/tools/bim/test_create_note_vault.py`
- **Responsibility**: Pin the zone of the daily log and the archive folder under a UTC host.
- **Exports**: `TestDailyLogZone`
New symbols: `TestDailyLogZone`, `LateNightTemplate`, `_FrozenClock`, `test_daily_log_uses_configured_zone_not_host_zone`, `test_dry_run_entry_uses_configured_zone`, `test_article_archive_month_uses_configured_zone`

### Module: docs
- **Location**: `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: State the rule for users.
- **Exports**: none

### Dependencies
- create-note-vault-tests: No dependencies (foundation)
- create-note-command: Depends on [create-note-vault-tests]
- docs: Depends on [create-note-command]

## Tasks

### Phase 0: Foundation
- [ ] Append the code block below to the end of `tests/tools/bim/test_create_note_vault.py`. Add the imports it needs to the file's import block: `import os`, `import time`, `from collections.abc import Iterator`, `from typing import Any`, `from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData`, `from buvis.pybase.zettel.naive_timezone import set_naive_timezone, to_naive_timezone`. Then run `uv run ruff check --fix tests/tools/bim/test_create_note_vault.py` and `uv run ruff format tests/tools/bim/test_create_note_vault.py`. - Acceptance: `uv run pytest tests/tools/bim/test_create_note_vault.py -k TestDailyLogZone` reports 4 failed on the current code (verified with this exact text on 2026-11-29: the entries show `_01.12.2026 23:30:00_` and the archive folder is `20261100`).

```python
class LateNightTemplate(NoteTemplate):
    """A note dated 2026-12-01 23:30 UTC: 2026-12-02 00:30 in Prague, 2026-12-01 17:30 in Chicago."""

    def build_data(self, answers: dict[str, Any]) -> ZettelData:
        data = super().build_data(answers)
        data.metadata["date"] = datetime(2026, 12, 1, 23, 30, tzinfo=timezone.utc)
        return data


class _FrozenClock(datetime):
    """``datetime`` whose ``now`` is 2026-11-30 23:30 UTC (2026-12-01 00:30 in Prague)."""

    @classmethod
    def now(cls, tz: Any = None) -> datetime:
        instant = datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc)
        return instant.astimezone().replace(tzinfo=None) if tz is None else instant.astimezone(tz)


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


@pytest.mark.usefixtures("utc_host")
class TestDailyLogZone:
    @pytest.mark.parametrize(
        ("zone", "day", "stamp"),
        [
            ("Europe/Prague", "2026-12-02", "02.12.2026 00:30:00"),
            ("America/Chicago", "2026-12-01", "01.12.2026 17:30:00"),
        ],
    )
    def test_daily_log_uses_configured_zone_not_host_zone(
        self, scratch_vault: ScratchVault, zone: str, day: str, stamp: str
    ) -> None:
        set_naive_timezone(zone)
        notes, _, _ = scratch_vault
        daily_dir = notes / "calendar" / "daily"
        daily_dir.mkdir(parents=True)
        daily = daily_dir / f"{day}.md"
        daily.write_text("# Today\n\n## Log\n\n## Notes\n")

        result = create_command(
            scratch_vault, CreateNoteParams(zettel_type="note", title="Late"), LateNightTemplate(), path_daily=daily_dir
        ).execute()

        assert result.success is True
        entry = f"- [ ] _{stamp}_ - {result.metadata['wikilink']}"
        assert result.metadata["daily_log"] == {"status": "added", "path": str(daily), "entry": entry}

    def test_dry_run_entry_uses_configured_zone(self, scratch_vault: ScratchVault) -> None:
        notes, _, _ = scratch_vault

        result = create_command(
            scratch_vault,
            CreateNoteParams(zettel_type="note", title="Late", dry_run=True),
            LateNightTemplate(),
            path_daily=notes / "d",
        ).execute()

        assert result.metadata["daily_log"]["entry"] == f"- [ ] _02.12.2026 00:30:00_ - {result.metadata['wikilink']}"

    def test_article_archive_month_uses_configured_zone(self, scratch_vault: ScratchVault, tmp_path: Path) -> None:
        params = CreateNoteParams(zettel_type="article", title="T", body="Original", summary="Facts", dry_run=True)

        with patch("bim.commands.create_note.create_note.datetime", _FrozenClock):
            result = article_command(scratch_vault, tmp_path, params).execute()

        assert result.success is True, result.error
        archive = Path(result.metadata["archive"]["path"])
        assert archive.parent == tmp_path / "archives" / "articles" / "2026" / "20261200"
```

- [ ] Rewrite the host-zone expectations in `tests/tools/bim/test_create_note_vault.py`. Premise: before the Phase 0 task 1 code is appended, `rg -c "astimezone\(\)" tests/tools/bim/test_create_note_vault.py` printed 4; after it, the count is 5 (the `_FrozenClock` line). If the count before this task is not 5, stop and report; do not force. Replace exactly these lines and keep every other line: `daily = daily_dir / f"{datetime.now().astimezone():%Y-%m-%d}.md"` becomes `daily = daily_dir / f"{to_naive_timezone(datetime.now(timezone.utc)):%Y-%m-%d}.md"`; `local = saved.date.astimezone()` becomes `local = to_naive_timezone(saved.date)`; `(daily_dir / f"{datetime.now().astimezone():%Y-%m-%d}.md").write_bytes(b"\xff")` becomes `(daily_dir / f"{to_naive_timezone(datetime.now(timezone.utc)):%Y-%m-%d}.md").write_bytes(b"\xff")`; `target = archive_path(cmd.path_articles, "T", datetime.now().astimezone())` becomes `target = archive_path(cmd.path_articles, "T", to_naive_timezone(datetime.now(timezone.utc)))`. (depends on: Phase 0 task 1) - Acceptance: `rg -c "astimezone\(\)" tests/tools/bim/test_create_note_vault.py` prints 1.

### Phase 1: Core
- [ ] In `src/tools/bim/commands/create_note/create_note.py`: change `from datetime import datetime` to `from datetime import datetime, timezone`; add `from buvis.pybase.zettel.naive_timezone import to_naive_timezone` after the `print_zettel_use_case` import; replace `now = datetime.now().astimezone().replace(microsecond=0)` with `now = to_naive_timezone(datetime.now(timezone.utc)).replace(microsecond=0)`; replace `entry = daily_log_entry((zettel.date or plan.now).astimezone(), metadata["wikilink"])` with `entry = daily_log_entry(to_naive_timezone(zettel.date or plan.now), metadata["wikilink"])`; replace the comment `# The parsed date comes back in UTC; the daily note and its log line live in local time.` with `# The parsed date comes back in UTC; the daily note and its log line use the configured zone.`; replace `self._after_save(metadata, (saved.date or plan.now).astimezone(), plan.source)` with `self._after_save(metadata, to_naive_timezone(saved.date or plan.now), plan.source)`. (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/bim/test_create_note_vault.py tests/tools/bim/test_create_note.py` passes (verified on 2026-11-29: these exact replacements make the 4 new tests pass), and `rg -n "astimezone\(\)" src/tools/bim/commands/create_note/create_note.py` prints nothing.

### Phase 2: Integration
- [ ] In `docs/source/tools/bim.rst`, section "Daily log, contact links and articles", after the line that ends with `turns it off.` (the first paragraph, which starts with `Every created note is logged`), add this line to the same paragraph, written as RST with double backticks around date and id_naive_timezone: `The daily-note date and the log time are the note's date in id_naive_timezone, on any machine.` Add the CHANGELOG line from Requirements under `[Unreleased]` `### Fixed`. (depends on: Phase 1) - Acceptance: `rg -n "log time are the note's" docs/source/tools/bim.rst` and `rg -n "stamp the create log line in the configured zone" CHANGELOG.md` each print one line.

## Success Criteria

- `uv run pytest tests/tools/bim/test_create_note_vault.py -k TestDailyLogZone` passes (4 tests), and the same 4 failed before Phase 1.
- `rg -n "astimezone\(\)" src/tools/bim/commands/create_note/create_note.py` prints nothing.
- Full gate at the end: `uv run pytest tests/tools/bim tests/lib/zettel`, `uv run mypy src/lib/ src/tools/` and `uv run ruff check src tests` pass.

## Risks

- **A user who travels**: on a laptop in another zone, Obsidian names the daily note by the laptop's date, but bim uses the configured zone. For up to a few hours a day the entry goes to the configured zone's day or is skipped (bim never creates a daily note). Accepted: the configured zone is the vault's zone, and query, serve and save use it too. A user who moves sets `id_naive_timezone`.
- **Sibling draft `00231-bim-save-dates-in-configured-zone-v1.md`**: it lists this item as out of scope in its Risks. The two PRDs touch different files, except both add one `CHANGELOG.md` line under `### Fixed`. Either order works; the second one rebases a one-line conflict at most.
- **The note `id` stays the UTC digits** (`20261201233000` in the test), per PRD 00165. This PRD does not change ids.
