"""Fail-closed git handling and alias parsing of ``bim tx`` prune.

When git cannot say what HEAD or the index hold (non-zero exit, a missing binary), prune must
protect the candidate instead of reading the failure as "nothing committed". An unborn HEAD is no
failure. A tracked file name that is not valid UTF-8 must not crash prune. A wikilink alias never
contains ``[`` or a line break, so ``[[other|unfinished`` cannot swallow a valid link after it.
Every vault and git repository lives under ``tmp_path``.
"""

from __future__ import annotations

import datetime as dt
import os
import shutil
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared import prune as prune_module
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.prune import PruneCandidate, PruneOutcome, external_inbound, find_candidates, prune
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Prune", email="tess@example.org")
PREFIX = "notes/tiromex"
T_ID = "20260411145301"
OTHER_ID = "20260411145399"
T = f"{PREFIX}/{T_ID}.md"
OUTSIDE = "notes/journal/private.md"
RUN_REL = "notes/journal/run.md"
NOW = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc)
FLEETING = "assent: tentative\nlifecycle: fleeting\n"
LINK = f"See [[{T_ID}]].\n"
NO_LINK = "Nothing to see.\n"
GIT_READS = ["ls-tree", "ls-files", "show"]


def _concept(note_id: str) -> str:
    date = f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"
    return (
        "---\n"
        f"id: {note_id}\n"
        'title: "Knowledge"\n'
        f"date: {date}\n"
        "tags: []\ntype: note\npublish: false\nprocessed: false\n"
        "concept-type: thesis\n"
        f"{FLEETING}"
        "---\n"
        "\n# Knowledge\n\nA claim.\n"
    )


def _run_note(body: str) -> str:
    front = "---\nid: 20260411160000\ntitle: Run\ndate: 2026-04-11T16:00:00+02:00\ntags: []\ntype: tx-run\n---\n"
    return front + f"\n# Run\n\n{body}\n"


def _keys(body: str) -> set[str]:
    reference_keys = getattr(prune_module, "_reference_keys")
    return set(reference_keys(_run_note(body), RUN_REL))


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
def top(tx_notes: TxNoteBuilder, tx_vault: TxVault) -> Path:
    """A committed vault holding only the idle fleeting candidate T."""
    tx_notes.write(_concept(T_ID), T_ID)
    return init_git_vault(tx_vault.root)


@pytest.fixture
def candidate(top: Path, paths: TiromexPaths) -> PruneCandidate:
    found = find_candidates(TxGraph.build(paths), window_days=30, now=NOW)
    assert [c.path for c in found] == [T]
    return found[0]


def _prune(top: Path, paths: TiromexPaths, candidate: PruneCandidate) -> PruneOutcome:
    return prune(top, paths, candidate, window_days=30, now=NOW, identity=IDENTITY)


def _assert_protected(outcome: PruneOutcome, top: Path, head_before: str) -> None:
    assert outcome.path == T
    assert outcome.sha is None
    assert isinstance(outcome.skipped, str)
    assert outcome.skipped.strip()
    assert (top / T).exists()
    assert head(top) == head_before


