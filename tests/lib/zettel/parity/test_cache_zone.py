"""The Rust metadata cache records the naive zone and is not reused across a zone change.

The filtered read matches ``metadata_eq`` against cached metadata, so a stale cache shows
up only through a filter on a zone-dependent field such as the default ``id``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from buvis.pybase.zettel.naive_timezone import set_naive_timezone

_core = pytest.importorskip("buvis.pybase.zettel._core")
load_filtered = _core.load_filtered
refresh_cache = _core.refresh_cache

# Naive dates: 2026-11-17 08:37:39 (CET / CST) and 2026-07-01 12:00:00 (CEST / CDT).
PRAGUE_A, PRAGUE_B = 20261117073739, 20260701100000
CHICAGO_A, CHICAGO_B = 20261117143739, 20260701170000
PRAGUE_IDS = [PRAGUE_B, PRAGUE_A]
CHICAGO_IDS = [CHICAGO_B, CHICAGO_A]
NOTE_FILTER = {"type": "note"}


def _note(title: str, note_type: str, date: str) -> str:
    return f"---\ntitle: {title}\ntype: {note_type}\ndate: {date}\n---\nbody\n"


def _make_vault(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "a.md").write_text(_note("a", "note", "2026-11-17 08:37:39"), encoding="utf-8")
    (vault / "b.md").write_text(_note("b", "note", "2026-07-01 12:00:00"), encoding="utf-8")
    # Near-miss type: shares the "note" prefix and must be filtered out.
    (vault / "c.md").write_text(_note("c", "notes", "2026-03-10 09:00:00"), encoding="utf-8")
    return vault


def _ids(vault: Path, cache: Path, metadata_eq: dict[str, object] = NOTE_FILTER) -> list[int]:
    results, errors = load_filtered(str(vault), metadata_eq=metadata_eq, cache_path=str(cache))
    assert errors == []
    return sorted(r["metadata"]["id"] for r in results)


def test_cache_not_reused_after_zone_change(tmp_path: Path):
    vault = _make_vault(tmp_path)
    cache = tmp_path / "cache" / "meta.bin"
    cache.parent.mkdir()

    assert _ids(vault, cache) == PRAGUE_IDS
    assert cache.is_file()
    assert _ids(vault, cache) == PRAGUE_IDS
    assert _ids(vault, cache, {"id": PRAGUE_A}) == [PRAGUE_A]
    assert _ids(vault, cache, {"id": CHICAGO_A}) == []

    set_naive_timezone("America/Chicago")
    assert _ids(vault, cache, {"id": CHICAGO_A}) == [CHICAGO_A]
    assert _ids(vault, cache, {"id": PRAGUE_A}) == []
    assert _ids(vault, cache) == CHICAGO_IDS

    set_naive_timezone("Europe/Prague")
    assert _ids(vault, cache, {"id": PRAGUE_A}) == [PRAGUE_A]
    assert _ids(vault, cache, {"id": CHICAGO_A}) == []
    assert _ids(vault, cache) == PRAGUE_IDS


def test_version_five_cache_file_is_rebuilt_cold(tmp_path: Path):
    vault = _make_vault(tmp_path)
    cache = tmp_path / "meta.bin"
    assert _ids(vault, cache) == PRAGUE_IDS

    # Change the date but keep size and mtime, so only a cold read sees the change.
    note = vault / "a.md"
    stat = note.stat()
    note.write_text(_note("a", "note", "2026-11-17 09:37:39"), encoding="utf-8")
    os.utime(note, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    new_id = 20261117083739
    assert _ids(vault, cache, {"id": new_id}) == []  # a valid v7 cache is reused

    cache.write_bytes(b"\x05" + cache.read_bytes()[1:])
    assert _ids(vault, cache, {"id": new_id}) == [new_id]
    assert _ids(vault, cache, {"id": PRAGUE_A}) == []
    assert cache.read_bytes()[0] == 7


def test_version_five_garbage_file_is_replaced_by_version_seven(tmp_path: Path):
    vault = _make_vault(tmp_path)
    cache = tmp_path / "meta.bin"
    cache.write_bytes(b"\x05\x81\xa4junk\xc0")

    assert _ids(vault, cache) == PRAGUE_IDS
    content = cache.read_bytes()
    assert content[0] == 7
    assert b"Europe/Prague" in content


def test_cache_built_by_refresh_in_other_zone_is_not_reused(tmp_path: Path):
    vault = _make_vault(tmp_path)
    cache = tmp_path / "meta.bin"

    set_naive_timezone("America/Chicago")
    assert refresh_cache(str(vault), str(cache)) != ""
    assert _ids(vault, cache, {"id": CHICAGO_A}) == [CHICAGO_A]

    set_naive_timezone("Europe/Prague")
    assert _ids(vault, cache, {"id": PRAGUE_A}) == [PRAGUE_A]
    assert _ids(vault, cache, {"id": CHICAGO_A}) == []
    assert _ids(vault, cache) == PRAGUE_IDS


def test_cache_file_header_records_version_and_zone_of_the_build(tmp_path: Path):
    vault = _make_vault(tmp_path)
    cache = tmp_path / "meta.bin"

    assert _ids(vault, cache) == PRAGUE_IDS
    prague_content = cache.read_bytes()
    assert prague_content[0] == 7
    assert b"Europe/Prague" in prague_content
    assert b"America/Chicago" not in prague_content

    set_naive_timezone("America/Chicago")
    assert _ids(vault, cache) == CHICAGO_IDS
    chicago_content = cache.read_bytes()
    assert chicago_content[0] == 7
    assert b"America/Chicago" in chicago_content
    assert b"Europe/Prague" not in chicago_content

    set_naive_timezone("Europe/Prague")
    refresh_cache(str(vault), str(cache))
    refreshed = cache.read_bytes()
    assert refreshed[0] == 7
    assert b"Europe/Prague" in refreshed
    assert b"America/Chicago" not in refreshed


def test_refresh_counts_all_files_as_new_after_zone_change(tmp_path: Path):
    vault = _make_vault(tmp_path)
    cache = tmp_path / "meta.bin"

    assert refresh_cache(str(vault), str(cache)) != ""
    assert refresh_cache(str(vault), str(cache)) == ""

    set_naive_timezone("America/Chicago")
    assert refresh_cache(str(vault), str(cache)) != ""
    assert refresh_cache(str(vault), str(cache)) == ""
    assert _ids(vault, cache, {"id": CHICAGO_B}) == [CHICAGO_B]
    assert _ids(vault, cache, {"id": PRAGUE_B}) == []


def test_empty_vault_returns_no_notes_across_zone_change(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    cache = tmp_path / "meta.bin"

    assert _ids(vault, cache) == []
    set_naive_timezone("America/Chicago")
    assert _ids(vault, cache) == []
