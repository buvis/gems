"""``run_maintain`` never moves a clean concept on inbound links or doubt removals that are uncommitted.

A dirty (unstaged or staged) note is no evidence for an inbound link, and an uncommitted removal of
a disagreement doubt does not lift the blocker. Every vault is a real git work tree under
``tmp_path``. The graph, the planners and the sweep are the real ones.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.sweep import MaintainResult, run_maintain
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import git, git_env, head, init_git_vault

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Inbound", email="tess@example.org")
PREFIX = "notes/tiromex"
SRC_X = "mirror:books/x.md"
SRC_Y = "mirror:books/y.md"
SRC_Z = "mirror:books/z.md"
SRC_W = "mirror:books/w.md"
NOW = dt.datetime(2026, 4, 21, 12, 0, tzinfo=dt.UTC)
DISAGREE_ON_ALPHA = f"doubts:\n  - mode: disagreement\n    target: {{to: {PREFIX}/alpha.md}}\n"
OWN_REGRESS = "doubts:\n  - mode: regress\n"


def _rel(stem: str) -> str:
    return f"{PREFIX}/{stem}.md"


def _concept(
    note_id: str,
    *,
    lifecycle: str,
    sources: list[str],
    supports: str | None = None,
    doubts: str = "",
) -> str:
    """A concept note with ``assent: tentative``; ``supports`` names the stem it supports."""
    date = f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"
    front = (
        f'---\nid: {note_id}\ntitle: "Concept {note_id}"\ndate: {date}\ntags: []\ntype: note\n'
        f"publish: false\nprocessed: false\nconcept-type: thesis\nassent: tentative\nlifecycle: {lifecycle}\n"
        f"{doubts}---\n"
    )
    back = [f"- parent:: [[{PREFIX}/epistemology|§ Epistemology]]", f"- source:: {', '.join(sources)}"]
    if supports is not None:
        back.append(f"- supports:: [[{PREFIX}/{supports}|{supports}]]")
    return front + f"\n# Concept {note_id}\n\nA claim.\n\n---\n\n" + "\n".join(back) + "\n"


def _meta(paths: TiromexPaths, stem: str) -> dict[str, object]:
    return dict(TxGraph.build(paths).concepts[_rel(stem)].note.data.metadata)


def _sweep(paths: TiromexPaths, top: Path) -> MaintainResult:
    return run_maintain(
        paths,
        top,
        identity=IDENTITY,
        now=NOW,
        max_body_lines=60,
        prune_window_days=30,
        pruning_enabled=False,
        dry_run=False,
    )


def _touched(top: Path, base: str, stem: str) -> list[str]:
    """The commits since ``base`` that changed the note ``stem``."""
    return git(top, "log", "--format=%H", f"{base}..HEAD", "--", _rel(stem)).stdout.split()


def _commit(top: Path, message: str) -> None:
    git(top, "add", "-A")
    git(top, "-c", "commit.gpgsign=false", "commit", "-q", "-m", message)


def _add_link(top: Path, stem: str, target: str) -> bytes:
    """Append a ``supports`` link from ``stem`` to ``target`` to the working copy."""
    path = top / _rel(stem)
    line = f"- supports:: [[{PREFIX}/{target}|{target}]]\n"
    path.write_text(path.read_text(encoding="utf-8") + line, encoding="utf-8")
    return path.read_bytes()


def _link_unstaged(top: Path, stem: str, target: str) -> bytes:
    return _add_link(top, stem, target)


def _link_staged(top: Path, stem: str, target: str) -> bytes:
    data = _add_link(top, stem, target)
    git(top, "add", "--", _rel(stem))
    return data


def _drop_doubt_unstaged(top: Path, stem: str) -> bytes:
    path = top / _rel(stem)
    path.write_text(path.read_text(encoding="utf-8").replace(DISAGREE_ON_ALPHA, ""), encoding="utf-8")
    return path.read_bytes()


def _drop_doubt_staged(top: Path, stem: str) -> bytes:
    data = _drop_doubt_unstaged(top, stem)
    git(top, "add", "--", _rel(stem))
    return data


def _edit_unstaged(top: Path, stem: str) -> bytes:
    path = top / _rel(stem)
    path.write_text(path.read_text(encoding="utf-8").replace("A claim.", "A claim, edited."), encoding="utf-8")
    return path.read_bytes()


DIRTY_LINK = pytest.mark.parametrize("link", [_link_unstaged, _link_staged], ids=["unstaged", "staged"])
DIRTY_DROP = pytest.mark.parametrize("drop", [_drop_doubt_unstaged, _drop_doubt_staged], ids=["unstaged", "staged"])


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
def inbound_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    """``alpha`` and ``gamma`` are fleeting with a source each; ``beta`` and ``delta`` link to nothing."""
    tx_notes.write(_concept("20260411145301", lifecycle="fleeting", sources=[SRC_X]), "alpha")
    tx_notes.write(_concept("20260411145302", lifecycle="evergreen", sources=[SRC_X]), "beta")
    tx_notes.write(_concept("20260411145303", lifecycle="fleeting", sources=[SRC_Z]), "gamma")
    tx_notes.write(_concept("20260411145304", lifecycle="evergreen", sources=[SRC_W]), "delta")
    return init_git_vault(tx_vault.root)


@pytest.fixture
def blocked_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    """``alpha`` has two clean supporters; ``delta`` holds a committed disagreement doubt on it."""
    tx_notes.write(_concept("20260411145301", lifecycle="evergreen", sources=[SRC_X]), "alpha")
    tx_notes.write(_concept("20260411145302", lifecycle="evergreen", sources=[SRC_Y], supports="alpha"), "beta")
    tx_notes.write(_concept("20260411145303", lifecycle="evergreen", sources=[SRC_Z], supports="alpha"), "gamma")
    doubter = _concept("20260411145304", lifecycle="evergreen", sources=[SRC_W], doubts=DISAGREE_ON_ALPHA)
    tx_notes.write(doubter, "delta")
    return init_git_vault(tx_vault.root)


class TestInboundIgnoresDirtyNotes:
    @DIRTY_LINK
    def test_fleeting_is_not_promoted_on_a_link_from_a_dirty_note(
        self, paths: TiromexPaths, inbound_vault: Path, link: Callable[[Path, str, str], bytes]
    ) -> None:
        base = head(inbound_vault)
        dirty_bytes = link(inbound_vault, "beta", "alpha")
        alpha_before = (inbound_vault / _rel("alpha")).read_bytes()

        result = _sweep(paths, inbound_vault)

        assert result.transitions == []
        assert _meta(paths, "alpha")["lifecycle"] == "fleeting"
        assert (inbound_vault / _rel("alpha")).read_bytes() == alpha_before
        assert _touched(inbound_vault, base, "alpha") == []
        assert (inbound_vault / _rel("beta")).read_bytes() == dirty_bytes
        assert _touched(inbound_vault, base, "beta") == []

    def test_fleeting_is_promoted_on_a_link_from_a_clean_committed_note(
        self, paths: TiromexPaths, inbound_vault: Path
    ) -> None:
        _add_link(inbound_vault, "beta", "alpha")
        _commit(inbound_vault, "link beta to alpha")
        base = head(inbound_vault)

        result = _sweep(paths, inbound_vault)

        assert [(t.path, t.field, t.old, t.new) for t in result.transitions] == [
            (_rel("alpha"), "lifecycle", "fleeting", "literature")
        ]
        assert _meta(paths, "alpha")["lifecycle"] == "literature"
        assert len(_touched(inbound_vault, base, "alpha")) == 1

    @DIRTY_LINK
    def test_dirty_link_to_a_different_concept_neither_promotes_it_nor_blocks_a_clean_link(
        self, paths: TiromexPaths, inbound_vault: Path, link: Callable[[Path, str, str], bytes]
    ) -> None:
        _add_link(inbound_vault, "beta", "alpha")
        _commit(inbound_vault, "link beta to alpha")
        dirty_bytes = link(inbound_vault, "delta", "gamma")

        _sweep(paths, inbound_vault)

        assert _meta(paths, "alpha")["lifecycle"] == "literature"
        assert _meta(paths, "gamma")["lifecycle"] == "fleeting"
        assert (inbound_vault / _rel("delta")).read_bytes() == dirty_bytes

    def test_a_dirty_edit_elsewhere_does_not_block_a_clean_link(self, paths: TiromexPaths, inbound_vault: Path) -> None:
        _add_link(inbound_vault, "beta", "alpha")
        _commit(inbound_vault, "link beta to alpha")
        dirty_bytes = _edit_unstaged(inbound_vault, "gamma")

        _sweep(paths, inbound_vault)

        assert _meta(paths, "alpha")["lifecycle"] == "literature"
        assert (inbound_vault / _rel("gamma")).read_bytes() == dirty_bytes


class TestAssentKeepsCommittedDisagreements:
    @DIRTY_DROP
    def test_tentative_is_not_accepted_on_an_uncommitted_doubt_removal(
        self, paths: TiromexPaths, blocked_vault: Path, drop: Callable[[Path, str], bytes]
    ) -> None:
        base = head(blocked_vault)
        dirty_bytes = drop(blocked_vault, "delta")
        alpha_before = (blocked_vault / _rel("alpha")).read_bytes()

        result = _sweep(paths, blocked_vault)

        assert result.transitions == []
        assert _meta(paths, "alpha")["assent"] == "tentative"
        assert (blocked_vault / _rel("alpha")).read_bytes() == alpha_before
        assert _touched(blocked_vault, base, "alpha") == []
        assert (blocked_vault / _rel("delta")).read_bytes() == dirty_bytes
        assert _touched(blocked_vault, base, "delta") == []

    def test_tentative_is_not_accepted_while_the_committed_doubt_stands(
        self, paths: TiromexPaths, blocked_vault: Path
    ) -> None:
        result = _sweep(paths, blocked_vault)

        assert result.transitions == []
        assert _meta(paths, "alpha")["assent"] == "tentative"

    def test_tentative_is_accepted_once_the_doubt_removal_is_committed(
        self, paths: TiromexPaths, blocked_vault: Path
    ) -> None:
        _drop_doubt_unstaged(blocked_vault, "delta")
        _commit(blocked_vault, "drop the doubt")
        base = head(blocked_vault)

        result = _sweep(paths, blocked_vault)

        assert [(t.path, t.field, t.old, t.new) for t in result.transitions] == [
            (_rel("alpha"), "assent", "tentative", "accepted")
        ]
        assert _meta(paths, "alpha")["assent"] == "accepted"
        assert len(_touched(blocked_vault, base, "alpha")) == 1

    def test_a_committed_regress_doubt_never_blocks_assent(
        self, tx_vault: TxVault, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        own = _concept("20260411145301", lifecycle="evergreen", sources=[SRC_X], doubts=OWN_REGRESS)
        tx_notes.write(own, "alpha")
        tx_notes.write(_concept("20260411145302", lifecycle="evergreen", sources=[SRC_Y], supports="alpha"), "beta")
        tx_notes.write(_concept("20260411145303", lifecycle="evergreen", sources=[SRC_Z], supports="alpha"), "gamma")
        top = init_git_vault(tx_vault.root)

        _sweep(paths, top)

        assert _meta(paths, "alpha")["assent"] == "accepted"
