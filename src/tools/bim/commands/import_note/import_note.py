from __future__ import annotations

from os.path import isfile, samestat
from pathlib import Path
from typing import TYPE_CHECKING

from buvis.pybase.filesystem import atomic_write_text
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel import ReadZettelUseCase
from buvis.pybase.zettel.application.use_cases.print_zettel_use_case import PrintZettelUseCase

from bim.params.import_note import ImportNoteParams
from bim.shared.note_files import note_file_problem

if TYPE_CHECKING:
    from os import stat_result

    from buvis.pybase.zettel.domain.interfaces.zettel_formatter import ZettelFormatter
    from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelRepository


class CommandImportNote:
    def __init__(
        self,
        params: ImportNoteParams,
        path_zettelkasten: Path,
        repo: ZettelRepository,
        formatter: ZettelFormatter,
    ) -> None:
        if not path_zettelkasten.is_dir():
            raise FileNotFoundError(f"Zettelkasten directory not found: {path_zettelkasten}")
        self.params = params
        self.path_zettelkasten = path_zettelkasten
        self.repo = repo
        self.formatter = formatter

    def execute(self) -> CommandResult:
        messages: list[str] = []
        warnings: list[str] = []
        imported_count = 0

        unreadable_paths = self._scan_unreadable_inputs()
        written_paths: set[Path] = set()
        for path in self.params.paths:
            msgs, warns, count = self._import_path(path, unreadable_paths, written_paths)
            messages.extend(msgs)
            warnings.extend(warns)
            imported_count += count

        if not messages and warnings:
            return CommandResult(success=False, error="\n".join(warnings), warnings=warnings)

        return CommandResult(
            success=True,
            output="\n".join(messages),
            warnings=warnings,
            metadata={"imported_count": imported_count},
        )

    def _scan_unreadable_inputs(self) -> set[Path]:
        """Find inputs a forced batch cannot read, before anything is written."""
        unreadable_paths: set[Path] = set()
        if not self.params.force:
            return unreadable_paths
        reader = ReadZettelUseCase(self.repo)
        for path in self.params.paths:
            if not isfile(path):
                continue
            try:
                reader.execute(str(path))
            except (OSError, ValueError):
                unreadable_paths.add(path)
        return unreadable_paths

    def _import_path(
        self,
        path: Path,
        unreadable_paths: set[Path],
        written_paths: set[Path],
    ) -> tuple[list[str], list[str], int]:
        if (problem := note_file_problem(path)) is not None:
            return [], [problem], 0

        # Read now, not in the pre-scan: the file may have changed since, and it may be removed below.
        try:
            note = ReadZettelUseCase(self.repo).execute(str(path))
        except (OSError, ValueError) as exc:
            return [], [f"{path.name}: {exc}"], 0

        if note.type == "project":
            note.data.metadata["resources"] = f"[project resources]({path.parent.resolve().as_uri()})"

        if self.params.tags is not None:
            note.tags = self.params.tags

        if note.id is None:
            return [], [f"Note at {path} has no ID, skipping"], 0

        path_output = self.path_zettelkasten / f"{note.id}.md"
        # Every listed input, whether or not an existence check succeeded for it.
        listed_paths = set(self.params.paths) if self.params.force else set()
        warning = self._get_destination_warning(path, path_output, unreadable_paths, listed_paths, written_paths)
        if warning is not None:
            return [], [warning], 0

        try:
            formatted = PrintZettelUseCase(self.formatter).execute(note.get_data())
        except ValueError as exc:
            return [], [f"{path.name}: {exc}"], 0
        atomic_write_text(path_output, formatted)
        written_paths.add(path_output)
        messages = [f"Imported {path.name} as {path_output.name}"]

        if self.params.remove_original:
            path.unlink()
            messages.append(f"Removed {path}")
        return messages, [], 1

    def _get_destination_warning(
        self,
        path: Path,
        path_output: Path,
        unreadable_paths: set[Path],
        listed_paths: set[Path],
        written_paths: set[Path],
    ) -> str | None:
        try:
            resolved_output = path_output.resolve()
            try:
                output_stat = path_output.stat()
            except FileNotFoundError:
                output_stat = None
            same_file = self._is_any_of(resolved_output, output_stat, {path})
            is_written = self._is_any_of(resolved_output, output_stat, written_paths)
            protected = self._is_any_of(resolved_output, output_stat, unreadable_paths)
            is_input = self._is_any_of(resolved_output, output_stat, listed_paths)
            # Without force nothing is pre-read, so an existing destination that is an input is read below.
            is_unforced_input = not self.params.force and self._is_any_of(
                resolved_output, output_stat, set(self.params.paths)
            )
        except (OSError, RuntimeError) as exc:
            return f"{path.name}: {exc}"
        if same_file:
            return f"{path.name} is already at its import destination and is left unchanged"
        if is_written:
            return f"{path_output.name} was already written by this import; not overwritten by {path.name}"
        if is_unforced_input and path_output.is_file():
            try:
                ReadZettelUseCase(self.repo).execute(str(path_output))
            except (OSError, ValueError):
                protected = True
        if protected or is_input:
            reason = "was skipped as unreadable" if protected else "is an input of this import"
            return f"{path_output.name} {reason} and is left unchanged; not overwritten by {path.name}"
        if path_output.is_file() and not self.params.force:
            return f"{path_output} already exists"
        return None

    @staticmethod
    def _is_any_of(resolved_output: Path, output_stat: stat_result | None, candidates: set[Path]) -> bool:
        """Tell whether the destination is one of the candidates, by resolved path or file identity.

        Raises:
            OSError: A candidate exists but its identity cannot be checked.
            RuntimeError: A candidate is a symlink loop (before Python 3.13) and the destination exists.
        """
        for candidate in candidates:
            try:
                resolved_candidate = candidate.resolve()
            except (OSError, RuntimeError):
                # A destination that does not exist cannot be this candidate, so there is nothing to protect.
                if output_stat is None:
                    continue
                raise
            if resolved_candidate == resolved_output:
                return True
            if output_stat is None:
                continue
            try:
                candidate_stat = candidate.stat()
            except (FileNotFoundError, NotADirectoryError):
                continue
            if samestat(output_stat, candidate_stat):
                return True
        return False
