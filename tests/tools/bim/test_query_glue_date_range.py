from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest
from bim.cli import cli
from bim.dependencies import parse_query_string
from bim.shared.query_paths import resolve_query_paths
from bim.shared.query_presentation import _finish_refresh
from buvis.pybase.zettel.application.use_cases.query_zettels_use_case import QueryZettelsUseCase
from buvis.pybase.zettel.domain.value_objects.query_spec import QueryColumn, QuerySource, QuerySpec
from buvis.pybase.zettel.infrastructure.query.expression_engine import python_eval
from buvis.pybase.zettel.naive_timezone import set_naive_timezone
from click.testing import CliRunner

from tests.tools.bim.date_range_cases import DATE_RANGE, DATE_RANGE_THREE_ZONES, date_zettel

QUERY = "source:\n  directory: /notes\ncolumns:\n  - field: date\n  - field: file_path\n"
OTHER_ERRORS = pytest.mark.parametrize(
    "error",
    [
        OSError("disk gone"),
        KeyboardInterrupt(),
        TypeError("not a date"),
        KeyError("unrelated"),
        RuntimeError("x"),
        AttributeError("x"),
    ],
    ids=["os", "interrupt", "type", "key", "runtime", "attribute"],
)
UPDATES = "Updates found — re-run for latest results"


def _repo(*whens: datetime) -> MagicMock:
    repo = MagicMock()
    repo.find_all.return_value = [date_zettel(f"n{i}", when) for i, when in enumerate(whens)]
    return repo


def _resolve(mocker, repo: MagicMock) -> tuple[list[Path] | None, MagicMock, MagicMock]:
    get_repo = mocker.patch("bim.shared.query_paths.get_repo", return_value=repo)
    console = mocker.patch("bim.shared.query_paths.console")
    return resolve_query_paths(None, QUERY, "/default"), console, get_repo


