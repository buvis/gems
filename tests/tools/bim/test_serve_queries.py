from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
from buvis.pybase.zettel.domain.value_objects.query_spec import QueryColumn, QuerySource, QuerySpec
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.infrastructure.query.expression_engine import python_eval
from buvis.pybase.zettel.naive_timezone import set_naive_timezone, to_naive_timezone
from starlette.testclient import TestClient

from tests.tools.bim.date_range_cases import DATE_RANGE

# `date: 2026-12-01` read as Prague midnight, handed over by the Rust bridge in UTC.
DATE_ONLY_UTC = datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)
# 2026-12-02 00:30 in Prague, still 2026-12-01 in UTC.
LATE_EVENING_UTC = datetime(2026, 12, 1, 23, 30, tzinfo=timezone.utc)
# Summer instant: 2026-07-02 00:30 in Prague (+02:00), 2026-07-01 17:30 in Chicago (-05:00).
SUMMER_UTC = datetime(2026, 7, 1, 22, 30, tzinfo=timezone.utc)
# A naive wall clock, read in the configured zone.
NAIVE_MIDNIGHT = datetime(2026, 12, 1, 0, 0)


@dataclass
class SourceSpec:
    directory: str | None
    extensions: list[str] | None = None


@dataclass
class ColumnSpec:
    name: str


@dataclass
class DashboardSpec:
    title: str


@dataclass
class SchemaSpec:
    label: str


@dataclass
class ItemSpec:
    title: str


@dataclass
class ActionSpec:
    name: str


@dataclass
class OutputSpec:
    format: str = "json"


@dataclass
class QuerySpecStub:
    source: SourceSpec
    columns: list[ColumnSpec] | None
    dashboard: DashboardSpec | None
    schema: dict[str, SchemaSpec]
    item: ItemSpec | None
    actions: list[ActionSpec] | None
    output: OutputSpec


@dataclass
class LookupSpec:
    source: SourceSpec


@pytest.fixture
def query_spec() -> QuerySpecStub:
    return QuerySpecStub(
        source=SourceSpec(directory=None, extensions=["md"]),
        columns=[ColumnSpec(name="title")],
        dashboard=None,
        schema={"custom": SchemaSpec(label="Custom")},
        item=None,
        actions=[ActionSpec(name="open")],
        output=OutputSpec(format="json"),
    )


