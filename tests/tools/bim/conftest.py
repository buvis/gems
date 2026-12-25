from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest

from tests.tools.bim.unreadable_note_helpers import HAS_RUST

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tests.tools.bim.create_note_helpers import ScratchVault


@pytest.fixture(params=["rust", "python"])
def parser(request: pytest.FixtureRequest) -> Iterator[str]:
    """Run a test once with the Rust parser and once with the pure-Python one."""
    from buvis.pybase.zettel.infrastructure.formatting.markdown_zettel_formatter import markdown_zettel_formatter
    from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository import markdown_zettel_repository

    if request.param == "python":
        with patch(HAS_RUST, False), patch.object(markdown_zettel_formatter, "_HAS_RUST", False):
            yield "python"
    else:
        pytest.importorskip("buvis.pybase.zettel._core")
        assert markdown_zettel_repository._HAS_RUST
        assert markdown_zettel_formatter._HAS_RUST
        yield "rust"


MINIMAL_ZETTEL = """\
---
title: Original Title
type: note
tags:
  - alpha
  - beta
processed: false
publish: false
---

## Content

Some body text.
"""


@pytest.fixture
def minimal_zettel() -> str:
    return MINIMAL_ZETTEL


@pytest.fixture
def client(tmp_path: Path):
    """A ``TestClient`` for the bim serve app, shared across the ``test_serve_*``
    modules. Imports are local to the fixture so this conftest stays importable
    even when ``fastapi``/``httpx`` (the ``bim-web`` extra) are not installed;
    each consuming test module guards itself with its own
    ``pytest.importorskip`` calls."""
    from bim.commands.serve._app import create_app
    from starlette.testclient import TestClient

    zettels_dir = tmp_path / "zettels"
    zettels_dir.mkdir()
    with (
        patch("bim.commands.serve._app.start_watcher", new_callable=AsyncMock),
        patch("bim.commands.serve._app.stop_watcher", new_callable=AsyncMock),
    ):
        app = create_app(default_directory=str(zettels_dir), archive_directory="archive")
        with TestClient(app, base_url="http://127.0.0.1") as test_client:
            yield test_client


@pytest.fixture
def scratch_vault(tmp_path: Path) -> ScratchVault:
    from tests.tools.bim.create_note_helpers import scratch_vault as make_vault

    return make_vault(tmp_path)
