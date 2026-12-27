from __future__ import annotations

from pathlib import Path
from typing import Any

from buvis.pybase.adapters import console
from buvis.pybase.configuration import GlobalSettings
from buvis.pybase.filesystem import atomic_write_text
from rich.markup import escape

from bim.shared.note_files import note_file_problem


def resolve_output_path(
    note: Any,
    path_output: Path,
    path_note: Path,
    path_zettelkasten: Path,
) -> Path:
    overwrite_confirmed = False

    while path_output.is_file() and not overwrite_confirmed:
        console.failure(f"{path_output} already exists")
        console.nl()
        try:
            content = path_output.read_text(encoding="utf-8")
        except (OSError, ValueError) as exc:
            console.failure(escape(f"{path_output.name}: {exc}"))
            console.panic(escape(f"Can't import {path_note}"))
            return path_output
        console.print(content, mode="raw")
        console.nl()
        overwrite_file = console.confirm("Overwrite file?")

        if overwrite_file:
            overwrite_confirmed = True
        else:
            alternative_note_id = (note.id or 0) + 1
            alternative_path_output = path_zettelkasten / f"{alternative_note_id}.md"

            while alternative_path_output.is_file():
                alternative_note_id += 1
                alternative_path_output = path_zettelkasten / f"{alternative_note_id}.md"

            accept_alternative_id = console.confirm(
                f"Change ID to {alternative_note_id}?",
            )

            if accept_alternative_id:
                path_output = alternative_path_output
                note.data.metadata["id"] = alternative_note_id
            else:
                console.panic(f"Can't import {path_note}")
                return path_output

    return path_output


def interactive_import(path_note: Path, path_zettelkasten: Path, global_settings: GlobalSettings) -> bool:
    """Import one note after confirmation; return False if the path is not a file or the note has no ID."""
    source = _read_import_source(path_note)
    if isinstance(source, bool):
        return source
    original_content, note = source

    from buvis.pybase.zettel.application.use_cases.print_zettel_use_case import PrintZettelUseCase

    from bim.dependencies import get_formatter

    path_output = _resolve_import_destination(path_note, path_zettelkasten, note)
    if path_output is None:
        return True
    try:
        formatted_content = PrintZettelUseCase(get_formatter()).execute(note.get_data())
    except ValueError as exc:
        console.failure(escape(str(exc)))
        return True
    _, _, markdown_content = formatted_content.partition("\n---\n")

    if not _confirm_import(original_content, formatted_content):
        return True

    requested_output = path_output
    path_output = resolve_output_path(note, path_output, path_note, path_zettelkasten)
    if path_output != requested_output:  # a new id was accepted
        formatted_content = PrintZettelUseCase(get_formatter()).execute(note.get_data())

    if not note.tags and global_settings.ollama_model:
        formatted = _suggest_tags(note, markdown_content, global_settings.ollama_model, global_settings.ollama_url)
        if formatted is None:
            return True
        formatted_content = formatted

    atomic_write_text(path_output, formatted_content)
    console.success(f"Note imported as {path_output}")
    remove_file = console.confirm("Do you want to remove the original?")

    if remove_file:
        path_note.unlink()
        console.success(f"{path_note} was removed")
    return True


def _read_import_source(path_note: Path) -> tuple[str, Any] | bool:
    """Return the file text and loaded note, or the import outcome after reporting why it stops."""
    if (problem := note_file_problem(path_note)) is not None:
        console.failure(escape(problem))
        return False
    try:
        original_content = path_note.read_text(encoding="utf-8")
        note = _load_note_for_import(path_note)
    except (OSError, ValueError) as exc:
        console.failure(escape(f"{path_note.name}: {exc}"))
        return True
    if note.id is None:
        console.failure(f"Note at {path_note} has no ID, skipping")
        return False
    return original_content, note


def _resolve_import_destination(path_note: Path, path_zettelkasten: Path, note: Any) -> Path | None:
    path_output = path_zettelkasten / f"{note.id}.md"
    try:
        same_path = path_note.resolve() == path_output.resolve()
        if not same_path:
            try:
                same_path = path_note.samefile(path_output)
            except FileNotFoundError:
                pass
    except (OSError, RuntimeError) as exc:
        console.warning(escape(f"{path_note.name}: {exc}"))
        return None
    if same_path:
        console.warning(escape(f"{path_note.name} is already at its import destination and is left unchanged"))
        return None
    return path_output


def _load_note_for_import(path_note: Path) -> Any:
    from buvis.pybase.zettel import ReadZettelUseCase

    from bim.dependencies import get_repo

    repo = get_repo()
    reader = ReadZettelUseCase(repo)
    note = reader.execute(str(path_note))

    if note.type == "project":
        note.data.metadata["resources"] = f"[project resources]({path_note.parent.resolve().as_uri()})"

    return note


def _confirm_import(original_content: str, formatted_content: str) -> bool:
    console.print_side_by_side(
        "Original",
        original_content,
        "Formatted",
        formatted_content,
        mode_left="raw",
        mode_right="raw",
    )
    console.nl()

    is_import_approved = console.confirm(
        "Check the resulting note and compare to original. Should I continue importing?"
    )

    if not is_import_approved:
        console.warning("Import cancelled by user")
        return False

    return True


def _suggest_tags(note: Any, markdown_content: str, ollama_model: str, ollama_url: str) -> str | None:
    from buvis.pybase.zettel.application.use_cases.print_zettel_use_case import PrintZettelUseCase

    from bim.dependencies import get_formatter
    from bim.shared.suggest_tags import suggest_tags

    console.nl()
    console.warning("There are no tags in this note. Suggesting via ollama...")
    console.nl()
    new_tags = []
    suggested = suggest_tags(
        markdown_content,
        ollama_model,
        ollama_url,
    )
    for suggested_tag in suggested:
        add_tag = console.confirm(f"Tag with '{suggested_tag}'?")
        if add_tag:
            new_tags.append(suggested_tag)
    note.tags = new_tags
    try:
        return PrintZettelUseCase(get_formatter()).execute(note.get_data())
    except ValueError as exc:
        console.failure(escape(str(exc)))
        return None
