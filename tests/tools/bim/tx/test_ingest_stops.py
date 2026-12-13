"""Stops in ``bim tx ingest``: a journal retry that needs recovery ends the run.

The vault and the state home come from ``conftest.py``; every git repository and mirror
root lives under ``tmp_path``, and git never sees the host's config. Faults come from a
wrapper on ``pipeline.apply_and_commit`` that raises for chosen subjects and passes every
other call to the real function. A source that changes during the run comes from a
wrapper on ``pipeline.select_pending`` that writes the file after the real selection; the
bytes a source read returns come from a wrapper on ``pipeline.read_source``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.ingest import CommandTxIngest, IngestLimits
from bim.commands.tx.shared import pipeline
from bim.commands.tx.shared.paths import resolve_tiromex
from bim.commands.tx.shared.sources import MAX_SOURCE_BYTES, SourcePathError, file_for_path, scan_mirrors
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
    from bim.commands.tx.shared.sources import Selection
    from bim.shared.llm.base import LLMRequest
    from buvis.pybase.result import CommandResult

    from tests.tools.bim.tx.conftest import TxVault

NOW = dt.datetime(2027, 5, 1, 10, 0, tzinfo=dt.UTC)
LATER = NOW + dt.timedelta(days=1)
LIMITS = IngestLimits(max_sources=5, timeout_seconds=60, max_body_lines=12, settle_minutes=10)
IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
ALPHA, BETA, GAMMA = "mirror:git/a.md", "mirror:git/b.md", "mirror:git/c.md"
M1, M2 = "mirror:git/m1.md", "mirror:git/m2.md"
JOURNAL = "tx ingest: run journal "
NOT_COMMITTED = "run journal not committed:"
BACKEND_FAILURE = "backend failed (timeout): no answer in 60 s"
DISK_FULL = "journal disk full"
UNREADABLE = "journal index unreadable"
LOCKED = "move index locked"
CHANGED = "changed during the run"
TEXTS = {
    "a.md": "Alpha source: evidence piles up.\n",
    "b.md": "Beta source: doubt stays.\n",
    "c.md": "Gamma source: a third view arrives.\n",
}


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


def _sources(bed: IngestBed, *names: str, now: dt.datetime = NOW) -> None:
    """Write mirror sources an hour older than ``now``, so a run at ``now`` takes them."""
    mtime = (now - dt.timedelta(hours=1)).timestamp()
    for name in names:
        write_source(bed.mirror, name, TEXTS[name], mtime)


def _alpha_fails_backend() -> RecordingBackend:
    """Fail the first request (source ``a.md``, taken first); draft Beta, then Gamma, for the later ones."""
    later = [draft("Beta thesis", "Beta claim."), draft("Gamma thesis", "Gamma claim differs.")]
    calls: list[int] = []

    def reply(request: LLMRequest) -> dict[str, object]:
        calls.append(1)
        if len(calls) == 1:
            raise BackendError("timeout", "no answer in 60 s", backend="recording")
        return {"notes": [later[len(calls) - 2]]}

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


def _assert_stopped_clean(bed: IngestBed, base: str, result: CommandResult) -> None:
    """No commit after ``base``, a clean work tree, a failed result that reports no commit."""
    assert head(bed.top) == base
    assert subjects(bed.top, base) == []
    assert git(bed.top, "status", "--porcelain").stdout == ""
    assert not result.success
    assert result.metadata["commits"] == []
    assert _not_committed(result) == [f"{NOT_COMMITTED} {UNREADABLE}"] * 2


def _ingest_then_rename(bed: IngestBed) -> dict[str, bytes]:
    """Ingest a.md and b.md, rename them to m1.md and m2.md; return Beta's notes as bytes."""
    _sources(bed, "a.md", "b.md")
    backend = RecordingBackend(
        [{"notes": [draft("Alpha thesis", "Alpha claim.")]}, {"notes": [draft("Beta thesis", "Beta claim.")]}]
    )
    assert _ingest(bed, backend, now=NOW).success
    beta_notes = {handle: (bed.paths.folder / f"{handle}.md").read_bytes() for handle in citing(bed.paths, BETA)}
    assert len(beta_notes) == 1
    (bed.mirror / "a.md").rename(bed.mirror / "m1.md")
    (bed.mirror / "b.md").rename(bed.mirror / "m2.md")
    return beta_notes


