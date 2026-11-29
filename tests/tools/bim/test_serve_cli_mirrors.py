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
