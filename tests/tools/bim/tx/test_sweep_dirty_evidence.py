"""``run_maintain`` takes no uncommitted evidence from a note of any kind, and git read failures fail closed.

A staged, modified, deleted or untracked note is no evidence for a lifecycle promotion or an
assent acceptance, whether it is a concept, an index or a plain note. An uncommitted deletion or a
staged-only disagreement keeps the block on its target, and a failed read of a dirty concept's
committed or staged version keeps the block too. Every vault is a real git work tree under
``tmp_path``. The graph, the planners and the sweep are the real ones.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

import bim.commands.tx.shared.sweep as sweep_module
import pytest
from bim.commands.tx.shared.format import Relation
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
IDENTITY = GitIdentity(name="Tess Evidence", email="tess@example.org")
PREFIX = "notes/tiromex"
SRC_X = "mirror:books/x.md"
SRC_Y = "mirror:books/y.md"
SRC_Z = "mirror:books/z.md"
SRC_W = "mirror:books/w.md"
NOW = dt.datetime(2026, 4, 21, 12, 0, tzinfo=dt.UTC)
DISAGREE_ON_ALPHA = f"doubts:\n  - mode: disagreement\n    target: {{to: {PREFIX}/alpha.md}}\n"
REGRESS_ON_ALPHA = f"doubts:\n  - mode: regress\n    target: {{to: {PREFIX}/alpha.md}}\n"
DISAGREE_ON_ZETA = f"doubts:\n  - mode: disagreement\n    target: {{to: {PREFIX}/zeta.md}}\n"
SEPARATOR = "\n---\n\n"
PENDING = "\nA pending remark.\n"


def _rel(stem: str) -> str:
    return f"{PREFIX}/{stem}.md"


def _concept(
    note_id: str,
    *,
    lifecycle: str,
    sources: list[str],
    supports: str | None = None,
    doubts: str = "",
    prefix: str = PREFIX,
) -> str:
    """A concept note with ``assent: tentative``; ``supports`` names the stem it supports."""
    date = f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"
    front = (
        f'---\nid: {note_id}\ntitle: "Concept {note_id}"\ndate: {date}\ntags: []\ntype: note\n'
        f"publish: false\nprocessed: false\nconcept-type: thesis\nassent: tentative\nlifecycle: {lifecycle}\n"
        f"{doubts}---\n"
    )
    back = [f"- parent:: [[{prefix}/epistemology|§ Epistemology]]", f"- source:: {', '.join(sources)}"]
    if supports is not None:
        back.append(f"- supports:: [[{prefix}/{supports}|{supports}]]")
    return front + f"\n# Concept {note_id}\n\nA claim.\n\n---\n\n" + "\n".join(back) + "\n"


def _meta(paths: TiromexPaths, stem: str) -> dict[str, object]:
    return dict(TxGraph.build(paths).concepts[_rel(stem)].note.data.metadata)


def _sweep(paths: TiromexPaths, top: Path, *, dry_run: bool = False) -> MaintainResult:
    return run_maintain(
        paths,
        top,
        identity=IDENTITY,
        now=NOW,
        max_body_lines=60,
        prune_window_days=30,
        pruning_enabled=False,
        dry_run=dry_run,
    )


def _moves(result: MaintainResult) -> list[tuple[str, str, str, str]]:
    return [(t.path, t.field, t.old, t.new) for t in result.transitions]


def _touched(top: Path, base: str, stem: str) -> list[str]:
    """The commits since ``base`` that changed the note ``stem``."""
    return git(top, "log", "--format=%H", f"{base}..HEAD", "--", _rel(stem)).stdout.split()


def _commit(top: Path, message: str) -> None:
    git(top, "add", "-A")
    git(top, "-c", "commit.gpgsign=false", "commit", "-q", "-m", message)


def _status(top: Path, stem: str) -> str:
    return git(top, "status", "--porcelain", "--", _rel(stem)).stdout


def _tracked(top: Path, stem: str) -> list[str]:
    return git(top, "ls-files", "--", _rel(stem)).stdout.split()


def _untracked(top: Path, stem: str) -> list[str]:
    return git(top, "ls-files", "--others", "--exclude-standard", "--", _rel(stem)).stdout.split()


def _in_head(top: Path, stem: str) -> list[str]:
    return git(top, "ls-tree", "--name-only", "HEAD", "--", _rel(stem)).stdout.split()


def _write(top: Path, stem: str, text: str) -> bytes:
    path = top / _rel(stem)
    path.write_text(text, encoding="utf-8")
    return path.read_bytes()


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


# --------------------------------------------------------------------------- #
# A. Dirty non-concept linkers
# --------------------------------------------------------------------------- #

LINKERS = {
    "plain": ("shopping", "defines"),
    "index": ("ethics", "exemplifies"),
}


def _linker_base(tx_notes: TxNoteBuilder, kind: str) -> str:
    return tx_notes.plain() if kind == "plain" else tx_notes.index("20260411140001", "§ Ethics")


def _link_tail(kind: str) -> str:
    rel = LINKERS[kind][1]
    return f"{SEPARATOR}- {rel}:: [[{PREFIX}/alpha|alpha]]\n"


def _link_added_unstaged(top: Path, stem: str, base: str, tail: str) -> bytes:
    """Commit the linker without its link, then add the link to the working copy."""
    _write(top, stem, base)
    _commit(top, "add the linker")
    return _write(top, stem, base + tail)


def _link_added_staged(top: Path, stem: str, base: str, tail: str) -> bytes:
    data = _link_added_unstaged(top, stem, base, tail)
    git(top, "add", "--", _rel(stem))
    return data


def _edited_unstaged(top: Path, stem: str, base: str, tail: str) -> bytes:
    """Commit the linker with its link, then edit its body in the working copy."""
    _write(top, stem, base + tail)
    _commit(top, "add the linker")
    return _write(top, stem, base + PENDING + tail)


def _edited_staged(top: Path, stem: str, base: str, tail: str) -> bytes:
    data = _edited_unstaged(top, stem, base, tail)
    git(top, "add", "--", _rel(stem))
    return data


def _untracked_linker(top: Path, stem: str, base: str, tail: str) -> bytes:
    return _write(top, stem, base + tail)


LINKER_KIND = pytest.mark.parametrize("kind", list(LINKERS), ids=list(LINKERS))
LINKER_STATE = pytest.mark.parametrize(
    "state",
    [_link_added_unstaged, _link_added_staged, _edited_unstaged, _edited_staged, _untracked_linker],
    ids=["link-added-unstaged", "link-added-staged", "edited-unstaged", "edited-staged", "untracked"],
)


@pytest.fixture
def linker_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    """``alpha`` and ``alphabet`` are fleeting with a source each and link to nothing."""
    tx_notes.write(_concept("20260411145301", lifecycle="fleeting", sources=[SRC_X]), "alpha")
    tx_notes.write(_concept("20260411145302", lifecycle="fleeting", sources=[SRC_Y]), "alphabet")
    return init_git_vault(tx_vault.root)


class TestDirtyNonConceptLinkers:
    @LINKER_KIND
    @LINKER_STATE
    def test_fleeting_is_not_promoted_on_a_link_from_a_dirty_plain_or_index_note(
        self,
        tx_notes: TxNoteBuilder,
        paths: TiromexPaths,
        linker_vault: Path,
        kind: str,
        state: Callable[[Path, str, str, str], bytes],
    ) -> None:
        stem = LINKERS[kind][0]
        dirty_bytes = state(linker_vault, stem, _linker_base(tx_notes, kind), _link_tail(kind))
        base = head(linker_vault)
        alpha_before = (linker_vault / _rel("alpha")).read_bytes()

        result = _sweep(paths, linker_vault)

        assert result.transitions == []
        assert _meta(paths, "alpha")["lifecycle"] == "fleeting"
        assert _meta(paths, "alphabet")["lifecycle"] == "fleeting"
        assert (linker_vault / _rel("alpha")).read_bytes() == alpha_before
        assert _touched(linker_vault, base, "alpha") == []
        assert (linker_vault / _rel(stem)).read_bytes() == dirty_bytes
        assert _touched(linker_vault, base, stem) == []
        assert _status(linker_vault, stem) != ""

    @pytest.mark.parametrize("relation", list(Relation), ids=[relation.value for relation in Relation])
    def test_fleeting_is_not_promoted_on_any_relation_link_from_an_untracked_plain_note(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths, linker_vault: Path, relation: Relation
    ) -> None:
        tail = f"{SEPARATOR}- {relation.value}:: [[{PREFIX}/alpha|alpha]]\n"
        dirty_bytes = _untracked_linker(linker_vault, "shopping", tx_notes.plain(), tail)
        base = head(linker_vault)
        alpha_before = (linker_vault / _rel("alpha")).read_bytes()

        result = _sweep(paths, linker_vault)

        assert result.transitions == []
        assert _meta(paths, "alpha")["lifecycle"] == "fleeting"
        assert (linker_vault / _rel("alpha")).read_bytes() == alpha_before
        assert _touched(linker_vault, base, "alpha") == []
        assert (linker_vault / _rel("shopping")).read_bytes() == dirty_bytes
        assert _untracked(linker_vault, "shopping") == [_rel("shopping")]

    @LINKER_KIND
    def test_fleeting_is_promoted_on_a_link_from_a_committed_clean_plain_or_index_note(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths, linker_vault: Path, kind: str
    ) -> None:
        stem = LINKERS[kind][0]
        _write(linker_vault, stem, _linker_base(tx_notes, kind) + _link_tail(kind))
        _commit(linker_vault, "add the linker")
        base = head(linker_vault)

        result = _sweep(paths, linker_vault)

        assert _moves(result) == [(_rel("alpha"), "lifecycle", "fleeting", "literature")]
        assert _meta(paths, "alpha")["lifecycle"] == "literature"
        assert _meta(paths, "alphabet")["lifecycle"] == "fleeting"
        assert len(_touched(linker_vault, base, "alpha")) == 1


# --------------------------------------------------------------------------- #
# B, C, D. Disagreements that are deleted, staged only, or unreadable
# --------------------------------------------------------------------------- #


def _write_supported_alpha(tx_notes: TxNoteBuilder) -> None:
    """``alpha`` is evergreen and tentative with source X; ``beta`` (Y) and ``gamma`` (Z) support it."""
    tx_notes.write(_concept("20260411145301", lifecycle="evergreen", sources=[SRC_X]), "alpha")
    tx_notes.write(_concept("20260411145302", lifecycle="evergreen", sources=[SRC_Y], supports="alpha"), "beta")
    tx_notes.write(_concept("20260411145303", lifecycle="evergreen", sources=[SRC_Z], supports="alpha"), "gamma")


def _doubter(*, doubts: str = DISAGREE_ON_ALPHA) -> str:
    return _concept("20260411145304", lifecycle="evergreen", sources=[SRC_W], doubts=doubts)


@pytest.fixture
def blocked_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    """``alpha`` has two clean supporters; ``delta`` holds a committed disagreement doubt on it."""
    _write_supported_alpha(tx_notes)
    tx_notes.write(_doubter(), "delta")
    return init_git_vault(tx_vault.root)


@pytest.fixture
def open_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    """``alpha`` has two clean supporters and no doubt against it."""
    _write_supported_alpha(tx_notes)
    return init_git_vault(tx_vault.root)


def _assert_alpha_not_accepted(paths: TiromexPaths, top: Path, base: str, alpha_before: bytes) -> None:
    assert _meta(paths, "alpha")["assent"] == "tentative"
    assert (top / _rel("alpha")).read_bytes() == alpha_before
    assert _touched(top, base, "alpha") == []


def _assert_alpha_accepted(paths: TiromexPaths, top: Path, base: str, result: MaintainResult) -> None:
    assert _moves(result) == [(_rel("alpha"), "assent", "tentative", "accepted")]
    assert _meta(paths, "alpha")["assent"] == "accepted"
    assert len(_touched(top, base, "alpha")) == 1


class TestUnrelatedDirtyNote:
    @pytest.mark.parametrize("kind", ["concept", "plain"])
    def test_tentative_is_accepted_beside_an_unrelated_tracked_note_with_a_dirty_body(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths, open_vault: Path, kind: str
    ) -> None:
        concept = _concept("20260411145305", lifecycle="evergreen", sources=[SRC_W])
        text = concept if kind == "concept" else tx_notes.plain()
        _write(open_vault, "epsilon", text)
        _commit(open_vault, "add epsilon")
        epsilon_bytes = _write(open_vault, "epsilon", text + PENDING)
        base = head(open_vault)

        result = _sweep(paths, open_vault)

        _assert_alpha_accepted(paths, open_vault, base, result)
        assert (open_vault / _rel("epsilon")).read_bytes() == epsilon_bytes
        assert _status(open_vault, "epsilon") == f" M {_rel('epsilon')}\n"


def _delete_plain(top: Path, stem: str) -> None:
    (top / _rel(stem)).unlink()


def _delete_staged(top: Path, stem: str) -> None:
    git(top, "rm", "-q", "--", _rel(stem))


class TestDeletedDisagreeingConcept:
    @pytest.mark.parametrize(("delete", "code"), [(_delete_plain, " D"), (_delete_staged, "D ")], ids=["rm", "git-rm"])
    def test_tentative_is_not_accepted_while_the_disagreeing_concepts_deletion_is_uncommitted(
        self, paths: TiromexPaths, blocked_vault: Path, delete: Callable[[Path, str], None], code: str
    ) -> None:
        base = head(blocked_vault)
        alpha_before = (blocked_vault / _rel("alpha")).read_bytes()
        delete(blocked_vault, "delta")

        result = _sweep(paths, blocked_vault)

        assert result.transitions == []
        _assert_alpha_not_accepted(paths, blocked_vault, base, alpha_before)
        assert not (blocked_vault / _rel("delta")).exists()
        assert _status(blocked_vault, "delta") == f"{code} {_rel('delta')}\n"
        assert _in_head(blocked_vault, "delta") == [_rel("delta")]

    def test_tentative_is_accepted_once_the_disagreeing_concepts_deletion_is_committed(
        self, paths: TiromexPaths, blocked_vault: Path
    ) -> None:
        _delete_plain(blocked_vault, "delta")
        _commit(blocked_vault, "delete delta")
        base = head(blocked_vault)

        result = _sweep(paths, blocked_vault)

        _assert_alpha_accepted(paths, blocked_vault, base, result)
        assert _in_head(blocked_vault, "delta") == []

    @pytest.mark.parametrize("committed", [False, True], ids=["uncommitted", "committed"])
    def test_dry_run_plans_acceptance_only_once_the_disagreeing_concepts_deletion_is_committed(
        self, paths: TiromexPaths, blocked_vault: Path, committed: bool
    ) -> None:
        _delete_plain(blocked_vault, "delta")
        if committed:
            _commit(blocked_vault, "delete delta")
        base = head(blocked_vault)
        alpha_before = (blocked_vault / _rel("alpha")).read_bytes()

        result = _sweep(paths, blocked_vault, dry_run=True)

        planned = [move for move in _moves(result) if move[0] == _rel("alpha")]
        assert planned == ([(_rel("alpha"), "assent", "tentative", "accepted")] if committed else [])
        _assert_alpha_not_accepted(paths, blocked_vault, base, alpha_before)
        assert head(blocked_vault) == base


class TestDeletedDisagreerInAnotherFolder:
    @pytest.mark.parametrize("committed", [False, True], ids=["uncommitted", "committed"])
    def test_deletion_releases_the_target_only_once_committed_whatever_the_folder_is_named(
        self, tx_vault: TxVault, tx_notes: TxNoteBuilder, committed: bool
    ) -> None:
        prefix, folder, ever = "notes/lore", tx_vault.zettelkasten / "lore", "evergreen"
        doubt = f"doubts:\n  - mode: disagreement\n    target: {{to: {prefix}/alpha.md}}\n"
        notes = {
            "alpha": _concept("20260411145301", lifecycle=ever, sources=[SRC_X], prefix=prefix),
            "beta": _concept("20260411145302", lifecycle=ever, sources=[SRC_Y], supports="alpha", prefix=prefix),
            "gamma": _concept("20260411145303", lifecycle=ever, sources=[SRC_Z], supports="alpha", prefix=prefix),
            "delta": _concept("20260411145304", lifecycle=ever, sources=[SRC_W], doubts=doubt, prefix=prefix),
        }
        for stem, text in notes.items():
            tx_notes.write(text, stem, folder=folder)
        top = init_git_vault(tx_vault.root)
        (folder / "delta.md").unlink()
        if committed:
            _commit(top, "delete delta")
        base = head(top)
        lore = resolve_tiromex(tx_vault.zettelkasten, "lore")
        alpha = f"{prefix}/alpha.md"

        result = _sweep(lore, top)

        assert _moves(result) == ([(alpha, "assent", "tentative", "accepted")] if committed else [])
        expected = "accepted" if committed else "tentative"
        assert TxGraph.build(lore).concepts[alpha].note.data.metadata["assent"] == expected
        touched = git(top, "log", "--format=%H", f"{base}..HEAD", "--", alpha).stdout.split()
        assert len(touched) == (1 if committed else 0)


def _stage_new_then_remove(top: Path) -> None:
    """``delta`` with the doubt exists only in the index: staged, then removed from the working copy."""
    _write(top, "delta", _doubter())
    git(top, "add", "--", _rel("delta"))
    (top / _rel("delta")).unlink()


def _stage_edit_then_revert(top: Path) -> None:
    """``delta`` is committed without a doubt; the doubt is staged, then reverted in the working copy."""
    clean = _doubter(doubts="")
    _write(top, "delta", clean)
    _commit(top, "add delta without a doubt")
    _write(top, "delta", _doubter())
    git(top, "add", "--", _rel("delta"))
    _write(top, "delta", clean)


class TestStagedOnlyObjection:
    @pytest.mark.parametrize(
        "stage", [_stage_new_then_remove, _stage_edit_then_revert], ids=["new-file", "edit-reverted"]
    )
    def test_tentative_is_not_accepted_on_a_disagreement_present_only_in_the_index(
        self, paths: TiromexPaths, open_vault: Path, stage: Callable[[Path], None]
    ) -> None:
        stage(open_vault)
        base = head(open_vault)
        alpha_before = (open_vault / _rel("alpha")).read_bytes()

        result = _sweep(paths, open_vault)

        assert result.transitions == []
        _assert_alpha_not_accepted(paths, open_vault, base, alpha_before)
        assert "mode: disagreement" in git(open_vault, "show", f":{_rel('delta')}").stdout
        assert git(open_vault, "diff", "--cached", "--name-only").stdout.split() == [_rel("delta")]

    def test_tentative_is_accepted_beside_a_committed_concept_with_no_disagreement(
        self, paths: TiromexPaths, open_vault: Path
    ) -> None:
        _write(open_vault, "delta", _doubter(doubts=""))
        _commit(open_vault, "add delta without a doubt")
        base = head(open_vault)

        result = _sweep(paths, open_vault)

        _assert_alpha_accepted(paths, open_vault, base, result)


def _committed_then_edited(top: Path, text: str) -> None:
    _write(top, "delta", text)
    _commit(top, "add delta")
    _write(top, "delta", text + PENDING)


def _committed_then_deleted(top: Path, text: str) -> None:
    _write(top, "delta", text)
    _commit(top, "add delta")
    (top / _rel("delta")).unlink()


def _staged_only(top: Path, text: str) -> None:
    _write(top, "delta", text)
    git(top, "add", "--", _rel("delta"))
    (top / _rel("delta")).unlink()


class TestDirtyConceptWithoutAnObjectionToTheTarget:
    @pytest.mark.parametrize(
        "doubts", [REGRESS_ON_ALPHA, DISAGREE_ON_ZETA], ids=["regress-on-alpha", "disagreement-on-another-note"]
    )
    @pytest.mark.parametrize(
        "state",
        [_committed_then_edited, _committed_then_deleted, _staged_only],
        ids=["edited", "deleted", "staged-only"],
    )
    def test_tentative_is_accepted_beside_a_dirty_concept_whose_doubt_is_no_disagreement_with_it(
        self, paths: TiromexPaths, open_vault: Path, doubts: str, state: Callable[[Path, str], None]
    ) -> None:
        state(open_vault, _doubter(doubts=doubts))
        base = head(open_vault)

        result = _sweep(paths, open_vault)

        _assert_alpha_accepted(paths, open_vault, base, result)
        assert _status(open_vault, "delta") != ""


def _first_git_arg(args: tuple[object, ...], kwargs: dict[str, object]) -> object:
    """The first git argument of a ``git_read`` call, skipping the repository path."""
    for value in (*args, *kwargs.values()):
        if isinstance(value, (list, tuple)):
            return value[0] if value else None
        if isinstance(value, str) and not value.startswith("/"):
            return value
    return None


def _fail_reads(monkeypatch: pytest.MonkeyPatch, *, show: bool) -> list[object]:
    """Make the ``sweep.git_read`` calls fail that are (``show``) or are not ``git show``; return the failed calls."""
    real = sweep_module.git_read
    failed: list[object] = []

    def reader(*args: object, **kwargs: object) -> object:
        if (_first_git_arg(args, kwargs) == "show") == show:
            failed.append(args)
            return None
        return real(*args, **kwargs)

    monkeypatch.setattr(sweep_module, "git_read", reader)
    return failed


def _fail_show(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Make every ``git show`` read through ``sweep.git_read`` fail; return the failed calls."""
    return _fail_reads(monkeypatch, show=True)