class TestJournalRetryStops:
    def test_journal_retry_that_needs_recovery_stops_before_the_next_source(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _sources(bed, "a.md", "b.md", "c.md")
        base = head(bed.top)
        seen = _fault(monkeypatch, {JOURNAL: [ApplyError(UNREADABLE), RecoveryRequiredError(UNREADABLE)]})
        backend = _alpha_fails_backend()

        result = _ingest(bed, backend, now=NOW)

        _assert_stopped_clean(bed, base, result)
        assert len(seen) == 2
        assert all(subject.startswith(JOURNAL) for subject in seen)  # no source transaction started
        assert len(backend.requests) == 2  # a and b; the run never reached c
        assert "Alpha source" in backend.prompts[0]
        assert "Beta source" in backend.prompts[1]
        records = load_records(bed.paths)
        for citation in (ALPHA, BETA, GAMMA):
            assert citing(bed.paths, citation) == {}
            assert citation not in records
        assert journals(bed.paths) == []
        assert result.metadata["committed"] == []
        assert any(BACKEND_FAILURE in str(line) for line in result.metadata["failed"])

    def test_journal_retry_that_needs_recovery_stops_before_a_move(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        beta_notes = _ingest_then_rename(bed)
        _sources(bed, "c.md", now=LATER)
        move_1 = f"move {ALPHA} -> mirror:git/m1.md"
        base = head(bed.top)
        seen = _fault(
            monkeypatch,
            {
                f"tx ingest: {move_1}": [ApplyError(LOCKED)],
                JOURNAL: [ApplyError(UNREADABLE), RecoveryRequiredError(UNREADABLE)],
            },
        )
        backend = RecordingBackend([])

        result = _ingest(bed, backend, now=LATER)

        _assert_stopped_clean(bed, base, result)
        assert seen[0] == f"tx ingest: {move_1}"
        assert len(seen) == 3  # move 1, its journal commit, the retry; move 2 never started
        assert all(subject.startswith(JOURNAL) for subject in seen[1:])
        assert backend.requests == []  # the run never reached c
        assert {handle: (bed.paths.folder / f"{handle}.md").read_bytes() for handle in beta_notes} == beta_notes
        assert set(citing(bed.paths, BETA)) == set(beta_notes)
        assert citing(bed.paths, M2) == {}
        assert citing(bed.paths, GAMMA) == {}
        records = load_records(bed.paths)
        assert BETA in records
        assert M2 not in records
        assert GAMMA not in records
        assert not any(M2 in str(entry) for entry in result.metadata["moved"])
        assert any(move_1 in str(line) and LOCKED in str(line) for line in result.metadata["failed"])

    def test_journal_retry_that_fails_again_rides_the_next_commit(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _sources(bed, "a.md", "b.md", "c.md")
        base = head(bed.top)
        seen = _fault(monkeypatch, {JOURNAL: [ApplyError(DISK_FULL), ApplyError(UNREADABLE)]})

        result = _ingest(bed, _alpha_fails_backend(), now=NOW)

        beta_subject = f"tx ingest: {BETA}"
        log = subjects(bed.top, base)
        assert log.count(beta_subject) == 1
        assert log.count(f"tx ingest: {GAMMA}") == 1
        assert f"tx ingest: {ALPHA}" not in log
        before_beta = seen[: seen.index(beta_subject)]
        assert len(before_beta) == 2
        assert all(subject.startswith(JOURNAL) for subject in before_beta)
        shas = git(bed.top, "log", "--reverse", "--format=%H", f"{base}..HEAD").stdout.split()
        beta_sha = shas[log.index(beta_subject)]
        (journal,) = journals(bed.paths)
        journal_rel = journal.relative_to(bed.top).as_posix()
        assert journal_rel in changed_files(bed.top, beta_sha)
        assert BACKEND_FAILURE in git(bed.top, "show", f"{beta_sha}:{journal_rel}").stdout
        records = load_records(bed.paths)
        for citation in (BETA, GAMMA):
            assert len(citing(bed.paths, citation)) == 1
            assert citation in records
        assert ALPHA not in records
        warnings = _not_committed(result)
        assert f"{NOT_COMMITTED} {DISK_FULL}" in warnings
        assert f"{NOT_COMMITTED} {UNREADABLE}" in warnings

    def test_committed_transaction_clears_the_pending_journal(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _sources(bed, "a.md", "b.md", "c.md")
        base = head(bed.top)
        seen = _fault(monkeypatch, {JOURNAL: [ApplyError(DISK_FULL), ApplyError(UNREADABLE)]})

        result = _ingest(bed, _alpha_fails_backend(), now=NOW)

        beta_subject, gamma_subject = f"tx ingest: {BETA}", f"tx ingest: {GAMMA}"
        assert subjects(bed.top, base) == [beta_subject, gamma_subject]
        before_beta = seen[: seen.index(beta_subject)]
        assert len(before_beta) == 2  # the journal commit and its retry, both failed
        assert all(subject.startswith(JOURNAL) for subject in before_beta)
        between = seen[seen.index(beta_subject) + 1 : seen.index(gamma_subject)]
        assert between == []  # the b commit carried the journal; nothing was pending
        assert _not_committed(result) == [f"{NOT_COMMITTED} {DISK_FULL}", f"{NOT_COMMITTED} {UNREADABLE}"]
        assert not any(warning.endswith("git commit failed: ") for warning in result.warnings)
        records = load_records(bed.paths)
        assert BETA in records
        assert GAMMA in records
        assert ALPHA not in records


def _answer_reads(monkeypatch: pytest.MonkeyPatch, answers: dict[Path, bytes | OSError]) -> list[Path]:
    """Wrap ``pipeline.read_source``; return every path it got, resolved, in call order.

    A path named in ``answers`` gets its bytes or raises its error; every other path goes to
    the real function. Before ``read_source`` exists the lookup of the real function fails.
    """
    real = pipeline.read_source
    seen: list[Path] = []

    def wrapper(path: Path) -> bytes:
        seen.append(path.resolve())
        answer = answers.get(path.resolve())
        if isinstance(answer, OSError):
            raise answer
        return real(path) if answer is None else answer

    monkeypatch.setattr(pipeline, "read_source", wrapper)
    return seen


def _guard_read_bytes(monkeypatch: pytest.MonkeyPatch, guarded: Path) -> None:
    """Make ``Path.read_bytes`` raise ``AssertionError`` for ``guarded`` only."""
    real_read = Path.read_bytes

    def guarded_read(self: Path) -> bytes:
        if self.resolve() == guarded:
            raise AssertionError(f"source read whole: {self}")
        return real_read(self)

    monkeypatch.setattr(Path, "read_bytes", guarded_read)


def _after_selection(monkeypatch: pytest.MonkeyPatch, source: Path, data: bytes) -> list[list[str]]:
    """Write ``data`` to ``source`` right after the real selection; return the pending citations of each."""
    real_select = pipeline.select_pending
    selected: list[list[str]] = []

    def select_then_write(*args: object, **kwargs: object) -> Selection:
        selection = real_select(*args, **kwargs)
        selected.append([file.citation for file in selection.pending])
        source.write_bytes(data)
        return selection

    monkeypatch.setattr(pipeline, "select_pending", select_then_write)
    return selected


def _beta_only_backend() -> RecordingBackend:
    def reply(request: LLMRequest) -> dict[str, object]:
        if "Alpha source" in request.as_text():
            raise AssertionError("backend asked for a source that changed")
        return {"notes": [draft("Beta thesis", "Beta claim.")]}

    return RecordingBackend(reply)


def _committed_journals(bed: IngestBed) -> str:
    return "".join(
        git(bed.top, "show", f"HEAD:{path.relative_to(bed.top).as_posix()}").stdout for path in journals(bed.paths)
    )


def _assert_alpha_failed_beta_committed(
    bed: IngestBed, base: str, result: CommandResult, backend: RecordingBackend, line: str
) -> None:
    """``a.md`` failed with ``line`` (result and committed journal) and left nothing; ``b.md`` committed."""
    assert not result.success
    assert result.error == "1 source(s) failed"
    assert line in [str(entry) for entry in result.metadata["failed"]]
    assert line in _committed_journals(bed)
    log = subjects(bed.top, base)
    assert log.count(f"tx ingest: {BETA}") == 1
    assert f"tx ingest: {ALPHA}" not in log
    assert len(backend.requests) == 1
    assert "Beta source" in backend.prompts[0]
    records = load_records(bed.paths)
    assert citing(bed.paths, ALPHA) == {}
    assert ALPHA not in records
    assert len(citing(bed.paths, BETA)) == 1
    assert BETA in records


ALPHA_RAW = TEXTS["a.md"].encode()
LOCKED_SOURCE = PermissionError("source locked by the mirror")
JUDGED = [
    pytest.param(ALPHA_RAW[:-2] + b"?" + ALPHA_RAW[-1:], f"{ALPHA}: {CHANGED}", "unreadable", id="same-size-edit"),
    pytest.param(b"\xff\xfe" + ALPHA_RAW, f"{ALPHA}: {CHANGED}", "unreadable", id="changed-and-not-utf8"),
    pytest.param(LOCKED_SOURCE, f"{ALPHA}: unreadable: {LOCKED_SOURCE}", CHANGED, id="read-error"),
]
MOVE_CHECKS = [
    pytest.param({"m1.md": b"Other bytes.\n"}, False, id="bytes-differ"),
    pytest.param({"m1.md": LOCKED_SOURCE}, False, id="read-error"),
    pytest.param({}, True, id="unchanged"),
]


class TestSourceReads:
    def test_source_that_grows_after_the_scan_is_not_read_whole(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _sources(bed, "a.md", "b.md")
        source = (bed.mirror / "a.md").resolve()
        grown = ALPHA_RAW + b"x" * MAX_SOURCE_BYTES
        reads = _answer_reads(monkeypatch, {})
        selected = _after_selection(monkeypatch, source, grown)
        _guard_read_bytes(monkeypatch, source)
        backend = _beta_only_backend()
        base = head(bed.top)

        result = _ingest(bed, backend, now=NOW)

        assert selected == [[ALPHA, BETA]]
        assert reads == [source, (bed.mirror / "b.md").resolve()]
        _assert_alpha_failed_beta_committed(bed, base, result, backend, f"{ALPHA}: {CHANGED}")
        assert source.stat().st_size == len(grown)

    @pytest.mark.parametrize(("answer", "line", "not_said"), JUDGED)
    def test_source_is_judged_by_the_bytes_of_its_one_read(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch, answer: bytes | OSError, line: str, not_said: str
    ) -> None:
        _sources(bed, "a.md", "b.md")
        source = (bed.mirror / "a.md").resolve()
        _answer_reads(monkeypatch, {source: answer})
        backend = _beta_only_backend()
        base = head(bed.top)

        result = _ingest(bed, backend, now=NOW)

        _assert_alpha_failed_beta_committed(bed, base, result, backend, line)
        assert not any(ALPHA in str(entry) and not_said in str(entry) for entry in result.metadata["failed"])
        assert source.read_bytes() == ALPHA_RAW

    def test_source_text_and_hash_come_from_the_one_read(self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch) -> None:
        _sources(bed, "a.md", "b.md")
        source = (bed.mirror / "a.md").resolve()
        _answer_reads(monkeypatch, {source: ALPHA_RAW})
        _after_selection(monkeypatch, source, ALPHA_RAW.replace(b"Alpha", b"Omega"))
        backend = RecordingBackend(
            [{"notes": [draft("Alpha thesis", "Alpha claim.")]}, {"notes": [draft("Beta thesis", "Beta claim.")]}]
        )
        base = head(bed.top)

        result = _ingest(bed, backend, now=NOW)

        assert result.success, result.error
        assert TEXTS["a.md"] in backend.prompts[0]
        assert "Omega" not in backend.prompts[0]
        assert subjects(bed.top, base).count(f"tx ingest: {ALPHA}") == 1
        assert len(citing(bed.paths, ALPHA)) == 1
        assert ALPHA in load_records(bed.paths)

    @pytest.mark.parametrize(("answers", "moves"), MOVE_CHECKS)
    def test_move_check_judges_the_new_file_by_one_bounded_read(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch, answers: dict[str, bytes | OSError], moves: bool
    ) -> None:
        _ingest_then_rename(bed)
        new = (bed.mirror / "m1.md").resolve()
        reads = _answer_reads(monkeypatch, {(bed.mirror / name).resolve(): answer for name, answer in answers.items()})
        _guard_read_bytes(monkeypatch, new)
        base = head(bed.top)

        _ingest(bed, RecordingBackend([]), now=LATER)

        assert new in reads
        assert subjects(bed.top, base).count(f"tx ingest: move {ALPHA} -> {M1}") == int(moves)
        assert (f"skipped move: {ALPHA} (changed)" in _committed_journals(bed)) is not moves
        holder, other = (M1, ALPHA) if moves else (ALPHA, M1)
        assert len(citing(bed.paths, holder)) == 1
        assert citing(bed.paths, other) == {}
        records = load_records(bed.paths)
        assert holder in records
        assert other not in records


class _SmallStat:
    """A real ``stat`` result that reports ``st_size`` 10: the size the check saw before the file grew."""

    st_size = 10

    def __init__(self, real: os.stat_result) -> None:
        self._real = real

    def __getattr__(self, name: str) -> object:
        return getattr(self._real, name)


def _grown_source(bed: IngestBed, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Write ``big.md`` of ``MAX_SOURCE_BYTES + 1`` bytes whose ``Path.stat`` reports 10 bytes; return it."""
    big = write_source(bed.mirror, "big.md", "x" * (MAX_SOURCE_BYTES + 1), (NOW - dt.timedelta(hours=1)).timestamp())
    real_stat = Path.stat

    def stat(self: Path, *args: object, **kwargs: object) -> object:
        result = real_stat(self, *args, **kwargs)
        return _SmallStat(result) if os.path.realpath(self) == str(big.resolve()) else result

    monkeypatch.setattr(Path, "stat", stat)
    return big


class TestBoundedSourceHash:
    def test_source_that_grows_past_the_cap_during_the_scan_is_skipped(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _sources(bed, "a.md", "b.md")
        big = _grown_source(bed, monkeypatch)
        assert big.stat().st_size == 10

        scan = scan_mirrors(bed.mirrors)

        assert [file.citation for file in scan.files] == [ALPHA, BETA]
        assert scan.files[0].sha256 == hashlib.sha256(TEXTS["a.md"].encode()).hexdigest()
        assert scan.files[1].sha256 == hashlib.sha256(TEXTS["b.md"].encode()).hexdigest()
        assert scan.warnings == [f"skipped {bed.mirror / 'big.md'}: larger than 1048576 bytes"]

    def test_explicit_path_that_grows_past_the_cap_is_too_large(
        self, bed: IngestBed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _sources(bed, "a.md")
        big = _grown_source(bed, monkeypatch)

        with pytest.raises(SourcePathError) as raised:
            file_for_path(bed.mirrors, big)

        assert str(raised.value).startswith("source too large:")
        assert str(big) in str(raised.value)
        alpha = file_for_path(bed.mirrors, bed.mirror / "a.md")
        assert alpha.citation == ALPHA
        assert alpha.sha256 == hashlib.sha256(TEXTS["a.md"].encode()).hexdigest()
