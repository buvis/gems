"""``bim tx ingest`` turns a git failure into a journal line or a failed result, never a traceback.

The vault and the state home come from ``conftest.py``; every git repository and mirror root
lives under ``tmp_path``, and git never sees the host's config.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.ingest import CommandTxIngest, IngestLimits
from bim.commands.tx.shared.paths import resolve_tiromex
from bim.shared import git_commit
from bim.shared.git_commit import GitCommitError, GitIdentity

from tests.tools.bim.tx.fixtures.ingest import (
    IngestBed,
    RecordingBackend,
    draft,
    git_env,
    make_ingest_bed,
    write_source,
)

if TYPE_CHECKING:
    from pathlib import Path

    from buvis.pybase.result import CommandResult

    from tests.tools.bim.tx.conftest import TxVault

NOW = dt.datetime(2027, 5, 1, 10, 0, tzinfo=dt.UTC)
LATER = NOW + dt.timedelta(days=1)
LIMITS = IngestLimits(max_sources=5, timeout_seconds=60, max_body_lines=12, settle_minutes=10)
IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
ALPHA_TEXT = "Alpha source: evidence piles up.\n"
BETA_TEXT = "Beta source: more evidence.\n"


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


class TestGitFailureInAMove:
    def test_git_failure_in_a_move_skips_only_that_move(self, bed: IngestBed, mocker: Any) -> None:
        alpha, beta = "mirror:git/a.md", "mirror:git/b.md"
        write_source(bed.mirror, "a.md", ALPHA_TEXT, (NOW - dt.timedelta(hours=1)).timestamp())
        assert _ingest(bed, RecordingBackend([{"notes": [draft("Alpha thesis", "Alpha claim.")]}]), now=NOW).success
        (bed.mirror / "a.md").rename(bed.mirror / "renamed.md")
        write_source(bed.mirror, "b.md", BETA_TEXT, (NOW - dt.timedelta(hours=1)).timestamp())
        real = git_commit.dirty_paths
        calls: list[int] = []

        def fail_once(*args: Any, **kwargs: Any) -> Any:
            calls.append(1)
            if len(calls) == 1:
                raise GitCommitError("boom")
            return real(*args, **kwargs)

        mocker.patch("bim.commands.tx.shared.ingest_steps.dirty_paths", side_effect=fail_once)

        result = _ingest(bed, RecordingBackend([{"notes": [draft("Beta thesis", "Beta claim.")]}]), now=LATER)

        assert result.success, result.error
        assert result.metadata["committed"] == [beta]
        assert result.metadata["moved"] == []
        assert result.metadata["failed"] == []
        journal = (bed.paths.vault_root / str(result.metadata["journal"])).read_text(encoding="utf-8")
        assert f"skipped move: {alpha} (git failed: boom)" in journal


class TestRunLevelErrors:
    def test_git_failure_outside_a_source_returns_a_failed_result(self, bed: IngestBed, mocker: Any) -> None:
        mocker.patch("bim.commands.tx.shared.pipeline.recover_interrupted", side_effect=GitCommitError("boom"))

        result = _ingest(bed, RecordingBackend([]), now=NOW)

        assert not result.success
        assert result.error == "git failed: boom"

    def test_run_level_os_error_reports_a_filesystem_error(self, bed: IngestBed, mocker: Any) -> None:
        mocker.patch("bim.commands.tx.shared.pipeline.recover_interrupted", side_effect=PermissionError("denied"))

        result = _ingest(bed, RecordingBackend([]), now=NOW)

        assert not result.success
        assert result.error == "filesystem error: denied"
