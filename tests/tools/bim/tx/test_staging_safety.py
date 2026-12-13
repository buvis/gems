"""Run safety for ``bim tx ingest`` staging: snapshots, write confinement, apply/commit, rollback, recovery.

The vault and the state home come from ``conftest.py``; every git repository lives under
``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared.format import parse_note
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.staging import (
    ApplyError,
    ConcurrentChangeError,
    RecordPendingError,
    RecordUpdate,
    RecoveryRequiredError,
    WriteSet,
    apply_and_commit,
    confine_write,
    manifest_dir,
    read_snapshots,
    recover_interrupted,
    rollback,
)
from bim.commands.tx.shared.state import SourceRecord, load_records, save_record, state_file, vault_digest
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
SUBJECT = "tx ingest: mirror:books/x.md"
TX_ID = "20261129120000a1b2c3d4-1"
CITATION = "mirror:books/x.md"
SOURCE_SHA = hashlib.sha256(b"source x\n").hexdigest()
RECORD = RecordUpdate(citation=CITATION, sha256=SOURCE_SHA)
BROKEN_STATE = b"{broken state"
A_REL = "notes/tiromex/a.md"
N_REL = "notes/tiromex/sub/n.md"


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
    """A git vault with ``a.md`` committed, an unrelated staged file and an unrelated dirty file."""
    root = init_git_vault(tx_vault.root)
    commit_file(root, A_REL, "a old\n", "feat: a")
    commit_file(root, "notes/tiromex/dirty.md", "dirty old\n", "feat: dirty")
    (root / "notes/tiromex/dirty.md").write_bytes(b"dirty, not staged\n")
    (root / "notes/tiromex/staged.md").write_bytes(b"staged by someone\n")
    git(root, "add", "--", "notes/tiromex/staged.md")
    return root


def _blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _manifest(paths: TiromexPaths) -> Path:
    target = manifest_dir(paths) / f"{TX_ID}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _write_set(top: Path, paths: TiromexPaths, extra: dict[str, bytes] | None = None) -> WriteSet:
    """Edit ``a.md`` from its committed bytes and create ``sub/n.md`` plus any ``extra`` new files."""
    write_set = WriteSet(top=top, paths=paths, writes={}, originals={})
    write_set.add(paths.folder / "a.md", b"a new\n", b"a old\n")
    write_set.add(paths.folder / "sub" / "n.md", b"n new\n", None)
    for name, data in (extra or {}).items():
        write_set.add(paths.folder / name, data, None)
    return write_set


def _apply(
    write_set: WriteSet, paths: TiromexPaths, *, record: RecordUpdate | None = RECORD, identity: GitIdentity = IDENTITY
) -> str:
    manifest = _manifest(paths)
    return apply_and_commit(
        write_set, subject=SUBJECT, tx_id=TX_ID, identity=identity, manifest=manifest, paths=paths, record=record
    )


def _git_state(top: Path) -> tuple[str, str, str]:
    """The whole index, the work-tree status and HEAD."""
    status = git(top, "status", "--porcelain=v1", "--untracked-files=all").stdout
    return git(top, "ls-files", "-s").stdout, status, head(top)


def _committed_files(top: Path, sha: str) -> list[str]:
    return sorted(git(top, "diff-tree", "--no-commit-id", "--name-only", "-r", sha).stdout.split())


def _pre_commit_hook(top: Path, body: str) -> None:
    hook = top / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    hook.chmod(0o755)


def _subcommand(argv: list[str]) -> str:
    index = 3
    while index < len(argv) and argv[index] == "-c":
        index += 2
    return argv[index] if index < len(argv) else ""


def _raise_after_git(
    monkeypatch: pytest.MonkeyPatch, sub: str, error: BaseException, observe: Callable[[], None] | None = None
) -> None:
    """Raise ``error`` right after the first successful ``git <sub>`` run, as a signal would.

    ``observe`` runs at that moment, before the raise, to look at what is on disk then.
    """
    real = subprocess.run

    def run(argv: Any, *args: Any, **kwargs: Any) -> Any:
        result = real(argv, *args, **kwargs)
        if isinstance(argv, list) and argv[:1] == ["git"] and _subcommand([str(part) for part in argv]) == sub:
            if result.returncode == 0:
                monkeypatch.setattr(subprocess, "run", real)
                if observe is not None:
                    observe()
                raise error
        return result

    monkeypatch.setattr(subprocess, "run", run)


def _now() -> datetime:
    """The current time, truncated to the second so a second-precision stamp can compare."""
    return datetime.now(UTC).replace(microsecond=0)


def _assert_ingested_since(record: SourceRecord, start: datetime) -> None:
    """``ingested_at`` is an aware ISO 8601 time between ``start`` and now."""
    stamp = datetime.fromisoformat(record.ingested_at)
    assert stamp.utcoffset() is not None
    assert start <= stamp <= datetime.now(UTC)


def _break_state(paths: TiromexPaths) -> None:
    target = state_file(paths)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(BROKEN_STATE)


def _land_without_record(top: Path, paths: TiromexPaths, extra: dict[str, bytes] | None = None) -> str:
    """Land a commit whose record store fails, leaving its manifest; then repair the state file."""
    _break_state(paths)
    with pytest.raises(RecordPendingError) as raised:
        _apply(_write_set(top, paths, extra), paths)
    state_file(paths).unlink()
    return raised.value.sha


def _replace(value: Any, old: str, new: str) -> Any:
    if isinstance(value, dict):
        return {(new if key == old else key): _replace(item, old, new) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace(item, old, new) for item in value]
    return new if value == old else value


def _symlinked_file(folder: Path, zettelkasten: Path, tmp_path: Path) -> Path:
    (folder / "a.md").write_bytes(b"a\n")
    (folder / "link.md").symlink_to(folder / "a.md")
    return folder / "link.md"


def _symlinked_dir(folder: Path, zettelkasten: Path, tmp_path: Path) -> Path:
    (folder / "sub").mkdir()
    (folder / "linkdir").symlink_to(folder / "sub", target_is_directory=True)
    return folder / "linkdir" / "n.md"


def _via_outer_symlink(folder: Path, zettelkasten: Path, tmp_path: Path) -> Path:
    (tmp_path / "alias").symlink_to(zettelkasten, target_is_directory=True)
    return tmp_path / "alias" / "tiromex" / "n.md"


def _symlinked_grandparent(folder: Path, zettelkasten: Path, tmp_path: Path) -> Path:
    (tmp_path / "outside" / "deep").mkdir(parents=True)
    (folder / "linkdir").symlink_to(tmp_path / "outside", target_is_directory=True)
    return folder / "linkdir" / "deep" / "n.md"


REFUSED: dict[str, Callable[[Path, Path, Path], Path]] = {
    "relative": lambda folder, zk, tmp: Path("notes/tiromex/a.md"),
    "dotdot-inside": lambda folder, zk, tmp: folder / "sub" / ".." / "a.md",
    "outside-folder": lambda folder, zk, tmp: zk / "a.md",
    "prefix-sibling": lambda folder, zk, tmp: zk / "tiromex-old" / "a.md",
    "foreign-path-holding-the-folder-name": lambda folder, zk, tmp: tmp / "etc" / "notes" / "tiromex" / "x.md",
    "symlinked-file": _symlinked_file,
    "symlinked-dir": _symlinked_dir,
    "symlinked-grandparent": _symlinked_grandparent,
    "outer-symlink": _via_outer_symlink,
}


def _outside(tmp_path: Path) -> Path:
    outside = tmp_path / "outside"
    outside.mkdir(exist_ok=True)
    return outside


def _through_symlinked_dir(top: Path, tmp_path: Path) -> str:
    (top / "notes/tiromex/linkdir").symlink_to(_outside(tmp_path), target_is_directory=True)
    return "notes/tiromex/linkdir/a.md"


# A manifest's vault-relative ``a.md`` path replaced by a hostile one; each also makes ``tmp_path/outside``.
TAMPERED: dict[str, Callable[[Path, Path], str]] = {
    "dotdot": lambda top, tmp: (_outside(tmp), "notes/tiromex/sub/../a.md")[1],
    "outside-folder": lambda top, tmp: (_outside(tmp), "notes/a.md")[1],
    "prefix-sibling": lambda top, tmp: (_outside(tmp), "notes/tiromex-old/a.md")[1],
    "symlinked-dir": _through_symlinked_dir,
    "absolute-elsewhere": lambda top, tmp: str(_outside(tmp) / "notes/tiromex/a.md"),
}


class TestConfineWrite:
    def test_accepts_an_existing_or_new_nested_file_under_the_folder(self, paths: TiromexPaths) -> None:
        existing = paths.folder / "a.md"
        existing.write_bytes(b"a\n")
        nested = paths.folder / "sub" / "deep" / "n.md"

        assert confine_write(paths, existing) == existing
        assert confine_write(paths, nested) == nested

    def test_confines_to_the_configured_folder_not_to_a_fixed_name(self, paths: TiromexPaths) -> None:
        other = resolve_tiromex(paths.zettelkasten, "other")
        other.folder.mkdir()
        nested = other.folder / "sub" / "deep" / "n.md"

        assert confine_write(other, nested) == nested
        with pytest.raises(ApplyError):
            confine_write(other, paths.folder / "a.md")

    @pytest.mark.parametrize("case", list(REFUSED))
    def test_refuses_relative_dotdot_outside_and_symlinked_targets(
        self, tmp_path: Path, paths: TiromexPaths, case: str
    ) -> None:
        target = REFUSED[case](paths.folder, paths.zettelkasten, tmp_path)

        with pytest.raises(ApplyError):
            confine_write(paths, target)

    def test_write_set_records_the_given_original_and_refuses_outside_targets(
        self, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        edited, created = paths.folder / "a.md", paths.folder / "n.md"
        edited.write_bytes(b"on disk now\n")
        write_set = WriteSet(top=tx_vault.root, paths=paths, writes={}, originals={})

        write_set.add(edited, b"a new\n", b"a planned from\n")
        write_set.add(created, b"n new\n", None)
        with pytest.raises(ApplyError):
            write_set.add(paths.zettelkasten / "x.md", b"x\n", None)

        assert write_set.writes == {edited: b"a new\n", created: b"n new\n"}
        assert write_set.originals == {edited: b"a planned from\n", created: None}


class TestReadSnapshots:
    def test_reads_every_note_keyed_by_vault_relative_path(
        self, tmp_path: Path, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        concept = tx_notes.write(tx_notes.concept(title="Čaj is tea"), "20260411145300")
        index = tx_notes.write(tx_notes.index(), "20260411140000", paths.folder / "mocs")
        (paths.folder / "readme.txt").write_text("not a note\n", encoding="utf-8")
        outside = tmp_path / "outside.md"
        outside.write_text(tx_notes.concept(title="Outside the folder"), encoding="utf-8")
        (paths.folder / "escape.md").symlink_to(outside)

        snapshots, warnings = read_snapshots(paths)

        files = {"notes/tiromex/20260411145300.md": concept, "notes/tiromex/mocs/20260411140000.md": index}
        assert warnings == []
        assert sorted(snapshots) == sorted(files)
        for rel, file in files.items():
            snapshot = snapshots[rel]
            expected = parse_note(file.read_text(encoding="utf-8"), rel)
            assert snapshot.file == file
            assert snapshot.raw == file.read_bytes()
            assert (snapshot.note.path, snapshot.note.kind, snapshot.note.body) == (
                expected.path,
                expected.kind,
                expected.body,
            )
        assert snapshots[sorted(files)[0]].note.kind != snapshots[sorted(files)[1]].note.kind

    def test_unparseable_notes_are_skipped_with_a_warning(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> None:
        tx_notes.write(tx_notes.concept(), "20260411145300")
        (paths.folder / "bad.md").write_bytes(b"no front matter here\n")
        (paths.folder / "binary.md").write_bytes(b"---\nid: \xff\xfe\n---\n")

        snapshots, warnings = read_snapshots(paths)

        assert list(snapshots) == ["notes/tiromex/20260411145300.md"]
        assert len(warnings) == 2
        for name, line in zip(["bad.md", "binary.md"], sorted(warnings), strict=True):
            assert line.startswith("skipped unparseable note ")
            assert f"notes/tiromex/{name}: " in line

    def test_empty_folder_gives_no_snapshot_and_no_warning(self, paths: TiromexPaths) -> None:
        assert read_snapshots(paths) == ({}, [])


class TestManifestDir:
    def test_is_the_staging_dir_named_by_the_vault_digest(
        self, tmp_path: Path, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        zettelkasten = tmp_path / "vault2" / "notes"
        (zettelkasten / "tiromex").mkdir(parents=True)
        other = resolve_tiromex(zettelkasten, "tiromex")

        assert manifest_dir(paths) == tx_vault.state_home / "bim" / "tx" / "staging" / vault_digest(paths)
        assert manifest_dir(other) == tx_vault.state_home / "bim" / "tx" / "staging" / vault_digest(other)
        assert manifest_dir(paths) != manifest_dir(other)


class TestRollback:
    def test_restores_owned_targets_and_leaves_changed_ones(self, paths: TiromexPaths) -> None:
        owned_edit, owned_new, changed_edit, changed_new = (paths.folder / n for n in ("a.md", "n.md", "c.md", "d.md"))
        owned_edit.write_bytes(b"ours a\n")
        owned_new.write_bytes(b"ours n\n")
        changed_edit.write_bytes(b"OURS c\n")  # same length as our bytes, different content
        changed_new.write_bytes(b"ours d\nand theirs\n")
        writes = {owned_edit: b"ours a\n", owned_new: b"ours n\n", changed_edit: b"ours c\n", changed_new: b"ours d\n"}
        originals = {owned_edit: b"a before\n", owned_new: None, changed_edit: b"c before\n", changed_new: None}

        lines = rollback(writes, originals)

        assert owned_edit.read_bytes() == b"a before\n"
        assert not owned_new.exists()
        assert changed_edit.read_bytes() == b"OURS c\n"
        assert changed_new.read_bytes() == b"ours d\nand theirs\n"
        assert sorted(lines) == [
            f"left in place, changed by another writer: {changed_edit}",
            f"left in place, changed by another writer: {changed_new}",
        ]
        assert rollback({}, {}) == []


class TestApplyAndCommit:
    def test_commits_exactly_the_write_set_and_stores_the_record(self, top: Path, paths: TiromexPaths) -> None:
        before = head(top)
        _, status_before, _ = _git_state(top)
        start = _now()

        sha = _apply(_write_set(top, paths), paths)

        assert sha == head(top) != before
        assert git(top, "rev-parse", f"{sha}^").stdout.strip() == before
        assert git(top, "log", "-1", "--format=%B", sha).stdout.strip() == f"{SUBJECT}\n\nTx-Id: {TX_ID}"
        assert _committed_files(top, sha) == [A_REL, N_REL]
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert (top / N_REL).read_bytes() == b"n new\n"
        assert _git_state(top)[1] == status_before
        assert (top / "notes/tiromex/dirty.md").read_bytes() == b"dirty, not staged\n"
        blobs = git(top, "ls-files", "-s", "--", "notes/tiromex/staged.md", "notes/tiromex/dirty.md").stdout
        assert _blob(b"staged by someone\n") in blobs
        assert _blob(b"dirty old\n") in blobs
        assert load_records(paths)[CITATION].sha256 == SOURCE_SHA
        _assert_ingested_since(load_records(paths)[CITATION], start)
        assert not _manifest(paths).exists()

    def test_move_record_replaces_only_the_old_citation(self, top: Path, paths: TiromexPaths) -> None:
        kept = SourceRecord(sha256="1" * 64, ingested_at="2026-11-01T10:00:00+00:00")
        save_record(paths, CITATION, SourceRecord(sha256="0" * 64, ingested_at="2026-11-01T09:00:00+00:00"))
        save_record(paths, f"{CITATION}.bak", kept)
        moved = RecordUpdate(citation="mirror:books/moved/x.md", sha256=SOURCE_SHA, old_citation=CITATION)
        start = _now()

        _apply(_write_set(top, paths), paths, record=moved)

        records = load_records(paths)
        assert set(records) == {f"{CITATION}.bak", "mirror:books/moved/x.md"}
        assert records["mirror:books/moved/x.md"].sha256 == SOURCE_SHA
        _assert_ingested_since(records["mirror:books/moved/x.md"], start)
        assert records[f"{CITATION}.bak"] == kept

    def test_journal_only_transaction_stores_no_record(self, top: Path, paths: TiromexPaths) -> None:
        sha = _apply(_write_set(top, paths), paths, record=None)

        assert sha == head(top)
        assert not state_file(paths).exists()
        assert not _manifest(paths).exists()

    def test_commit_carries_the_tx_identity_unsigned_under_hostile_env(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        git(top, "config", "commit.gpgsign", "true")
        for name in IDENTITY_VARS:
            monkeypatch.setenv(name, "leaky@host")
        other = GitIdentity(name="Other Tx", email="other-tx@example.net")

        sha = _apply(_write_set(top, paths), paths, identity=other)

        out = git(top, "log", "-1", "--format=%an|%ae|%cn|%ce", sha).stdout.strip()
        assert out == "Other Tx|other-tx@example.net|Other Tx|other-tx@example.net"
        assert "gpgsig" not in git(top, "cat-file", "commit", sha).stdout

    def test_failing_pre_commit_hook_rolls_back_byte_for_byte_and_unstages(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        manifest = _manifest(paths)
        _pre_commit_hook(  # the crash journal must exist while git commits our writes
            top, f"if [ -f '{manifest}' ]; then echo 'hook says no' >&2; else echo 'no manifest' >&2; fi\nexit 1\n"
        )
        state_before = _git_state(top)

        with pytest.raises(ApplyError) as raised:
            _apply(_write_set(top, paths), paths)

        assert "hook says no" in str(raised.value)
        assert not isinstance(raised.value, (ConcurrentChangeError, RecoveryRequiredError))
        assert _git_state(top) == state_before
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not (top / N_REL).exists()
        assert (top / "notes/tiromex/dirty.md").read_bytes() == b"dirty, not staged\n"
        assert (top / "notes/tiromex/staged.md").read_bytes() == b"staged by someone\n"
        assert not state_file(paths).exists()
        assert not _manifest(paths).exists()

    def test_target_another_writer_changed_during_the_commit_is_left_in_place(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        _pre_commit_hook(top, f"printf 'A NEW\\n' > {A_REL}\nexit 1\n")  # same length as our b"a new\n"
        before = head(top)

        with pytest.raises(ApplyError) as raised:
            _apply(_write_set(top, paths), paths)

        assert re.search(r"left in place, changed by another writer: \S*notes/tiromex/a\.md", str(raised.value))
        assert head(top) == before
        assert (top / A_REL).read_bytes() == b"A NEW\n"
        assert not (top / N_REL).exists()
        assert git(top, "diff", "--cached", "--name-only").stdout.split() == ["notes/tiromex/staged.md"]
        assert not _manifest(paths).exists()

    @pytest.mark.parametrize(
        "change",
        [
            lambda top: commit_file(top, A_REL, "a committed by another\n", "feat: other"),
            lambda top: commit_file(top, A_REL, "a OLD\n", "feat: other"),
            lambda top: (top / A_REL).write_bytes(b"a dirty\n"),
            lambda top: (
                (top / A_REL).write_bytes(b"a staged\n"),
                git(top, "add", "--", A_REL),
                (top / A_REL).write_bytes(b"a old\n"),
            ),
            lambda top: ((top / N_REL).parent.mkdir(), (top / N_REL).write_bytes(b"n by another\n")),
            lambda top: (
                (top / N_REL).parent.mkdir(),
                (top / N_REL).write_bytes(b"n staged\n"),
                git(top, "add", "--", N_REL),
                (top / N_REL).unlink(),
            ),
        ],
        ids=[
            "changed-and-committed",
            "changed-and-committed-same-length",
            "dirty",
            "staged-bytes-equal",
            "new-file-appeared",
            "staged-absent-new-file",
        ],
    )
    def test_target_changed_since_the_plan_raises_and_writes_nothing(
        self, top: Path, paths: TiromexPaths, change: Callable[[Path], object]
    ) -> None:
        change(top)
        state_before = _git_state(top)
        a_before = (top / A_REL).read_bytes()
        n_before = (top / N_REL).read_bytes() if (top / N_REL).exists() else None

        with pytest.raises(ConcurrentChangeError) as raised:
            _apply(_write_set(top, paths), paths)

        assert isinstance(raised.value, ApplyError)
        assert _git_state(top) == state_before
        assert (top / A_REL).read_bytes() == a_before
        assert ((top / N_REL).read_bytes() if (top / N_REL).exists() else None) == n_before
        assert not _manifest(paths).exists()
        assert not state_file(paths).exists()

    @pytest.mark.parametrize("error_type", [KeyboardInterrupt, SystemExit])
    def test_interrupt_after_the_commit_keeps_it_and_stores_the_record(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, error_type: type[BaseException]
    ) -> None:
        before = head(top)
        error = error_type("stop")
        _raise_after_git(monkeypatch, "commit", error)
        start = _now()

        with pytest.raises(error_type) as raised:
            _apply(_write_set(top, paths), paths)

        assert raised.value is error
        assert head(top) != before
        assert git(top, "log", "-1", "--format=%B").stdout.strip() == f"{SUBJECT}\n\nTx-Id: {TX_ID}"
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert (top / N_REL).read_bytes() == b"n new\n"
        assert git(top, "status", "--porcelain", "--", A_REL, N_REL).stdout == ""
        assert load_records(paths)[CITATION].sha256 == SOURCE_SHA
        _assert_ingested_since(load_records(paths)[CITATION], start)
        assert not _manifest(paths).exists()

    def test_interrupt_before_the_commit_rolls_back_unstages_and_re_raises(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        state_before = _git_state(top)
        error = KeyboardInterrupt("stop")
        journal_seen: list[bool] = []
        _raise_after_git(monkeypatch, "add", error, lambda: journal_seen.append(_manifest(paths).is_file()))

        with pytest.raises(KeyboardInterrupt) as raised:
            _apply(_write_set(top, paths), paths)

        assert journal_seen == [True]  # a SIGKILL at this point would still leave the crash journal
        assert raised.value is error
        assert _git_state(top) == state_before
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not (top / N_REL).exists()
        assert not state_file(paths).exists()
        assert not _manifest(paths).exists()

    def test_record_failure_after_the_commit_raises_record_pending_and_keeps_the_manifest(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        before = head(top)
        _break_state(paths)

        with pytest.raises(RecordPendingError) as raised:
            _apply(_write_set(top, paths), paths)

        assert not isinstance(raised.value, ApplyError)
        assert raised.value.sha == head(top) != before
        assert _committed_files(top, raised.value.sha) == [A_REL, N_REL]
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert _manifest(paths).is_file()
        assert state_file(paths).read_bytes() == BROKEN_STATE


class TestRecoverInterrupted:
    def test_landed_commit_behind_an_advanced_head_keeps_files_and_stores_the_record(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        start = _now()
        landed = _land_without_record(top, paths)
        advanced = commit_file(top, "notes/tiromex/later.md", "later\n", "feat: later")

        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        assert head(top) == advanced
        assert git(top, "rev-parse", f"{advanced}^").stdout.strip() == landed
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert (top / N_REL).read_bytes() == b"n new\n"
        assert load_records(paths)[CITATION].sha256 == SOURCE_SHA
        _assert_ingested_since(load_records(paths)[CITATION], start)
        assert not _manifest(paths).exists()
        assert recover_interrupted(paths, top) == []

    def test_unlanded_apply_is_unstaged_and_rolled_back_leaving_changed_files(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        before = head(top)
        _land_without_record(top, paths, {"c.md": b"c ours\n"})
        git(top, "reset", "-q", "--soft", before)  # our blobs stay staged
        git(top, "reflog", "expire", "--expire=now", "--all")  # recovery cannot find the commit
        (paths.folder / "c.md").write_bytes(b"C OURS\n")  # same length as our bytes, different content

        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        assert any("left in place, changed by another writer" in line and "c.md" in line for line in lines)
        assert head(top) == before
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not (top / N_REL).exists()
        assert (paths.folder / "c.md").read_bytes() == b"C OURS\n"
        assert git(top, "ls-files", "-s", "--", A_REL).stdout.split()[1] == _blob(b"a old\n")
        assert git(top, "ls-files", "--", N_REL).stdout == ""
        assert (top / "notes/tiromex/dirty.md").read_bytes() == b"dirty, not staged\n"
        assert load_records(paths) == {}
        assert not _manifest(paths).exists()

    def test_git_failure_during_recovery_raises_recovery_required_and_keeps_the_manifest(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        _land_without_record(top, paths)
        manifest = _manifest(paths)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["head_before"] = "0" * 40  # an object git does not have, so the landed-commit search fails
        manifest.write_text(json.dumps(data), encoding="utf-8")
        kept = manifest.read_bytes()

        with pytest.raises(RecoveryRequiredError) as raised:
            recover_interrupted(paths, top)

        assert manifest.name in str(raised.value)
        assert manifest.read_bytes() == kept
        assert load_records(paths) == {}

    @pytest.mark.parametrize("bad", list(TAMPERED))
    def test_manifest_path_outside_the_folder_is_refused_and_kept(
        self, tmp_path: Path, top: Path, paths: TiromexPaths, bad: str
    ) -> None:
        landed = _land_without_record(top, paths)
        manifest = _manifest(paths)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        tampered = _replace(data, A_REL, TAMPERED[bad](top, tmp_path))
        assert tampered != data
        manifest.write_text(json.dumps(tampered), encoding="utf-8")
        tampered_bytes = manifest.read_bytes()

        with pytest.raises(ApplyError) as raised:
            recover_interrupted(paths, top)

        assert manifest.name in str(raised.value)
        assert manifest.read_bytes() == tampered_bytes
        assert load_records(paths) == {}
        assert head(top) == landed
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert not (top / "notes/a.md").exists()
        assert not (top / "notes/tiromex-old").exists()
        assert list((tmp_path / "outside").iterdir()) == []

    def test_manifest_of_a_vault_with_another_folder_name_is_refused_and_kept(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        landed = _land_without_record(top, paths)  # its manifest names notes/tiromex/... paths
        other = resolve_tiromex(paths.zettelkasten, "other")
        other.folder.mkdir()
        manifest = _manifest(paths)
        manifest_bytes = manifest.read_bytes()
        assert manifest_dir(other) == manifest.parent  # same vault root, so recovery finds it

        with pytest.raises(ApplyError) as raised:
            recover_interrupted(other, top)

        assert manifest.name in str(raised.value)
        assert manifest.read_bytes() == manifest_bytes
        assert load_records(other) == {}
        assert head(top) == landed
        assert (top / A_REL).read_bytes() == b"a new\n"
