from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest
from bim.dependencies import parse_query_string
from bim.shared.query_paths import resolve_query_paths
from bim.shared.query_presentation import _finish_refresh
from buvis.pybase.zettel.application.use_cases.query_zettels_use_case import QueryZettelsUseCase
from buvis.pybase.zettel.domain.value_objects.query_spec import QueryColumn, QuerySource, QuerySpec
from buvis.pybase.zettel.infrastructure.query.expression_engine import python_eval
from buvis.pybase.zettel.naive_timezone import set_naive_timezone

from tests.tools.bim.date_range_cases import DATE_RANGE, date_zettel

QUERY = "source:\n  directory: /notes\ncolumns:\n  - field: date\n  - field: file_path\n"
OTHER_ERRORS = pytest.mark.parametrize(
    "error",
    [OSError("disk gone"), KeyboardInterrupt(), TypeError("not a date"), KeyError("unrelated")],
    ids=["os", "interrupt", "type", "key"],
)


def _repo(*whens: datetime) -> MagicMock:
    repo = MagicMock()
    repo.find_all.return_value = [date_zettel(f"n{i}", when) for i, when in enumerate(whens)]
    return repo


def _resolve(mocker, repo: MagicMock) -> tuple[list[Path] | None, MagicMock, MagicMock]:
    get_repo = mocker.patch("bim.shared.query_paths.get_repo", return_value=repo)
    console = mocker.patch("bim.shared.query_paths.console")
    return resolve_query_paths(None, QUERY, "/default"), console, get_repo


class TestResolveQueryPathsDateRange:
    @DATE_RANGE
    def test_query_paths_date_range_reports_failure_and_returns_none(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        for whens in [(value,), (near, value)]:
            paths, console, _ = _resolve(mocker, _repo(*whens))
            assert paths is None
            assert console.failure.call_args_list == [call(message)]
            console.warning.assert_not_called()

    @DATE_RANGE
    def test_query_paths_date_range_near_miss_returns_every_path(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        paths, console, get_repo = _resolve(mocker, _repo(near, near))
        assert paths == [Path("/notes/n0.md"), Path("/notes/n1.md")]
        console.failure.assert_not_called()
        console.warning.assert_not_called()
        get_repo.assert_called_once_with(extensions=parse_query_string(QUERY).source.extensions)

    @DATE_RANGE
    def test_query_paths_date_range_other_zone_accepts_same_note(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        # The configured zone decides: the same instant fits in another zone.
        set_naive_timezone(other_zone)
        paths, console, _ = _resolve(mocker, _repo(near, value))
        assert paths == [Path("/notes/n0.md"), Path("/notes/n1.md")]
        console.failure.assert_not_called()

    def test_query_paths_date_range_empty_query_warns_without_failure(self, mocker) -> None:
        paths, console, _ = _resolve(mocker, _repo())
        assert paths is None
        assert console.warning.call_args_list == [call("Query returned no results")]
        console.failure.assert_not_called()

    @OTHER_ERRORS
    def test_query_paths_date_range_handling_lets_other_errors_raise(self, mocker, error: BaseException) -> None:
        repo = MagicMock()
        repo.find_all.side_effect = error
        with pytest.raises(type(error)) as raised:
            _resolve(mocker, repo)
        assert raised.value is error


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


class TestFinishRefreshDateRange:
    @DATE_RANGE
    def test_refresh_date_range_reports_failure_after_status_exits(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        for whens in [(value,), (near, value)]:
            console = _refresh(mocker, _repo(*whens), [{"date": near}])
            assert console.failure.call_args_list == [call(message)]
            console.success.assert_not_called()
            console.warning.assert_not_called()
            names = [name for name, _, _ in console.mock_calls]
            assert names.index("failure") > names.index("status().__exit__")
            # The status block exits cleanly, so the error never escaped through it.
            assert console.status.return_value.__exit__.call_args == call(None, None, None)

    @DATE_RANGE
    def test_refresh_date_range_near_miss_keeps_success_paths(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        original = QueryZettelsUseCase(_repo(near, near), python_eval).execute(_spec())
        same = _refresh(mocker, _repo(near, near), original)
        assert same.success.call_args_list == [call("Up to date")]
        same.warning.assert_not_called()
        same.failure.assert_not_called()
        changed = _refresh(mocker, _repo(near), original)
        assert changed.warning.call_args_list == [call("Updates found — re-run for latest results")]
        changed.success.assert_not_called()
        changed.failure.assert_not_called()

    @DATE_RANGE
    def test_refresh_date_range_other_zone_accepts_same_note(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(other_zone)
        console = _refresh(mocker, _repo(near, value), None)
        assert console.warning.call_args_list == [call("Updates found — re-run for latest results")]
        console.failure.assert_not_called()

    @DATE_RANGE
    def test_refresh_date_range_empty_summary_never_queries(
        self, mocker, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        repo = _repo(value)
        console = _refresh(mocker, repo, [{"date": near}], stdout=b"  \n")
        repo.find_all.assert_not_called()
        assert console.success.call_args_list == [call("Up to date")]
        console.failure.assert_not_called()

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
