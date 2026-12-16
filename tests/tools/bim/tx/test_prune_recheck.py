"""The grouped prune transaction of ``bim tx`` maintenance and its execution-time recheck.

``prune`` rebuilds the graph, rechecks the candidate, its outside references and the dirty state
of every file it would touch, then deletes the note and rewrites its referrers (doubt targets
and index member blocks) in one commit. Any changed premise cancels the whole prune with a
reason. ``strip_target`` drops only the doubt's ``target`` key, and only from a note that
round-trips. Every vault and git repository lives under ``tmp_path``.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.prune import PruneCandidate, PruneOutcome, find_candidates, prune, strip_target
from bim.commands.tx.shared.render import RenderedNote
from bim.commands.tx.shared.staging import manifest_dir
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Prune", email="tess@example.org")
PREFIX = "notes/tiromex"
T_ID, K_ID, D1_ID, D2_ID, D3_ID = (
    "20260411145301",
    "20260411145302",
    "20260411145303",
    "20260411145304",
    "20260411145305",
)
INDEX_ID = "20260411140000"
T, K, D1, D2, D3 = (f"{PREFIX}/{note_id}.md" for note_id in (T_ID, K_ID, D1_ID, D2_ID, D3_ID))
INDEX = f"{PREFIX}/{INDEX_ID}.md"
INDEX2_ID, INDEX3_ID, U_ID, LINKER_ID = "20260411140001", "20260411140002", "20260420090000", "20260411160000"
INDEX2, INDEX3, U = (f"{PREFIX}/{note_id}.md" for note_id in (INDEX2_ID, INDEX3_ID, U_ID))
JOURNAL = "notes/journal/today.md"
NOW = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc)
T_ANCHOR = dt.datetime(2026, 4, 11, 12, 53, 1, tzinfo=dt.timezone.utc)
REASON = "fleeting, unlinked, uncorroborated, idle 50d (window 30d)"
FLEETING = "assent: tentative\nlifecycle: fleeting\n"
EVERGREEN = "assent: tentative\nlifecycle: evergreen\n"
CLOSE = "<!-- /tx:members -->"


def _date(note_id: str) -> str:
    return f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"


def _concept(
    note_id: str, title: str = "Knowledge", *, extra: str = FLEETING, back: tuple[str, ...] = (), body: str = "A claim."
) -> str:
    """A hand-written concept note dated by its id, with a parent link to the index."""
    lines = [f"- parent:: [[{PREFIX}/{INDEX_ID}|§ Epistemology]]", *back]
    return (
        "---\n"
        f"id: {note_id}\n"
        f'title: "{title}"\n'
        f"date: {_date(note_id)}\n"
        "tags: []\ntype: note\npublish: false\nprocessed: false\n"
        "concept-type: thesis\n"
        f"{extra}"
        "---\n"
        f"\n# {title}\n\n{body}\n\n---\n\n" + "\n".join(lines) + "\n"
    )


def _doubter(note_id: str, title: str, doubts: str) -> str:
    """A concept note in the exact form ``RenderedNote.text()`` writes, so it round-trips."""
    return (
        "---\n"
        f"id: {note_id}\n"
        f"title: {title}\n"
        f"date: {_date(note_id)}\n"
        "tags: []\ntype: note\npublish: false\nprocessed: false\n"
        "concept-type: thesis\nassent: tentative\nlifecycle: evergreen\n"
        "doubts:\n" + doubts + "---\n"
        f"\n# {title}\n\nA claim.\n\n---\n\n- parent:: [[{PREFIX}/{INDEX_ID}|§ Epistemology]]\n"
    )


TO_T = f"  target:\n    to: {T}\n"
TO_K = f"  target:\n    to: {K}\n"
TO_T_OLD = f"  target:\n    to: {PREFIX}/{T_ID}-old.md\n"
D1_TEXT = _doubter(
    D1_ID,
    "Doubter",
    f"- mode: disagreement\n  target:\n    to: {T}\n    claim: c1\n  note: keep\n"
    f"- mode: regress\n{TO_K}- mode: context-relative\n{TO_T}- mode: assumption\n{TO_T_OLD}- mode: circular\n",
)
D1_WITHOUT_T = _doubter(
    D1_ID,
    "Doubter",
    "- mode: disagreement\n  note: keep\n"
    f"- mode: regress\n{TO_K}- mode: context-relative\n- mode: assumption\n{TO_T_OLD}- mode: circular\n",
)
D1_WITHOUT_K = _doubter(
    D1_ID,
    "Doubter",
    f"- mode: disagreement\n  target:\n    to: {T}\n    claim: c1\n  note: keep\n"
    f"- mode: regress\n- mode: context-relative\n{TO_T}- mode: assumption\n{TO_T_OLD}- mode: circular\n",
)
D2_TEXT = _doubter(D2_ID, "Second doubter", f"- mode: disagreement\n{TO_T}")
D2_WITHOUT_T = _doubter(D2_ID, "Second doubter", "- mode: disagreement\n")
D2_NO_ROUND_TRIP = D2_TEXT.replace("title: Second doubter", 'title: "Second doubter"')
D3_TEXT = _concept(  # doubts only near misses of T, and does not round-trip: it must never be touched
    D3_ID,
    "Near doubter",
    extra=EVERGREEN
    + f"doubts:\n  - mode: disagreement\n    target: {{to: notes/other/{T_ID}.md}}\n"
    + f"  - mode: regress\n    target: {{to: {PREFIX}/{T_ID}-old.md}}\n",
)


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


class TestStripTarget:
    def test_prune_strip_target_removes_only_the_matching_doubts_target_key(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(D1_TEXT, D1_ID)
        tx_notes.write(D2_TEXT, D2_ID)
        graph = TxGraph.build(paths)

        assert strip_target(graph.concepts[D1], T) == D1_WITHOUT_T.encode()
        assert strip_target(graph.concepts[D1], K) == D1_WITHOUT_K.encode()
        assert strip_target(graph.concepts[D2], T) == D2_WITHOUT_T.encode()

    def test_prune_strip_target_refuses_a_note_that_does_not_round_trip(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(D2_NO_ROUND_TRIP, D2_ID)
        snapshot = TxGraph.build(paths).concepts[D2]
        assert RenderedNote(D2, snapshot.note.data).text().encode() != snapshot.raw

        assert strip_target(snapshot, T) is None


def _index_text(tx_notes: TxNoteBuilder, members: list[tuple[str, str]]) -> str:
    return tx_notes.index(INDEX_ID, members=members)


@pytest.fixture
def top(tx_notes: TxNoteBuilder, tx_vault: TxVault) -> Path:
    """A committed vault: candidate T, kept K, doubters D1/D2 of T, near doubter D3, an index, a journal note."""
    tx_notes.write(_concept(T_ID), T_ID)
    tx_notes.write(_concept(K_ID, "Kept", extra=EVERGREEN), K_ID)
    tx_notes.write(D1_TEXT, D1_ID)
    tx_notes.write(D2_TEXT, D2_ID)
    tx_notes.write(D3_TEXT, D3_ID)
    tx_notes.write(_index_text(tx_notes, [(T_ID, "Knowledge"), (K_ID, "Kept")]), INDEX_ID)
    root = init_git_vault(tx_vault.root)
    commit_file(root, JOURNAL, "Unrelated day.\n", "feat: journal")
    return root


@pytest.fixture
def candidate(top: Path, paths: TiromexPaths) -> PruneCandidate:
    found = find_candidates(TxGraph.build(paths), window_days=30, now=NOW)
    assert found == [PruneCandidate(path=T, reason=REASON)]
    return found[0]


def _prune(
    top: Path, paths: TiromexPaths, candidate: PruneCandidate, *, window_days: int = 30, now: dt.datetime = NOW
) -> PruneOutcome:
    return prune(top, paths, candidate, window_days=window_days, now=now, identity=IDENTITY)


def _status(top: Path) -> str:
    return git(top, "status", "--porcelain", "--untracked-files=all").stdout


def _tree(top: Path) -> dict[str, bytes]:
    return {
        file.relative_to(top).as_posix(): file.read_bytes()
        for file in top.rglob("*")
        if file.is_file() and ".git" not in file.relative_to(top).parts
    }


def _manifests(paths: TiromexPaths) -> list[Path]:
    folder = manifest_dir(paths)
    return sorted(folder.iterdir()) if folder.is_dir() else []


class TestPruneSuccess:
    def test_prune_deletes_the_candidate_and_rewrites_its_referrers_in_one_commit(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate, tx_notes: TxNoteBuilder
    ) -> None:
        commit_file(top, INDEX2, tx_notes.index(INDEX2_ID, "§ Other", members=[(K_ID, "Kept")]), "feat: drift")
        commit_file(top, INDEX3, tx_notes.index(INDEX3_ID, "§ Third", members=[]), "feat: third")
        _write(top, INDEX3, _replace(top, INDEX3, "knowledge is.", "it is."))  # dirty index not listing T
        tx_notes.write(tx_notes.plain(), "scratch")  # untracked and unrelated: no reason to cancel
        (top / D3).write_text(D3_TEXT.replace("A claim.", "A changed claim."), encoding="utf-8")  # dirty non-referrer
        untouched = {rel: (top / rel).read_bytes() for rel in (K, D3, JOURNAL, INDEX2, INDEX3)}
        before = head(top)

        outcome = _prune(top, paths, candidate)

        assert outcome == PruneOutcome(path=T, sha=head(top), skipped=None)
        assert git(top, "rev-list", "--count", f"{before}..HEAD").stdout.strip() == "1"
        changes = git(top, "show", "--name-status", "--format=", "HEAD").stdout.splitlines()
        assert sorted(changes) == sorted([f"D\t{T}", f"M\t{D1}", f"M\t{D2}", f"M\t{INDEX}"])
        assert not (top / T).exists()
        assert git(top, "ls-tree", "--name-only", "HEAD", "--", T).stdout == ""
        assert (top / D1).read_text(encoding="utf-8") == D1_WITHOUT_T
        assert (top / D2).read_text(encoding="utf-8") == D2_WITHOUT_T
        members = [(K_ID, "Kept"), (D1_ID, "Doubter"), (D2_ID, "Second doubter"), (D3_ID, "Near doubter")]
        assert (top / INDEX).read_text(encoding="utf-8") == _index_text(tx_notes, members)
        assert {rel: (top / rel).read_bytes() for rel in untouched} == untouched
        assert git(top, "log", "-1", "--format=%an <%ae>").stdout.strip() == "Tess Prune <tess@example.org>"
        assert _status(top) == f" M {INDEX3}\n M {D3}\n?? {PREFIX}/scratch.md\n"
        assert _manifests(paths) == []

    def test_prune_gives_every_commit_its_own_tx_id(
        self, tx_notes: TxNoteBuilder, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept(T_ID), T_ID)
        tx_notes.write(_concept(U_ID, "Later"), U_ID)
        top = init_git_vault(tx_vault.root)
        first, second = find_candidates(TxGraph.build(paths), window_days=30, now=NOW)

        assert _prune(top, paths, first).sha is not None
        assert _prune(top, paths, second).sha is not None

        ids = re.findall(r"^Tx-Id: (\S+)$", git(top, "log", "-2", "--format=%B").stdout, flags=re.MULTILINE)
        assert len(ids) == 2
        assert ids[0] != ids[1]
        assert all(re.fullmatch(r"[0-9a-f]{32}", tx_id) for tx_id in ids)

    def test_prune_of_a_candidate_without_referrers_commits_only_the_delete(
        self, tx_notes: TxNoteBuilder, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept(T_ID), T_ID)
        top = init_git_vault(tx_vault.root)
        before = head(top)
        [found] = find_candidates(TxGraph.build(paths), window_days=30, now=NOW)

        outcome = _prune(top, paths, found)

        assert outcome == PruneOutcome(path=T, sha=head(top), skipped=None)
        assert outcome.sha != before
        assert git(top, "show", "--name-status", "--format=", "HEAD").stdout.splitlines() == [f"D\t{T}"]
        assert not (top / T).exists()
        assert _status(top) == ""


def _replace(top: Path, rel: str, old: str, new: str) -> str:
    text = (top / rel).read_text(encoding="utf-8")
    assert old in text
    return text.replace(old, new)


def _commit(top: Path, rel: str, text: str) -> None:
    commit_file(top, rel, text, f"edit: {rel}")


def _write(top: Path, rel: str, text: str) -> None:
    (top / rel).write_text(text, encoding="utf-8")


OPPONENT = _concept("20260411145306", "Opponent", extra=EVERGREEN, back=(f"- contradicts:: [[{PREFIX}/{T_ID}|K]]",))
UPDATED_RECENTLY = _concept(T_ID, extra=FLEETING + "updated: 2026-05-30T00:00:00+00:00\n")


def _note(note_id: str, note_type: str, body: str) -> str:
    """A hand-written non-concept note of ``note_type`` with ``body``."""
    front = f"---\nid: {note_id}\ntitle: Linker\ndate: {_date(note_id)}\ntags: []\ntype: {note_type}\n---\n"
    return front + f"\n# Linker\n\n{body}\n"


def _swap_candidate(top: Path, text: str) -> None:
    """Commit T as ``text`` beside a new idle fleeting U, so the candidate list stays non-empty without T."""
    _commit(top, U, _concept(U_ID, "Later"))
    _commit(top, T, text)


CHANGES: dict[str, Callable[[Path], None]] = {
    "candidate edited": lambda top: _swap_candidate(top, _concept(T_ID, extra=EVERGREEN)),
    "new inbound relation": lambda top: _commit(top, f"{PREFIX}/20260411145306.md", OPPONENT),
    "new outside link": lambda top: _commit(top, "notes/journal/later.md", f"See [[{T_ID}]].\n"),
    "new plain link in folder": lambda top: _commit(
        top, f"{PREFIX}/later.md", _note(LINKER_ID, "note", f"See [[{T_ID}]].")
    ),
    "new run link in folder": lambda top: _commit(top, f"{PREFIX}/run.md", _note(LINKER_ID, "tx-run", f"[[{T_ID}]]")),
    "window not elapsed": lambda top: _swap_candidate(top, UPDATED_RECENTLY),
    "dirty target": lambda top: _write(top, T, _concept(T_ID, body="A changed claim.")),
    "dirty doubt referrer": lambda top: _write(top, D1, D1_TEXT.replace("A claim.", "A changed claim.")),
    "dirty index referrer": lambda top: _write(top, INDEX, _replace(top, INDEX, "knowledge is.", "it is.")),
    "strip_target returns None": lambda top: _commit(top, D2, D2_NO_ROUND_TRIP),
    "reconciled_text returns None": lambda top: _commit(top, INDEX, _replace(top, INDEX, CLOSE, f"{CLOSE}\n{CLOSE}")),
}


class TestPruneRecheck:
    @pytest.mark.parametrize("change", list(CHANGES.values()), ids=list(CHANGES))
    def test_prune_skips_with_a_reason_and_writes_nothing_when_a_premise_changed(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate, change: Callable[[Path], None]
    ) -> None:
        change(top)
        head_before, status_before, tree_before = head(top), _status(top), _tree(top)

        outcome = _prune(top, paths, candidate)

        assert outcome == PruneOutcome(path=T, sha=None, skipped=outcome.skipped)
        assert isinstance(outcome.skipped, str)
        assert outcome.skipped.strip()
        assert head(top) == head_before
        assert _status(top) == status_before
        assert _tree(top) == tree_before
        assert _manifests(paths) == []

    @pytest.mark.parametrize(
        ("window_days", "now"),
        [(60, NOW), (30, T_ANCHOR + dt.timedelta(days=10))],
        ids=["longer window", "earlier now"],
    )
    def test_prune_rechecks_the_candidate_with_the_given_window_and_now(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate, window_days: int, now: dt.datetime
    ) -> None:
        head_before, tree_before = head(top), _tree(top)

        outcome = _prune(top, paths, candidate, window_days=window_days, now=now)

        assert outcome.path == T
        assert outcome.sha is None
        assert isinstance(outcome.skipped, str)
        assert outcome.skipped.strip()
        assert head(top) == head_before
        assert _tree(top) == tree_before
