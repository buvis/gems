from __future__ import annotations

from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.application.use_cases.print_zettel_use_case import PrintZettelUseCase

from bim.params.show_note import ShowNoteParams
from bim.shared.note_files import note_file_problem

if TYPE_CHECKING:
    from buvis.pybase.zettel.domain.interfaces.zettel_formatter import ZettelFormatter
    from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelRepository


class CommandShowNote:
    def __init__(
        self,
        params: ShowNoteParams,
        repo: ZettelRepository,
        formatter: ZettelFormatter,
    ) -> None:
        self.params = params
        self.repo = repo
        self.formatter = formatter

    def execute(self) -> CommandResult:
        results: list[str] = []
        warnings: list[str] = []
        use_case = PrintZettelUseCase(self.formatter)

        for path in self.params.paths:
            if (problem := note_file_problem(path)) is not None:
                warnings.append(problem)
                continue

            try:
                zettel = self.repo.find_by_location(str(path))
            except (OSError, ValueError) as exc:  # unreadable file or front matter, e.g. not UTF-8
                warnings.append(f"{path.name}: {exc}")
                continue
            try:
                results.append(use_case.execute(zettel.get_data()))
            except ValueError as exc:
                warnings.append(f"{path.name}: {exc}")

        if not results:
            return CommandResult(success=False, error="\n".join(warnings), warnings=warnings)

        return CommandResult(
            success=True,
            output="\n---\n".join(results),
            warnings=warnings,
            metadata={"count": len(results)},
        )
