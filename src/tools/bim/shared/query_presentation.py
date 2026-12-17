from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

from buvis.pybase.adapters import console
from buvis.pybase.zettel.application.use_cases.query_zettels_use_case import QueryZettelsUseCase
from buvis.pybase.zettel.naive_timezone import get_naive_timezone
from rich.text import Text

from bim.commands.shared.os_open import open_in_os
from bim.dependencies import (
    format_query_csv,
    format_query_html,
    format_query_json,
    format_query_jsonl,
    format_query_kanban,
    format_query_markdown,
    format_query_pdf,
    format_query_table,
    get_cache_path,
)

if TYPE_CHECKING:
    from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelRepository

    from bim.settings import BimSettings


def present_query_result(  # noqa: PLR0913  # presentation dispatcher aggregates query context
    rows: list[dict[str, Any]],
    columns: list[str],
    spec: Any,
    *,
    tui: bool,
    edit: bool,
    archive_directory: str | None,
    directory: str,
    repo: ZettelRepository,
    evaluator: Any,
    bim_settings: BimSettings | None = None,
) -> None:
    output = spec.output
    refresh_proc = _start_cache_refresh(directory)
    use_case = QueryZettelsUseCase(repo, evaluator)

    try:
        if tui:
            _present_tui(rows, columns, output, archive_directory, bim_settings)
        else:
            _present_format(rows, columns, output)

        if edit:
            _fzf_edit(rows, columns)
    finally:
        _finish_refresh(refresh_proc, rows, use_case, spec)


def _present_tui(
    rows: list[dict[str, Any]],
    columns: list[str],
    output: Any,
    archive_directory: str | None,
    bim_settings: BimSettings | None = None,
) -> None:
    if output.format == "kanban":
        if not output.group_by:
            console.failure("kanban format requires output.group_by")
            return
        _run_kanban_tui(rows, columns, output.group_by, archive_directory)
    else:
        _run_tui(rows, columns, archive_directory, bim_settings)


def _present_format(rows: list[dict[str, Any]], columns: list[str], output: Any) -> None:
    handler = _FORMAT_HANDLERS.get(output.format)
    if handler is None:
        console.failure(f"Unknown output format: {output.format}")
        return
    handler(rows, columns, output)


def _fmt_kanban(rows: list[dict[str, Any]], columns: list[str], output: Any) -> None:
    if not output.group_by:
        console.failure("kanban format requires output.group_by")
        return
    display_columns = [c for c in columns if c != "file_path"]
    format_query_kanban(rows, display_columns, output.group_by)


def _fmt_table(rows: list[dict[str, Any]], columns: list[str], _output: Any) -> None:
    _linkify_titles(rows)
    display_columns = [c for c in columns if c != "file_path"]
    format_query_table(rows, display_columns)


def _fmt_text(formatter: Any) -> Any:
    def handler(rows: list[dict[str, Any]], columns: list[str], output: Any) -> None:
        text = formatter(rows, columns)
        _write_output(text, output.file)

    return handler


def _fmt_html(rows: list[dict[str, Any]], columns: list[str], output: Any) -> None:
    text = format_query_html(rows, columns)
    dest = output.file or _tmp_file("html")
    _write_output(text, dest)
    if not output.file:
        _open_file(dest)


def _fmt_pdf(rows: list[dict[str, Any]], columns: list[str], output: Any) -> None:
    try:
        raw = format_query_pdf(rows, columns)
    except ImportError:
        console.failure("PDF requires fpdf2: uv pip install 'buvis-gems[bim]'")
        return
    dest = output.file or _tmp_file("pdf")
    Path(dest).write_bytes(raw)
    console.success(f"Written to {dest}")
    if not output.file:
        _open_file(dest)


_FORMAT_HANDLERS: dict[str, Any] = {
    "kanban": _fmt_kanban,
    "table": _fmt_table,
    "csv": _fmt_text(format_query_csv),
    "markdown": _fmt_text(format_query_markdown),
    "json": _fmt_text(format_query_json),
    "jsonl": _fmt_text(format_query_jsonl),
    "html": _fmt_html,
    "pdf": _fmt_pdf,
}


def _linkify_titles(rows: list[dict[str, Any]]) -> None:
    """Turn title into a cmd-clickable file:// hyperlink when file_path exists."""
    for row in rows:
        fp = row.get("file_path")
        title = row.get("title")
        if fp and title is not None:
            t = Text(str(title))
            t.stylize(f"link {Path(fp).as_uri()}")
            row["title"] = t


