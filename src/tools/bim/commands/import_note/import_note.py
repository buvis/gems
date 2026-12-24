from __future__ import annotations

from os.path import samestat
from pathlib import Path
from typing import TYPE_CHECKING

from buvis.pybase.filesystem import atomic_write_text
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel import ReadZettelUseCase
from buvis.pybase.zettel.application.use_cases.print_zettel_use_case import PrintZettelUseCase

from bim.params.import_note import ImportNoteParams

if TYPE_CHECKING:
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

        unreadable_paths, in_place_paths = self._scan_protected_inputs()
        written_paths: set[Path] = set()
        for path in self.params.paths:
            msgs, warns, count = self._import_path(path, unreadable_paths, in_place_paths, written_paths)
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

    def _scan_protected_inputs(self) -> tuple[set[Path], set[Path]]:
        """Find inputs a forced batch must not overwrite, before anything is written.

        Returns:
            Unreadable inputs, and inputs that already sit at their own destination.
        """
        unreadable_paths: set[Path] = set()
        in_place_paths: set[Path] = set()
        if not self.params.force:
            return unreadable_paths, in_place_paths
        reader = ReadZettelUseCase(self.repo)
        for path in self.params.paths:
            if not path.is_file():
                continue
            try:
                note = reader.execute(str(path))
            except (OSError, ValueError):
                unreadable_paths.add(path)
                continue
            try:
                if note.id is not None and path.samefile(self.path_zettelkasten / f"{note.id}.md"):
                    in_place_paths.add(path)
            except OSError:
                pass  # _get_destination_warning reports it for this path
        return unreadable_paths, in_place_paths

    def _import_path(
        self, path: Path, unreadable_paths: set[Path], in_place_paths: set[Path], written_paths: set[Path]
    ) -> tuple[list[str], list[str], int]:
        if not path.is_file():
            return [], [f"{path} doesn't exist"], 0

        reader = ReadZettelUseCase(self.repo)
        try:
            note = reader.execute(str(path))
        except (OSError, ValueError) as exc:
            return [], [f"{path.name}: {exc}"], 0

        if note.type == "project":
            note.data.metadata["resources"] = f"[project resources]({path.parent.resolve().as_uri()})"

        if self.params.tags is not None:
            note.tags = self.params.tags

        if note.id is None:
            return [], [f"Note at {path} has no ID, skipping"], 0

        path_output = self.path_zettelkasten / f"{note.id}.md"
        warning = self._get_destination_warning(path, path_output, unreadable_paths, in_place_paths, written_paths)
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
        in_place_paths: set[Path],
        written_paths: set[Path],
    ) -> str | None:
        try:
            resolved_output = path_output.resolve()
            resolved_source = path.resolve()
            try:
                output_stat = path_output.stat()
            except FileNotFoundError:
                output_stat = None
            protected = output_stat is not None and any(
                samestat(output_stat, skipped.stat()) for skipped in unreadable_paths
            )
            is_input = output_stat is not None and any(samestat(output_stat, kept.stat()) for kept in in_place_paths)
            is_written = output_stat is not None and any(samestat(output_stat, done.stat()) for done in written_paths)
            same_file = resolved_source == resolved_output or (
                output_stat is not None and samestat(output_stat, path.stat())
            )
        except (OSError, RuntimeError) as exc:
            return f"{path.name}: {exc}"
        if same_file:
            return f"{path.name} is already at its import destination and is left unchanged"
        if is_written:
            return f"{path_output.name} was already written by this import; not overwritten by {path.name}"
        if is_input:
            return (
                f"{path_output.name} is an input of this import and is left unchanged; not overwritten by {path.name}"
            )
        if protected or (path_output.is_file() and not self.params.force):
            return (
                f"{path_output.name} was skipped as unreadable and is left unchanged; not overwritten by {path.name}"
                if protected
                else f"{path_output} already exists"
            )
        return None
