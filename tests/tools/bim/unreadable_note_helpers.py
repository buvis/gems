"""Shared pieces of the unreadable-note batch tests (PRD 00260, 00264, 00265)."""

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

# Valid UTF-8 whose front matter does not parse: the loader raises ValueError (PRD 00265 reproduction).
MALFORMED_BYTES = b"---\nid: [1\ntitle: x\n---\n\n# X\n\nBody.\n"
# A second malformed note with a different parse error, so a hardcoded message cannot pass.
MALFORMED_OTHER_BYTES = b"---\nid: 1\ntitle: [x\n---\n\n# Y\n"

READ_ERRORS = [
    pytest.param(OSError("denied"), id="oserror"),
    pytest.param(UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"), id="unicode"),
]


# Load errors outside the skip contract (OSError, ValueError): each must escape the batch.
FOREIGN_LOAD_ERRORS = [
    pytest.param(RuntimeError("x"), id="runtime"),
    pytest.param(TypeError("x"), id="type"),
    pytest.param(KeyError("x"), id="key"),
    pytest.param(KeyboardInterrupt(), id="keyboard-interrupt"),
    pytest.param(AttributeError("x"), id="attribute"),
    pytest.param(ZeroDivisionError("x"), id="zero-division"),
    pytest.param(AssertionError("x"), id="assertion"),
]


def fail_on_b(exc: BaseException) -> Any:
    """Return a ``find_by_location`` replacement that raises ``exc`` for ``b.md`` only."""
    original = MarkdownZettelRepository.find_by_location

    def find_by_location(self: MarkdownZettelRepository, location: Any, *args: Any, **kwargs: Any) -> Any:
        if Path(str(location)).name == "b.md":
            raise exc
        return original(self, location, *args, **kwargs)

    return find_by_location


def load_error(path: Path) -> str:
    """Return the message the active loader backend raises for the malformed note at ``path``."""
    with pytest.raises(ValueError, match=r"^Failed to parse metadata: ") as raised:
        MarkdownZettelRepository().find_by_location(str(path))
    return str(raised.value)
