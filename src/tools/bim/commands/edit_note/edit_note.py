from __future__ import annotations

from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.application.use_cases.update_zettel_use_case import UpdateZettelUseCase

from bim.params.edit_note import EditNoteParams
from bim.shared.note_files import note_file_problem

if TYPE_CHECKING:
    from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelRepository


class CommandEditNote:
    def __init__(
        self,
        params: EditNoteParams,
        repo: ZettelRepository,
    ) -> None:
        self.params = params
        self.repo = repo

    def execute(self) -> CommandResult:
        if self.params.changes is None:
            return CommandResult(success=False, error="No changes provided")

        results: list[str] = []
        warnings: list[str] = []
        use_case = UpdateZettelUseCase(self.repo)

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
                use_case.execute(zettel, self.params.changes, self.params.target)
            except (OSError, ValueError) as exc:
                warnings.append(f"{path.name}: {exc}")
                continue
            results.append(f"Updated {path.name}")

        if not results:
            error = "\n".join(warnings) if warnings else "No notes updated"
            return CommandResult(success=False, error=error, warnings=warnings)

        return CommandResult(
            success=True,
            output="\n".join(results),
            warnings=warnings,
            metadata={"updated_count": len(results)},
        )
