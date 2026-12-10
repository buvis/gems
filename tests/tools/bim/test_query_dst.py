from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock

import pytest
from buvis.pybase.zettel.application.use_cases.query_zettels_use_case import QueryZettelsUseCase
from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
from buvis.pybase.zettel.domain.value_objects.query_spec import (
    QueryColumn,
    QueryExpand,
    QueryFilter,
    QueryOutput,
    QuerySort,
    QuerySource,
    QuerySpec,
)
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.infrastructure.query.expression_engine import python_eval, safe_eval
from buvis.pybase.zettel.naive_timezone import set_naive_timezone, to_naive_timezone

from tests.tools.bim.test_query import _lookup, _run_with_lookup


@pytest.fixture(
    params=[
        ("Europe/Prague", "2026-10-25T00:45:00+00:00", "2026-10-25T01:15:00+00:00"),
        ("America/Chicago", "2026-11-01T06:45:00+00:00", "2026-11-01T07:15:00+00:00"),
        ("Europe/Prague", "2026-03-29T00:45:00+00:00", "2026-03-29T01:15:00+00:00"),
        ("America/Chicago", "2026-03-08T07:45:00+00:00", "2026-03-08T08:15:00+00:00"),
    ],
    ids=["prague-overlap", "chicago-overlap", "prague-gap", "chicago-gap"],
)
def dst_notes(request: pytest.FixtureRequest) -> list[Zettel]:
    zone, first, second = request.param
    set_naive_timezone(zone)
    start, end = datetime.fromisoformat(first), datetime.fromisoformat(second)
    return [
        Zettel(
            ZettelData(
                metadata={"title": title, "date": instant, "deadline": end, "reviews": [start, end], "tags": ["one"]}
            ),
            from_rust=True,
        )
        for title, instant in (("earlier", start), ("later", end))
    ]


@pytest.fixture
def zoned_dst_notes(dst_notes: list[Zettel]) -> list[Zettel]:
    return [
        Zettel(ZettelData(metadata={**note.get_data().metadata, "date": to_naive_timezone(note.date)}))
        for note in dst_notes
    ]


class TestQueryInstantComparisons:
    def test_sort_compares_stored_zoned_dates_by_instant(self, zoned_dst_notes: list[Zettel]) -> None:
        repository = MagicMock()
        repository.find_all.return_value = zoned_dst_notes
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            columns=[QueryColumn(field="title")],
            sort=[QuerySort(field="date")],
        )

        rows = QueryZettelsUseCase(repository, python_eval).execute(spec)

        assert [row["title"] for row in rows] == ["earlier", "later"]

    def test_operator_filter_compares_stored_zoned_dates_by_instant(self, zoned_dst_notes: list[Zettel]) -> None:
        repository = MagicMock()
        repository.find_all.return_value = zoned_dst_notes
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            filter=QueryFilter(field="date", operator="lt", value=zoned_dst_notes[1].date),
            columns=[QueryColumn(field="title")],
        )

        rows = QueryZettelsUseCase(repository, python_eval).execute(spec)

        assert [row["title"] for row in rows] == ["earlier"]

    def test_expanded_sort_selects_earliest_instant_across_dst(self, dst_notes: list[Zettel]) -> None:
        repository = MagicMock()
        repository.find_all.return_value = dst_notes
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            expand=QueryExpand(field="tags", as_="tag"),
            columns=[QueryColumn(field="title"), QueryColumn(field="date")],
            sort=[QuerySort(field="date")],
            output=QueryOutput(limit=1),
        )

        [row] = QueryZettelsUseCase(repository, python_eval).execute(spec)

        assert row["title"] == "earlier"
        assert row["date"] == dst_notes[0].date
        assert row["date"].isoformat() == to_naive_timezone(dst_notes[0].date).isoformat()

    @pytest.mark.parametrize("evaluator", [python_eval, safe_eval])
    def test_expression_filter_compares_instants_across_dst(self, dst_notes: list[Zettel], evaluator) -> None:
        repository = MagicMock()
        repository.find_all.return_value = dst_notes
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            filter=QueryFilter(expr="date < deadline"),
            columns=[QueryColumn(field="title")],
        )

        rows = QueryZettelsUseCase(repository, evaluator).execute(spec)

        assert [row["title"] for row in rows] == ["earlier"]

    def test_expression_subtraction_measures_elapsed_time_across_dst(self, dst_notes: list[Zettel]) -> None:
        repository = MagicMock()
        repository.find_all.return_value = [dst_notes[0]]
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            columns=[
                QueryColumn(expr="(deadline - date).total_seconds()", label="elapsed"),
                QueryColumn(expr="(reviews[1] - reviews[0]).total_seconds()", label="nested_elapsed"),
                QueryColumn(expr="format_date(date, '%Z')", label="zone"),
            ],
        )

        [row] = QueryZettelsUseCase(repository, python_eval).execute(spec)

        assert row["elapsed"] == row["nested_elapsed"] == 1800
        assert row["zone"] == to_naive_timezone(dst_notes[0].date).tzname()

    def test_lookup_match_compares_instants_across_dst(self, dst_notes: list[Zettel]) -> None:
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            lookups=[_lookup(match="other.date > date")],
            columns=[QueryColumn(field="title"), QueryColumn(expr="len(other)", label="matches")],
        )

        [row] = _run_with_lookup(spec, [dst_notes[0]], [dst_notes[1]])

        assert row["matches"] == 1
