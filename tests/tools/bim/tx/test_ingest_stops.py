"""Stops in ``bim tx ingest``: a journal retry that needs recovery ends the run.

The vault and the state home come from ``conftest.py``; every git repository and mirror
root lives under ``tmp_path``, and git never sees the host's config. Faults come from a
wrapper on ``pipeline.apply_and_commit`` that raises for chosen subjects and passes every
other call to the real function.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.ingest import CommandTxIngest, IngestLimits
from bim.commands.tx.shared import pipeline
from bim.commands.tx.shared.paths import resolve_tiromex
from bim.commands.tx.shared.staging import ApplyError, RecoveryRequiredError
from bim.commands.tx.shared.state import load_records
from bim.shared.git_commit import GitIdentity
from bim.shared.llm.base import BackendError

from tests.tools.bim.tx.fixtures.ingest import (
    IngestBed,
    RecordingBackend,
    changed_files,
    citing,
    draft,
    git,
    git_env,
    head,
    journals,
    make_ingest_bed,
    subjects,
    write_source,
)

if TYPE_CHECKING:
    from pathlib import Path

    from bim.shared.llm.base import LLMRequest
    from buvis.pybase.result import CommandResult

    from tests.tools.bim.tx.conftest import TxVault

NOW = dt.datetime(2027, 5, 1, 10, 0, tzinfo=dt.UTC)
LATER = NOW + dt.timedelta(days=1)
LIMITS = IngestLimits(max_sources=5, timeout_seconds=60, max_body_lines=12, settle_minutes=10)
IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
ALPHA, BETA = "mirror:git/a.md", "mirror:git/b.md"
JOURNAL = "tx ingest: run journal "
NOT_COMMITTED = "run journal not committed:"
BACKEND_FAILURE = "backend failed (timeout): no answer in 60 s"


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


def _two_sources(bed: IngestBed) -> None:
    mtime = (NOW - dt.timedelta(hours=1)).timestamp()
    write_source(bed.mirror, "a.md", "Alpha source: evidence piles up.\n", mtime)
    write_source(bed.mirror, "b.md", "Beta source: doubt stays.\n", mtime)


def _alpha_fails_backend() -> RecordingBackend:
    """Fail the first request (source ``a.md``, taken first) and draft a note for every later one."""
    calls: list[int] = []

    def reply(request: LLMRequest) -> dict[str, object]:
        calls.append(1)
        if len(calls) == 1:
            raise BackendError("timeout", "no answer in 60 s", backend="recording")
        return {"notes": [draft("Beta thesis", "Beta claim.")]}

    return RecordingBackend(reply)


def _fault(monkeypatch: pytest.MonkeyPatch, faults: dict[str, list[Exception]]) -> list[str]:
    """Wrap ``pipeline.apply_and_commit``; return the subjects of every call, in order.

    A call whose subject starts with a key raises the next exception of that key; once a
    key's list is empty, its calls pass to the real function like every other call.
    """
    real = pipeline.apply_and_commit
    pending = {key: list(errors) for key, errors in faults.items()}
    seen: list[str] = []

    def wrapper(*args: object, **kwargs: object) -> str:
        subject = str(kwargs["subject"])
        seen.append(subject)
        for key, errors in pending.items():
            if subject.startswith(key) and errors:
                raise errors.pop(0)
        return real(*args, **kwargs)

    monkeypatch.setattr(pipeline, "apply_and_commit", wrapper)
    return seen


def _not_committed(result: CommandResult) -> list[str]:
    return [warning for warning in result.warnings if warning.startswith(NOT_COMMITTED)]


class TestJournalRetryStops:
    def test_journal_retry_that_needs_recovery_stops_before_the_next_source(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _two_sources(bed)
        base = head(bed.top)
        seen = _fault(
            monkeypatch,
            {JOURNAL: [ApplyError("journal disk full"), RecoveryRequiredError("journal index unreadable")]},
        )

        result = _ingest(bed, _alpha_fails_backend(), now=NOW)

        assert head(bed.top) == base
        assert subjects(bed.top, base) == []
        assert len(seen) == 2
        assert all(subject.startswith(JOURNAL) for subject in seen)  # no source transaction started
        assert citing(bed.paths, BETA) == {}
        assert citing(bed.paths, ALPHA) == {}
        records = load_records(bed.paths)
        assert BETA not in records
        assert ALPHA not in records
        warnings = _not_committed(result)
        assert any("journal disk full" in warning for warning in warnings)
        assert any("journal index unreadable" in warning for warning in warnings)

    def test_journal_retry_that_needs_recovery_stops_before_a_move(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _two_sources(bed)
        backend = RecordingBackend(
            [{"notes": [draft("Alpha thesis", "Alpha claim.")]}, {"notes": [draft("Beta thesis", "Beta claim.")]}]
        )
        assert _ingest(bed, backend, now=NOW).success
        beta_notes = {handle: (bed.paths.folder / f"{handle}.md").read_bytes() for handle in citing(bed.paths, BETA)}
        assert len(beta_notes) == 1
        (bed.mirror / "a.md").rename(bed.mirror / "m1.md")
        (bed.mirror / "b.md").rename(bed.mirror / "m2.md")
        move_1 = f"tx ingest: move {ALPHA} -> mirror:git/m1.md"
        base = head(bed.top)
        seen = _fault(
            monkeypatch,
            {
                move_1: [ApplyError("move index locked")],
                JOURNAL: [ApplyError("journal disk full"), RecoveryRequiredError("journal index unreadable")],
            },
        )

        result = _ingest(bed, RecordingBackend([]), now=LATER)

        assert head(bed.top) == base
        assert seen[0] == move_1
        assert len(seen) == 3  # move 1, its journal commit, the retry; move 2 never started
        assert all(subject.startswith(JOURNAL) for subject in seen[1:])
        assert {handle: (bed.paths.folder / f"{handle}.md").read_bytes() for handle in beta_notes} == beta_notes
        assert set(citing(bed.paths, BETA)) == set(beta_notes)
        assert citing(bed.paths, "mirror:git/m2.md") == {}
        records = load_records(bed.paths)
        assert BETA in records
        assert "mirror:git/m2.md" not in records
        assert any("journal index unreadable" in warning for warning in _not_committed(result))

    def test_journal_retry_that_fails_again_rides_the_next_commit(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _two_sources(bed)
        base = head(bed.top)
        _fault(monkeypatch, {JOURNAL: [ApplyError("journal disk full"), ApplyError("journal disk still full")]})

        result = _ingest(bed, _alpha_fails_backend(), now=NOW)

        beta_subject = f"tx ingest: {BETA}"
        log = subjects(bed.top, base)
        assert log.count(beta_subject) == 1
        assert f"tx ingest: {ALPHA}" not in log
        shas = git(bed.top, "log", "--reverse", "--format=%H", f"{base}..HEAD").stdout.split()
        beta_sha = shas[log.index(beta_subject)]
        (journal,) = journals(bed.paths)
        journal_rel = journal.relative_to(bed.top).as_posix()
        assert journal_rel in changed_files(bed.top, beta_sha)
        assert BACKEND_FAILURE in git(bed.top, "show", f"{beta_sha}:{journal_rel}").stdout
        assert len(citing(bed.paths, BETA)) == 1
        records = load_records(bed.paths)
        assert BETA in records
        assert ALPHA not in records
        assert any("journal disk full" in warning for warning in _not_committed(result))
