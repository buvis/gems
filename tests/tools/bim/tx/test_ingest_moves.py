"""Moves in ``bim tx ingest``: a renamed mirror file rewrites its citations without a backend call.

Overflow of ``test_ingest.py``. The vault and the state home come from ``conftest.py``; every
git repository and mirror root lives under ``tmp_path``, and git never sees the host's config.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.ingest import CommandTxIngest, IngestLimits
from bim.commands.tx.shared.paths import resolve_tiromex
from bim.commands.tx.shared.state import load_records
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import (
    IngestBed,
    RecordingBackend,
    changed_files,
    citing,
    commit_file,
    draft,
    git,
    git_env,
    head,
    make_ingest_bed,
    subjects,
    tiromex_concept,
    write_source,
)

if TYPE_CHECKING:
    from buvis.pybase.result import CommandResult

    from tests.tools.bim.tx.conftest import TxVault

NOW = dt.datetime(2027, 5, 1, 10, 0, tzinfo=dt.UTC)
LATER = NOW + dt.timedelta(days=1)
LIMITS = IngestLimits(max_sources=5, timeout_seconds=60, max_body_lines=12, settle_minutes=10)
IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
FOLDER_REL = "notes/tiromex"
ALPHA_TEXT = "Alpha source: evidence piles up.\n"
MULTI_ID = "20260302090000"


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def bed(tmp_path: Path, tx_vault: TxVault) -> IngestBed:
    return make_ingest_bed(resolve_tiromex(tx_vault.zettelkasten, "tiromex"), tmp_path.resolve() / "mirror-git")


def _ingest(bed: IngestBed, backend: RecordingBackend, *, now: dt.datetime) -> CommandResult:
    command = CommandTxIngest(bed.paths, bed.mirrors, backend=backend, identity=IDENTITY, limits=LIMITS, now=now)
    return command.execute()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class TestMoves:
    def test_renamed_source_rewrites_only_its_citation_and_moves_the_record(self, bed: IngestBed) -> None:
        alpha, renamed = "mirror:git/a.md", "mirror:git/renamed.md"
        write_source(bed.mirror, "a.md", ALPHA_TEXT, (NOW - dt.timedelta(hours=1)).timestamp())
        assert _ingest(bed, RecordingBackend([{"notes": [draft("Alpha thesis", "Alpha claim.")]}]), now=NOW).success
        (h_alpha,) = citing(bed.paths, alpha)
        alpha_rel = f"{FOLDER_REL}/{h_alpha}.md"
        multi_rel = f"{FOLDER_REL}/{MULTI_ID}.md"
        multi = tiromex_concept(
            MULTI_ID,
            "Two sources agree",
            assent="accepted",
            claims=[("c1", "Both agree.")],
            citation=f"{alpha}, mirror:git/other.md",
        )
        commit_file(bed.top, multi_rel, multi, "owner: a note citing two sources")
        alpha_before = (bed.top / alpha_rel).read_text(encoding="utf-8")
        (bed.mirror / "a.md").rename(bed.mirror / "renamed.md")
        base = head(bed.top)
        backend = RecordingBackend([])

        result = _ingest(bed, backend, now=LATER)

        assert result.success, result.error
        assert backend.requests == []
        move_subject = f"tx ingest: move {alpha} -> {renamed}"
        log = subjects(bed.top, base)
        assert log.count(move_subject) == 1
        assert not any(subject.startswith("tx ingest: mirror:") for subject in log)
        shas = git(bed.top, "log", "--reverse", "--format=%H", f"{base}..HEAD").stdout.split()
        touched = [name for name in changed_files(bed.top, shas[log.index(move_subject)]) if "/runs/" not in name]
        assert touched == sorted([alpha_rel, multi_rel])
        assert (bed.top / alpha_rel).read_text(encoding="utf-8") == alpha_before.replace(
            f"- source:: {alpha}\n", f"- source:: {renamed}\n"
        )
        assert (bed.top / multi_rel).read_text(encoding="utf-8") == multi.replace(
            f"- source:: {alpha}, mirror:git/other.md\n", f"- source:: {renamed}, mirror:git/other.md\n"
        )
        records = load_records(bed.paths)
        assert alpha not in records
        assert records[renamed].sha256 == _sha(ALPHA_TEXT)
        (moved,) = result.metadata["moved"]
        assert alpha in str(moved)
        assert renamed in str(moved)
        assert git(bed.top, "status", "--porcelain").stdout == ""
