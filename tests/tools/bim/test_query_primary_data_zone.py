from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import MagicMock

from buvis.pybase.zettel.application.use_cases.query_zettels_use_case import QueryZettelsUseCase
from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
from buvis.pybase.zettel.domain.value_objects.query_spec import (
    QueryColumn,
    QueryExpand,
    QueryFilter,
    QuerySource,
    QuerySpec,
)
from buvis.pybase.zettel.infrastructure.query.expression_engine import python_eval
from buvis.pybase.zettel.naive_timezone import set_naive_timezone

from tests.tools.bim.test_query import ZONES, _deadline_note, _lookup, _run, _run_with_lookup

DEADLINE_DAY = "str(data.metadata['deadline'])[:10]"


def _earlier(instant: datetime, title: str) -> Zettel:
    return _deadline_note(instant - timedelta(days=1), title=title, id=title)


class TestPrimaryDataVariableZone:
    @ZONES
    def test_query_expr_data_variable_reads_dates_in_configured_zone(
        self, zone: str, instant: datetime, day: str
    ) -> None:
        set_naive_timezone(zone)
        earlier = _earlier(instant, "b-earlier")
        columns = [QueryColumn(field="title"), QueryColumn(expr=DEADLINE_DAY, label="day")]

        rows = _run([_deadline_note(instant, title="a-note", id="a-note"), earlier], columns)

        assert [row["title"] for row in rows] == ["a-note", "b-earlier"]
        assert rows[0]["day"] == day
        assert rows[1]["day"] != day
        assert rows[1]["day"] != rows[0]["day"]

    @ZONES
    def test_query_filter_expr_data_variable_reads_dates_in_configured_zone(
        self, zone: str, instant: datetime, day: str
    ) -> None:
        set_naive_timezone(zone)
        zettels = [_deadline_note(instant, title="a-kept", id="a-kept"), _earlier(instant, "b-dropped")]
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            filter=QueryFilter(expr=f"{DEADLINE_DAY} == '{day}'"),
            columns=[QueryColumn(field="title")],
        )
        repo = MagicMock()
        repo.find_all.return_value = zettels

        rows = QueryZettelsUseCase(repo, python_eval).execute(spec)

        assert [row["title"] for row in rows] == ["a-kept"]

    @ZONES
    def test_query_expand_filter_data_variable_reads_dates_in_configured_zone(
        self, zone: str, instant: datetime, day: str
    ) -> None:
        set_naive_timezone(zone)
        note = _deadline_note(instant, tags=["one", "two"])
        wrong = _deadline_note(instant - timedelta(days=1), title="wrong", id="wrong", tags=["three"])
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            expand=QueryExpand(field="tags", as_="t", filter=f"{DEADLINE_DAY} == '{day}'"),
            columns=[QueryColumn(field="title"), QueryColumn(expr="t", label="tag")],
        )
        repo = MagicMock()
        repo.find_all.return_value = [note, wrong]

        rows = QueryZettelsUseCase(repo, python_eval).execute(spec)

        assert sorted(row["tag"] for row in rows) == ["one", "two"]

    @ZONES
    def test_query_lookup_match_data_variable_reads_dates_in_configured_zone(
        self, zone: str, instant: datetime, day: str
    ) -> None:
        set_naive_timezone(zone)
        spec = QuerySpec(
            source=QuerySource(directory="/notes"),
            lookups=[_lookup(match=f"{DEADLINE_DAY} == '{day}'")],
            columns=[QueryColumn(field="title"), QueryColumn(expr="[k.title for k in other]", label="titles")],
        )
        primary = [_deadline_note(instant, title="a-kept", id="a-kept"), _earlier(instant, "b-dropped")]
        candidates = [_deadline_note(instant, title="cand", id="cand")]

        rows = _run_with_lookup(spec, primary, candidates)

        assert [(row["title"], row["titles"]) for row in rows] == [("a-kept", ["cand"]), ("b-dropped", [])]

    @ZONES
    def test_query_field_data_column_keeps_stored_data_and_expr_data_column_is_a_zoned_copy(
        self, zone: str, instant: datetime, day: str
    ) -> None:
        set_naive_timezone(zone)
        note = _deadline_note(instant)
        original_data = note.get_data()
        columns = [
            QueryColumn(field="title"),
            QueryColumn(field="data"),
            QueryColumn(expr="data", label="copy"),
        ]

        [row] = _run([note], columns)

        assert row["data"] is original_data
        assert row["copy"] is not original_data
        assert str(row["copy"].metadata["deadline"])[:10] == day
        assert note.get_data() is original_data
        assert note.get_data().metadata["deadline"] is instant

    @ZONES
    def test_query_data_variable_expressions_never_mutate_the_stored_note(
        self, zone: str, instant: datetime, day: str
    ) -> None:
        set_naive_timezone(zone)
        note = _deadline_note(instant)
        note.get_data().sections.append(("kept", "text"))
        columns = [
            QueryColumn(field="title"),
            QueryColumn(expr="data.metadata.update(x=1)", label="updated"),
            QueryColumn(expr="data.sections.append(('s', 't'))", label="appended"),
            QueryColumn(expr=DEADLINE_DAY, label="day"),
        ]

        [row] = _run([note], columns)

        assert row["day"] == day
        assert "x" not in note.get_data().metadata
        assert note.get_data().sections == [("kept", "text")]
        assert note.get_data().metadata["deadline"] is instant
