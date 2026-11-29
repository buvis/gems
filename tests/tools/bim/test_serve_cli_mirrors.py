from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

pytest.importorskip("fastapi")

from bim.serve_cli import serve
from click.testing import CliRunner


class TestServeCliMirrors:
    def test_serve_hands_configured_mirror_roots_to_the_server(self, tmp_path: Path) -> None:
        settings = MagicMock(
            path_zettelkasten=str(tmp_path / "zettels"),
            path_archive=str(tmp_path / "archive"),
            path_projects=str(tmp_path / "projects"),
            path_daily=str(tmp_path / "daily"),
            path_articles=str(tmp_path / "articles"),
            doc=None,
            adapters={},
            mirrors={"git": str(tmp_path / "git"), "lab": None},
            mirror_articles_root="lab",
        )

        with (
            patch("bim.serve_cli.get_settings", return_value=settings),
            patch("bim.commands.serve.serve.CommandServe") as mock_serve,
        ):
            result = CliRunner().invoke(serve, ["--no-browser"], catch_exceptions=False)

        assert result.exit_code == 0
        params = mock_serve.call_args.kwargs["params"]
        assert params.mirrors == {"git": str(tmp_path / "git"), "lab": None}
        assert params.mirror_articles_root == "lab"
        mock_serve.return_value.execute.assert_called_once_with()


def _params_for(tmp_path: Path, *, path_articles: str, path_archive: str) -> object:
    settings = MagicMock(
        path_zettelkasten=str(tmp_path / "zettels"),
        path_archive=path_archive,
        path_projects=str(tmp_path / "projects"),
        path_daily=str(tmp_path / "daily"),
        path_articles=path_articles,
        doc=None,
        adapters={},
        mirrors={},
        mirror_articles_root=None,
    )
    with (
        patch("bim.serve_cli.get_settings", return_value=settings),
        patch("bim.commands.serve.serve.CommandServe") as mock_serve,
    ):
        result = CliRunner().invoke(serve, ["--no-browser"], catch_exceptions=False)

    assert result.exit_code == 0
    return mock_serve.call_args.kwargs["params"]


class TestServeCliBlankRoots:
    def test_blank_path_articles_reaches_the_server_as_none(self, tmp_path: Path) -> None:
        params = _params_for(tmp_path, path_articles="", path_archive=str(tmp_path / "archive"))

        assert params.path_articles is None
        assert params.archive_directory == str((tmp_path / "archive").resolve())

    def test_blank_path_archive_reaches_the_server_as_none(self, tmp_path: Path) -> None:
        params = _params_for(tmp_path, path_articles=str(tmp_path / "articles"), path_archive="")

        assert params.archive_directory is None
        assert params.path_articles == str(tmp_path / "articles")

    def test_both_blank_never_become_cwd_or_dot(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)

        params = _params_for(tmp_path, path_articles="", path_archive="")

        assert params.path_articles is None
        assert params.archive_directory is None

    def test_non_blank_roots_are_expanded_and_archive_is_resolved(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("HOME", str(tmp_path))

        params = _params_for(tmp_path, path_articles="~/legacy", path_archive="~/arch/../arch2")

        assert params.path_articles == str(tmp_path / "legacy")
        assert params.archive_directory == str((tmp_path / "arch2").resolve())
