"""``CommandTxMaintain``: the lock, recovery, error mapping and report around ``run_maintain``.

Every vault is a real git work tree under ``tmp_path`` (one test uses a vault with no
git at all). Git never sees the host's config or a repository above ``tmp_path``. Only
the error-mapping test replaces ``run_maintain``, to raise each expected failure type.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

import bim.commands.tx.maintain as maintain_module
import bim.commands.tx.shared.sweep as sweep_module
import pytest
from bim.commands.tx.maintain import CommandTxMaintain
from bim.commands.tx.shared.git import GIT_REFUSAL
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.lock import lock_path, tx_lock
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex, tx_state_dir
from bim.commands.tx.shared.prune import find_candidates
from bim.commands.tx.shared.staging import (
    ApplyError,
    RecordPendingError,
    RecordUpdate,
    WriteSet,
    apply_and_commit,
    manifest_dir,
)
from bim.commands.tx.shared.state import StateError, state_file
from bim.commands.tx.shared.validator import validate_tiromex
from bim.shared.git_commit import GitCommitError, GitIdentity

from tests.tools.bim.tx.fixtures.ingest import git, git_env, head, init_git_vault
from tests.tools.bim.tx.test_sweep import (
    ALPHA_STEPS,
    IDENTITY,
    IDENTITY_VARS,
    NOW,
    commit_all,
    concept_text,
    index_text,
    last_maintain,
    log_since,
    meta,
    rel,
    write_converging,
    write_prunable,
    write_uneditable,
)

if TYPE_CHECKING:
    from pathlib import Path

    from buvis.pybase.result import CommandResult

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

METADATA_KEYS = {"dry_run", "lint", "transitions", "moc_reconciled", "prune_candidates", "pruned", "commits", "journal"}
STEP_LINES = [
    f"transition: {rel('alpha')} lifecycle fleeting -> literature",
    f"transition: {rel('alpha')} lifecycle literature -> evergreen",
]
SUBJECT = "tx ingest: mirror:books/r.md"
TX_ID = "20261210120000c0ffee00-1"
RECORD = RecordUpdate(citation="mirror:books/r.md", sha256=hashlib.sha256(b"source r\n").hexdigest())
PENDING = "interrupted apply(ies) pending"


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


def run_command(
    paths: TiromexPaths,
    *,
    identity: GitIdentity = IDENTITY,
    max_body_lines: int = 60,
    prune_window_days: int = 30,
    pruning_enabled: bool = False,
    dry_run: bool = False,
) -> CommandResult:
    command = CommandTxMaintain(
        paths,
        identity=identity,
        max_body_lines=max_body_lines,
        prune_window_days=prune_window_days,
        pruning_enabled=pruning_enabled,
        dry_run=dry_run,
        now=NOW,
    )
    return command.execute()


def lines(result: CommandResult) -> list[str]:
    return (result.output or "").splitlines()


def warnings(result: CommandResult) -> list[str]:
    return list(result.warnings or [])


def starting(result: CommandResult, prefix: str) -> list[str]:
    return [line for line in lines(result) if line.startswith(prefix)]


def attr(item: object, name: str) -> object:
    """A field of a metadata item, whether it is the sweep's record or a plain dict."""
    return item[name] if isinstance(item, dict) else getattr(item, name)


