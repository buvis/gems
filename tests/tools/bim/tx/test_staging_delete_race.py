"""Delete-time race in ``bim tx`` staging: a delete verifies the target's bytes when it happens.

The vault and the state home come from ``conftest.py``; every git repository lives under
``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared import staging
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.staging import ApplyError, RecordUpdate, WriteSet, apply_and_commit, manifest_dir
from bim.commands.tx.shared.state import load_records
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
SUBJECT = "tx ingest: mirror:books/x.md"
TX_ID = "20261129120000a1b2c3d4-1"
CITATION = "mirror:books/x.md"
RECORD = RecordUpdate(citation=CITATION, sha256=hashlib.sha256(b"source x\n").hexdigest())
A_REL = "notes/tiromex/a.md"
D_REL = "notes/tiromex/d.md"
E_REL = "notes/tiromex/e.md"


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def top(tx_vault: TxVault) -> Path:
    """A git vault with ``a.md``, ``d.md`` and ``e.md`` committed."""
    root = init_git_vault(tx_vault.root)
    commit_file(root, A_REL, "a old\n", "feat: a")
    commit_file(root, D_REL, "d old\n", "feat: d")
    commit_file(root, E_REL, "e old\n", "feat: e")
    return root


def _manifest(paths: TiromexPaths) -> Path:
    target = manifest_dir(paths) / f"{TX_ID}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _write_set(top: Path, paths: TiromexPaths, *, delete: tuple[str, ...] = ("d.md",)) -> WriteSet:
    """Rewrite ``a.md`` first, then delete each of ``delete`` from its committed bytes."""
    write_set = WriteSet(top=top, paths=paths, writes={}, originals={})
    write_set.add(paths.folder / "a.md", b"a new\n", b"a old\n")
    for name in delete:
        write_set.add(paths.folder / name, None, f"{name[0]} old\n".encode())
    return write_set


def _apply(write_set: WriteSet, paths: TiromexPaths) -> str:
    return apply_and_commit(
        write_set,
        subject=SUBJECT,
        tx_id=TX_ID,
        identity=IDENTITY,
        manifest=_manifest(paths),
        paths=paths,
        record=RECORD,
    )


def _edit_after_write_of(monkeypatch: pytest.MonkeyPatch, written: str, target: Path, data: bytes) -> list[str]:
    """Right after ``written`` is written, another writer replaces the bytes of ``target`` (once)."""
    real_write = staging.atomic_write_bytes
    edits: list[str] = []

    def write(*args: Any, **kwargs: Any) -> Any:
        result = real_write(*args, **kwargs)
        if Path(args[0]).name == written and not edits:
            target.write_bytes(data)
            edits.append(target.name)
        return result

    monkeypatch.setattr(staging, "atomic_write_bytes", write)
    return edits


def _files_in(folder: Path) -> list[str]:
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file())


class TestDeleteRace:
    @pytest.mark.parametrize("edited", [b"d EDITED by someone else\n", b"d OLD\n"], ids=["longer", "same-length"])
    def test_delete_of_a_target_edited_during_the_earlier_write_is_refused_and_the_edit_kept(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, edited: bytes
    ) -> None:
        before = head(top)
        edits = _edit_after_write_of(monkeypatch, "a.md", paths.folder / "d.md", edited)
        files_before = _files_in(paths.folder)

        with pytest.raises(ApplyError):
            _apply(_write_set(top, paths), paths)

        assert edits == ["d.md"]
        assert (top / D_REL).read_bytes() == edited
        assert _files_in(paths.folder) == files_before  # no moved-aside copy is left behind
        assert head(top) == before

    def test_refused_delete_rolls_back_the_earlier_write_and_stores_no_record(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        _edit_after_write_of(monkeypatch, "a.md", paths.folder / "d.md", b"d EDITED\n")

        with pytest.raises(ApplyError):
            _apply(_write_set(top, paths), paths)

        assert (top / A_REL).read_bytes() == b"a old\n"
        assert git(top, "diff", "--cached", "--name-only").stdout == ""
        assert load_records(paths) == {}
        assert not _manifest(paths).exists()

    def test_only_the_raced_delete_is_refused_when_two_targets_are_deleted(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        before = head(top)
        _edit_after_write_of(monkeypatch, "a.md", paths.folder / "e.md", b"e EDITED\n")

        with pytest.raises(ApplyError):
            _apply(_write_set(top, paths, delete=("d.md", "e.md")), paths)

        assert (top / E_REL).read_bytes() == b"e EDITED\n"
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert (top / D_REL).read_bytes() == b"d old\n"  # an unraced delete done earlier is undone too
        assert head(top) == before

    def test_unraced_delete_removes_the_file_and_commits_it_with_the_rewrite(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        before = head(top)

        sha = _apply(_write_set(top, paths), paths)

        assert sha == head(top) != before
        assert not (top / D_REL).exists()
        assert (top / A_REL).read_bytes() == b"a new\n"
        changed = git(top, "diff-tree", "--no-commit-id", "--name-status", "-r", sha).stdout.split()
        assert changed == ["M", A_REL, "D", D_REL]
        assert "d.md" not in _files_in(paths.folder)
        assert "e.md" in _files_in(paths.folder)
        assert load_records(paths)[CITATION].sha256 == RECORD.sha256
        assert not _manifest(paths).exists()
