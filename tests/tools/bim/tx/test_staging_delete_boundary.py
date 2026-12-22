"""Delete-boundary race in ``bim tx`` staging: a writer replaces the target after the final check.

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
from bim.commands.tx.shared.staging import ConcurrentChangeError, RecordUpdate, WriteSet, apply_and_commit, manifest_dir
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


def _write_set(top: Path, paths: TiromexPaths, *, delete: str = "d.md") -> WriteSet:
    """Rewrite ``a.md`` first, then delete ``delete`` from its committed bytes."""
    write_set = WriteSet(top=top, paths=paths, writes={}, originals={})
    write_set.add(paths.folder / "a.md", b"a new\n", b"a old\n")
    write_set.add(paths.folder / delete, None, f"{delete[0]} old\n".encode())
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


def _edit_after_check_of(monkeypatch: pytest.MonkeyPatch, a_file: Path, target: Path, data: bytes) -> list[str]:
    """Once ``a_file`` holds its new bytes, the first read of ``target`` returns, then a writer replaces it."""
    real_read = staging._read
    edits: list[str] = []

    def read(path: Any, *args: Any, **kwargs: Any) -> Any:
        result = real_read(path, *args, **kwargs)
        if Path(path) == target and not edits and a_file.read_bytes() == b"a new\n":
            target.write_bytes(data)
            edits.append(target.name)
        return result

    monkeypatch.setattr(staging, "_read", read)
    return edits


def _vault_files(top: Path) -> dict[str, bytes]:
    return {
        path.relative_to(top).as_posix(): path.read_bytes()
        for path in top.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(top).parts
    }


class TestDeleteBoundary:
    @pytest.mark.parametrize(
        ("name", "edited"),
        [("d.md", b"d EDITED at the boundary\n"), ("e.md", b"e OLD!\n")],
        ids=["longer", "same-length"],
    )
    def test_replacement_between_final_check_and_removal_is_refused_and_its_bytes_survive(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, name: str, edited: bytes
    ) -> None:
        before = head(top)
        target = paths.folder / name
        edits = _edit_after_check_of(monkeypatch, paths.folder / "a.md", target, edited)

        with pytest.raises(ConcurrentChangeError):
            _apply(_write_set(top, paths, delete=name), paths)

        assert edits == [name]
        assert edited in _vault_files(top).values()  # at the target or at a recovery path, never lost
        if target.exists():
            assert target.read_bytes() == edited
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert head(top) == before
        assert git(top, "diff", "--cached", "--name-only").stdout == ""
        assert load_records(paths) == {}

    def test_unraced_delete_removes_the_target_and_leaves_no_recovery_file(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        before = head(top)
        files_before = set(_vault_files(top))

        sha = _apply(_write_set(top, paths), paths)

        assert sha == head(top) != before
        assert git(top, "diff-tree", "--no-commit-id", "--name-status", "-r", sha).stdout.split() == [
            "M",
            A_REL,
            "D",
            D_REL,
        ]
        assert not (top / D_REL).exists()
        assert set(_vault_files(top)) == files_before - {D_REL}
        assert (top / E_REL).read_bytes() == b"e old\n"

    def test_rewrite_to_the_same_bytes_at_the_boundary_is_not_refused(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        edits = _edit_after_check_of(monkeypatch, paths.folder / "a.md", paths.folder / "d.md", b"d old\n")

        sha = _apply(_write_set(top, paths), paths)

        assert edits == ["d.md"]
        assert sha == head(top)
        assert not (top / D_REL).exists()
        assert D_REL not in _vault_files(top)
        assert {A_REL, E_REL} <= set(_vault_files(top))
        assert all("d old" not in text.decode() for text in _vault_files(top).values())
