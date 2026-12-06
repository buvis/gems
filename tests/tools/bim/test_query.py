from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

import pytest
from bim.commands.query.query import CommandQuery
from bim.note_read_cli import query
from bim.params.query import QueryParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.application.use_cases.query_zettels_use_case import QueryZettelsUseCase
from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
from buvis.pybase.zettel.domain.value_objects.query_spec import (
    QueryColumn,
    QueryExpand,
    QueryFilter,
    QueryLookup,
    QuerySource,
    QuerySpec,
)
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.infrastructure.query.expression_engine import python_eval
from buvis.pybase.zettel.naive_timezone import get_naive_timezone, set_naive_timezone
from click.testing import CliRunner

from tests.tools.bim.date_range_cases import DATE_RANGE

# `date: 2026-12-01` read as Prague midnight, handed over by the Rust bridge in UTC.
DATE_ONLY_UTC = datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)
# 2026-12-02 00:30 in Prague, still 2026-12-01 in UTC.
LATE_EVENING_UTC = datetime(2026, 12, 1, 23, 30, tzinfo=timezone.utc)
RAW_TEXT = "2026-11-30T23:00:00+00:00"
# Summer instant: 2026-07-02 00:30 in Prague (+02:00), 2026-07-01 17:30 in Chicago (-05:00).
SUMMER_UTC = datetime(2026, 7, 1, 22, 30, tzinfo=timezone.utc)
# Late evening UTC with sub-second precision: 2026-12-02 00:30:15.123456 in Prague.
PRECISE_UTC = datetime(2026, 12, 1, 23, 30, 15, 123456, tzinfo=timezone.utc)
# A naive wall clock, read in the configured zone.
NAIVE_MIDNIGHT = datetime(2026, 12, 1, 0, 0)
# 2026-12-01 21:00 in Chicago, already 2026-12-02 in UTC.
CHICAGO_EVENING_UTC = datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc)
PRAGUE_ZONE = ("Europe/Prague", LATE_EVENING_UTC, "2026-12-02")
CHICAGO_ZONE = ("America/Chicago", CHICAGO_EVENING_UTC, "2026-12-01")
ZONES = pytest.mark.parametrize(("zone", "instant", "day"), [PRAGUE_ZONE, CHICAGO_ZONE], ids=["prague", "chicago"])


def _zettel(title: str, when: datetime) -> Zettel:
    data = ZettelData()
    data.metadata.update({"id": title, "title": title, "date": when, "raw": RAW_TEXT})
    data.file_path = f"/notes/{title}.md"
    return Zettel(data, from_rust=True)


def _run(zettels: list[Zettel], columns: list[QueryColumn]) -> list[dict]:
    repo = MagicMock()
    repo.find_all.return_value = zettels
    spec = QuerySpec(source=QuerySource(directory="/notes"), columns=columns)
    return sorted(QueryZettelsUseCase(repo, python_eval).execute(spec), key=lambda row: row["title"])


def _mixed_zettel() -> Zettel:
    data = ZettelData()
    data.metadata.update(
        {
            "id": "mixed",
            "title": "mixed",
            "date": DATE_ONLY_UTC,
            "reviewed": SUMMER_UTC,
            "stamped": PRECISE_UTC,
            "drafted": NAIVE_MIDNIGHT,
        }
    )
    data.file_path = "/notes/mixed.md"
    return Zettel(data, from_rust=True)


def _formatted_dates(zettels: list[Zettel]) -> list[str]:
    rows = _run(zettels, [QueryColumn(field="title"), QueryColumn(field="date", format="%Y-%m-%d")])
    return [row["date"] for row in rows]


def _run_with_lookup(spec: QuerySpec, primary: list[Zettel], candidates: list[Zettel]) -> list[dict]:
    repo = MagicMock()

    def find_all(directory: str, *_args: object, **_kwargs: object) -> list[Zettel]:
        return candidates if "kanban" in directory else primary

    repo.find_all.side_effect = find_all
    return sorted(QueryZettelsUseCase(repo, python_eval).execute(spec), key=lambda row: row["title"])


def _lookup(match: str | None = "True", expr: str | None = None) -> QueryLookup:
    flt = QueryFilter(expr=expr) if expr else None
    return QueryLookup(name="other", source=QuerySource(directory="/kanban"), filter=flt, match=match)