def _fzf_edit(rows: list[dict[str, Any]], columns: list[str]) -> None:
    """Let user pick a row via fzf and open the file in nvim."""
    if not shutil.which("fzf"):
        console.failure("fzf not found in PATH")
        return

    display_cols = [c for c in columns if c != "file_path"]
    lines = []
    paths = []
    for row in rows:
        fp = str(row.get("file_path", ""))
        paths.append(fp)
        parts = [str(row.get(c, "")) for c in display_cols]
        lines.append("\t".join(parts))

    if not any(paths):
        console.failure("No file_path in results — add file_path column to use --edit")
        return

    header = "\t".join(display_cols)
    fzf_input = "\n".join(lines)

    try:
        result = subprocess.run(
            ["fzf", "--header", header, "--no-multi", "--ansi"],
            input=fzf_input,
            capture_output=True,
            text=True,
        )
    except KeyboardInterrupt:
        console.info("Cancelled")
        return

    if result.returncode != 0:
        return

    selected = result.stdout.strip()
    if not selected:
        return

    try:
        idx = lines.index(selected)
    except ValueError:
        return

    fp = paths[idx]
    if fp:
        subprocess.run(["nvim", fp])


def _start_cache_refresh(directory: str) -> subprocess.Popen[bytes] | None:
    """Start a subprocess that walks the directory and updates the cache."""
    try:
        from buvis.pybase.zettel._core import refresh_cache as _rc  # noqa: F401
    except ImportError:
        return None

    cache_path = get_cache_path()
    zone = get_naive_timezone().key
    script = (
        "from buvis.pybase.zettel._core import refresh_cache, set_naive_timezone;"
        f"set_naive_timezone({zone!r});"
        f"print(refresh_cache({directory!r}, {cache_path!r}))"
    )
    return subprocess.Popen(
        [sys.executable, "-c", script],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )


def _finish_refresh(
    proc: subprocess.Popen[bytes] | None,
    original_rows: list[dict[str, Any]] | None,
    use_case: QueryZettelsUseCase,
    spec: Any,
) -> None:
    """Wait for background refresh, then verify results."""
    if proc is None:
        return

    failure: str | None = None
    stale = False
    with console.status("Checking for updates..."):
        stdout, _ = proc.communicate()
        summary = stdout.decode().strip()

        if summary:
            try:
                new_rows = use_case.execute(spec)
            except ValueError as exc:
                failure = str(exc)
            else:
                if original_rows is None:
                    stale = bool(new_rows)
                else:
                    stale = not _results_match(original_rows, new_rows)

    if failure is not None:
        console.failure(failure)
        return

    if stale:
        console.warning("Updates found — re-run for latest results")
    else:
        console.success("Up to date")


def _results_match(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> bool:
    if len(a) != len(b):
        return False
    try:
        fa = {tuple(sorted(r.items())) for r in a}
        fb = {tuple(sorted(r.items())) for r in b}
        return fa == fb
    except TypeError:
        return len(a) == len(b)


def _tmp_file(ext: str) -> str:
    fd, path = tempfile.mkstemp(suffix=f".{ext}", prefix="bim_query_")
    os.close(fd)
    return path


def _open_file(path: str) -> None:
    open_in_os(path)


def _run_tui(
    rows: list[dict[str, Any]],
    columns: list[str],
    archive_directory: str | None = None,
    bim_settings: BimSettings | None = None,
) -> None:
    from bim.tui.query import QueryTuiApp

    archive_dir = Path(archive_directory).expanduser().resolve() if archive_directory else None
    app = QueryTuiApp(rows, columns, archive_dir=archive_dir, bim_settings=bim_settings)
    app.run()


def _run_kanban_tui(
    rows: list[dict[str, Any]],
    columns: list[str],
    group_by: str,
    archive_directory: str | None = None,
) -> None:
    from bim.tui.query import KanbanTuiApp

    archive_dir = Path(archive_directory).expanduser().resolve() if archive_directory else None
    app = KanbanTuiApp(rows, columns, group_by, archive_dir=archive_dir)
    app.run()


def _write_output(text: str, file: str | None) -> None:
    if file:
        Path(file).write_text(text, encoding="utf-8")
        console.success(f"Written to {file}")
    else:
        console.print(text, mode="raw")
