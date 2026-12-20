"""``run_maintain`` never moves a clean concept on evidence from a dirty (uncommitted) supporter.

Every vault is a real git work tree under ``tmp_path``. Git never sees the host's config or a
repository above ``tmp_path``. The graph, the planners and the sweep are the real ones.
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
IDENTITY = GitIdentity(name="Tess Maintain", email="tess@example.org")
PREFIX = "notes/tiromex"
SRC_X = "mirror:books/x.md"
SRC_Y = "mirror:books/y.md"
SRC_Z = "mirror:books/z.md"
SRC_W = "mirror:books/w.md"
NOW = dt.datetime(2026, 4, 21, 12, 0, tzinfo=dt.UTC)


def _rel(stem: str) -> str:
    return f"{PREFIX}/{stem}.md"


def _concept(
    note_id: str,
    *,
    lifecycle: str,
    sources: list[str],
    supports: str | None = None,
) -> str:
    """A concept note with ``assent: tentative``; ``supports`` names the stem it supports."""
    date = f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"
    front = (
        f'---\nid: {note_id}\ntitle: "Concept {note_id}"\ndate: {date}\ntags: []\ntype: note\n'
        f"publish: false\nprocessed: false\nconcept-type: thesis\nassent: tentative\nlifecycle: {lifecycle}\n---\n"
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


def _edit_unstaged(top: Path, stem: str) -> bytes:
    target = top / _rel(stem)
    target.write_text(target.read_text(encoding="utf-8").replace("A claim.", "A claim, edited."), encoding="utf-8")
    return target.read_bytes()


def _edit_staged(top: Path, stem: str) -> bytes:
    data = _edit_unstaged(top, stem)
    git(top, "add", "--", _rel(stem))
    return data


DIRT = pytest.mark.parametrize("dirty", [_edit_unstaged, _edit_staged], ids=["unstaged", "staged"])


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
def lifecycle_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    """``alpha`` is literature with source X; ``beta`` (source Y) supports it; ``gamma`` is unrelated."""
    tx_notes.write(_concept("20260411145301", lifecycle="literature", sources=[SRC_X]), "alpha")
    tx_notes.write(_concept("20260411145302", lifecycle="evergreen", sources=[SRC_Y], supports="alpha"), "beta")
    tx_notes.write(_concept("20260411145303", lifecycle="evergreen", sources=[SRC_Z]), "gamma")
    return init_git_vault(tx_vault.root)


@pytest.fixture
def assent_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    """``alpha`` is evergreen and tentative with source X; ``beta`` (Y) and ``gamma`` (Z) support it."""
    tx_notes.write(_concept("20260411145301", lifecycle="evergreen", sources=[SRC_X]), "alpha")
    tx_notes.write(_concept("20260411145302", lifecycle="evergreen", sources=[SRC_Y], supports="alpha"), "beta")
    tx_notes.write(_concept("20260411145303", lifecycle="evergreen", sources=[SRC_Z], supports="alpha"), "gamma")
    return init_git_vault(tx_vault.root)


class TestLifecycleIgnoresDirtySupporters:
    @DIRT
    def test_literature_is_not_promoted_on_the_evidence_of_a_dirty_supporter(
        self, paths: TiromexPaths, lifecycle_vault: Path, dirty: Callable[[Path, str], bytes]
    ) -> None:
        base = head(lifecycle_vault)
        dirty_bytes = dirty(lifecycle_vault, "beta")
        alpha_before = (lifecycle_vault / _rel("alpha")).read_bytes()

        result = _sweep(paths, lifecycle_vault)

        assert result.transitions == []
        assert _meta(paths, "alpha")["lifecycle"] == "literature"
        assert (lifecycle_vault / _rel("alpha")).read_bytes() == alpha_before
        assert _touched(lifecycle_vault, base, "alpha") == []
        assert (lifecycle_vault / _rel("beta")).read_bytes() == dirty_bytes

    def test_staged_supporter_stays_staged_and_uncommitted_after_the_sweep(
        self, paths: TiromexPaths, lifecycle_vault: Path
    ) -> None:
        base = head(lifecycle_vault)
        _edit_staged(lifecycle_vault, "beta")

        _sweep(paths, lifecycle_vault)

        assert git(lifecycle_vault, "diff", "--cached", "--name-only").stdout.split() == [_rel("beta")]
        assert _touched(lifecycle_vault, base, "beta") == []

    def test_literature_is_promoted_when_its_supporter_is_clean_and_committed(
        self, paths: TiromexPaths, lifecycle_vault: Path
    ) -> None:
        base = head(lifecycle_vault)

        result = _sweep(paths, lifecycle_vault)

        assert [(t.path, t.field, t.old, t.new) for t in result.transitions] == [
            (_rel("alpha"), "lifecycle", "literature", "evergreen")
        ]
        assert _meta(paths, "alpha")["lifecycle"] == "evergreen"
        assert len(_touched(lifecycle_vault, base, "alpha")) == 1

    @DIRT
    def test_literature_is_promoted_when_only_an_unrelated_note_is_dirty(
        self, paths: TiromexPaths, lifecycle_vault: Path, dirty: Callable[[Path, str], bytes]
    ) -> None:
        dirty_bytes = dirty(lifecycle_vault, "gamma")

        _sweep(paths, lifecycle_vault)

        assert _meta(paths, "alpha")["lifecycle"] == "evergreen"
        assert (lifecycle_vault / _rel("gamma")).read_bytes() == dirty_bytes


class TestAssentIgnoresDirtySupporters:
    @DIRT
    def test_tentative_is_not_accepted_when_one_of_two_supporters_is_dirty(
        self, paths: TiromexPaths, assent_vault: Path, dirty: Callable[[Path, str], bytes]
    ) -> None:
        base = head(assent_vault)
        dirty_bytes = dirty(assent_vault, "beta")
        alpha_before = (assent_vault / _rel("alpha")).read_bytes()

        result = _sweep(paths, assent_vault)

        assert result.transitions == []
        assert _meta(paths, "alpha")["assent"] == "tentative"
        assert (assent_vault / _rel("alpha")).read_bytes() == alpha_before
        assert _touched(assent_vault, base, "alpha") == []
        assert (assent_vault / _rel("beta")).read_bytes() == dirty_bytes

    def test_tentative_is_accepted_when_both_supporters_are_clean_and_committed(
        self, paths: TiromexPaths, assent_vault: Path
    ) -> None:
        base = head(assent_vault)

        result = _sweep(paths, assent_vault)

        assert [(t.path, t.field, t.old, t.new) for t in result.transitions] == [
            (_rel("alpha"), "assent", "tentative", "accepted")
        ]
        assert _meta(paths, "alpha")["assent"] == "accepted"
        assert len(_touched(assent_vault, base, "alpha")) == 1

    @DIRT
    def test_tentative_is_accepted_on_two_clean_supporters_beside_a_dirty_one(
        self,
        tx_notes: TxNoteBuilder,
        paths: TiromexPaths,
        assent_vault: Path,
        dirty: Callable[[Path, str], bytes],
    ) -> None:
        extra = _concept("20260411145304", lifecycle="evergreen", sources=[SRC_W], supports="alpha")
        tx_notes.write(extra, "delta")
        git(assent_vault, "add", "-A")
        git(assent_vault, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "add delta")
        dirty_bytes = dirty(assent_vault, "beta")

        _sweep(paths, assent_vault)

        assert _meta(paths, "alpha")["assent"] == "accepted"
        assert (assent_vault / _rel("beta")).read_bytes() == dirty_bytes