class TestResolveQueryPathsDateRange:
    @DATE_RANGE_THREE_ZONES
    def test_query_paths_date_range_reports_failure_and_returns_none(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        for whens in [(value,), (near, value)]:
            repo = _repo(*whens)
            paths, console, _ = _resolve(mocker, repo)
            assert paths is None
            assert console.mock_calls == [call.panic(message)]
            repo.find_all.assert_called_once()

    def test_query_paths_date_range_reports_any_query_value_error_text(self, mocker) -> None:
        repo = MagicMock()
        repo.find_all.side_effect = ValueError("some other text")
        paths, console, _ = _resolve(mocker, repo)
        assert paths is None
        assert console.mock_calls == [call.panic("some other text")]

    def test_query_selection_value_error_exits_one(self, mocker) -> None:
        repo = MagicMock()
        repo.find_all.side_effect = ValueError("some other text")
        mocker.patch("bim.shared.query_paths.get_repo", return_value=repo)
        result = CliRunner().invoke(cli, ["show", "-q", QUERY])
        assert result.exit_code == 1
        assert "some other text" in result.output

    @DATE_RANGE
    def test_query_paths_date_range_near_miss_returns_every_path(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        repo = _repo(near, near)
        paths, console, get_repo = _resolve(mocker, repo)
        assert paths == [Path("/notes/n0.md"), Path("/notes/n1.md")]
        assert console.mock_calls == []
        get_repo.assert_called_once_with(extensions=parse_query_string(QUERY).source.extensions)
        repo.find_all.assert_called_once()

    @DATE_RANGE
    def test_query_paths_date_range_other_zone_accepts_same_note(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        # The configured zone decides: the same instant fits in another zone.
        set_naive_timezone(other_zone)
        paths, console, _ = _resolve(mocker, _repo(near, value))
        assert paths == [Path("/notes/n0.md"), Path("/notes/n1.md")]
        assert console.mock_calls == []

    def test_query_paths_date_range_empty_query_warns_without_failure(self, mocker) -> None:
        paths, console, _ = _resolve(mocker, _repo())
        assert paths is None
        assert console.mock_calls == [call.warning("Query returned no results")]

    @OTHER_ERRORS
    def test_query_paths_date_range_handling_lets_other_errors_raise(self, mocker, error: BaseException) -> None:
        repo = MagicMock()
        repo.find_all.side_effect = error
        with pytest.raises(type(error)) as raised:
            _resolve(mocker, repo)
        assert raised.value is error

    def test_query_paths_date_range_guard_excludes_get_repo(self, mocker) -> None:
        error = ValueError("repo")
        mocker.patch("bim.shared.query_paths.get_repo", side_effect=error)
        console = mocker.patch("bim.shared.query_paths.console")
        with pytest.raises(ValueError, match="^repo$") as raised:
            resolve_query_paths(None, QUERY, "/default")
        assert raised.value is error
        assert console.mock_calls == []

    def test_query_paths_without_a_file_path_column_fails_and_returns_none(self, mocker) -> None:
        mocker.patch("bim.shared.query_paths.get_repo", return_value=_repo(datetime(2024, 1, 15, tzinfo=UTC)))
        console = mocker.patch("bim.shared.query_paths.console")
        paths = resolve_query_paths(None, "source:\n  directory: /notes\ncolumns:\n  - field: date\n", "/default")
        assert paths is None
        assert console.mock_calls == [call.failure("Query results have no file_path column")]


def _spec() -> QuerySpec:
    return QuerySpec(source=QuerySource(directory="/notes"), columns=[QueryColumn(field="date")])


def _proc(stdout: bytes) -> MagicMock:
    proc = MagicMock()
    proc.communicate.return_value = (stdout, None)
    return proc


def _refresh(mocker, repo: MagicMock, original_rows, stdout: bytes = b"1") -> MagicMock:
    console = mocker.patch("bim.shared.query_presentation.console")
    _finish_refresh(_proc(stdout), original_rows, QueryZettelsUseCase(repo, python_eval), _spec())
    return console


def _status_then(*after) -> list:
    # The status block exits cleanly (None, None, None), so no error escaped through it.
    return [
        call.status("Checking for updates..."),
        call.status().__enter__(),
        call.status().__exit__(None, None, None),
        *after,
    ]


class TestFinishRefreshDateRange:
    @DATE_RANGE_THREE_ZONES
    def test_refresh_date_range_reports_failure_after_status_exits(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        for whens in [(value,), (near, value)]:
            repo = _repo(*whens)
            console = _refresh(mocker, repo, [{"date": near}])
            assert console.mock_calls == _status_then(call.failure(message))
            repo.find_all.assert_called_once()

    @DATE_RANGE_THREE_ZONES
    def test_refresh_date_range_unknown_original_rows_reports_failure(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        repo = _repo(near, value)
        console = _refresh(mocker, repo, None)
        assert console.mock_calls == _status_then(call.failure(message))
        repo.find_all.assert_called_once()

    @DATE_RANGE
    def test_refresh_date_range_unknown_original_rows_empty_query_is_up_to_date(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        repo = _repo()
        console = _refresh(mocker, repo, None)
        assert console.mock_calls == _status_then(call.success("Up to date"))
        repo.find_all.assert_called_once()

    def test_refresh_date_range_reports_any_query_value_error_text(self, mocker) -> None:
        console = mocker.patch("bim.shared.query_presentation.console")
        use_case = MagicMock()
        use_case.execute.side_effect = ValueError("some other text")
        _finish_refresh(_proc(b"1"), [], use_case, _spec())
        use_case.execute.assert_called_once()
        assert console.mock_calls == _status_then(call.failure("some other text"))

    @DATE_RANGE
    def test_refresh_date_range_near_miss_keeps_success_paths(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        original = QueryZettelsUseCase(_repo(near, near), python_eval).execute(_spec())
        same_repo = _repo(near, near)
        same = _refresh(mocker, same_repo, original)
        assert same.mock_calls == _status_then(call.success("Up to date"))
        same_repo.find_all.assert_called_once()
        changed_repo = _repo(near)
        changed = _refresh(mocker, changed_repo, original)
        assert changed.mock_calls == _status_then(call.warning(UPDATES))
        changed_repo.find_all.assert_called_once()

    @DATE_RANGE
    def test_refresh_date_range_other_zone_accepts_same_note(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(other_zone)
        repo = _repo(near, value)
        console = _refresh(mocker, repo, None)
        assert console.mock_calls == _status_then(call.warning(UPDATES))
        repo.find_all.assert_called_once()

    @DATE_RANGE
    def test_refresh_date_range_empty_summary_never_queries(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        repo = _repo(value)
        console = _refresh(mocker, repo, [{"date": near}], stdout=b"  \n")
        repo.find_all.assert_not_called()
        assert console.mock_calls == _status_then(call.success("Up to date"))

    def test_refresh_date_range_without_process_does_nothing(self, mocker) -> None:
        console = mocker.patch("bim.shared.query_presentation.console")
        use_case = MagicMock()
        _finish_refresh(None, [], use_case, _spec())
        use_case.execute.assert_not_called()
        assert console.mock_calls == []

    @OTHER_ERRORS
    def test_refresh_date_range_handling_lets_other_errors_raise(self, mocker, error: BaseException) -> None:
        mocker.patch("bim.shared.query_presentation.console")
        use_case = MagicMock()
        use_case.execute.side_effect = error
        with pytest.raises(type(error)) as raised:
            _finish_refresh(_proc(b"1"), [], use_case, _spec())
        assert raised.value is error

    def test_refresh_date_range_guard_excludes_stdout_decode(self, mocker) -> None:
        console = mocker.patch("bim.shared.query_presentation.console")
        use_case = MagicMock()
        with pytest.raises(UnicodeDecodeError):
            _finish_refresh(_proc(b"\xff"), [], use_case, _spec())
        use_case.execute.assert_not_called()
        names = [name for name, _, _ in console.mock_calls]
        assert names == ["status", "status().__enter__", "status().__exit__"]
