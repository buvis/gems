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
from bim.commands.tx.shared.staging import (
    RecordPendingError,
    RecordUpdate,
    WriteSet,
    apply_and_commit,
    manifest_dir,
)
from bim.commands.tx.shared.state import load_records, state_file
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import (
    ACCEPTED_ID,
    IngestBed,
    RecordingBackend,
    changed_files,
    citing,
    commit_file,
    draft,
    git,
    git_env,
    head,
    journals,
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
ZETA_ID = "20260303090000"
ZETA = "mirror:git/zeta.md"
ZETA_SHA = hashlib.sha256(b"zeta source\n").hexdigest()
LEFTOVER_SUBJECT = f"tx ingest: {ZETA}"
LEFTOVER_TX_ID = "20270501090000a1b2c3d4-1"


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


def _leave_manifest(bed: IngestBed, *, landed: bool) -> tuple[bytes, bytes]:
    """Leave an interrupted apply (new zeta note + accepted-note edit) whose manifest a run must recover.

    The record store fails after the commit, so the manifest stays; ``landed=False`` then
    resets the commit away (our blobs stay staged), as if the process died before it.
    Return the accepted note's (original, edited) bytes.
    """
    accepted = bed.paths.folder / f"{ACCEPTED_ID}.md"
    original = accepted.read_bytes()
    edited = original.replace(b"as an earlier source argued.", b"as the interrupted apply restated.")
    zeta = tiromex_concept(ZETA_ID, "Zeta thesis", assent="accepted", claims=[("c1", "Zeta claim.")], citation=ZETA)
    write_set = WriteSet(top=bed.top, paths=bed.paths, writes={}, originals={})
    write_set.add(accepted, edited, original)
    write_set.add(bed.paths.folder / f"{ZETA_ID}.md", zeta.encode(), None)
    manifest = manifest_dir(bed.paths) / f"{LEFTOVER_TX_ID}.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    state = state_file(bed.paths)
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_bytes(b"{broken state")
    before = head(bed.top)
    with pytest.raises(RecordPendingError):
        apply_and_commit(
            write_set,
            subject=LEFTOVER_SUBJECT,
            tx_id=LEFTOVER_TX_ID,
            identity=IDENTITY,
            manifest=manifest,
            paths=bed.paths,
            record=RecordUpdate(ZETA, ZETA_SHA),
        )
    state.unlink()
    if not landed:
        git(bed.top, "reset", "-q", "--soft", before)
        git(bed.top, "reflog", "expire", "--expire=now", "--all")  # no ref or reflog holds the lost commit
    assert manifest.is_file()
    return original, edited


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


class TestInterruptedApplyRecovery:
    @pytest.mark.parametrize("landed", [True, False], ids=["commit-landed", "commit-lost"])
    def test_next_run_recovers_a_leftover_manifest_before_any_source(self, bed: IngestBed, landed: bool) -> None:
        original, edited = _leave_manifest(bed, landed=landed)
        tip = head(bed.top)
        manifests = manifest_dir(bed.paths)
        accepted = bed.paths.folder / f"{ACCEPTED_ID}.md"
        zeta = bed.paths.folder / f"{ZETA_ID}.md"
        alpha = "mirror:git/a.md"
        write_source(bed.mirror, "a.md", ALPHA_TEXT, (NOW - dt.timedelta(hours=1)).timestamp())
        seen: list[tuple[list[Path], bytes, bool, bool]] = []

        def reply(request: object) -> dict[str, object]:
            state = (sorted(manifests.glob("*")), accepted.read_bytes(), zeta.exists(), ZETA in load_records(bed.paths))
            seen.append(state)
            return {"notes": [draft("Alpha thesis", "Alpha claim.")]}

        result = _ingest(bed, RecordingBackend(reply), now=NOW)

        assert result.success, result.error
        assert seen == [([], edited if landed else original, landed, landed)]
        assert list(manifests.glob("*")) == []
        assert accepted.read_bytes() == (edited if landed else original)
        records = load_records(bed.paths)
        assert set(records) == ({ZETA, alpha} if landed else {alpha})
        history = git(bed.top, "log", "--format=%s", "HEAD").stdout.splitlines()
        assert history.count(LEFTOVER_SUBJECT) == (1 if landed else 0)
        assert LEFTOVER_SUBJECT not in subjects(bed.top, tip)  # recovery never commits it again
        if landed:
            assert records[ZETA].sha256 == ZETA_SHA
        else:
            assert git(bed.top, "ls-files", "--", f"{FOLDER_REL}/{ZETA_ID}.md").stdout == ""
        (journal,) = journals(bed.paths)
        assert f"recovered interrupted apply: {LEFTOVER_SUBJECT}" in journal.read_text(encoding="utf-8")
        assert git(bed.top, "status", "--porcelain", "--", FOLDER_REL).stdout == ""
