from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

import pytest
from bim.note_read_cli import query
from bim.params.query import QueryParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.application.use_cases.query_zettels_use_case import QueryZettelsUseCase
from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
from buvis.pybase.zettel.domain.value_objects.query_spec import QueryColumn, QuerySource, QuerySpec
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.infrastructure.query.expression_engine import python_eval
from buvis.pybase.zettel.naive_timezone import get_naive_timezone, set_naive_timezone
from click.testing import CliRunner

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

        prague = get_naive_timezone()
        assert [row["title"] for row in rows] == ["a-date-only", "b-late-evening"]
        for key in ("date", "when"):
            values = [row[key] for row in rows]
            assert [value.date().isoformat() for value in values] == ["2026-12-01", "2026-12-02"]
            assert [value.utcoffset() for value in values] == [timedelta(hours=1)] * 2
            assert [value.tzinfo for value in values] == [prague, prague]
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

        prague = get_naive_timezone()
        assert [row[key].tzinfo for key in ("reviewed", "stamped", "drafted")] == [prague] * 3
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

        prague = get_naive_timezone()
        assert row["reviewed_at"] == SUMMER_UTC
        assert row["reviewed_at"].tzinfo == prague
        assert row["reviewed_at"].replace(tzinfo=None) == datetime(2026, 7, 2, 0, 30)
        assert row["stamped_at"] == PRECISE_UTC
        assert row["stamped_at"].replace(tzinfo=None) == datetime(2026, 12, 2, 0, 30, 15, 123456)
        assert row["drafted_at"].tzinfo == prague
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

        prague = get_naive_timezone()
        assert [v.tzinfo for v in row["reviews"]] == [prague, prague]
        assert row["reviews"] == [LATE_EVENING_UTC, SUMMER_UTC]
        assert row["reviews"][0].date().isoformat() == "2026-12-02"
        assert row["log"]["seen"].tzinfo == prague
        assert isinstance(row["pair"], tuple)
        assert row["pair"][1] == "x"
        assert row["pair"][0].tzinfo == prague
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
