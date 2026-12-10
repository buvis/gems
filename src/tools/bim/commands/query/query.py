from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.application.use_cases.query_zettels_use_case import QueryZettelsUseCase

from bim.params.query import QueryParams

if TYPE_CHECKING:
    from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelRepository

BUNDLED_QUERY_DIR = Path(__file__).parent


class CommandQuery:
    def __init__(
        self,
        params: QueryParams,
        repo: ZettelRepository,
        evaluator: Any,
    ) -> None:
        self.params = params
        self.repo = repo
        self.evaluator = evaluator

    def execute(self) -> CommandResult:
        spec = self.params.spec
        if spec.source.directory is None:
            spec.source.directory = self.params.default_directory

        directory = str(Path(spec.source.directory).expanduser().resolve())
        use_case = QueryZettelsUseCase(self.repo, self.evaluator)
        try:
            rows = use_case.execute(spec)
        except RuntimeError as exc:  # the Rust scanner reports a missing notes directory this way
            return CommandResult(
                success=False,
                error=f"{exc} (set path_zettelkasten or the query's source.directory)",
            )
        except ValueError as exc:  # query spec, expression, and date-range errors
            return CommandResult(success=False, error=str(exc))
        columns = list(rows[0].keys()) if rows else []

        return CommandResult(
            success=True,
            metadata={
                "rows": rows,
                "columns": columns,
                "count": len(rows),
                "directory": directory,
                "spec": spec,
            },
        )
