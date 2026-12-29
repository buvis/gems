from __future__ import annotations

from typing import TYPE_CHECKING

from buvis.pybase.filesystem import atomic_write_text
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel import ReadZettelUseCase
from buvis.pybase.zettel.application.use_cases.print_zettel_use_case import PrintZettelUseCase

from bim.params.format_note import FormatNoteParams
from bim.shared.note_files import note_file_problem

if TYPE_CHECKING:
    from pathlib import Path

    from buvis.pybase.zettel.domain.interfaces.zettel_formatter import ZettelFormatter
    from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelRepository


class CommandFormatNote:
    def __init__(
        self,
        params: FormatNoteParams,
        repo: ZettelRepository,
        formatter: ZettelFormatter,
    ) -> None:
        self.params = params
        self.repo = repo
        self.formatter = formatter

    def _format_many(self, reader: ReadZettelUseCase, printer: PrintZettelUseCase) -> CommandResult:
        """Format every path, skipping missing or unreadable notes with a warning."""
        warnings: list[str] = []
        formatted_count = 0
        for path in self.params.paths:
            if (problem := note_file_problem(path)) is not None:
                warnings.append(problem)
                continue
            try:
                zettel = reader.execute(str(path))
            except (OSError, ValueError) as exc:  # unreadable file or front matter, e.g. not UTF-8
                warnings.append(f"{path.name}: {exc}")
                continue
            try:
                formatted_content = printer.execute(zettel.get_data())
            except ValueError as exc:
                warnings.append(f"{path.name}: {exc}")
                continue
            atomic_write_text(path, formatted_content)
            formatted_count += 1
        return CommandResult(
            success=True,
            metadata={"formatted_count": formatted_count},
            warnings=warnings,
        )

    def execute(self) -> CommandResult:
        reader = ReadZettelUseCase(self.repo)
        printer = PrintZettelUseCase(self.formatter)
        path_output = self.params.path_output.resolve() if self.params.path_output else None

        if len(self.params.paths) > 1:
            return self._format_many(reader, printer)

        path = self.params.paths[0]
        if (problem := note_file_problem(path)) is not None:
            return CommandResult(success=False, error=problem)

        try:
            original_content = path.read_text(encoding="utf-8")
            zettel = reader.execute(str(path))
        except (OSError, ValueError) as exc:  # unreadable file or front matter, e.g. not UTF-8
            return CommandResult(success=False, error=f"{path.name}: {exc}")
        try:
            formatted_content = printer.execute(zettel.get_data())
        except ValueError as exc:
            return CommandResult(success=False, error=str(exc))

        if path_output:
            return _write_output(path_output, formatted_content)

        return CommandResult(
            success=True,
            output=formatted_content,
            metadata={"original": original_content},
        )


def _write_output(path_output: Path, formatted_content: str) -> CommandResult:
    try:
        atomic_write_text(path_output, formatted_content)
    except OSError as exc:
        return CommandResult(
            success=False,
            error=f"An error occurred while writing to the file: {exc}",
        )
    except UnicodeEncodeError:
        return CommandResult(
            success=False,
            error="The text could not be encoded with UTF-8",
        )
    return CommandResult(success=True, metadata={"written_to": str(path_output)})
