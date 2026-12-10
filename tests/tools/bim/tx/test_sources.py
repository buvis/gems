"""Tests for the mirror scan, the pending predicate and the status sources line (PRD 00153).

The source state file tests live in ``test_source_state.py``.

Every mirror root is a scratch directory under ``tmp_path``; the vault and the state home
come from ``conftest.py``. No test reads the private vault or a real mirror, and every
mirror file keeps its bytes (checked when the ``mirror`` fixture tears down).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import errno
import hashlib
import os
import subprocess
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared import sources
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.settings import TxSettings
from bim.commands.tx.shared.sources import (
    MAX_SOURCE_BYTES,
    SOURCE_SUFFIX,
    MirrorFile,
    Move,
    Scan,
    Selection,
    SourcePathError,
    file_for_path,
    scan_mirrors,
    select_sources,
)
from bim.commands.tx.shared.state import (
    SourceRecord,
    load_records,
    save_record,
    state_file,
)
from bim.commands.tx.status import CommandTxStatus
from bim.settings import BimSettings
from bim.shared.mirrors import LOCAL_CONFIG_HINT, MirrorRoots, build_mirror_roots
from pydantic import ValidationError

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

NOW = dt.datetime(2027, 6, 1, 12, 0, tzinfo=dt.UTC)
STAMP = "2027-05-01T10:00:00+00:00"
OTHER_SHA = "0" * 64
ABSENT = " (not on host: books, gone)"
A_ID = "20260411145300"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _rec(data: bytes, stamp: str = STAMP) -> SourceRecord:
    return SourceRecord(sha256=_sha(data), ingested_at=stamp)


def _citations(files: list[MirrorFile]) -> list[str]:
    return [file.citation for file in files]


def _counts(pending: int, settling: int, moves: int, ambiguous: int) -> str:
    return f"sources: {pending} pending, {settling} settling, {moves} moves, {ambiguous} ambiguous"


class Mirror:
    """Write mirror files with a set age; the fixture teardown checks every file kept its bytes."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.kept: dict[Path, bytes] = {}

    def root(self, name: str) -> Path:
        path = self.base / f"m-{name}"
        path.mkdir(exist_ok=True)
        return path

    def write(self, root: str, rel: str, data: bytes, *, age: float = 60) -> Path:
        path = self.root(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        stamp = NOW.timestamp() - age * 60
        os.utime(path, (stamp, stamp))
        self.kept[path] = data
        return path

    def file(self, root: str, rel: str) -> MirrorFile:
        path = self.root(root) / rel
        return MirrorFile(root, PurePosixPath(rel), path, _sha(path.read_bytes()), path.stat().st_mtime)

    def check(self) -> None:
        for path, data in self.kept.items():
            assert path.read_bytes() == data, path


@pytest.fixture
def mirror(tmp_path: Path) -> Iterator[Mirror]:
    files = Mirror(tmp_path.resolve())
    yield files
    files.check()


@pytest.fixture
def roots(tmp_path: Path, mirror: Mirror) -> MirrorRoots:
    """Two present roots, one declared without a path, one whose directory does not exist."""
    return build_mirror_roots(
        {
            "git": str(mirror.root("git")),
            "scans": str(mirror.root("scans")),
            "books": None,
            "gone": str(tmp_path / "nowhere"),
        }
    )


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def outside(tmp_path: Path, mirror: Mirror) -> Path:
    """A directory beside the roots, reachable from ``git`` only through the ``out-dir`` symlink."""
    folder = tmp_path.resolve() / "outside"
    folder.mkdir()
    (folder / "secret.md").write_bytes(b"secret")
    (mirror.root("git") / "out-dir").symlink_to(folder, target_is_directory=True)
    return folder


def _no_git(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[Any]:
    text = kwargs.get("text") or kwargs.get("universal_newlines") or kwargs.get("encoding")
    empty: str | bytes = "" if text else b""
    return subprocess.CompletedProcess(argv, 128, empty, empty)


@pytest.fixture
def no_git(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("bim.commands.tx.status.subprocess.run", _no_git)


def _select(
    roots: MirrorRoots,
    records: dict[str, SourceRecord],
    *,
    cited: frozenset[str] = frozenset(),
    settle: int = 10,
    cap: int = 5,
    now: dt.datetime = NOW,
) -> Selection:
    return select_sources(
        scan_mirrors(roots), records, cited=cited, mirrors=roots, now=now, settle_minutes=settle, max_sources=cap
    )


def _state_files(vault: TxVault) -> list[Path]:
    return sorted(path for path in vault.state_home.rglob("*") if path.is_file())


def _mixed(mirror: Mirror, paths: TiromexPaths) -> None:
    """Three pending, one unchanged, one settling (3 min old), one move, one ambiguous, one deleted record."""
    mirror.write("git", "p1.md", b"p1")
    mirror.write("git", "p2.md", b"p2")
    mirror.write("scans", "p3.md", b"p3")
    mirror.write("git", "same.md", b"same")
    mirror.write("git", "fresh.md", b"fresh", age=3)
    mirror.write("git", "moved/m.md", b"move")
    mirror.write("git", "amb.md", b"amb")
    records = {
        "mirror:git/p2.md": SourceRecord(sha256=OTHER_SHA, ingested_at=STAMP),
        "mirror:git/same.md": _rec(b"same"),
        "mirror:git/m.md": _rec(b"move"),
        "mirror:git/gone1.md": _rec(b"amb"),
        "mirror:scans/gone2.md": _rec(b"amb"),
        "mirror:git/deleted.md": _rec(b"deleted"),
    }
    for citation, record in records.items():
        save_record(paths, citation, record)


class TestSettleSetting:
    def test_settle_minutes_default_to_ten_and_take_other_values(self) -> None:
        assert TxSettings().mirror_settle_minutes == 10
        assert TxSettings(mirror_settle_minutes=0).mirror_settle_minutes == 0
        assert TxSettings(mirror_settle_minutes=25).mirror_settle_minutes == 25

    @pytest.mark.parametrize("value", [-1, -10])
    def test_negative_settle_minutes_are_rejected(self, value: int) -> None:
        with pytest.raises(ValidationError):
            TxSettings(mirror_settle_minutes=value)

    @pytest.mark.parametrize("value", ["3", "17"])
    def test_settle_minutes_env_reaches_bim_settings(self, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
        monkeypatch.setenv("BUVIS_BIM_TX__MIRROR_SETTLE_MINUTES", value)

        assert BimSettings().tx.mirror_settle_minutes == int(value)


class TestScan:
    def test_takes_markdown_files_sorted_and_skips_hidden_parts_and_other_names(
        self, mirror: Mirror, roots: MirrorRoots
    ) -> None:
        for rel in ("z.md", "b/c.md", "a.md", "x.hidden/y.md"):
            mirror.write("git", rel, rel.encode())
        mirror.write("scans", "2026/r.md", b"r")
        for rel in ("notes.md.bak", "a.mdx", "amd", "readme.txt", ".hidden.md", ".git/h.md", "b/.cache/c.md"):
            mirror.write("git", rel, b"skip")
        (mirror.root("git") / "dir.md").mkdir()

        scan = scan_mirrors(roots)

        assert (SOURCE_SUFFIX, MAX_SOURCE_BYTES) == (".md", 1_048_576)
        expected = [mirror.file("git", rel) for rel in ("a.md", "b/c.md", "x.hidden/y.md", "z.md")]
        assert scan.files == [*expected, mirror.file("scans", "2026/r.md")]
        assert scan.files[0].sha256 == _sha(b"a.md")
        assert scan.files[0].path == mirror.root("git") / "a.md"
        assert _citations(scan.files)[-2:] == ["mirror:git/z.md", "mirror:scans/2026/r.md"]
        assert scan.absent_roots == ["books", "gone"]
        assert scan.warnings == []

    @pytest.mark.parametrize(
        ("mirrors", "absent"), [({}, []), ({"books": None, "gone": "/nonexistent/buvis-gone"}, ["books", "gone"])]
    )
    def test_no_present_root_gives_no_files(self, mirrors: dict[str, str | None], absent: list[str]) -> None:
        assert scan_mirrors(build_mirror_roots(mirrors)) == Scan(files=[], absent_roots=absent, warnings=[])

    def test_a_root_below_a_dot_directory_is_scanned(self, tmp_path: Path) -> None:
        base = tmp_path.resolve() / ".local" / "share"
        base.mkdir(parents=True)
        hidden = Mirror(base)
        hidden.write("dot", "a.md", b"a")
        hidden.write("dot", "sub/b.md", b"b")

        scan = scan_mirrors(build_mirror_roots({"dot": str(hidden.root("dot"))}))

        assert scan.files == [hidden.file("dot", "a.md"), hidden.file("dot", "sub/b.md")]
        hidden.check()

    def test_skips_symlinks_that_leave_the_root(self, mirror: Mirror, roots: MirrorRoots, outside: Path) -> None:
        mirror.write("git", "real.md", b"real")
        sibling = mirror.write("gitx", "secret.md", b"sibling")
        (mirror.root("git") / "out-file.md").symlink_to(outside / "secret.md")
        (mirror.root("git") / "sibling.md").symlink_to(sibling)

        scan = scan_mirrors(roots)

        assert scan.files == [mirror.file("git", "real.md")]
        assert (outside / "secret.md").read_bytes() == b"secret"

    def test_skips_a_file_over_the_size_limit_with_a_warning(self, mirror: Mirror, roots: MirrorRoots) -> None:
        big = mirror.write("git", "big.md", b"x" * (MAX_SOURCE_BYTES + 1))
        mirror.write("git", "edge.md", b"y" * MAX_SOURCE_BYTES)

        scan = scan_mirrors(roots)
        selection = _select(roots, {})

        assert scan.files == [mirror.file("git", "edge.md")]
        assert scan.warnings == [f"skipped {big}: larger than 1048576 bytes"]
        assert selection.pending == [mirror.file("git", "edge.md")]
        assert selection.warnings == scan.warnings

    @pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
    def test_skips_an_unreadable_file_with_a_warning(self, mirror: Mirror, roots: MirrorRoots) -> None:
        locked = mirror.write("git", "locked.md", b"locked")
        mirror.write("git", "open.md", b"open")
        locked.chmod(0)
        try:
            scan = scan_mirrors(roots)
        finally:
            locked.chmod(0o644)

        assert scan.files == [mirror.file("git", "open.md")]
        [warning] = scan.warnings
        assert warning.startswith("unreadable: ")
        assert "locked.md" in warning


class TestSelect:
    @pytest.mark.parametrize(
        ("settle", "cap", "pending", "deferred", "settling"),
        [
            (10, 2, ["mirror:git/p1.md", "mirror:git/p2.md"], ["mirror:scans/p3.md"], ["mirror:git/fresh.md"]),
            (10, 1, ["mirror:git/p1.md"], ["mirror:git/p2.md", "mirror:scans/p3.md"], ["mirror:git/fresh.md"]),
            (0, 3, ["mirror:git/fresh.md", "mirror:git/p1.md", "mirror:git/p2.md"], ["mirror:scans/p3.md"], []),
        ],
    )
    def test_one_pass_sorts_caps_and_classifies_every_file(
        self,
        mirror: Mirror,
        roots: MirrorRoots,
        paths: TiromexPaths,
        settle: int,
        cap: int,
        pending: list[str],
        deferred: list[str],
        settling: list[str],
    ) -> None:
        _mixed(mirror, paths)
        records = load_records(paths)

        selection = _select(roots, records, settle=settle, cap=cap)

        assert _citations(selection.pending) == pending
        assert _citations(selection.deferred) == deferred
        assert selection.pending[0] == mirror.file(*pending[0].removeprefix("mirror:").split("/", 1))
        assert selection.settling == settling
        assert selection.moves == [Move(old="mirror:git/m.md", new=mirror.file("git", "moved/m.md"))]
        assert selection.ambiguous == ["mirror:git/amb.md"]
        assert selection.absent_roots == ["books", "gone"]
        assert selection.warnings == []
        assert load_records(paths) == records

    def test_empty_scan_selects_nothing(self) -> None:
        empty = select_sources(
            Scan(files=[], absent_roots=[], warnings=[]),
            {},
            cited=frozenset(),
            mirrors=build_mirror_roots({}),
            now=NOW,
            settle_minutes=10,
            max_sources=5,
        )

        assert empty == Selection(
            pending=[], deferred=[], settling=[], moves=[], ambiguous=[], absent_roots=[], warnings=[]
        )

    @pytest.mark.parametrize(
        ("age", "settle", "settling"),
        [
            (9, 10, True),
            (9.5, 10, True),
            (9.99, 10, True),
            (10, 10, False),
            (10.5, 10, False),
            (11, 10, False),
            (4, 5, True),
            (4.5, 5, True),
            (6, 5, False),
            (0, 0, False),
        ],
    )
    def test_settle_window_follows_mtime_and_minutes(
        self, mirror: Mirror, roots: MirrorRoots, age: float, settle: int, settling: bool
    ) -> None:
        mirror.write("git", "a.md", b"a", age=age)

        selection = _select(roots, {}, settle=settle)

        assert selection.settling == (["mirror:git/a.md"] if settling else [])
        assert selection.pending == ([] if settling else [mirror.file("git", "a.md")])

    def test_now_moves_the_settle_window(self, mirror: Mirror, roots: MirrorRoots) -> None:
        mirror.write("git", "a.md", b"a", age=9)

        assert _select(roots, {}).settling == ["mirror:git/a.md"]
        assert _select(roots, {}, now=NOW + dt.timedelta(seconds=30)).settling == ["mirror:git/a.md"]
        assert _select(roots, {}, now=NOW + dt.timedelta(seconds=59)).settling == ["mirror:git/a.md"]
        assert _select(roots, {}, now=NOW + dt.timedelta(minutes=2)).settling == []

    def test_settling_file_is_not_pending_even_when_its_hash_changed(self, mirror: Mirror, roots: MirrorRoots) -> None:
        mirror.write("git", "a.md", b"new bytes", age=2)

        selection = _select(roots, {"mirror:git/a.md": _rec(b"old bytes")})

        assert selection.settling == ["mirror:git/a.md"]
        assert (selection.pending, selection.deferred, selection.moves) == ([], [], [])

    def test_changed_hash_is_pending_and_unchanged_is_ignored(self, mirror: Mirror, roots: MirrorRoots) -> None:
        mirror.write("git", "a.md", b"a")
        mirror.write("git", "ab.md", b"ab v2")
        records = {"mirror:git/a.md": _rec(b"a"), "mirror:git/ab.md": _rec(b"ab v1")}

        selection = _select(roots, records)

        assert selection.pending == [mirror.file("git", "ab.md")]
        assert (selection.deferred, selection.settling, selection.moves, selection.ambiguous) == ([], [], [], [])

    @pytest.mark.parametrize(("cited", "moved"), [(False, True), (True, False)])
    def test_cited_file_without_a_record_is_pending_not_a_move(
        self, mirror: Mirror, roots: MirrorRoots, cited: bool, moved: bool
    ) -> None:
        mirror.write("git", "new.md", b"body")
        citations = frozenset({"mirror:git/new.md" if cited else "mirror:git/new.mdx"})

        selection = _select(roots, {"mirror:git/old.md": _rec(b"body")}, cited=citations)

        new = mirror.file("git", "new.md")
        assert selection.moves == ([Move(old="mirror:git/old.md", new=new)] if moved else [])
        assert selection.pending == ([] if moved else [new])

    def test_lost_state_file_makes_every_cited_source_pending(
        self, mirror: Mirror, roots: MirrorRoots, paths: TiromexPaths
    ) -> None:
        mirror.write("git", "a.md", b"a")
        mirror.write("scans", "b.md", b"b")
        save_record(paths, "mirror:git/a.md", _rec(b"a"))
        save_record(paths, "mirror:scans/b.md", _rec(b"b"))
        cited = frozenset({"mirror:git/a.md", "mirror:scans/b.md"})
        assert _select(roots, load_records(paths), cited=cited).pending == []

        state_file(paths).unlink()
        selection = _select(roots, load_records(paths), cited=cited)

        assert selection.pending == [mirror.file("git", "a.md"), mirror.file("scans", "b.md")]
        assert selection.moves == []

    def test_moves_by_hash_to_missing_old_paths_are_not_capped(self, mirror: Mirror, roots: MirrorRoots) -> None:
        mirror.write("git", "new/a.md", b"a")
        mirror.write("scans", "2027/b.md", b"b")
        mirror.write("git", "p1.md", b"p1")
        mirror.write("git", "p2.md", b"p2")
        records = {"mirror:git/old/a.md": _rec(b"a"), "mirror:scans/2026/b.md": _rec(b"b")}

        selection = _select(roots, records, cap=1)

        assert sorted(selection.moves, key=lambda move: move.old) == [
            Move(old="mirror:git/old/a.md", new=mirror.file("git", "new/a.md")),
            Move(old="mirror:scans/2026/b.md", new=mirror.file("scans", "2027/b.md")),
        ]
        assert _citations(selection.pending) == ["mirror:git/p1.md"]
        assert _citations(selection.deferred) == ["mirror:git/p2.md"]

    def test_deleted_old_path_without_a_new_file_selects_nothing(self, mirror: Mirror, roots: MirrorRoots) -> None:
        mirror.write("git", "other.md", b"other")
        records = {"mirror:git/deleted.md": _rec(b"deleted"), "mirror:git/other.md": _rec(b"other")}

        selection = _select(roots, records)

        assert (selection.pending, selection.moves, selection.ambiguous, selection.settling) == ([], [], [], [])
        assert records == {"mirror:git/deleted.md": _rec(b"deleted"), "mirror:git/other.md": _rec(b"other")}

    @pytest.mark.parametrize(
        ("old", "moved"),
        [
            ("mirror:git/old.md", True),
            ("mirror:git/orig.md", False),
            ("mirror:books/old.md", False),
            ("mirror:git/out-dir/old.md", False),
        ],
        ids=["missing-old-path", "identical-copy-of-present-file", "old-root-absent", "old-citation-escapes"],
    )
    def test_only_a_missing_old_path_in_a_present_root_is_a_move_candidate(
        self, mirror: Mirror, roots: MirrorRoots, outside: Path, old: str, moved: bool
    ) -> None:
        if old == "mirror:git/orig.md":
            mirror.write("git", "orig.md", b"body")
        mirror.write("git", "new.md", b"body")

        selection = _select(roots, {old: _rec(b"body")})

        new = mirror.file("git", "new.md")
        assert selection.moves == ([Move(old=old, new=new)] if moved else [])
        assert selection.pending == ([] if moved else [new])
        assert selection.ambiguous == []
        assert not (outside / "old.md").exists()


class TestAmbiguous:
    @pytest.mark.parametrize("second", ["mirror:scans/old2.md", "mirror:git/old2.md"], ids=["two-roots", "one-root"])
    def test_two_missing_candidates_make_the_file_ambiguous(
        self, mirror: Mirror, roots: MirrorRoots, second: str
    ) -> None:
        mirror.write("git", "new.md", b"body")
        records = {"mirror:git/old1.md": _rec(b"body"), second: _rec(b"body")}

        selection = _select(roots, records)

        assert selection.ambiguous == ["mirror:git/new.md"]
        assert (selection.pending, selection.moves) == ([], [])

    def test_two_unrecorded_copies_of_one_candidate_are_both_ambiguous(
        self, mirror: Mirror, roots: MirrorRoots
    ) -> None:
        mirror.write("git", "copy1.md", b"body")
        mirror.write("scans", "copy2.md", b"body")
        mirror.write("git", "unrelated.md", b"unrelated")

        selection = _select(roots, {"mirror:git/old.md": _rec(b"body")})

        assert sorted(selection.ambiguous) == ["mirror:git/copy1.md", "mirror:scans/copy2.md"]
        assert selection.pending == [mirror.file("git", "unrelated.md")]
        assert selection.moves == []

    def test_a_settling_identical_copy_counts_as_a_peer(self, mirror: Mirror, roots: MirrorRoots) -> None:
        mirror.write("git", "new.md", b"body")
        mirror.write("git", "copy.md", b"body", age=1)

        selection = _select(roots, {"mirror:git/old.md": _rec(b"body")})

        assert selection.ambiguous == ["mirror:git/new.md"]
        assert selection.settling == ["mirror:git/copy.md"]
        assert (selection.pending, selection.moves) == ([], [])

    def test_a_recorded_identical_copy_counts_as_a_peer(self, mirror: Mirror, roots: MirrorRoots) -> None:
        mirror.write("git", "new.md", b"body")
        mirror.write("scans", "kept.md", b"body")
        records = {"mirror:git/old.md": _rec(b"body"), "mirror:scans/kept.md": _rec(b"body")}

        selection = _select(roots, records)

        assert "mirror:git/new.md" in selection.ambiguous
        assert (selection.pending, selection.moves) == ([], [])


class TestFileForPath:
    def test_file_in_a_root_maps_in_place(self, tx_vault: TxVault, mirror: Mirror, roots: MirrorRoots) -> None:
        first = mirror.write("git", "papers/x.md", b"x", age=5)
        second = mirror.write("scans", "2026/y.md", b"y")
        before = sorted(mirror.base.rglob("*"))

        assert file_for_path(roots, first) == mirror.file("git", "papers/x.md")
        assert file_for_path(roots, second) == MirrorFile(
            "scans", PurePosixPath("2026/y.md"), second, _sha(b"y"), second.stat().st_mtime
        )
        assert file_for_path(roots, first).citation == "mirror:git/papers/x.md"
        assert sorted(mirror.base.rglob("*")) == before
        assert _state_files(tx_vault) == []

    def test_the_longest_containing_root_wins(self, mirror: Mirror) -> None:
        inner = mirror.write("git", "papers/x.md", b"x")
        top = mirror.write("git", "y.md", b"y")
        roots = build_mirror_roots({"git": str(mirror.root("git")), "papers": str(mirror.root("git") / "papers")})

        inner_file, top_file = file_for_path(roots, inner), file_for_path(roots, top)

        assert (inner_file.root, inner_file.rel) == ("papers", PurePosixPath("x.md"))
        assert (top_file.root, top_file.rel) == ("git", PurePosixPath("y.md"))

    @pytest.mark.parametrize("kind", ["missing", "directory"])
    def test_missing_path_or_directory_is_not_a_source(self, mirror: Mirror, roots: MirrorRoots, kind: str) -> None:
        target = mirror.root("git") / "papers"
        if kind == "directory":
            target.mkdir()

        with pytest.raises(SourcePathError) as caught:
            file_for_path(roots, target)

        assert str(caught.value) == f"source not found: {target}"

    @pytest.mark.parametrize("rel", ["x.md/a.md", "d.md", "a\x00.md"], ids=["under-file", "dangling-link", "nul"])
    def test_path_under_a_file_dangling_link_or_nul_byte_is_not_a_source(
        self, mirror: Mirror, roots: MirrorRoots, rel: str
    ) -> None:
        mirror.write("git", "x.md", b"x")
        target = mirror.root("git") / rel
        if rel == "d.md":
            target.symlink_to(mirror.root("git") / "nowhere.md")

        with pytest.raises(SourcePathError) as caught:
            file_for_path(roots, target)

        assert str(caught.value) == f"source not found: {target}"

    @pytest.mark.skipif(os.geteuid() == 0, reason="root reads mode-000 files and searches mode-000 directories")
    @pytest.mark.parametrize("relative", [False, True], ids=["absolute", "relative"])
    @pytest.mark.parametrize(
        ("rel", "depth"),
        [("2026/locked.md", 0), ("locked/a.md", 1), ("locked/deep/a.md", 2)],
        ids=["mode-000-file", "mode-000-parent-directory", "mode-000-grandparent-directory"],
    )
    def test_unreadable_explicit_path_is_a_source_path_error(
        self, monkeypatch: pytest.MonkeyPatch, mirror: Mirror, roots: MirrorRoots, rel: str, depth: int, relative: bool
    ) -> None:
        target = mirror.write("scans", rel, b"locked body")
        open_file = mirror.write("scans", "open.md", b"open")
        given, neighbor = (Path(rel), Path("open.md")) if relative else (target, open_file)
        monkeypatch.chdir(mirror.root("scans"))
        locked = target.parents[depth - 1] if depth else target
        locked.chmod(0)
        try:
            with pytest.raises(SourcePathError) as caught:
                file_for_path(roots, given)
            readable = file_for_path(roots, neighbor)
        finally:
            locked.chmod(0o755 if depth else 0o644)

        cause = caught.value.__cause__
        assert str(caught.value) == f"source unreadable: {given}: {cause}"
        assert isinstance(cause, PermissionError)
        assert cause.errno == errno.EACCES
        assert readable == mirror.file("scans", "open.md")

    @pytest.mark.parametrize(
        "error",
        [PermissionError(errno.EPERM, "Operation not permitted"), OSError(errno.EIO, "Input/output error")],
        ids=["eperm", "eio"],
    )
    def test_os_error_from_stat_of_the_path_is_a_source_path_error(
        self, monkeypatch: pytest.MonkeyPatch, mirror: Mirror, roots: MirrorRoots, error: OSError
    ) -> None:
        target = mirror.write("git", "a.md", b"a")

        def failing_stat(self: Path, *args: Any, **kwargs: Any) -> os.stat_result:
            if self == target:
                raise error
            return os.stat(self, *args, **kwargs)

        monkeypatch.setattr(Path, "stat", failing_stat)
        with pytest.raises(SourcePathError) as caught:
            file_for_path(roots, target)

        assert str(caught.value) == f"source unreadable: {target}: {error}"
        assert caught.value.__cause__ is error

    @pytest.mark.parametrize("folder", ["m-gitx", "elsewhere"])
    def test_file_under_no_present_root_names_the_config_to_edit(
        self, mirror: Mirror, roots: MirrorRoots, folder: str
    ) -> None:
        target = mirror.base / folder / "a.md"
        target.parent.mkdir()
        target.write_bytes(b"a")

        with pytest.raises(SourcePathError) as caught:
            file_for_path(roots, target)

        assert str(caught.value) == (
            f"{target} is under no mirror root on this host; register its parent directory "
            f"under mirrors in {LOCAL_CONFIG_HINT} first"
        )
        assert target.read_bytes() == b"a"

    def test_path_over_the_size_limit_is_refused_without_reading_it(
        self, monkeypatch: pytest.MonkeyPatch, mirror: Mirror, roots: MirrorRoots
    ) -> None:
        big = mirror.write("git", "big.md", b"x" * (MAX_SOURCE_BYTES + 1))
        edge = mirror.write("git", "edge.md", b"y" * MAX_SOURCE_BYTES)
        assert file_for_path(roots, edge).sha256 == _sha(b"y" * MAX_SOURCE_BYTES)
        opened: list[Path] = []
        real_open = Path.open

        def spy_open(self: Path, *args: Any, **kwargs: Any) -> Any:
            opened.append(self)
            return real_open(self, *args, **kwargs)

        monkeypatch.setattr(Path, "open", spy_open)

        with pytest.raises(SourcePathError) as caught:
            file_for_path(roots, big)

        assert str(big) in str(caught.value)
        assert str(MAX_SOURCE_BYTES) in str(caught.value)
        assert big not in opened

    def test_path_that_resolves_outside_every_root_is_rejected(
        self, mirror: Mirror, roots: MirrorRoots, outside: Path
    ) -> None:
        with pytest.raises(SourcePathError):
            file_for_path(roots, mirror.root("git") / "out-dir" / "secret.md")

        assert (outside / "secret.md").read_bytes() == b"secret"


class TestReadSource:
    def test_read_source_stops_one_byte_past_the_cap(self, monkeypatch: pytest.MonkeyPatch, mirror: Mirror) -> None:
        grown = bytes(range(256)) * (MAX_SOURCE_BYTES // 256) + b"0123456789"
        files = {"grown.md": grown, "edge.md": b"e" * MAX_SOURCE_BYTES, "small.md": b"ten bytes!", "empty.md": b""}
        written = {name: mirror.write("git", name, data) for name, data in files.items()}
        reads: dict[Path, list[tuple[int, int]]] = {}  # per path: (size asked, bytes returned) of each read
        real_open = Path.open

        def spy_open(self: Path, *args: Any, **kwargs: Any) -> Any:
            handle, calls = real_open(self, *args, **kwargs), reads.setdefault(self, [])

            def read(size: int = -1) -> bytes:
                calls.append((size, len(data := handle.read(size))))
                return data

            return contextlib.closing(SimpleNamespace(read=read, close=handle.close))

        assert len(grown) == MAX_SOURCE_BYTES + 10
        with monkeypatch.context() as patch:  # the mirror teardown reads through the real Path.open
            patch.setattr(Path, "open", spy_open)
            got = {name: sources.read_source(path) for name, path in written.items()}
            with pytest.raises(FileNotFoundError):
                sources.read_source(mirror.root("git") / "grown.md.missing")
        assert got["grown.md"] == grown[: MAX_SOURCE_BYTES + 1]
        for name in ("edge.md", "small.md", "empty.md"):
            assert got[name] == files[name]
        for path in written.values():
            assert reads.get(path), path
            assert all(0 < size <= MAX_SOURCE_BYTES + 1 for size, _ in reads[path]), reads[path]
            assert sum(count for _, count in reads[path]) <= MAX_SOURCE_BYTES + 1, path


@pytest.mark.usefixtures("no_git")
class TestStatusSources:
    @pytest.mark.parametrize(
        ("settle", "cap", "line"),
        [(10, 2, _counts(3, 1, 1, 1) + ABSENT), (0, 1, _counts(4, 0, 1, 1) + ABSENT)],
    )
    def test_sources_line_counts_the_selection_ingest_uses(
        self, mirror: Mirror, roots: MirrorRoots, paths: TiromexPaths, settle: int, cap: int, line: str
    ) -> None:
        _mixed(mirror, paths)
        before = state_file(paths).read_bytes()

        result = CommandTxStatus(paths, now=NOW, mirrors=roots, settle_minutes=settle, max_sources=cap).execute()

        selection = _select(roots, load_records(paths), settle=settle, cap=cap)
        lines = result.output.splitlines()
        assert result.success is True
        assert len(lines) == 10
        assert lines[7].startswith("git: ")
        assert lines[8].startswith("maintenance: ")
        assert lines[9] == line
        assert result.metadata["pending_sources"] == len(selection.pending) + len(selection.deferred)
        assert any("mirror:git/amb.md" in warning for warning in result.warnings)
        assert state_file(paths).read_bytes() == before

    @pytest.mark.parametrize(("cited", "line"), [(True, _counts(1, 0, 0, 0)), (False, _counts(0, 0, 1, 0))])
    def test_citations_in_vault_notes_turn_a_move_into_a_pending_source(
        self, mirror: Mirror, paths: TiromexPaths, tx_notes: TxNoteBuilder, cited: bool, line: str
    ) -> None:
        roots = build_mirror_roots({"git": str(mirror.root("git"))})
        mirror.write("git", "new.md", b"body")
        save_record(paths, "mirror:git/old.md", _rec(b"body"))
        value = "https://a.example/web, mirror:git/new.md" if cited else "mirror:git/new.mdx"
        tx_notes.write(tx_notes.concept(A_ID, backmatter=[f"- source:: {value}"]), A_ID)

        result = CommandTxStatus(paths, now=NOW, mirrors=roots).execute()

        assert result.output.splitlines()[9] == line
        assert result.metadata["pending_sources"] == (1 if cited else 0)

    @pytest.mark.parametrize(
        ("mirrors", "line"),
        [
            (None, "sources: no mirror roots configured"),
            ({}, "sources: no mirror roots configured"),
            ({"books": None, "gone": "/nonexistent/buvis-gone"}, _counts(0, 0, 0, 0) + ABSENT),
        ],
        ids=["none", "no-names", "all-absent"],
    )
    def test_sources_line_without_present_roots(
        self, paths: TiromexPaths, mirrors: dict[str, str | None] | None, line: str
    ) -> None:
        roots = None if mirrors is None else build_mirror_roots(mirrors)

        result = CommandTxStatus(paths, now=NOW, mirrors=roots).execute()

        lines = result.output.splitlines()
        assert result.success is True
        assert len(lines) == 10
        assert lines[9] == line
        assert result.metadata["pending_sources"] == 0

    @pytest.mark.parametrize(
        ("content", "line"),
        [
            (b"{not json", "sources: state unreadable"),
            (b'{"version": 1, "sources": {}}', _counts(1, 0, 0, 0) + ABSENT),
        ],
        ids=["junk", "valid"],
    )
    def test_unreadable_state_gives_its_own_line_and_a_warning(
        self, mirror: Mirror, roots: MirrorRoots, paths: TiromexPaths, content: bytes, line: str
    ) -> None:
        mirror.write("git", "a.md", b"a")
        target = state_file(paths)
        target.parent.mkdir(parents=True)
        target.write_bytes(content)

        result = CommandTxStatus(paths, now=NOW, mirrors=roots).execute()

        assert result.success is True
        assert result.output.splitlines()[9] == line
        assert bool(result.warnings) is (line == "sources: state unreadable")
        assert result.metadata["pending_sources"] == (0 if line == "sources: state unreadable" else 1)
        assert target.read_bytes() == content

    def test_status_is_read_only_and_reports_scan_warnings(
        self, tx_vault: TxVault, mirror: Mirror, roots: MirrorRoots, paths: TiromexPaths
    ) -> None:
        big = mirror.write("scans", "big.md", b"x" * (MAX_SOURCE_BYTES + 1))
        mirror.write("git", "a.md", b"a")
        mirror.write("git", "b.md", b"b", age=1)

        result = CommandTxStatus(paths, now=NOW, mirrors=roots).execute()

        assert result.output.splitlines()[9] == _counts(1, 1, 0, 0) + ABSENT
        assert any(f"skipped {big}: larger than 1048576 bytes" in warning for warning in result.warnings)
        assert _state_files(tx_vault) == []
