from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock

import pytest
from bim.commands.query.query import CommandQuery
from bim.params.query import QueryParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
from buvis.pybase.zettel.domain.value_objects.query_spec import QueryColumn, QuerySource, QuerySpec
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.infrastructure.query.expression_engine import python_eval
from buvis.pybase.zettel.naive_timezone import set_naive_timezone

from tests.tools.bim.date_range_cases import DATE_RANGE


def _zettel(title: str, when: datetime) -> Zettel:
    data = ZettelData()
    data.metadata.update({"id": title, "title": title, "date": when})
    data.file_path = f"/notes/{title}.md"
    return Zettel(data, from_rust=True)


def _execute(repo: MagicMock) -> CommandResult:
    spec = QuerySpec(source=QuerySource(directory="/notes"), columns=[QueryColumn(field="date")])
    return CommandQuery(QueryParams(spec=spec, default_directory="/notes"), repo, python_eval).execute()


def _execute_notes(*whens: datetime) -> CommandResult:
    repo = MagicMock()
    repo.find_all.return_value = [_zettel(f"n{i}", when) for i, when in enumerate(whens)]
    return _execute(repo)


class TestQueryConfiguredZone:
    @DATE_RANGE
    def test_query_date_range_returns_failed_result(
        self, zone: str, other_zone: str, value: datetime, near: datetime, message: str
    ) -> None:
        set_naive_timezone(zone)
        for whens in [(value,), (near, value)]:
            failed = _execute_notes(*whens)
            assert (failed.success, failed.error) == (False, message)
            # A failed result carries no rows, so none computed in another zone can leak out.
            assert "rows" not in failed.metadata
            assert not failed.warnings
        ok = _execute_notes(near, near)
        assert ok.success is True
        assert [row["date"] for row in ok.metadata["rows"]] == [near, near]
        assert _execute_notes().success is True
        # The same instant fits in another zone, so the configured zone decides.
        set_naive_timezone(other_zone)
        assert _execute_notes(near, value).success is True

    @pytest.mark.parametrize("error", [TypeError("not a date"), KeyError("unrelated")], ids=["type", "key"])
    def test_query_date_range_handling_lets_other_errors_raise(self, error: Exception) -> None:
        repo = MagicMock()
        repo.find_all.side_effect = error

        # Only a ValueError becomes a failed result; a real bug still raises.
        with pytest.raises(type(error)):
            _execute(repo)
