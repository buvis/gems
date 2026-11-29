"""``bim tx validate``: run every mechanical check over the tiromex folder."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult

from bim.commands.tx.shared.validator import source_availability, validate_tiromex

if TYPE_CHECKING:
    from bim.commands.tx.shared.paths import TiromexPaths
    from bim.commands.tx.shared.validator import Diagnostic
    from bim.shared.mirrors import MirrorRoots


def _rows(diagnostics: list[Diagnostic]) -> list[dict[str, object]]:
    return [{"path": d.path, "rule": d.rule, "message": d.message, "line": d.line} for d in diagnostics]


class CommandTxValidate:
    """Validate the tiromex folder. ``as_json`` gives a machine-readable report.

    No errors give ``success=True``; any error gives ``success=False``. With
    ``mirrors``, each source is also resolved: an escape is an error, a root not
    on this host is an info notice, and a missing file is a warning.
    """

    def __init__(
        self,
        paths: TiromexPaths,
        *,
        as_json: bool = False,
        max_body_lines: int = 60,
        mirrors: MirrorRoots | None = None,
    ) -> None:
        self.paths = paths
        self.as_json = as_json
        self.max_body_lines = max_body_lines
        self.mirrors = mirrors

    def execute(self) -> CommandResult:
        """Validate and render the diagnostics as JSON or text."""
        errors = validate_tiromex(self.paths, max_body_lines=self.max_body_lines)
        notices: list[Diagnostic] = []
        if self.mirrors is not None:
            escapes, notices = source_availability(self.paths, self.mirrors)
            errors += escapes

        if self.as_json:
            payload: dict[str, object] = {"clean": not errors, "error_count": len(errors), "errors": _rows(errors)}
            if self.mirrors is not None:
                payload["notices"] = _rows(notices)
            output = json.dumps(payload, indent=2, sort_keys=True)
            return CommandResult(success=not errors, output=output, metadata={"error_count": len(errors)})

        info = [f"{n.path}: {n.message}" for n in notices if n.rule == "source-not-on-host"]
        warnings = [f"{n.path}: {n.message}" for n in notices if n.rule == "source-missing"]
        if not errors:
            return CommandResult(
                success=True, output=f"tiromex is clean: {self.paths.folder}", info=info, warnings=warnings
            )

        lines = [f"{e.path}: [{e.rule}] {e.message}" for e in errors]
        return CommandResult(
            success=False,
            error=f"{len(errors)} validation error(s):\n" + "\n".join(lines),
            metadata={"error_count": len(errors)},
            info=info,
            warnings=warnings,
        )
