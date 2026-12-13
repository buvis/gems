"""Shared pieces of the unreadable-note batch tests (PRD 00260, 00264)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)

HAS_RUST = (
    "buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository._HAS_RUST"
)

BAD_BYTES = b"---\nid: 1\n---\n\xff\xfe bad\n"

READ_ERRORS = [
    pytest.param(OSError("denied"), id="oserror"),
    pytest.param(UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"), id="unicode"),
]


def fail_on_b(exc: Exception) -> Any:
    """Return a ``find_by_location`` replacement that raises ``exc`` for ``b.md`` only."""
    original = MarkdownZettelRepository.find_by_location

    def find_by_location(self: MarkdownZettelRepository, location: Any, *args: Any, **kwargs: Any) -> Any:
        if Path(str(location)).name == "b.md":
            raise exc
        return original(self, location, *args, **kwargs)

    return find_by_location
