"""Moves in ``bim tx ingest`` refuse notes they cannot rewrite completely (00153 cycle 1 rework, task 13).

The vault and the state home come from ``conftest.py``; every git repository lives under
``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.ingest_steps import move_writes
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.staging import read_snapshots

from tests.tools.bim.tx.fixtures.ingest import commit_file, git_env, init_git_vault, tiromex_concept

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxVault

OLD, NEW, OTHER = "mirror:git/a.md", "mirror:git/renamed.md", "mirror:git/other.md"
NOTE_ID = "20260302090000"
NOTE_REL = f"notes/tiromex/{NOTE_ID}.md"


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def top(tx_vault: TxVault) -> Path:
    return init_git_vault(tx_vault.root)


def _note(citation: str) -> str:
    return tiromex_concept(NOTE_ID, "Two sources agree", assent="accepted", claims=[("c1", "Both.")], citation=citation)


class TestMoveRefusesIncompleteRewrites:
    @pytest.mark.parametrize("first", [OLD, OTHER], ids=["old-on-the-first-line", "old-on-the-last-line"])
    def test_note_with_several_source_lines_blocks_the_move_and_writes_nothing(
        self, top: Path, paths: TiromexPaths, first: str
    ) -> None:
        second = OTHER if first == OLD else OLD
        text = _note(first) + f"- source:: {second}\n"
        commit_file(top, NOTE_REL, text, "owner: a note with two source lines")
        snapshots, _ = read_snapshots(paths)

        writes, why = move_writes(top, paths, snapshots, OLD, NEW)

        assert writes == {}
        assert why is not None
        assert NOTE_REL in why
        assert (top / NOTE_REL).read_text(encoding="utf-8") == text

    @pytest.mark.parametrize("longer_first", [True, False], ids=["longer-on-the-first-line", "longer-on-the-last-line"])
    def test_longer_citation_does_not_block_a_move(self, top: Path, paths: TiromexPaths, longer_first: bool) -> None:
        longer = f"{OLD}.bak"
        first, second = (longer, OTHER) if longer_first else (OTHER, longer)
        bystander = _note(first) + f"- source:: {second}\n"
        commit_file(top, NOTE_REL, bystander, "owner: a note citing a longer path on two source lines")
        citing_rel = "notes/tiromex/20260304090000.md"
        citing = tiromex_concept(
            "20260304090000", "One source", assent="accepted", claims=[("c1", "One.")], citation=OLD
        )
        commit_file(top, citing_rel, citing, "owner: a note citing the old path")
        snapshots, _ = read_snapshots(paths)

        writes, why = move_writes(top, paths, snapshots, OLD, NEW)

        assert why is None
        assert set(writes) == {citing_rel}
        new, original = writes[citing_rel]
        assert original == citing.encode()
        assert new == citing.replace(f"- source:: {OLD}\n", f"- source:: {NEW}\n").encode()
        assert new != original
        assert (top / NOTE_REL).read_text(encoding="utf-8") == bystander

    @pytest.mark.parametrize("quoted_first", [True, False], ids=["quoted-on-the-first-line", "quoted-on-the-last-line"])
    def test_quoted_citation_on_one_of_several_source_lines_blocks_the_move(
        self, top: Path, paths: TiromexPaths, quoted_first: bool
    ) -> None:
        quoted = f'"{OLD}"'
        first, second = (quoted, OTHER) if quoted_first else (OTHER, quoted)
        text = _note(first) + f"- source:: {second}\n"
        commit_file(top, NOTE_REL, text, "owner: a note citing the old path in quotes on one of two source lines")
        snapshots, _ = read_snapshots(paths)

        writes, why = move_writes(top, paths, snapshots, OLD, NEW)

        assert writes == {}
        assert why == f"{NOTE_REL}: cites it on one of several - source:: lines"
        assert (top / NOTE_REL).read_text(encoding="utf-8") == text

    def test_single_source_line_still_moves(self, top: Path, paths: TiromexPaths) -> None:
        text = _note(f"{OLD}, {OTHER}")
        commit_file(top, NOTE_REL, text, "owner: a note citing two sources")
        snapshots, _ = read_snapshots(paths)

        writes, why = move_writes(top, paths, snapshots, OLD, NEW)

        assert why is None
        new, original = writes[NOTE_REL]
        assert original == text.encode()
        assert new == text.replace(f"- source:: {OLD}, {OTHER}", f"- source:: {NEW}, {OTHER}").encode()

    @pytest.mark.skipif(os.geteuid() == 0, reason="root reads mode-000 files")
    def test_unreadable_note_blocks_the_move(self, top: Path, paths: TiromexPaths) -> None:
        commit_file(top, NOTE_REL, _note(OTHER), "owner: an unrelated note")
        locked = paths.folder / "20260303090000.md"
        locked.write_text(_note(OLD), encoding="utf-8")
        locked.chmod(0o000)
        try:
            snapshots, _ = read_snapshots(paths)
            writes, why = move_writes(top, paths, snapshots, OLD, NEW)
        finally:
            locked.chmod(0o644)

        assert writes == {}
        assert why is not None
        assert "notes/tiromex/20260303090000.md" in why