@pytest.fixture
def converging(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    write_converging(tx_notes)
    return init_git_vault(tx_vault.root)


@pytest.fixture
def prune_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    write_prunable(tx_vault, tx_notes)
    top = init_git_vault(tx_vault.root)
    commit_all(top, "add daily note")
    return top


@pytest.fixture
def full_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    """``alpha`` converges, ``epistemology`` misses ``beta`` and ``old-a``, ``old-a`` is an idle fleeting note."""
    write_converging(tx_notes)
    tx_notes.write(concept_text("20260411145311"), "old-a")
    tx_notes.write(index_text("20260411140000", "epistemology", ["alpha"]), "epistemology")
    return init_git_vault(tx_vault.root)


class TestMaintainCommandReport:
    def test_maintain_command_reports_every_step_in_its_line_format(
        self, paths: TiromexPaths, full_vault: Path
    ) -> None:
        diagnostics = validate_tiromex(paths, max_body_lines=60)
        reasons = {c.path: c.reason for c in find_candidates(TxGraph.build(paths), window_days=5, now=NOW)}
        assert sorted(reasons) == [rel("old-a")]
        base = head(full_vault)

        result = run_command(paths, prune_window_days=5, pruning_enabled=True)

        assert result.success is True
        assert f"lint: {len(diagnostics)}" in lines(result)
        assert starting(result, "transition: ") == STEP_LINES
        assert f"moc: {rel('epistemology')}" in lines(result)
        assert starting(result, "candidate: ") == [f"candidate: {rel('old-a')}: {reasons[rel('old-a')]}"]
        assert starting(result, "pruned: ") == [f"pruned: {rel('old-a')}"]
        assert set(result.metadata) == METADATA_KEYS
        assert result.metadata["dry_run"] is False
        assert result.metadata["journal"] is not None
        assert {sha for sha, _ in log_since(full_vault, base)[:-1]} <= set(result.metadata["commits"])

    def test_maintain_command_metadata_carries_the_sweep_values(self, paths: TiromexPaths, full_vault: Path) -> None:
        diagnostics = validate_tiromex(paths, max_body_lines=60)

        metadata = run_command(paths, prune_window_days=5, pruning_enabled=True).metadata

        steps = [tuple(attr(t, name) for name in ("path", "field", "old", "new")) for t in metadata["transitions"]]
        assert steps == ALPHA_STEPS
        assert metadata["moc_reconciled"] == [rel("epistemology")]
        assert [attr(c, "path") for c in metadata["prune_candidates"]] == [rel("old-a")]
        assert metadata["pruned"] == [rel("old-a")]
        assert [attr(d, "path") for d in metadata["lint"]] == [d.path for d in diagnostics]

    def test_maintain_command_passes_sweep_warnings_through(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes)
        write_uneditable(tx_notes)
        init_git_vault(tx_vault.root)
        findings = [d.message for d in validate_tiromex(paths, max_body_lines=60) if d.path == rel("kilo")]

        result = run_command(paths)

        assert result.success is True
        named = [w for w in warnings(result) if rel("kilo") in w and not any(m in w for m in findings)]
        assert len(named) == 1  # the skip warning, once; lint lines for kilo, if listed, do not count
        assert starting(result, "transition: ") == STEP_LINES

    def test_maintain_command_that_fails_after_committing_does_not_stamp_last_maintain(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes)
        (tx_vault.folder / "runs").write_text("a file where the runs folder belongs\n", encoding="utf-8")
        top = init_git_vault(tx_vault.root)
        base = head(top)

        result = run_command(paths)

        assert result.success is False
        assert result.error
        assert len(log_since(top, base)) == 2  # both transitions landed before the journal failed
        assert last_maintain() is None

    def test_maintain_command_reports_a_skipped_prune_as_a_skipped_line(
        self, paths: TiromexPaths, prune_vault: Path, tx_vault: TxVault
    ) -> None:
        old = tx_vault.folder / "old-a.md"
        old.write_text(old.read_text(encoding="utf-8").replace("A claim.", "A claim, edited."), encoding="utf-8")

        result = run_command(paths, prune_window_days=5, pruning_enabled=True)

        skipped = starting(result, "skipped: ")
        assert len(skipped) == 1
        assert "uncommitted changes" in skipped[0]
        assert rel("old-a") in skipped[0]
        assert starting(result, "pruned: ") == [f"pruned: {rel('old-b')}"]
        assert result.success is True

    def test_maintain_command_succeeds_with_lint_findings_and_transitions(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes, extra_lines=5)
        init_git_vault(tx_vault.root)
        lint = len(validate_tiromex(paths, max_body_lines=2))
        assert lint > 0

        result = run_command(paths, max_body_lines=2)

        assert result.success is True
        assert result.error is None
        assert f"lint: {lint}" in lines(result)
        assert starting(result, "transition: ") == STEP_LINES
        assert meta(paths, "alpha")["lifecycle"] == "evergreen"

    def test_maintain_command_no_op_writes_last_maintain_only(self, paths: TiromexPaths, tx_vault: TxVault) -> None:
        top = init_git_vault(tx_vault.root)
        base = head(top)

        result = run_command(paths)

        assert result.success is True
        assert result.metadata["commits"] == []
        assert result.metadata["journal"] is None
        assert head(top) == base
        assert last_maintain() == NOW.isoformat()
        assert not (tx_vault.folder / "runs").exists()


class TestMaintainCommandPassThrough:
    @pytest.mark.parametrize(
        "identity",
        [GitIdentity(name="Tess One", email="one@example.org"), GitIdentity(name="Tess Two", email="two@example.net")],
        ids=["one", "two"],
    )
    def test_maintain_command_commits_every_step_under_the_given_identity(
        self, paths: TiromexPaths, full_vault: Path, identity: GitIdentity
    ) -> None:
        base = head(full_vault)

        result = run_command(paths, identity=identity, prune_window_days=5, pruning_enabled=True)

        assert result.success is True
        log = git(full_vault, "log", "--reverse", "--format=%an <%ae>|%s", f"{base}..HEAD").stdout.splitlines()
        subjects = [line.split("|", 1)[1] for line in log]
        assert subjects[:4] == [
            f"tx maintain: {rel('alpha')} lifecycle fleeting to literature",
            f"tx maintain: {rel('alpha')} lifecycle literature to evergreen",
            "tx maintain: reconcile index epistemology",
            f"tx: prune {rel('old-a')}",
        ]
        assert subjects[4].startswith("tx maintain: run journal ")
        assert len(log) == 5
        assert {line.split("|", 1)[0] for line in log} == {f"{identity.name} <{identity.email}>"}

    def test_maintain_command_lint_follows_max_body_lines(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes, extra_lines=5)
        init_git_vault(tx_vault.root)
        tight, loose = len(validate_tiromex(paths, max_body_lines=2)), len(validate_tiromex(paths, max_body_lines=60))
        assert tight != loose

        assert f"lint: {tight}" in lines(run_command(paths, max_body_lines=2, dry_run=True))
        assert f"lint: {loose}" in lines(run_command(paths, max_body_lines=60, dry_run=True))

    @pytest.mark.parametrize(("window", "count"), [(5, 2), (30, 0)])
    def test_maintain_command_candidates_follow_the_prune_window(
        self, paths: TiromexPaths, prune_vault: Path, window: int, count: int
    ) -> None:
        result = run_command(paths, prune_window_days=window, dry_run=True)

        candidates = starting(result, "candidate: ")
        assert len(candidates) == count
        assert not any(rel("kept") in line for line in candidates)

    @pytest.mark.parametrize("enabled", [True, False])
    def test_maintain_command_deletes_only_when_pruning_is_enabled(
        self, paths: TiromexPaths, prune_vault: Path, tx_vault: TxVault, enabled: bool
    ) -> None:
        result = run_command(paths, prune_window_days=5, pruning_enabled=enabled)

        assert result.success is True
        assert (tx_vault.folder / "old-a.md").exists() is not enabled
        assert (f"pruned: {rel('old-a')}" in lines(result)) is enabled
        assert (tx_vault.folder / "kept.md").exists()


def land_without_record(top: Path, paths: TiromexPaths) -> str:
    """Land a transaction commit whose record store fails, leaving its manifest; repair the state file."""
    write_set = WriteSet(top=top, paths=paths, writes={}, originals={})
    write_set.add(paths.folder / "recovered.md", b"recovered\n", None)
    manifest = manifest_dir(paths) / f"{TX_ID}.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    state_file(paths).parent.mkdir(parents=True, exist_ok=True)
    state_file(paths).write_bytes(b"{broken state")
    with pytest.raises(RecordPendingError) as raised:
        apply_and_commit(
            write_set, subject=SUBJECT, tx_id=TX_ID, identity=IDENTITY, manifest=manifest, paths=paths, record=RECORD
        )
    state_file(paths).unlink()
    return raised.value.sha


class TestMaintainCommandRecovery:
    def test_maintain_command_recovers_interrupted_applies_into_warnings(
        self, paths: TiromexPaths, converging: Path
    ) -> None:
        sha = land_without_record(converging, paths)
        manifest = manifest_dir(paths) / f"{TX_ID}.json"
        assert manifest.exists()

        result = run_command(paths)

        assert result.success is True
        assert f"recovered interrupted apply: {SUBJECT}" in warnings(result)
        assert f"kept landed commit {sha}" in warnings(result)
        assert not manifest.exists()
        assert meta(paths, "alpha")["lifecycle"] == "evergreen"

    def test_maintain_command_dry_run_leaves_a_landed_manifest_alone(
        self, paths: TiromexPaths, converging: Path, tx_vault: TxVault
    ) -> None:
        land_without_record(converging, paths)
        manifest = manifest_dir(paths) / f"{TX_ID}.json"
        base = head(converging)

        result = run_command(paths, dry_run=True)

        assert result.success is True
        assert f"1 {PENDING}" in warnings(result)
        assert not any(line.startswith("recovered interrupted apply") for line in warnings(result))
        assert manifest.exists()
        assert head(converging) == base
        assert last_maintain() is None
        assert result.metadata["dry_run"] is True
        assert result.metadata["commits"] == []
        assert not (tx_vault.folder / "runs").exists()

    @pytest.mark.parametrize("count", [0, 1, 2])
    def test_maintain_command_dry_run_counts_pending_manifests(
        self, paths: TiromexPaths, converging: Path, count: int
    ) -> None:
        folder = manifest_dir(paths)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "notes.txt").write_text("not a manifest\n", encoding="utf-8")
        for n in range(count):
            (folder / f"garbage-{n}.json").write_text("{not json", encoding="utf-8")

        result = run_command(paths, dry_run=True)

        assert result.success is True
        pending = [line for line in warnings(result) if PENDING in line]
        assert pending == ([f"{count} {PENDING}"] if count else [])
        assert len(list(folder.glob("*.json"))) == count