def _drop_doubt(top: Path) -> None:
    path = top / _rel("delta")
    path.write_text(path.read_text(encoding="utf-8").replace(DISAGREE_ON_ALPHA, ""), encoding="utf-8")


def _dirty_body_edit(top: Path) -> None:
    path = top / _rel("delta")
    path.write_text(path.read_text(encoding="utf-8").replace("A claim.", "A claim, edited."), encoding="utf-8")


def _dirty_doubt_dropped_staged(top: Path) -> None:
    _drop_doubt(top)
    git(top, "add", "--", _rel("delta"))


class TestGitReadFailureFailsClosed:
    @pytest.mark.parametrize(
        "dirty",
        [_dirty_body_edit, _drop_doubt, _dirty_doubt_dropped_staged],
        ids=["body-edited", "doubt-dropped-unstaged", "doubt-dropped-staged"],
    )
    def test_tentative_is_not_accepted_when_the_dirty_disagreeing_concepts_versions_cannot_be_read(
        self,
        paths: TiromexPaths,
        blocked_vault: Path,
        monkeypatch: pytest.MonkeyPatch,
        dirty: Callable[[Path], None],
    ) -> None:
        base = head(blocked_vault)
        alpha_before = (blocked_vault / _rel("alpha")).read_bytes()
        dirty(blocked_vault)
        delta_before = (blocked_vault / _rel("delta")).read_bytes()
        failed = _fail_show(monkeypatch)

        result = _sweep(paths, blocked_vault)

        assert failed != []
        assert result.transitions == []
        _assert_alpha_not_accepted(paths, blocked_vault, base, alpha_before)
        assert (blocked_vault / _rel("delta")).read_bytes() == delta_before
        assert _touched(blocked_vault, base, "delta") == []

    @pytest.mark.parametrize(
        "dirty", [_drop_doubt, _dirty_doubt_dropped_staged], ids=["doubt-dropped-unstaged", "doubt-dropped-staged"]
    )
    def test_tentative_is_not_accepted_while_the_committed_disagreement_is_removed_but_not_committed(
        self, paths: TiromexPaths, blocked_vault: Path, dirty: Callable[[Path], None]
    ) -> None:
        base = head(blocked_vault)
        alpha_before = (blocked_vault / _rel("alpha")).read_bytes()
        dirty(blocked_vault)

        result = _sweep(paths, blocked_vault)

        assert result.transitions == []
        _assert_alpha_not_accepted(paths, blocked_vault, base, alpha_before)
        assert "mode: disagreement" not in (blocked_vault / _rel("delta")).read_text(encoding="utf-8")
        assert "mode: disagreement" in git(blocked_vault, "show", f"HEAD:{_rel('delta')}").stdout

    @pytest.mark.parametrize("dirty", [_dirty_body_edit, _drop_doubt], ids=["body-edited", "doubt-dropped-unstaged"])
    def test_tentative_is_not_accepted_when_a_status_or_listing_read_fails(
        self,
        paths: TiromexPaths,
        blocked_vault: Path,
        monkeypatch: pytest.MonkeyPatch,
        dirty: Callable[[Path], None],
    ) -> None:
        base = head(blocked_vault)
        alpha_before = (blocked_vault / _rel("alpha")).read_bytes()
        dirty(blocked_vault)
        _fail_reads(monkeypatch, show=False)

        result = _sweep(paths, blocked_vault)

        assert [move for move in _moves(result) if move[0] == _rel("alpha")] == []
        _assert_alpha_not_accepted(paths, blocked_vault, base, alpha_before)

    @pytest.mark.parametrize("failing_show", [False, True], ids=["real-reader", "failing-show"])
    def test_an_untracked_concept_without_a_doubt_does_not_block_an_unrelated_target(
        self, paths: TiromexPaths, open_vault: Path, monkeypatch: pytest.MonkeyPatch, failing_show: bool
    ) -> None:
        untracked = _concept("20260411145305", lifecycle="evergreen", sources=[SRC_W])
        epsilon_bytes = _write(open_vault, "epsilon", untracked)
        if failing_show:
            _fail_show(monkeypatch)
        base = head(open_vault)

        result = _sweep(paths, open_vault)

        _assert_alpha_accepted(paths, open_vault, base, result)
        assert (open_vault / _rel("epsilon")).read_bytes() == epsilon_bytes
        assert _untracked(open_vault, "epsilon") == [_rel("epsilon")]