class TestServeQueries:
    def test_list_queries(self, client: TestClient) -> None:
        with patch("bim.commands.serve._routes.list_query_files") as mock_list:
            mock_list.return_value = {
                "alpha": Path("/tmp/alpha.yaml"),
                "beta": Path("/tmp/beta.yaml"),
            }

            response = client.get("/api/queries")

        assert response.status_code == 200
        assert response.json() == {
            "queries": {
                "alpha": "/tmp/alpha.yaml",
                "beta": "/tmp/beta.yaml",
            }
        }

    def test_get_query_spec(self, client: TestClient, query_spec: QuerySpecStub) -> None:
        with (
            patch("bim.commands.serve._routes.resolve_query_file") as mock_resolve,
            patch("bim.commands.serve._routes.parse_query_file") as mock_parse,
        ):
            mock_resolve.return_value = Path("/tmp/query.yaml")
            mock_parse.return_value = query_spec

            response = client.get("/api/queries/example")

        assert response.status_code == 200
        body = response.json()
        assert body["output"]["format"] == "json"
        assert body["schema"]["custom"]["label"] == "Custom"

    def test_exec_query(self, client: TestClient, query_spec: QuerySpecStub, tmp_path: Path) -> None:
        query_spec.source.directory = None
        with (
            patch("bim.commands.serve._routes.resolve_query_file") as mock_resolve,
            patch("bim.commands.serve._routes.parse_query_file") as mock_parse,
            patch("bim.commands.serve._routes.get_repo") as mock_repo,
            patch("bim.commands.serve._routes.get_evaluator") as mock_eval,
            patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
        ):
            repo = MagicMock()
            evaluator = MagicMock()
            use_case = MagicMock()
            mock_repo.return_value = repo
            mock_eval.return_value = evaluator
            mock_use_case_cls.return_value = use_case
            use_case.execute.return_value = [{"title": "Z1"}]
            mock_resolve.return_value = Path("/tmp/query.yaml")
            mock_parse.return_value = query_spec

            response = client.post(
                "/api/queries/example/exec",
                headers={"X-Buvis-Token": client.app.state.buvis_token},
            )

        assert response.status_code == 200
        body = response.json()
        assert body["rows"] == [{"title": "Z1"}]
        assert body["count"] == 1
        assert body["columns"] == [{"name": "title"}]
        assert body["schema"]["custom"]["label"] == "Custom"
        assert query_spec.source.directory == str(tmp_path / "zettels")
        mock_use_case_cls.assert_called_once_with(repo, evaluator)
        use_case.execute.assert_called_once_with(query_spec)

    def test_exec_adhoc(self, client: TestClient, query_spec: QuerySpecStub, tmp_path: Path) -> None:
        query_spec.source.directory = None
        with (
            patch("bim.commands.serve._routes.parse_query_spec") as mock_parse,
            patch("bim.commands.serve._routes.get_repo") as mock_repo,
            patch("bim.commands.serve._routes.get_evaluator") as mock_eval,
            patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
        ):
            repo = MagicMock()
            evaluator = MagicMock()
            use_case = MagicMock()
            mock_repo.return_value = repo
            mock_eval.return_value = evaluator
            mock_use_case_cls.return_value = use_case
            use_case.execute.return_value = [{"title": "Z1"}]
            mock_parse.return_value = query_spec

            response = client.post(
                "/api/queries/_adhoc",
                json={"spec": {"source": {}}},
                headers={"X-Buvis-Token": client.app.state.buvis_token},
            )

        assert response.status_code == 200
        body = response.json()
        assert body["count"] == 1
        assert query_spec.source.directory == str(tmp_path / "zettels")
        mock_use_case_cls.assert_called_once_with(repo, evaluator)
        use_case.execute.assert_called_once_with(query_spec)

    def test_get_query_missing_returns_404(self, client: TestClient) -> None:
        with patch("bim.commands.serve._routes.resolve_query_file") as mock_resolve:
            mock_resolve.side_effect = FileNotFoundError("nope")

            response = client.get("/api/queries/missing")

        assert response.status_code == 404
        assert "nope" in response.json()["detail"]

    @pytest.mark.parametrize("name", ["report.yaml", "report.yml"])
    def test_get_query_yaml_suffix_returns_404(self, client: TestClient, name: str) -> None:
        with patch("bim.commands.serve._routes.resolve_query_file") as mock_resolve:
            mock_resolve.return_value = Path("/tmp/query.yaml")

            response = client.get(f"/api/queries/{name}")

        assert response.status_code == 404
        assert response.json()["detail"] == f"Unknown query: {name}"
        mock_resolve.assert_not_called()

    @pytest.mark.parametrize("name", ["report.yaml", "report.yml"])
    def test_exec_query_yaml_suffix_returns_404(self, client: TestClient, name: str) -> None:
        with patch("bim.commands.serve._routes.resolve_query_file") as mock_resolve:
            mock_resolve.return_value = Path("/tmp/query.yaml")

            response = client.post(
                f"/api/queries/{name}/exec",
                headers={"X-Buvis-Token": client.app.state.buvis_token},
            )

        assert response.status_code == 404
        assert response.json()["detail"] == f"Unknown query: {name}"
        mock_resolve.assert_not_called()

    def test_exec_query_missing_returns_404(self, client: TestClient) -> None:
        with patch("bim.commands.serve._routes.resolve_query_file") as mock_resolve:
            mock_resolve.side_effect = FileNotFoundError("nope")

            response = client.post(
                "/api/queries/missing/exec",
                headers={"X-Buvis-Token": client.app.state.buvis_token},
            )

        assert response.status_code == 404
        assert "nope" in response.json()["detail"]


