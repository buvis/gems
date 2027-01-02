"""Two-host real-git tests for pull rescue.

These tests create a realistic two-host scenario:
- A bare origin repo
- Host A and B as clones with work-trees
- Host A localizes a tracked file and pushes
- Host B pulls and should see rescue behavior
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from buvis.pybase.adapters.shell.shell import ShellAdapter
from buvis.pybase.result import CommandResult
from dot.cli import cli
from dot.commands.pull.pull import CommandPull
from dot.hostlinks.manifest import HostLink
from dot.hostlinks.rescue import RescuePlan, Resolution

from tests.tools.dot.conftest import _disable_git_secret, _git, _run


class TestTwoHostLocalizeAndPull:
    def test_pull_updates_mise_from_new_config_and_retries_after_failure(self, two_host_setup, monkeypatch, runner):
        _origin, host_a, host_b = two_host_setup
        path = ".config/mise/config.toml"
        config = host_a / path
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text('[tools]\nnode = "26.15.0"\n')
        git_a = _git(host_a / ".buvis", host_a)
        _run([*git_a, "add", path])
        _run([*git_a, "commit", "-m", "chore(mise): change tool pin"])
        _run([*git_a, "push"])

        calls = []

        def upgrade(shell, command, cwd):
            if command != "mise up --global --no-prune":
                return shell_exe(shell, command, cwd)
            assert cwd == host_b
            assert (host_b / path).read_text() == config.read_text()
            calls.append(command)
            return ("download failed" if len(calls) == 1 else ""), ""

        shell_exe = ShellAdapter.exe
        monkeypatch.setattr(ShellAdapter, "exe", upgrade)
        monkeypatch.setattr(ShellAdapter, "is_command_available", lambda _shell, name: name == "mise")
        monkeypatch.setenv("DOTFILES_ROOT", str(host_b))
        failed = runner.invoke(cli, ["pull"])
        assert failed.exit_code == 1
        assert "Dotfiles pulled, but mise up failed: download failed" in failed.output
        assert runner.invoke(cli, ["pull"]).exit_code == 0
        assert len(calls) == 2

    def test_failed_pull_restores_existing_relative_link(self, tmp_path: Path) -> None:
        target = tmp_path / "settings"
        target.symlink_to("local-settings")
        git_service = MagicMock()
        git_service.pull.return_value = CommandResult(success=False, error="pull failed")
        plan = RescuePlan(links=[HostLink("settings", "local-settings")])

        result = CommandPull(ShellAdapter(suppress_logging=True), str(tmp_path), git_service=git_service).execute(plan)

        assert not result.success
        assert result.error == "pull failed"
        assert target.is_symlink()
        assert target.readlink() == Path("local-settings")

    def test_pull_does_not_replace_link_that_appears_during_pull(self, tmp_path: Path) -> None:
        target = tmp_path / "settings"
        target.symlink_to("original")
        git_service = MagicMock()

        def pull(**_kwargs: object) -> CommandResult:
            target.symlink_to("other")
            return CommandResult(success=True)

        git_service.pull.side_effect = pull
        plan = RescuePlan(links=[HostLink("settings", "original")])
        result = CommandPull(ShellAdapter(suppress_logging=True), str(tmp_path), git_service=git_service).execute(plan)

        assert not result.success
        assert "could not restore link" in result.error
        assert target.readlink() == Path("other")
        # Python 3.11 glob skips a dangling symlink as its last component, so list the directories.
        backups = [directory / "link" for directory in tmp_path.glob(".dot-link-*")]
        assert len(backups) == 1
        assert backups[0].is_symlink()
        assert backups[0].readlink() == Path("original")

    def test_pull_preserves_existing_host_link_and_its_contents(self, two_host_setup: tuple[Path, Path, Path]) -> None:
        _origin, host_a, host_b = two_host_setup
        from dot.commands.localize.localize import CommandLocalize

        source = host_b / ".local/.zshrc"
        source.parent.mkdir()
        source.write_text("machine-specific settings")
        target = host_b / ".zshrc"
        target.unlink()
        target.symlink_to(source)

        assert CommandLocalize(ShellAdapter(suppress_logging=True), str(host_a), ".zshrc").execute().success
        git_a = _git(host_a / ".buvis", host_a)
        _run([*git_a, "commit", "-m", "Localize .zshrc"])
        _run([*git_a, "push"])

        shell_b = ShellAdapter(suppress_logging=True)
        _disable_git_secret(shell_b)
        result = CommandPull(shell_b, str(host_b)).execute()

        assert result.success, result.error
        assert target.is_symlink()
        assert target.readlink() == source
        assert source.read_text() == "machine-specific settings"
        assert not any("reset to HEAD" in warning for warning in result.warnings)

    def test_two_host_localize_then_pull_rescues(self, two_host_setup: tuple[Path, Path, Path]) -> None:
        """A localizes tracked file, pushes; B has tracked copy, pulls -> B's bytes rescued.

        This tests the primary PRD scenario: B has the original tracked file content.
        When A localizes and pushes, the deletion would remove B's copy. The rescue
        preserves B's bytes at the source location.
        """
        _origin, host_a, host_b = two_host_setup

        # Host B has the original tracked .zshrc (same as what was committed)
        assert (host_b / ".zshrc").exists()
        assert (host_b / ".zshrc").read_text() == "shared config"

        # Host A localizes .zshrc
        from dot.commands.localize.localize import CommandLocalize

        shell_a = ShellAdapter(suppress_logging=True)
        localize_result = CommandLocalize(
            shell=shell_a,
            dotfiles_root=str(host_a),
            path=".zshrc",
        ).execute()
        assert localize_result.success, localize_result.error

        # Host A commits and pushes (localize already staged the manifest and deletion)
        git_a = _git(host_a / ".buvis", host_a)
        _run([*git_a, "commit", "-m", "Localize .zshrc"])
        _run([*git_a, "push"])

        # Host B pulls - treat git-secret as unavailable to avoid the reveal step
        shell_b = ShellAdapter(suppress_logging=True)
        _disable_git_secret(shell_b)

        pull_result = CommandPull(shell=shell_b, dotfiles_root=str(host_b)).execute()
        assert pull_result.success, pull_result.error

        # Host B's original bytes should be at the source location
        assert (host_b / ".local/.zshrc").read_text() == "shared config"

        # Target should be a link pointing to source
        assert (host_b / ".zshrc").is_symlink()

    def test_two_host_collision_fails_noninteractive(self, two_host_setup: tuple[Path, Path, Path]) -> None:
        """A localizes, B also has a different source file -> noninteractive failure.

        This tests the collision scenario where B has BOTH a target file AND a
        source file at the host-link's source location with different content.
        """
        _origin, host_a, host_b = two_host_setup

        # Host B has the original tracked .zshrc
        assert (host_b / ".zshrc").read_text() == "shared config"

        # Host B also has a source file with different content (prior local changes)
        (host_b / ".local").mkdir()
        (host_b / ".local/.zshrc").write_text("host B source bytes")

        # Host A localizes .zshrc
        from dot.commands.localize.localize import CommandLocalize

        shell_a = ShellAdapter(suppress_logging=True)
        localize_result = CommandLocalize(
            shell=shell_a,
            dotfiles_root=str(host_a),
            path=".zshrc",
        ).execute()
        assert localize_result.success, localize_result.error

        # Host A commits and pushes
        git_a = _git(host_a / ".buvis", host_a)
        _run([*git_a, "commit", "-m", "Localize .zshrc"])
        _run([*git_a, "push"])

        # Get host B's HEAD before pull
        git_b = _git(host_b / ".buvis", host_b)
        head_before = _run([*git_b, "rev-parse", "HEAD"]).strip()

        # Host B pulls (noninteractive, no resolutions)
        shell_b = ShellAdapter(suppress_logging=True)
        _disable_git_secret(shell_b)

        pull_result = CommandPull(shell=shell_b, dotfiles_root=str(host_b)).execute()

        # Should fail with unresolved collision
        assert not pull_result.success
        assert "unresolved host-link collision" in pull_result.error

        # Host B's HEAD should be unchanged
        head_after = _run([*git_b, "rev-parse", "HEAD"]).strip()
        assert head_before == head_after

        # Files should be unchanged - original tracked content and source
        assert (host_b / ".zshrc").read_text() == "shared config"
        assert (host_b / ".local/.zshrc").read_text() == "host B source bytes"

    def test_two_host_collision_with_resolution_succeeds(self, two_host_setup: tuple[Path, Path, Path]) -> None:
        """A localizes, B has collision, provides resolution -> succeeds."""
        _origin, host_a, host_b = two_host_setup

        # Host B has the original tracked .zshrc
        assert (host_b / ".zshrc").read_text() == "shared config"

        # Host B also has a source file with different content
        (host_b / ".local").mkdir()
        (host_b / ".local/.zshrc").write_text("host B source bytes")

        # Host A localizes .zshrc
        from dot.commands.localize.localize import CommandLocalize

        shell_a = ShellAdapter(suppress_logging=True)
        localize_result = CommandLocalize(
            shell=shell_a,
            dotfiles_root=str(host_a),
            path=".zshrc",
        ).execute()
        assert localize_result.success, localize_result.error

        # Host A commits and pushes
        git_a = _git(host_a / ".buvis", host_a)
        _run([*git_a, "commit", "-m", "Localize .zshrc"])
        _run([*git_a, "push"])

        # Host B pulls with KEEP_SOURCE resolution
        shell_b = ShellAdapter(suppress_logging=True)
        _disable_git_secret(shell_b)

        pull_result = CommandPull(shell=shell_b, dotfiles_root=str(host_b)).execute(
            resolutions={".zshrc": Resolution.KEEP_SOURCE}
        )
        assert pull_result.success, pull_result.error

        # Source should still have B's original source bytes
        assert (host_b / ".local/.zshrc").read_text() == "host B source bytes"

        # Target (shared config) should be backed up
        backup_files = list((host_b / ".local").glob(".zshrc.dot-*"))
        assert len(backup_files) == 1
        assert backup_files[0].read_text() == "shared config"

        # Target should be a link
        assert (host_b / ".zshrc").is_symlink()