# --------------------------------------------------------------------------- #
# E. Untracked supporters
# --------------------------------------------------------------------------- #

UNTRACKED_TARGETS = pytest.mark.parametrize(
    ("lifecycle", "supporter_source", "promoted"),
    [("fleeting", SRC_X, "literature"), ("literature", SRC_Y, "evergreen")],
    ids=["fleeting", "literature"],
)


def _supporter(source: str) -> str:
    return _concept("20260411145302", lifecycle="evergreen", sources=[source], supports="alpha")


class TestUntrackedSupporters:
    @UNTRACKED_TARGETS
    def test_untracked_supporter_does_not_promote_a_clean_target(
        self,
        tx_vault: TxVault,
        tx_notes: TxNoteBuilder,
        paths: TiromexPaths,
        lifecycle: str,
        supporter_source: str,
        promoted: str,
    ) -> None:
        tx_notes.write(_concept("20260411145301", lifecycle=lifecycle, sources=[SRC_X]), "alpha")
        top = init_git_vault(tx_vault.root)
        beta_bytes = _write(top, "beta", _supporter(supporter_source))
        base = head(top)
        alpha_before = (top / _rel("alpha")).read_bytes()

        result = _sweep(paths, top)

        assert result.transitions == []
        assert _meta(paths, "alpha")["lifecycle"] == lifecycle
        assert (top / _rel("alpha")).read_bytes() == alpha_before
        assert _touched(top, base, "alpha") == []
        assert (top / _rel("beta")).read_bytes() == beta_bytes
        assert _untracked(top, "beta") == [_rel("beta")]
        assert _tracked(top, "beta") == []

    @UNTRACKED_TARGETS
    def test_committed_supporter_promotes_the_target_that_an_untracked_one_leaves(
        self,
        tx_vault: TxVault,
        tx_notes: TxNoteBuilder,
        paths: TiromexPaths,
        lifecycle: str,
        supporter_source: str,
        promoted: str,
    ) -> None:
        tx_notes.write(_concept("20260411145301", lifecycle=lifecycle, sources=[SRC_X]), "alpha")
        top = init_git_vault(tx_vault.root)
        _write(top, "beta", _supporter(supporter_source))
        _commit(top, "add beta")
        base = head(top)

        result = _sweep(paths, top)

        assert _moves(result) == [(_rel("alpha"), "lifecycle", lifecycle, promoted)]
        assert _meta(paths, "alpha")["lifecycle"] == promoted
        assert len(_touched(top, base, "alpha")) == 1