@pytest.fixture
def break_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    """Put a ``git`` first on PATH that exits 128 for one subcommand and runs real git otherwise."""

    def install(subcommand: str) -> None:
        real = shutil.which("git")
        assert real
        shim_dir = tmp_path / f"shim-{subcommand}"
        shim_dir.mkdir()
        shim = shim_dir / "git"
        shim.write_text(
            "#!/bin/sh\n"
            'for arg in "$@"; do\n'
            f'  if [ "$arg" = "{subcommand}" ]; then echo "fatal: injected failure" >&2; exit 128; fi\n'
            "done\n"
            f'exec "{real}" "$@"\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)
        monkeypatch.setenv("PATH", f"{shim_dir}{os.pathsep}{os.environ['PATH']}")

    return install


class TestGitFailureFailsClosed:
    @pytest.mark.parametrize("subcommand", GIT_READS)
    def test_keeps_candidate_when_a_git_read_fails_with_a_non_zero_exit(
        self,
        top: Path,
        paths: TiromexPaths,
        candidate: PruneCandidate,
        break_git: Callable[[str], None],
        subcommand: str,
    ) -> None:
        commit_file(top, OUTSIDE, LINK, "feat: link")
        (top / OUTSIDE).write_text(NO_LINK, encoding="utf-8")
        head_before = head(top)
        break_git(subcommand)

        outcome = _prune(top, paths, candidate)

        _assert_protected(outcome, top, head_before)

    def test_deletes_candidate_when_every_git_read_works_and_nothing_links_it(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        commit_file(top, OUTSIDE, f"See [[{OTHER_ID}]].\n", "feat: other link")

        outcome = _prune(top, paths, candidate)

        assert outcome == PruneOutcome(path=T, sha=head(top), skipped=None)
        assert not (top / T).exists()

    def test_proceeds_when_head_is_unborn(
        self, tx_notes: TxNoteBuilder, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept(T_ID), T_ID)
        git(tx_vault.root, "init")
        [found] = find_candidates(TxGraph.build(paths), window_days=30, now=NOW)

        outcome = _prune(tx_vault.root, paths, found)

        assert outcome.path == T
        assert outcome.sha is None
        assert isinstance(outcome.skipped, str)
        assert "uncommitted changes" in outcome.skipped  # the untracked target, not an unreadable HEAD
        assert "unreadable" not in outcome.skipped
        assert (tx_vault.root / T).exists()


class TestNonUtf8FileName:
    def test_does_not_raise_for_a_tracked_file_name_that_is_not_valid_utf8(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        odd = os.fsdecode(b"notes/journal/caf\xe9.md")
        blob = git(top, "hash-object", "-w", T).stdout.strip()  # index entry only: no filesystem name needed
        git(top, "update-index", "--add", "--cacheinfo", f"100644,{blob},{odd}")
        git(top, "commit", "-m", "feat: odd name")

        outcome = _prune(top, paths, candidate)

        # the odd-named tracked note holds T's id, so it protects T; the name must not crash the scan
        assert outcome.path == T
        assert outcome.sha is None
        assert isinstance(outcome.skipped, str)
        assert odd in outcome.skipped
        assert (top / T).exists()


class TestAliasRegex:
    @pytest.mark.parametrize(
        "body",
        [
            f"[[other|unfinished\n[[{T_ID}]]",
            f"[[other|unfinished [[{T_ID}]] tail",
            f"[[other|a\nb\n[[{T_ID}|alias]]",
        ],
        ids=["next line", "same line", "after line break"],
    )
    def test_reference_keys_find_the_valid_link_after_an_unfinished_alias(self, body: str) -> None:
        assert any(T_ID in key for key in _keys(body))

    def test_reference_keys_accept_a_plain_alias_and_reject_near_miss_text(self) -> None:
        accepted = _keys(f"[[{T_ID}|alias]]")
        rejected = _keys(f"[[{T_ID}0|alias]] [[0{T_ID}]] [[other|{T_ID}]]")

        assert any(T_ID in key for key in accepted)
        assert accepted
        assert accepted.isdisjoint(rejected)

    def test_external_inbound_finds_a_journal_link_after_an_unfinished_alias(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        commit_file(top, OUTSIDE, _run_note(f"[[other|unfinished\n[[{T_ID}]]"), "feat: journal")

        found = external_inbound(top, paths, T)

        assert len(found) == 1
        assert found[0].endswith(OUTSIDE)

    @pytest.mark.parametrize(
        "body",
        [
            f"[[other|unfinished\n{T_ID}]]",
            f"[[other|{T_ID}]] and [[{OTHER_ID}]]",
            "[[other|unfinished\n[[",
        ],
        ids=["id after line break", "id only in alias", "no valid link"],
    )
    def test_external_inbound_ignores_text_that_only_looks_like_a_link(
        self, top: Path, paths: TiromexPaths, body: str
    ) -> None:
        commit_file(top, OUTSIDE, _run_note(body), "feat: near miss")

        assert external_inbound(top, paths, T) == []
