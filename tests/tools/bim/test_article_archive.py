from __future__ import annotations

import os
import stat
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import pytest
from bim.shared.article_archive import (
    ARTICLES_FOLDER,
    archive_file_name,
    archive_original,
    archive_rel_path,
    archive_text,
    write_exclusive,
)

NOW = datetime(2026, 11, 9, 13, 49, 25, tzinfo=timezone(timedelta(hours=1)))
LATER = datetime(2027, 1, 31, 8, 5, 0, tzinfo=timezone(timedelta(hours=1)))
# Still January in UTC: the folder follows the fields of `now` as given.
MONTH_START = datetime(2027, 2, 1, 0, 30, 0, tzinfo=timezone(timedelta(hours=1)))


def _entries(folder: Path) -> list[str]:
    return sorted(child.name for child in folder.iterdir())


class TestArchiveRelPath:
    @pytest.mark.parametrize(
        ("title", "now", "expected"),
        [
            ("Why caches lie", NOW, "articles/2026/20261100/Why caches lie.md"),
            ("a/b: c", LATER, "articles/2027/20270100/a-b- c.md"),
            ("Edge", MONTH_START, "articles/2027/20270200/Edge.md"),
        ],
    )
    def test_rel_path_is_articles_year_month00_title(self, title: str, now: datetime, expected: str) -> None:
        rel = archive_rel_path(title, now)

        assert isinstance(rel, PurePosixPath)
        assert rel == PurePosixPath(expected)
        assert not rel.is_absolute()
        assert rel.parts[0] == ARTICLES_FOLDER == "articles"

    @pytest.mark.parametrize("title", ["", "...", "   "])
    def test_rel_path_rejects_title_that_cannot_name_a_file(self, title: str) -> None:
        with pytest.raises(ValueError, match="cannot be used as a file name"):
            archive_rel_path(title, NOW)


class TestArchiveText:
    def test_archive_text_appends_source_footer_only_with_web(self) -> None:
        assert archive_text("Why caches lie", "Body text", "https://example.com/post") == (
            "# Why caches lie\n\nBody text\n\n---\n\nSource: https://example.com/post\n"
        )
        assert archive_text("Plain", "Body", "") == "# Plain\n\nBody\n"


class TestWriteExclusive:
    @pytest.mark.parametrize(("name", "data"), [("one.md", b"first bytes\n"), ("Čaj [x].md", "žluť\n".encode())])
    def test_writes_exact_bytes_and_leaves_no_temp(self, tmp_path: Path, name: str, data: bytes) -> None:
        target = tmp_path / "parent" / name
        target.parent.mkdir()

        write_exclusive(target, data)

        assert target.read_bytes() == data
        assert _entries(target.parent) == [name]
        assert _entries(tmp_path) == ["parent"]

    def test_refuses_existing_target_and_keeps_its_bytes(self, tmp_path: Path) -> None:
        target = tmp_path / "same.md"
        target.write_bytes(b"owner bytes")

        with pytest.raises(FileExistsError):
            write_exclusive(target, b"intruder bytes")

        assert target.read_bytes() == b"owner bytes"
        assert _entries(tmp_path) == ["same.md"]

    @pytest.mark.parametrize("failing", ["fsync", "link"])
    def test_failure_before_link_completes_leaves_no_target_and_no_temp(
        self, tmp_path: Path, mocker: Any, failing: str
    ) -> None:
        mocker.patch(f"os.{failing}", side_effect=OSError(f"{failing} failed"))
        target = tmp_path / "parent" / "crash.md"
        target.parent.mkdir()

        with pytest.raises(OSError, match=f"{failing} failed"):
            write_exclusive(target, b"never visible")

        assert not target.exists()
        assert _entries(target.parent) == []
        assert _entries(tmp_path) == ["parent"]

    def test_file_data_is_fsynced_in_a_target_folder_temp_before_link(self, tmp_path: Path, mocker: Any) -> None:
        real_fsync, real_link = os.fsync, os.link
        events: list[str] = []
        sources: list[Path] = []

        def fsync(fd: Any) -> None:
            number = fd if isinstance(fd, int) else fd.fileno()
            events.append("fsync-file" if stat.S_ISREG(os.fstat(number).st_mode) else "fsync-other")
            real_fsync(fd)

        def link(src: Any, dst: Any, *args: Any, **kwargs: Any) -> None:
            events.append("link")
            sources.append(Path(src))
            real_link(src, dst, *args, **kwargs)

        mocker.patch("os.fsync", side_effect=fsync)
        mocker.patch("os.link", side_effect=link)
        target = tmp_path / "parent" / "synced.md"
        target.parent.mkdir()

        write_exclusive(target, b"durable bytes")

        assert "link" in events
        assert "fsync-file" in events[: events.index("link")]
        assert len(sources) == 1
        assert sources[0].parent == target.parent
        assert sources[0].name.startswith(".bim-")
        assert sources[0].name.endswith(".tmp")
        assert target.read_bytes() == b"durable bytes"
        assert _entries(target.parent) == ["synced.md"]

    @pytest.mark.parametrize("umask", [0o077, 0o000])
    def test_target_mode_is_0644_whatever_the_umask(self, tmp_path: Path, umask: int) -> None:
        target = tmp_path / "mode.md"
        previous = os.umask(umask)
        try:
            write_exclusive(target, b"x")
        finally:
            os.umask(previous)

        assert stat.S_IMODE(target.stat().st_mode) == 0o644


class TestArchiveOriginal:
    @pytest.mark.parametrize(
        ("title", "original", "web"),
        [
            ("Why caches lie", "Body text", "https://example.com/post"),
            ("Čeština ünïcödé", "Tělo článku", ""),
        ],
    )
    def test_writes_archive_text_as_utf8_under_new_parents(
        self, tmp_path: Path, title: str, original: str, web: str
    ) -> None:
        target = tmp_path / "mirror" / archive_rel_path(title, NOW)

        result = archive_original(target, title, original, web)

        assert result is None
        assert target.read_bytes() == archive_text(title, original, web).encode("utf-8")
        assert _entries(target.parent) == [target.name]
        assert _entries(target.parent.parent) == [target.parent.name]

    def test_refuses_existing_archive_and_keeps_first_text(self, tmp_path: Path) -> None:
        target = tmp_path / "mirror" / archive_rel_path("Same", NOW)
        archive_original(target, "Same", "First", "")

        with pytest.raises(FileExistsError):
            archive_original(target, "Same", "Second", "")

        assert target.read_text(encoding="utf-8") == "# Same\n\nFirst\n"
        assert _entries(target.parent) == ["Same.md"]

    def test_write_failure_leaves_no_partial_archive(self, tmp_path: Path, mocker: Any) -> None:
        mocker.patch("os.fsync", side_effect=OSError("write failed"))
        target = tmp_path / "mirror" / archive_rel_path("T", NOW)

        with pytest.raises(OSError, match="write failed"):
            archive_original(target, "T", "Body", "")

        assert not target.exists()
        assert _entries(target.parent) == []
        assert _entries(target.parent.parent) == [target.parent.name]


class TestArchiveFileName:
    def test_archive_name_replaces_path_characters(self) -> None:
        assert archive_file_name("a/b\\c:d\x01e. ") == "a-b-c-d-e"
        assert archive_file_name("Keep Ünïcödé & spaces") == "Keep Ünïcödé & spaces"
        assert archive_file_name(" / ") == "-"

    @pytest.mark.parametrize("title", ["", "...", "   "])
    def test_empty_name_is_rejected(self, title: str) -> None:
        with pytest.raises(ValueError, match="cannot be used as a file name"):
            archive_file_name(title)
