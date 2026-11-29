"""Tests for the per-vault tx source state file (PRD 00153).

The vault and the state home come from ``conftest.py``; no test reads the private vault.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.state import (
    SourceRecord,
    StateError,
    load_records,
    move_record,
    save_record,
    state_file,
    vault_digest,
)
from buvis.pybase.filesystem import atomic_write_text

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxVault

STAMP = "2027-05-01T10:00:00+00:00"
LATER = "2027-05-20T08:30:00+02:00"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _rec(data: bytes, stamp: str = STAMP) -> SourceRecord:
    return SourceRecord(sha256=_sha(data), ingested_at=stamp)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


def _other_paths(tmp_path: Path) -> TiromexPaths:
    zettelkasten = tmp_path.resolve() / "vault2" / "notes"
    (zettelkasten / "tiromex").mkdir(parents=True)
    return resolve_tiromex(zettelkasten, "tiromex")


def _state_files(vault: TxVault) -> list[Path]:
    return sorted(path for path in vault.state_home.rglob("*") if path.is_file())


class TestState:
    def test_state_file_is_named_by_the_vault_digest_and_differs_per_vault(
        self, tmp_path: Path, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        other = _other_paths(tmp_path)
        digest = hashlib.sha256(str(paths.vault_root.resolve()).encode()).hexdigest()[:12]

        assert vault_digest(paths) == digest
        assert vault_digest(other) != digest
        assert state_file(paths) == tx_vault.state_home / "bim" / "tx" / f"sources-{digest}.json"
        assert state_file(other) == tx_vault.state_home / "bim" / "tx" / f"sources-{vault_digest(other)}.json"
        assert _state_files(tx_vault) == []

    def test_missing_file_gives_no_records_and_creates_nothing(self, tx_vault: TxVault, paths: TiromexPaths) -> None:
        assert load_records(paths) == {}
        assert list(tx_vault.state_home.iterdir()) == []

    def test_saved_records_round_trip_in_the_versioned_shape(self, tmp_path: Path, paths: TiromexPaths) -> None:
        save_record(paths, "mirror:git/a.md", _rec(b"a"))
        save_record(paths, "mirror:scans/2026/b.md", _rec(b"b", LATER))

        assert load_records(paths) == {
            "mirror:git/a.md": _rec(b"a"),
            "mirror:scans/2026/b.md": _rec(b"b", LATER),
        }
        assert json.loads(state_file(paths).read_text(encoding="utf-8")) == {
            "version": 1,
            "sources": {
                "mirror:git/a.md": {"sha256": _sha(b"a"), "ingested_at": STAMP},
                "mirror:scans/2026/b.md": {"sha256": _sha(b"b"), "ingested_at": LATER},
            },
        }
        assert load_records(_other_paths(tmp_path)) == {}

    def test_saving_a_known_citation_replaces_its_record(self, paths: TiromexPaths) -> None:
        save_record(paths, "mirror:git/a.md", _rec(b"a"))
        save_record(paths, "mirror:git/ab.md", _rec(b"ab"))
        save_record(paths, "mirror:git/a.md", _rec(b"a2", LATER))

        assert load_records(paths) == {"mirror:git/a.md": _rec(b"a2", LATER), "mirror:git/ab.md": _rec(b"ab")}

    def test_move_record_drops_the_old_citation_and_keeps_the_others(self, paths: TiromexPaths) -> None:
        save_record(paths, "mirror:git/old.md", _rec(b"x"))
        save_record(paths, "mirror:git/old.md.keep", _rec(b"keep"))
        save_record(paths, "mirror:scans/copy.md", _rec(b"x"))

        move_record(paths, "mirror:git/old.md", "mirror:scans/new.md", _rec(b"x", LATER))

        assert load_records(paths) == {
            "mirror:scans/new.md": _rec(b"x", LATER),
            "mirror:git/old.md.keep": _rec(b"keep"),
            "mirror:scans/copy.md": _rec(b"x"),
        }

    def test_hand_written_valid_file_loads(self, paths: TiromexPaths) -> None:
        target = state_file(paths)
        target.parent.mkdir(parents=True)
        payload = {"version": 1, "sources": {"mirror:git/a.md": {"sha256": _sha(b"a"), "ingested_at": LATER}}}
        target.write_text(json.dumps(payload), encoding="utf-8")

        assert load_records(paths) == {"mirror:git/a.md": _rec(b"a", LATER)}

    @pytest.mark.parametrize(
        "content",
        [
            b"{not json",
            b"\xff\xfe{",
            b"[]",
            b'{"version": 2, "sources": {}}',
            b'{"sources": {}}',
            b'{"version": 1}',
            b'{"version": 1, "sources": []}',
            b'{"version": 1, "sources": {"mirror:git/a.md": "abc"}}',
            b'{"version": 1, "sources": {"mirror:git/a.md": {"sha256": "abc"}}}',
            b'{"version": 1, "sources": {"mirror:git/a.md": {"sha256": 1, "ingested_at": "x"}}}',
            b'{"version": 1, "sources": {"mirror:git/a.md": {"sha256": "abc", "ingested_at": 5}}}',
        ],
        ids=[
            "junk",
            "bad-bytes",
            "list",
            "version-2",
            "no-version",
            "no-sources",
            "sources-list",
            "record-string",
            "no-ingested-at",
            "sha-int",
            "stamp-int",
        ],
    )
    def test_bad_file_raises_state_error(self, paths: TiromexPaths, content: bytes) -> None:
        target = state_file(paths)
        target.parent.mkdir(parents=True)
        target.write_bytes(content)

        with pytest.raises(StateError):
            load_records(paths)
        assert target.read_bytes() == content

    @pytest.mark.parametrize("content", [b"{not json", b'{"version": 2, "sources": {}}'], ids=["junk", "version-2"])
    @pytest.mark.parametrize("write", ["save", "move"])
    def test_writing_over_a_corrupt_file_raises_and_keeps_its_bytes(
        self, paths: TiromexPaths, content: bytes, write: str
    ) -> None:
        target = state_file(paths)
        target.parent.mkdir(parents=True)
        target.write_bytes(content)

        with pytest.raises(StateError):
            if write == "save":
                save_record(paths, "mirror:git/a.md", _rec(b"a"))
            else:
                move_record(paths, "mirror:git/old.md", "mirror:git/new.md", _rec(b"a"))
        assert target.read_bytes() == content

    def test_save_and_move_write_the_state_file_atomically(
        self, monkeypatch: pytest.MonkeyPatch, paths: TiromexPaths
    ) -> None:
        hits: list[bool] = []

        def spy(*args: Any, **kwargs: Any) -> Any:
            given = [Path(arg) for arg in [*args, *kwargs.values()] if isinstance(arg, str | Path)]
            hits.append(state_file(paths) in given)
            return atomic_write_text(*args, **kwargs)

        monkeypatch.setattr("bim.commands.tx.shared.state.atomic_write_text", spy)

        save_record(paths, "mirror:git/old.md", _rec(b"x"))
        move_record(paths, "mirror:git/old.md", "mirror:git/new.md", _rec(b"x", LATER))

        assert hits == [True, True]
        assert load_records(paths) == {"mirror:git/new.md": _rec(b"x", LATER)}

    @pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
    def test_unreadable_file_raises_state_error(self, paths: TiromexPaths) -> None:
        save_record(paths, "mirror:git/a.md", _rec(b"a"))
        target = state_file(paths)
        target.chmod(0)
        try:
            with pytest.raises(StateError):
                load_records(paths)
        finally:
            target.chmod(0o644)