class TestMaintainCommandGates:
    def test_maintain_command_reports_a_busy_lock_as_nothing_done(self, paths: TiromexPaths, converging: Path) -> None:
        land_without_record(converging, paths)
        manifest = manifest_dir(paths) / f"{TX_ID}.json"
        base = head(converging)

        with tx_lock(paths):
            result = run_command(paths)

        assert result.success is True
        assert result.output == "nothing done"
        assert warnings(result) == [f"another bim tx run holds the lock: {lock_path(paths)}"]
        assert manifest.exists()  # recovery waits for the lock
        assert head(converging) == base
        assert last_maintain() is None
        assert meta(paths, "alpha")["lifecycle"] == "fleeting"

    def test_maintain_command_refuses_a_vault_outside_git(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes)
        original = (tx_vault.folder / "alpha.md").read_bytes()

        result = run_command(paths)

        assert result.success is False
        assert result.error == GIT_REFUSAL
        assert (tx_vault.folder / "alpha.md").read_bytes() == original
        assert last_maintain() is None


class TestMaintainCommandErrors:
    def test_maintain_command_fails_on_an_unreadable_state_file_but_dry_run_passes(
        self, paths: TiromexPaths, tx_vault: TxVault
    ) -> None:
        init_git_vault(tx_vault.root)
        target = tx_state_dir() / "state.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("{broken", encoding="utf-8")

        assert run_command(paths, dry_run=True).success is True
        result = run_command(paths)

        assert result.success is False
        assert "state.json" in (result.error or "")
        assert target.read_text(encoding="utf-8") == "{broken"

    def test_maintain_command_fails_on_an_unreadable_manifest(self, paths: TiromexPaths, converging: Path) -> None:
        folder = manifest_dir(paths)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "garbage.json").write_text("{not json", encoding="utf-8")
        base = head(converging)

        result = run_command(paths)

        assert result.success is False
        assert result.error
        assert head(converging) == base
        assert meta(paths, "alpha")["lifecycle"] == "fleeting"
        assert last_maintain() is None

    def test_maintain_command_maps_a_filesystem_failure(self, paths: TiromexPaths, converging: Path) -> None:
        blocker = tx_state_dir()
        blocker.parent.mkdir(parents=True, exist_ok=True)
        blocker.write_text("a file where the state dir belongs\n", encoding="utf-8")

        result = run_command(paths)

        assert result.success is False
        assert (result.error or "").startswith("filesystem error: ")

    @pytest.mark.parametrize(
        ("exc", "error"),
        [
            (GitCommitError("index locked"), "git failed: index locked"),
            (ApplyError("apply broke"), "apply broke"),
            (StateError("state broke"), "state broke"),
            (OSError("disk full"), "filesystem error: disk full"),
        ],
        ids=["git", "apply", "state", "os"],
    )
    def test_maintain_command_maps_each_expected_failure_and_releases_the_lock(
        self, paths: TiromexPaths, converging: Path, monkeypatch: pytest.MonkeyPatch, exc: Exception, error: str
    ) -> None:
        def fail(*_args: object, **_kwargs: object) -> None:
            raise exc

        monkeypatch.setattr(sweep_module, "run_maintain", fail)
        monkeypatch.setattr(maintain_module, "run_maintain", fail, raising=False)

        result = run_command(paths)

        assert result.success is False
        assert result.error == error
        with tx_lock(paths):
            pass