def _deadline_note(deadline: datetime, **extra: object) -> Zettel:
    data = ZettelData()
    data.metadata.update({"id": "note", "title": "note", "deadline": deadline, "raw": RAW_TEXT, **extra})
    data.file_path = "/notes/note.md"
    return Zettel(data, from_rust=True)


def _deadline_spec(*columns: QueryColumn) -> QuerySpec:
    return QuerySpec(
        source=QuerySource(directory="/notes"),
        lookups=[_lookup()],
        columns=[QueryColumn(field="title"), *columns],
    )


class TestQueryCli:
    def test_list_queries_uses_bundled_dir(self, runner: CliRunner) -> None:
        bundled_dir = Path("/tmp/bundled")
        queries = {
            "alpha": Path("/tmp/alpha.yml"),
            "beta": Path("/tmp/beta.yml"),
        }

        with (
            patch("bim.commands.query.query.BUNDLED_QUERY_DIR", bundled_dir),
            patch("bim.dependencies.list_query_files") as mock_list,
            patch("bim.note_read_cli.console") as mock_console,
        ):
            mock_list.return_value = queries
            result = runner.invoke(query, ["--list"], catch_exceptions=False)

        assert result.exit_code == 0
        mock_list.assert_called_once_with(bundled_dir=bundled_dir)
        mock_console.print.assert_any_call(f"{'alpha':30s} {queries['alpha']}", mode="raw")
        mock_console.print.assert_any_call(f"{'beta':30s} {queries['beta']}", mode="raw")

    def test_query_file_executes_command(self, runner: CliRunner) -> None:
        with (
            patch("bim.note_read_cli.get_settings") as mock_settings,
            patch("bim.dependencies.resolve_query_file") as mock_resolve,
            patch("bim.dependencies.parse_query_file") as mock_parse,
            patch("bim.dependencies.get_repo") as mock_get_repo,
            patch("bim.dependencies.get_evaluator") as mock_get_evaluator,
            patch("bim.commands.query.query.CommandQuery") as mock_cmd,
            patch("bim.shared.query_presentation.present_query_result") as mock_present,
        ):
            mock_settings.return_value = MagicMock(
                path_zettelkasten="/tmp/zk",
                path_archive="/tmp/archive",
            )
            spec = MagicMock()
            spec.source.extensions = [".md"]
            resolved = Path("/tmp/query.yml")
            mock_resolve.return_value = resolved
            mock_parse.return_value = spec
            repo = MagicMock()
            evaluator = MagicMock()
            mock_get_repo.return_value = repo
            mock_get_evaluator.return_value = evaluator
            instance = mock_cmd.return_value
            rows = [{"title": "Note"}]
            columns = ["title"]
            instance.execute.return_value = CommandResult(
                success=True,
                metadata={
                    "rows": rows,
                    "columns": columns,
                    "count": len(rows),
                    "directory": "/tmp/zk",
                    "spec": spec,
                },
            )

            result = runner.invoke(
                query,
                ["-Q", "query.yml", "--tui", "-e"],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_resolve.assert_called_once_with("query.yml", bundled_dir=ANY)
            mock_parse.assert_called_once_with(str(resolved))
            mock_get_repo.assert_called_once_with(extensions=spec.source.extensions)
            mock_get_evaluator.assert_called_once_with()
            mock_cmd.assert_called_once_with(
                params=QueryParams(
                    spec=spec,
                    default_directory=str(Path("/tmp/zk").expanduser().resolve()),
                    edit=True,
                    tui=True,
                ),
                repo=repo,
                evaluator=evaluator,
            )
            instance.execute.assert_called_once_with()
            mock_present.assert_called_once_with(
                rows,
                columns,
                spec,
                tui=True,
                edit=True,
                archive_directory=str(Path("/tmp/archive").expanduser().resolve()),
                directory="/tmp/zk",
                repo=repo,
                evaluator=evaluator,
            )

    def test_query_inline_yaml_executes_command(self, runner: CliRunner) -> None:
        with (
            patch("bim.note_read_cli.get_settings") as mock_settings,
            patch("bim.dependencies.parse_query_string") as mock_parse,
            patch("bim.dependencies.get_repo") as mock_get_repo,
            patch("bim.dependencies.get_evaluator") as mock_get_evaluator,
            patch("bim.commands.query.query.CommandQuery") as mock_cmd,
            patch("bim.shared.query_presentation.present_query_result") as mock_present,
        ):
            mock_settings.return_value = MagicMock(
                path_zettelkasten="/tmp/zk",
                path_archive="/tmp/archive",
            )
            spec = MagicMock()
            spec.source.extensions = [".md"]
            mock_parse.return_value = spec
            repo = MagicMock()
            evaluator = MagicMock()
            mock_get_repo.return_value = repo
            mock_get_evaluator.return_value = evaluator
            instance = mock_cmd.return_value
            rows = [{"title": "Note"}]
            columns = ["title"]
            instance.execute.return_value = CommandResult(
                success=True,
                metadata={
                    "rows": rows,
                    "columns": columns,
                    "count": len(rows),
                    "directory": "/tmp/zk",
                    "spec": spec,
                },
            )

            result = runner.invoke(
                query,
                ["-q", "sort: title"],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_parse.assert_called_once_with("sort: title")
            mock_get_repo.assert_called_once_with(extensions=spec.source.extensions)
            mock_get_evaluator.assert_called_once_with()
            mock_cmd.assert_called_once_with(
                params=QueryParams(
                    spec=spec,
                    default_directory=str(Path("/tmp/zk").expanduser().resolve()),
                ),
                repo=repo,
                evaluator=evaluator,
            )
            instance.execute.assert_called_once_with()
            mock_present.assert_called_once_with(
                rows,
                columns,
                spec,
                tui=False,
                edit=False,
                archive_directory=str(Path("/tmp/archive").expanduser().resolve()),
                directory="/tmp/zk",
                repo=repo,
                evaluator=evaluator,
            )

    def test_query_without_args_reports_error(self, runner: CliRunner) -> None:
        with (
            patch("bim.note_read_cli.console") as mock_console,
            patch("bim.note_read_cli.get_settings") as mock_settings,
            patch("bim.commands.query.query.CommandQuery") as mock_cmd,
        ):
            mock_settings.return_value = MagicMock()
            result = runner.invoke(query, [], catch_exceptions=False)

            assert result.exit_code == 1
            mock_console.failure.assert_called_once_with("Provide -Q/--query-file or -q/--query")
            mock_cmd.assert_not_called()


class TestQueryConfiguredZone:
    def test_query_renders_configured_calendar_date(self) -> None:
        zettels = [_zettel("a-date-only", DATE_ONLY_UTC), _zettel("b-late-evening", LATE_EVENING_UTC)]
        columns = [
            QueryColumn(field="title"),
            QueryColumn(field="date"),
            QueryColumn(field="raw"),
            QueryColumn(expr="date", label="when"),
        ]

        rows = _run(zettels, columns)

        assert [row["title"] for row in rows] == ["a-date-only", "b-late-evening"]
        for key in ("date", "when"):
            values = [row[key] for row in rows]
            assert [value.date().isoformat() for value in values] == ["2026-12-01", "2026-12-02"]
            assert [value.utcoffset() for value in values] == [timedelta(hours=1)] * 2
            assert [value.tzname() for value in values] == ["CET", "CET"]
            assert [value.hour for value in values] == [0, 0]
            # Same instant, only the zone it is shown in changed.
            assert values == [DATE_ONLY_UTC, LATE_EVENING_UTC]
        # A non-datetime value passes through untouched.
        assert [row["raw"] for row in rows] == [RAW_TEXT, RAW_TEXT]

        assert _formatted_dates(zettels) == ["2026-12-01", "2026-12-02"]
        assert _run([], columns) == []

        set_naive_timezone("America/Chicago")

        assert _formatted_dates(zettels) == ["2026-11-30", "2026-12-01"]
        chicago_rows = _run(zettels, columns)
        assert [row["when"].utcoffset() for row in chicago_rows] == [timedelta(hours=-6)] * 2
        assert [row["date"].date().isoformat() for row in chicago_rows] == ["2026-11-30", "2026-12-01"]

    def test_query_keeps_configured_zone_after_rejected_zone_name(self) -> None:
        zettels = [_zettel("a-date-only", DATE_ONLY_UTC), _zettel("b-late-evening", LATE_EVENING_UTC)]

        with pytest.raises(ValueError, match="unknown timezone: Europe/Pragu"):
            set_naive_timezone("Europe/Pragu")

        assert _formatted_dates(zettels) == ["2026-12-01", "2026-12-02"]

    def test_query_expr_sees_dates_in_configured_zone(self) -> None:
        zettels = [_zettel("a-date-only", DATE_ONLY_UTC), _zettel("b-late-evening", LATE_EVENING_UTC)]
        columns = [
            QueryColumn(field="title"),
            QueryColumn(expr="str(date)[:10]", label="day"),
            QueryColumn(expr="date.strftime('%Y-%m-%d')", label="fmt"),
        ]

        rows = _run(zettels, columns)

        assert [row["day"] for row in rows] == ["2026-12-01", "2026-12-02"]
        assert [row["fmt"] for row in rows] == ["2026-12-01", "2026-12-02"]

        set_naive_timezone("America/Chicago")

        rows = _run(zettels, columns)
        assert [row["day"] for row in rows] == ["2026-11-30", "2026-12-01"]
        assert [row["fmt"] for row in rows] == ["2026-11-30", "2026-12-01"]

    def test_query_converts_every_datetime_field_to_configured_zone(self) -> None:
        columns = [
            QueryColumn(field="title"),
            QueryColumn(field="reviewed"),
            QueryColumn(field="stamped"),
            QueryColumn(field="drafted"),
        ]

        [row] = _run([_mixed_zettel()], columns)

        assert [row[key].tzname() for key in ("reviewed", "stamped", "drafted")] == ["CEST", "CET", "CET"]
        # Summer instant uses the DST offset, not a fixed winter one.
        assert row["reviewed"] == SUMMER_UTC
        assert row["reviewed"].utcoffset() == timedelta(hours=2)
        assert row["reviewed"].replace(tzinfo=None) == datetime(2026, 7, 2, 0, 30)
        # Same instant down to the microsecond.
        assert row["stamped"] == PRECISE_UTC
        assert row["stamped"].replace(tzinfo=None) == datetime(2026, 12, 2, 0, 30, 15, 123456)
        # A naive value keeps its wall clock and gains the configured zone.
        assert row["drafted"].replace(tzinfo=None) == NAIVE_MIDNIGHT
        assert row["drafted"].utcoffset() == timedelta(hours=1)

        set_naive_timezone("America/Chicago")

        [row] = _run([_mixed_zettel()], columns)
        assert row["reviewed"] == SUMMER_UTC
        assert row["reviewed"].utcoffset() == timedelta(hours=-5)
        assert row["reviewed"].replace(tzinfo=None) == datetime(2026, 7, 1, 17, 30)
        assert row["drafted"].replace(tzinfo=None) == NAIVE_MIDNIGHT
        assert row["drafted"].utcoffset() == timedelta(hours=-6)

    def test_query_converts_expr_datetime_to_configured_zone(self) -> None:
        columns = [
            QueryColumn(field="title"),
            QueryColumn(expr="reviewed", label="reviewed_at"),
            QueryColumn(expr="stamped", label="stamped_at"),
            QueryColumn(expr="drafted", label="drafted_at"),
        ]

        [row] = _run([_mixed_zettel()], columns)

        assert row["reviewed_at"] == SUMMER_UTC
        assert row["reviewed_at"].tzname() == "CEST"
        assert row["reviewed_at"].replace(tzinfo=None) == datetime(2026, 7, 2, 0, 30)
        assert row["stamped_at"] == PRECISE_UTC
        assert row["stamped_at"].replace(tzinfo=None) == datetime(2026, 12, 2, 0, 30, 15, 123456)
        assert row["drafted_at"].tzname() == "CET"
        assert row["drafted_at"].replace(tzinfo=None) == NAIVE_MIDNIGHT
        assert row["drafted_at"].utcoffset() == timedelta(hours=1)

        set_naive_timezone("America/Chicago")

        [row] = _run([_mixed_zettel()], columns)
        assert row["reviewed_at"].replace(tzinfo=None) == datetime(2026, 7, 1, 17, 30)
        assert row["reviewed_at"].utcoffset() == timedelta(hours=-5)

    def test_query_converts_nested_datetimes_to_configured_zone(self) -> None:
        data = ZettelData()
        data.metadata.update(
            {
                "id": "nested",
                "title": "nested",
                "reviews": [LATE_EVENING_UTC, SUMMER_UTC],
                "log": {"seen": LATE_EVENING_UTC},
                "pair": (LATE_EVENING_UTC, "x"),
            }
        )
        data.file_path = "/notes/nested.md"
        columns = [
            QueryColumn(field="title"),
            QueryColumn(field="reviews"),
            QueryColumn(field="log"),
            QueryColumn(field="pair"),
            QueryColumn(expr="reviews[0].date().isoformat()", label="first_day"),
        ]

        [row] = _run([Zettel(data, from_rust=True)], columns)

        assert [v.tzname() for v in row["reviews"]] == ["CET", "CEST"]
        assert row["reviews"] == [LATE_EVENING_UTC, SUMMER_UTC]
        assert row["reviews"][0].date().isoformat() == "2026-12-02"
        assert row["log"]["seen"].tzname() == "CET"
        assert isinstance(row["pair"], tuple)
        assert row["pair"][1] == "x"
        assert row["pair"][0].tzname() == "CET"
        assert row["first_day"] == "2026-12-02"

    def test_query_applies_column_format_to_converted_datetime(self) -> None:
        fmt = "%d.%m.%Y %H:%M"
        columns = [
            QueryColumn(field="title"),
            QueryColumn(field="drafted", format=fmt),
            QueryColumn(field="reviewed", format=fmt),
            QueryColumn(field="stamped", format="%H:%M:%S.%f"),
            QueryColumn(field="date", format=fmt),
        ]

        [row] = _run([_mixed_zettel()], columns)

        assert row == {
            "title": "mixed",
            "drafted": "01.12.2026 00:00",
            "reviewed": "02.07.2026 00:30",
            "stamped": "00:30:15.123456",
            "date": "01.12.2026 00:00",
        }

        set_naive_timezone("America/Chicago")

        [row] = _run([_mixed_zettel()], columns)
        assert row == {
            "title": "mixed",
            "drafted": "01.12.2026 00:00",
            "reviewed": "01.07.2026 17:30",
            "stamped": "17:30:15.123456",
            "date": "30.11.2026 17:00",
        }

    @ZONES
    def test_query_expr_filter_sees_dates_in_configured_zone(self, zone: str, instant: datetime, day: str) -> None:
        set_naive_timezone(zone)
        zettels = [_zettel("a-kept", instant), _zettel("b-dropped", instant - timedelta(days=1))]
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            filter=QueryFilter(expr=f"str(date)[:10] == '{day}'"),
            columns=[QueryColumn(field="title")],
        )
        repo = MagicMock()
        repo.find_all.return_value = zettels

        rows = QueryZettelsUseCase(repo, python_eval).execute(spec)

        assert [row["title"] for row in rows] == ["a-kept"]

    @ZONES
    def test_query_expand_filter_sees_dates_in_configured_zone(self, zone: str, instant: datetime, day: str) -> None:
        set_naive_timezone(zone)
        data = ZettelData()
        data.metadata.update(
            {"id": "x", "title": "x", "reviews": [instant, instant - timedelta(days=1)], "raw": RAW_TEXT}
        )
        data.file_path = "/notes/x.md"
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            expand=QueryExpand(field="reviews", as_="r", filter=f"str(r)[:10] == '{day}'"),
            columns=[QueryColumn(field="title"), QueryColumn(expr="str(r)[:10]", label="day")],
        )
        repo = MagicMock()
        repo.find_all.return_value = [Zettel(data, from_rust=True)]

        rows = QueryZettelsUseCase(repo, python_eval).execute(spec)

        assert [row["day"] for row in rows] == [day]

    @pytest.mark.parametrize(
        ("zone", "primary_utc", "match_utc", "reject_utc"),
        [
            (
                "Europe/Prague",
                datetime(2026, 12, 1, 23, 30, tzinfo=timezone.utc),
                datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
                datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            ),
            (
                "America/Chicago",
                datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc),
                datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc),
                datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
            ),
        ],
        ids=["prague", "chicago"],
    )
    def test_query_lookup_match_compares_days_in_configured_zone(
        self, zone: str, primary_utc: datetime, match_utc: datetime, reject_utc: datetime
    ) -> None:
        set_naive_timezone(zone)
        candidates = [
            _zettel("match", match_utc),
            _zettel("reject", reject_utc),
            _zettel("same", primary_utc),
        ]
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            lookups=[_lookup(match="other.date.date() == date.date()")],
            columns=[
                QueryColumn(field="title"),
                QueryColumn(expr="sorted(k.title for k in other)", label="titles"),
            ],
        )

        [row] = _run_with_lookup(spec, [_zettel("primary", primary_utc)], candidates)

        assert row["titles"] == ["match", "same"]

    @ZONES
    def test_query_lookup_source_filter_expr_sees_dates_in_configured_zone(
        self, zone: str, instant: datetime, day: str
    ) -> None:
        set_naive_timezone(zone)
        candidates = [_zettel("kept", instant), _zettel("dropped", instant - timedelta(days=1))]
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            lookups=[_lookup(expr=f"str(date)[:10] == '{day}'")],
            columns=[QueryColumn(field="title"), QueryColumn(expr="[k.title for k in other]", label="titles")],
        )

        [row] = _run_with_lookup(spec, [_zettel("primary", DATE_ONLY_UTC)], candidates)

        assert row["titles"] == ["kept"]

    @ZONES
    def test_query_lookup_note_date_is_read_in_configured_zone(self, zone: str, instant: datetime, day: str) -> None:
        set_naive_timezone(zone)
        wrong_day = (instant - timedelta(days=1)).astimezone(get_naive_timezone()).date().isoformat()
        candidates = [_zettel("note", instant)]
        columns = [QueryColumn(field="title"), QueryColumn(expr="str(other[0].date)[:10]", label="day")]
        kept_filter = QueryFilter(expr=f"str(other[0].date)[:10] == '{day}'")
        dropped_filter = QueryFilter(expr=f"str(other[0].date)[:10] == '{wrong_day}'")
        primary = [_zettel("primary", DATE_ONLY_UTC)]

        def spec(flt: QueryFilter | None) -> QuerySpec:
            return QuerySpec(source=QuerySource(directory="/notes"), lookups=[_lookup()], filter=flt, columns=columns)

        [column_row] = _run_with_lookup(spec(None), primary, candidates)
        kept = _run_with_lookup(spec(kept_filter), primary, candidates)
        dropped = _run_with_lookup(spec(dropped_filter), primary, candidates)

        assert column_row["day"] == day
        assert [row["title"] for row in kept] == ["primary"]
        assert dropped == []

    @ZONES
    def test_query_lookup_note_data_and_get_data_read_dates_in_configured_zone(
        self, zone: str, instant: datetime, day: str
    ) -> None:
        set_naive_timezone(zone)
        note = _deadline_note(instant)
        original_data = note.get_data()
        spec = _deadline_spec(
            QueryColumn(expr="str(other[0].data.metadata['deadline'])[:10]", label="via_data"),
            QueryColumn(expr="str(other[0].get_data().metadata['deadline'])[:10]", label="via_get_data"),
        )

        [row] = _run_with_lookup(spec, [_zettel("primary", DATE_ONLY_UTC)], [note])

        assert row["via_data"] == day
        assert row["via_get_data"] == day
        assert note.get_data() is original_data
        assert note.get_data().metadata["deadline"] is instant
        assert instant.tzinfo is timezone.utc

    def test_query_lookup_note_data_zones_reference_and_nested_list_dates(self) -> None:
        set_naive_timezone("Europe/Prague")
        note = _deadline_note(LATE_EVENING_UTC, reviews=[SUMMER_UTC, LATE_EVENING_UTC])
        note.get_data().reference["seen"] = {"at": LATE_EVENING_UTC}
        spec = _deadline_spec(
            QueryColumn(expr="str(other[0].data.reference['seen']['at'])[:10]", label="ref_day"),
            QueryColumn(expr="str(other[0].data.metadata['reviews'][1])[:10]", label="list_day"),
            QueryColumn(expr="str(other[0].data.metadata['reviews'][0])[:10]", label="summer_day"),
        )

        [row] = _run_with_lookup(spec, [_zettel("primary", DATE_ONLY_UTC)], [note])

        assert row["ref_day"] == "2026-12-02"
        assert row["list_day"] == "2026-12-02"
        assert row["summer_day"] == "2026-07-02"
        assert note.get_data().reference["seen"]["at"] is LATE_EVENING_UTC
        assert note.get_data().metadata["reviews"] == [SUMMER_UTC, LATE_EVENING_UTC]

    def test_query_lookup_note_data_mutation_never_reaches_the_stored_note(self) -> None:
        note = _deadline_note(LATE_EVENING_UTC)
        note.get_data().sections.append(("kept", "text"))
        spec = _deadline_spec(
            QueryColumn(expr="other[0].data.metadata.update(x=1)", label="updated"),
            QueryColumn(expr="other[0].data.sections.append(('s', 't'))", label="appended"),
        )

        _run_with_lookup(spec, [_zettel("primary", DATE_ONLY_UTC)], [note])

        assert "x" not in note.get_data().metadata
        assert note.get_data().sections == [("kept", "text")]

    @ZONES
    def test_query_lookup_note_date_reaches_expand_filter_in_configured_zone(
        self, zone: str, instant: datetime, day: str
    ) -> None:
        set_naive_timezone(zone)
        data = ZettelData()
        data.metadata.update({"id": "p", "title": "p", "tags": ["one", "two"]})
        data.file_path = "/notes/p.md"
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            lookups=[_lookup()],
            expand=QueryExpand(field="tags", as_="t", filter=f"str(other[0].date)[:10] == '{day}'"),
            columns=[QueryColumn(field="title"), QueryColumn(expr="t", label="tag")],
        )

        rows = _run_with_lookup(spec, [Zettel(data, from_rust=True)], [_zettel("note", instant)])

        assert [row["tag"] for row in rows] == ["one", "two"]

    def test_query_lookup_stays_usable_as_a_list_of_notes(self) -> None:
        candidates = [
            _zettel("proj-1", LATE_EVENING_UTC),
            _zettel("proj-2", DATE_ONLY_UTC),
            _zettel("other-1", DATE_ONLY_UTC),
        ]
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            lookups=[_lookup(match="other.title.startswith(title)")],
            columns=[
                QueryColumn(field="title"),
                QueryColumn(expr="len(other)", label="count"),
                QueryColumn(expr="other[0].title", label="first"),
                QueryColumn(expr="[k.title for k in other]", label="titles"),
            ],
        )

        [row] = _run_with_lookup(spec, [_zettel("proj", DATE_ONLY_UTC)], candidates)

        assert row["count"] == 2
        assert row["first"] == "proj-1"
        assert row["titles"] == ["proj-1", "proj-2"]

    def test_query_lookup_match_reads_any_note_property(self) -> None:
        candidates = [_zettel("alpha", DATE_ONLY_UTC), _zettel("beta", DATE_ONLY_UTC)]
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            lookups=[_lookup(match="other.title == 'beta'")],
            columns=[QueryColumn(field="title"), QueryColumn(expr="[k.title for k in other]", label="titles")],
        )

        [row] = _run_with_lookup(spec, [_zettel("primary", DATE_ONLY_UTC)], candidates)

        assert row["titles"] == ["beta"]

    @pytest.mark.parametrize("zone", ["Europe/Prague", "America/Chicago"])
    def test_query_operator_filter_compares_instants_in_any_zone(self, zone: str) -> None:
        set_naive_timezone(zone)
        zettels = [_zettel("a-date-only", DATE_ONLY_UTC), _zettel("b-late-evening", LATE_EVENING_UTC)]
        repo = MagicMock()
        repo.find_all.return_value = zettels

        def titles(bound: datetime) -> list[str]:
            spec = QuerySpec(
                source=QuerySource(directory="/notes"),
                filter=QueryFilter(operator="gt", field="date", value=bound),
                columns=[QueryColumn(field="title")],
            )
            rows = QueryZettelsUseCase(repo, python_eval).execute(spec)
            return sorted(row["title"] for row in rows)

        assert titles(DATE_ONLY_UTC - timedelta(seconds=1)) == ["a-date-only", "b-late-evening"]
        assert titles(DATE_ONLY_UTC) == ["b-late-evening"]
        assert titles(LATE_EVENING_UTC) == []

    def test_query_documented_age_expression_returns_days(self) -> None:
        docs = Path(__file__).resolve().parents[3] / "docs" / "source" / "bim-query-examples.md"
        lines = docs.read_text(encoding="utf-8").splitlines()
        labels = [i for i, line in enumerate(lines) if line.strip() == "label: age_days"]
        assert labels, "docs/source/bim-query-examples.md has no column labelled age_days"
        above = lines[labels[0] - 1].strip()
        assert above.startswith("- expr:"), f"line above 'label: age_days' is not an expr column: {above!r}"
        age = above.removeprefix("- expr:").strip().strip('"')
        columns = [QueryColumn(field="title"), QueryColumn(expr=age, label="age")]

        rows = _run([_zettel("a-summer", SUMMER_UTC), _zettel("b-date-only", DATE_ONLY_UTC)], columns)

        ages = [row["age"] for row in rows]
        assert all(isinstance(value, int) for value in ages)
        assert ages[0] >= 150
        assert ages[0] > ages[1]

    @ZONES
    def test_query_lookup_note_column_holds_the_stored_zettel(self, zone: str, instant: datetime, day: str) -> None:
        set_naive_timezone(zone)
        alpha = _zettel("alpha", instant - timedelta(days=3))
        beta = _zettel("beta", instant)
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            lookups=[_lookup(match="other.title == 'beta'")],
            columns=[
                QueryColumn(field="title"),
                QueryColumn(expr="other[0]", label="note"),
                QueryColumn(expr="str(other[0].date)[:10]", label="day"),
            ],
        )

        [row] = _run_with_lookup(spec, [_zettel("primary", DATE_ONLY_UTC)], [alpha, beta])

        assert row["note"] is beta
        assert isinstance(row["note"], Zettel)
        assert repr(row["note"]) == repr(beta)
        assert row["day"] == day

    @ZONES
    def test_query_lookup_column_holds_a_list_of_the_stored_zettels(
        self, zone: str, instant: datetime, day: str
    ) -> None:
        set_naive_timezone(zone)
        candidates = [_zettel("proj-1", instant), _zettel("proj-2", DATE_ONLY_UTC), _zettel("other-1", instant)]
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            lookups=[_lookup(match="other.title.startswith(title)")],
            columns=[
                QueryColumn(field="title"),
                QueryColumn(expr="other", label="notes"),
                QueryColumn(expr="str(other[0].date)[:10]", label="day"),
            ],
        )

        [row] = _run_with_lookup(spec, [_zettel("proj", DATE_ONLY_UTC)], candidates)

        assert isinstance(row["notes"], list)
        assert len(row["notes"]) == 2
        assert row["notes"][0] is candidates[0]
        assert row["notes"][1] is candidates[1]
        assert all(isinstance(note, Zettel) for note in row["notes"])
        assert row["day"] == day

    def test_query_lookup_column_is_an_empty_list_when_no_note_matches(self) -> None:
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            lookups=[_lookup(match="other.title == 'missing'")],
            columns=[QueryColumn(field="title"), QueryColumn(expr="other", label="notes")],
        )

        [row] = _run_with_lookup(spec, [_zettel("primary", DATE_ONLY_UTC)], [_zettel("alpha", DATE_ONLY_UTC)])

        assert row["notes"] == []

    @DATE_RANGE
    def test_query_date_range_returns_failed_result(
        self, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        def execute(*whens: datetime) -> CommandResult:
            repo = MagicMock()
            repo.find_all.return_value = [_zettel(f"n{i}", when) for i, when in enumerate(whens)]
            spec = QuerySpec(source=QuerySource(directory="/notes"), columns=[QueryColumn(field="date")])
            return CommandQuery(QueryParams(spec=spec, default_directory="/notes"), repo, python_eval).execute()

        set_naive_timezone(zone)
        for whens in [(value,), (near, value)]:
            failed = execute(*whens)
            assert (failed.success, failed.error) == (False, message)
        ok = execute(near, near)
        assert ok.success is True
        assert [row["date"] for row in ok.metadata["rows"]] == [near, near]
        assert execute().success is True
        # The same instant fits in another zone, so the configured zone decides.
        set_naive_timezone(other_zone)
        assert execute(near, value).success is True