class TestServeQueriesSecurity:
    def test_exec_adhoc_without_token_returns_401(self, client: TestClient, query_spec: QuerySpecStub) -> None:
        with (
            patch("bim.commands.serve._routes.parse_query_spec") as mock_parse,
            patch("bim.commands.serve._routes.get_repo") as mock_repo,
            patch("bim.commands.serve._routes.get_evaluator") as mock_eval,
            patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
        ):
            mock_parse.return_value = query_spec

            response = client.post("/api/queries/_adhoc", json={"spec": {"source": {}}})

        assert response.status_code == 401
        mock_parse.assert_not_called()
        mock_repo.assert_not_called()
        mock_eval.assert_not_called()
        mock_use_case_cls.assert_not_called()

    def test_exec_adhoc_with_wrong_token_returns_401(self, client: TestClient, query_spec: QuerySpecStub) -> None:
        client.app.state.buvis_token = "correct-token"

        with (
            patch("bim.commands.serve._routes.parse_query_spec") as mock_parse,
            patch("bim.commands.serve._routes.get_repo") as mock_repo,
            patch("bim.commands.serve._routes.get_evaluator") as mock_eval,
            patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
        ):
            mock_parse.return_value = query_spec

            response = client.post(
                "/api/queries/_adhoc",
                json={"spec": {"source": {}}},
                headers={"X-Buvis-Token": "wrong-token"},
            )

        assert response.status_code == 401
        mock_parse.assert_not_called()
        mock_repo.assert_not_called()
        mock_eval.assert_not_called()
        mock_use_case_cls.assert_not_called()

    def test_exec_query_without_token_returns_401(self, client: TestClient, query_spec: QuerySpecStub) -> None:
        with (
            patch("bim.commands.serve._routes.resolve_query_file") as mock_resolve,
            patch("bim.commands.serve._routes.parse_query_file") as mock_parse,
            patch("bim.commands.serve._routes.get_repo") as mock_repo,
            patch("bim.commands.serve._routes.get_evaluator") as mock_eval,
            patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
        ):
            mock_resolve.return_value = Path("/tmp/query.yaml")
            mock_parse.return_value = query_spec

            response = client.post("/api/queries/example/exec")

        assert response.status_code == 401
        mock_resolve.assert_not_called()
        mock_repo.assert_not_called()
        mock_eval.assert_not_called()
        mock_use_case_cls.assert_not_called()

    def test_exec_query_with_wrong_token_returns_401(self, client: TestClient, query_spec: QuerySpecStub) -> None:
        client.app.state.buvis_token = "correct-token"

        with (
            patch("bim.commands.serve._routes.resolve_query_file") as mock_resolve,
            patch("bim.commands.serve._routes.parse_query_file") as mock_parse,
            patch("bim.commands.serve._routes.get_repo") as mock_repo,
            patch("bim.commands.serve._routes.get_evaluator") as mock_eval,
            patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
        ):
            mock_resolve.return_value = Path("/tmp/query.yaml")
            mock_parse.return_value = query_spec

            response = client.post(
                "/api/queries/example/exec",
                headers={"X-Buvis-Token": "wrong-token"},
            )

        assert response.status_code == 401
        mock_resolve.assert_not_called()
        mock_repo.assert_not_called()
        mock_eval.assert_not_called()
        mock_use_case_cls.assert_not_called()

    def test_exec_adhoc_source_directory_outside_vault_returns_403(
        self, client: TestClient, query_spec: QuerySpecStub
    ) -> None:
        client.app.state.buvis_token = "test-token"
        query_spec.source.directory = "/etc"

        with (
            patch("bim.commands.serve._routes.parse_query_spec") as mock_parse,
            patch("bim.commands.serve._routes.get_repo") as mock_repo,
            patch("bim.commands.serve._routes.get_evaluator") as mock_eval,
            patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
        ):
            mock_parse.return_value = query_spec

            response = client.post(
                "/api/queries/_adhoc",
                json={"spec": {"source": {"directory": "/etc"}}},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 403
        mock_repo.assert_not_called()
        mock_eval.assert_not_called()
        mock_use_case_cls.assert_not_called()

    def test_exec_adhoc_lookup_directory_outside_vault_returns_403(
        self, client: TestClient, query_spec: QuerySpecStub
    ) -> None:
        client.app.state.buvis_token = "test-token"
        query_spec.lookups = [LookupSpec(source=SourceSpec(directory="/etc"))]

        with (
            patch("bim.commands.serve._routes.parse_query_spec") as mock_parse,
            patch("bim.commands.serve._routes.get_repo") as mock_repo,
            patch("bim.commands.serve._routes.get_evaluator") as mock_eval,
            patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
        ):
            mock_parse.return_value = query_spec

            response = client.post(
                "/api/queries/_adhoc",
                json={"spec": {"source": {}, "lookups": [{"source": {"directory": "/etc"}}]}},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 403
        mock_repo.assert_not_called()
        mock_eval.assert_not_called()
        mock_use_case_cls.assert_not_called()

    def test_exec_adhoc_with_in_vault_source_directory_returns_200(
        self, client: TestClient, query_spec: QuerySpecStub, tmp_path: Path
    ) -> None:
        client.app.state.buvis_token = "test-token"
        in_vault_dir = str(tmp_path / "zettels")
        query_spec.source.directory = in_vault_dir

        with (
            patch("bim.commands.serve._routes.parse_query_spec") as mock_parse,
            patch("bim.commands.serve._routes.get_repo") as mock_repo,
            patch("bim.commands.serve._routes.get_evaluator") as mock_eval,
            patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
        ):
            repo = MagicMock()
            evaluator = MagicMock()
            use_case = MagicMock()
            mock_repo.return_value = repo
            mock_eval.return_value = evaluator
            mock_use_case_cls.return_value = use_case
            use_case.execute.return_value = [{"title": "Z1"}]
            mock_parse.return_value = query_spec

            response = client.post(
                "/api/queries/_adhoc",
                json={"spec": {"source": {"directory": in_vault_dir}}},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 200
        body = response.json()
        assert body["count"] == 1
        assert query_spec.source.directory == in_vault_dir

    def test_exec_adhoc_without_source_directory_returns_200_and_uses_default_directory(
        self, client: TestClient, query_spec: QuerySpecStub, tmp_path: Path
    ) -> None:
        client.app.state.buvis_token = "test-token"
        query_spec.source.directory = None

        with (
            patch("bim.commands.serve._routes.parse_query_spec") as mock_parse,
            patch("bim.commands.serve._routes.get_repo") as mock_repo,
            patch("bim.commands.serve._routes.get_evaluator") as mock_eval,
            patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
        ):
            repo = MagicMock()
            evaluator = MagicMock()
            use_case = MagicMock()
            mock_repo.return_value = repo
            mock_eval.return_value = evaluator
            mock_use_case_cls.return_value = use_case
            use_case.execute.return_value = [{"title": "Z1"}]
            mock_parse.return_value = query_spec

            response = client.post(
                "/api/queries/_adhoc",
                json={"spec": {"source": {}}},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 200
        body = response.json()
        assert body["count"] == 1
        assert query_spec.source.directory == str(tmp_path / "zettels")


def _exec_rows(client: TestClient, query_spec: QuerySpecStub, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    with (
        patch("bim.commands.serve._routes.resolve_query_file", return_value=Path("/tmp/query.yaml")),
        patch("bim.commands.serve._routes.parse_query_file", return_value=query_spec),
        patch("bim.commands.serve._routes.get_repo"),
        patch("bim.commands.serve._routes.get_evaluator"),
        patch("bim.commands.serve._routes.QueryZettelsUseCase") as mock_use_case_cls,
    ):
        mock_use_case_cls.return_value.execute.return_value = rows
        response = client.post(
            "/api/queries/example/exec",
            headers={"X-Buvis-Token": client.app.state.buvis_token},
        )
    assert response.status_code == 200
    return response.json()["rows"]


def _zettel_metadata(client: TestClient, tmp_path: Path, metadata: dict[str, Any]) -> dict[str, Any]:
    return _zettel_body(client, tmp_path, metadata, {})["metadata"]


def _zettel_body(
    client: TestClient, tmp_path: Path, metadata: dict[str, Any], reference: dict[str, Any]
) -> dict[str, Any]:
    data = SimpleNamespace(metadata=metadata, reference=reference, sections=[], file_path="note.md")
    repo = MagicMock()
    repo.find_by_location.return_value.get_data.return_value = data
    with (
        patch("pathlib.Path.is_file", return_value=True),
        patch("bim.commands.serve._routes.get_repo", return_value=repo),
    ):
        response = client.get(f"/api/zettels/{tmp_path / 'zettels' / 'note.md'}")
    assert response.status_code == 200
    return response.json()


def _note(title: str, when: datetime) -> Zettel:
    data = ZettelData()
    data.metadata.update({"id": title, "title": title, "date": when})
    data.file_path = f"/notes/{title}.md"
    return Zettel(data, from_rust=True)


def _post_query(
    client: TestClient, route: str, spec: Any, repo: MagicMock, rows: list[dict[str, Any]] | Exception | None
) -> Any:
    """POST one query to the named route; `rows`, when given, replaces the use case output (or its error)."""
    with ExitStack() as stack:
        stack.enter_context(patch("bim.commands.serve._routes.get_repo", return_value=repo))
        stack.enter_context(patch("bim.commands.serve._routes.get_evaluator", return_value=python_eval))
        if isinstance(rows, Exception):
            use_case_cls = stack.enter_context(patch("bim.commands.serve._routes.QueryZettelsUseCase"))
            use_case_cls.return_value.execute.side_effect = rows
        elif rows is not None:
            use_case_cls = stack.enter_context(patch("bim.commands.serve._routes.QueryZettelsUseCase"))
            use_case_cls.return_value.execute.return_value = rows
        headers = {"X-Buvis-Token": client.app.state.buvis_token}
        if route == "adhoc":
            stack.enter_context(patch("bim.commands.serve._routes.parse_query_spec", return_value=spec))
            return client.post("/api/queries/_adhoc", json={"spec": {"source": {}}}, headers=headers)
        resolved = Path("/tmp/query.yaml")
        stack.enter_context(patch("bim.commands.serve._routes.resolve_query_file", return_value=resolved))
        stack.enter_context(patch("bim.commands.serve._routes.parse_query_file", return_value=spec))
        return client.post("/api/queries/example/exec", headers=headers)


def _post_dates(client: TestClient, route: str, source: str, query_spec: QuerySpecStub, *whens: datetime) -> Any:
    """POST a query whose notes n0, n1, ... carry the given dates, from raw rows or from a real use case."""
    if source == "rows":
        rows = [{"title": f"n{i}", "date": when} for i, when in enumerate(whens)]
        return _post_query(client, route, query_spec, MagicMock(), rows)
    repo = MagicMock()
    repo.find_all.return_value = [_note(f"n{i}", when) for i, when in enumerate(whens)]
    spec = QuerySpec(
        source=QuerySource(directory=None), columns=[QueryColumn(field="title"), QueryColumn(field="date")]
    )
    return _post_query(client, route, spec, repo, None)


def _served_dates(response: Any) -> dict[str, str]:
    assert response.status_code == 200
    return {row["title"]: row["date"] for row in response.json()["rows"]}


def _shown(when: datetime) -> str:
    """The text serve must show for `when` in the configured zone."""
    return to_naive_timezone(when).isoformat()


class TestServeConfiguredZone:
    def test_serve_serializes_configured_calendar_date(
        self, client: TestClient, query_spec: QuerySpecStub, tmp_path: Path
    ) -> None:
        rows = [
            {"title": "a-date-only", "date": DATE_ONLY_UTC, "due": date(2026, 12, 1)},
            {"title": "b-late-evening", "date": LATE_EVENING_UTC, "due": date(2026, 12, 2)},
        ]

        served = _exec_rows(client, query_spec, rows)

        assert [row["title"] for row in served] == ["a-date-only", "b-late-evening"]
        assert [row["date"] for row in served] == ["2026-12-01T00:00:00+01:00", "2026-12-02T00:30:00+01:00"]
        # A pure date stays a plain calendar date, no time or offset added.
        assert [row["due"] for row in served] == ["2026-12-01", "2026-12-02"]
        assert _exec_rows(client, query_spec, []) == []

        metadata = _zettel_metadata(
            client, tmp_path, {"title": "Note", "date": LATE_EVENING_UTC, "due": date(2026, 12, 1)}
        )
        assert metadata == {"title": "Note", "date": "2026-12-02T00:30:00+01:00", "due": "2026-12-01"}

        set_naive_timezone("America/Chicago")

        served = _exec_rows(client, query_spec, rows)
        assert [row["date"] for row in served] == ["2026-11-30T17:00:00-06:00", "2026-12-01T17:30:00-06:00"]
        assert [row["due"] for row in served] == ["2026-12-01", "2026-12-02"]
        metadata = _zettel_metadata(client, tmp_path, {"date": DATE_ONLY_UTC})
        assert metadata == {"date": "2026-11-30T17:00:00-06:00"}

    def test_serve_rows_convert_every_datetime_key_to_configured_zone(
        self, client: TestClient, query_spec: QuerySpecStub
    ) -> None:
        precise = datetime(2026, 12, 1, 23, 30, 15, 123456, tzinfo=timezone.utc)
        rows = [{"modified": LATE_EVENING_UTC, "summer": SUMMER_UTC, "drafted": NAIVE_MIDNIGHT, "stamped": precise}]

        served = _exec_rows(client, query_spec, rows)

        assert served == [
            {
                "modified": "2026-12-02T00:30:00+01:00",
                # Summer instant uses the DST offset.
                "summer": "2026-07-02T00:30:00+02:00",
                # A naive value keeps its wall clock and gains the configured zone.
                "drafted": "2026-12-01T00:00:00+01:00",
                "stamped": "2026-12-02T00:30:15.123456+01:00",
            }
        ]

        set_naive_timezone("America/Chicago")

        served = _exec_rows(client, query_spec, rows)
        assert served == [
            {
                "modified": "2026-12-01T17:30:00-06:00",
                "summer": "2026-07-01T17:30:00-05:00",
                "drafted": "2026-12-01T00:00:00-06:00",
                "stamped": "2026-12-01T17:30:15.123456-06:00",
            }
        ]

    def test_serve_zettel_converts_every_datetime_key_to_configured_zone(
        self, client: TestClient, tmp_path: Path
    ) -> None:
        metadata = {"modified": LATE_EVENING_UTC, "summer": SUMMER_UTC, "drafted": NAIVE_MIDNIGHT}
        reference = {"reviewed": LATE_EVENING_UTC, "seen": SUMMER_UTC}

        body = _zettel_body(client, tmp_path, metadata, reference)

        assert body["metadata"] == {
            "modified": "2026-12-02T00:30:00+01:00",
            "summer": "2026-07-02T00:30:00+02:00",
            "drafted": "2026-12-01T00:00:00+01:00",
        }
        assert body["reference"] == {"reviewed": "2026-12-02T00:30:00+01:00", "seen": "2026-07-02T00:30:00+02:00"}

        set_naive_timezone("America/Chicago")

        body = _zettel_body(client, tmp_path, metadata, reference)
        assert body["metadata"]["drafted"] == "2026-12-01T00:00:00-06:00"
        assert body["reference"] == {"reviewed": "2026-12-01T17:30:00-06:00", "seen": "2026-07-01T17:30:00-05:00"}

    def test_serve_converts_nested_datetimes_to_configured_zone(
        self, client: TestClient, query_spec: QuerySpecStub, tmp_path: Path
    ) -> None:
        rows = [
            {
                "title": "n",
                "reviews": [LATE_EVENING_UTC, date(2026, 12, 1)],
                "log": {"seen": SUMMER_UTC},
                "pair": (LATE_EVENING_UTC, "x"),
            }
        ]

        assert _exec_rows(client, query_spec, rows) == [
            {
                "title": "n",
                "reviews": ["2026-12-02T00:30:00+01:00", "2026-12-01"],
                "log": {"seen": "2026-07-02T00:30:00+02:00"},
                "pair": ["2026-12-02T00:30:00+01:00", "x"],
            }
        ]
        assert _zettel_metadata(client, tmp_path, {"reviews": [LATE_EVENING_UTC]}) == {
            "reviews": ["2026-12-02T00:30:00+01:00"]
        }

        set_naive_timezone("America/Chicago")

        assert _zettel_metadata(client, tmp_path, {"reviews": [LATE_EVENING_UTC]}) == {
            "reviews": ["2026-12-01T17:30:00-06:00"]
        }

    @pytest.mark.parametrize("route", ["exec", "adhoc"])
    @pytest.mark.parametrize("source", ["use-case", "rows"])
    @DATE_RANGE
    def test_serve_query_date_range_returns_422(
        self,
        client: TestClient,
        query_spec: QuerySpecStub,
        zone: str,
        other_zone: str,
        value: datetime,
        near: datetime,
        message: str,
        source: str,
        route: str,
    ) -> None:
        set_naive_timezone(zone)
        shown_near = _shown(near)
        for whens in [(value,), (near, value)]:
            failed = _post_dates(client, route, source, query_spec, *whens)
            # The whole response fails: no rows from the in-range note leak out.
            assert (failed.status_code, failed.json()) == (422, {"detail": message})
        ok = _post_dates(client, route, source, query_spec, near, near)
        assert _served_dates(ok) == {"n0": shown_near, "n1": shown_near}
        if source == "rows":
            # A lookup column holds a list per row; an out-of-range date inside it fails the response too.
            listed = [{"title": "n0", "dates": [near, value]}]
            failed = _post_query(client, route, query_spec, MagicMock(), listed)
            assert (failed.status_code, failed.json()) == (422, {"detail": message})
            ok = _post_query(client, route, query_spec, MagicMock(), [{"title": "n0", "dates": [near, near]}])
            assert (ok.status_code, ok.json()["rows"]) == (200, [{"title": "n0", "dates": [shown_near] * 2}])
        # The same instant fits in another zone, so the configured zone decides.
        set_naive_timezone(other_zone)
        expected = {"n0": _shown(near), "n1": _shown(value)}
        assert _served_dates(_post_dates(client, route, source, query_spec, near, value)) == expected

    @pytest.mark.parametrize("route", ["exec", "adhoc"])
    @pytest.mark.parametrize("source", ["use-case", "rows"])
    @pytest.mark.parametrize("error", [TypeError("not a date"), KeyError("unrelated")], ids=["type", "key"])
    def test_serve_query_date_range_handling_lets_other_errors_raise(
        self, client: TestClient, query_spec: QuerySpecStub, error: Exception, source: str, route: str
    ) -> None:
        repo = MagicMock()
        spec: Any = query_spec
        rows: Exception | None = error
        if source == "use-case":
            repo.find_all.side_effect = error
            spec = QuerySpec(source=QuerySource(directory=None), columns=[QueryColumn(field="title")])
            rows = None

        # Only a ValueError becomes a 422; a real bug still raises instead of a 422 with its message.
        with pytest.raises(type(error)):
            _post_query(client, route, spec, repo, rows)
