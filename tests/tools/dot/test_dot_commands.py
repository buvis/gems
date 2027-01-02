from __future__ import annotations

import pytest
from buvis.pybase.result import CommandResult
from dot.cli import cli


class TestDotCliHelp:
    def test_help(self, runner) -> None:
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "status" in result.output
        assert "add" in result.output
        assert "pull" in result.output
        assert "commit" in result.output
        assert "push" in result.output
        assert "unstage" in result.output
        assert "rm" in result.output

    def test_status_help(self, runner) -> None:
        result = runner.invoke(cli, ["status", "--help"])
        assert result.exit_code == 0

    def test_add_help(self, runner) -> None:
        result = runner.invoke(cli, ["add", "--help"])
        assert result.exit_code == 0

    def test_pull_help(self, runner) -> None:
        result = runner.invoke(cli, ["pull", "--help"])
        assert result.exit_code == 0

    def test_commit_help(self, runner) -> None:
        result = runner.invoke(cli, ["commit", "--help"])
        assert result.exit_code == 0
        assert "MESSAGE" in result.output

    def test_unstage_help(self, runner) -> None:
        result = runner.invoke(cli, ["unstage", "--help"])
        assert result.exit_code == 0

    def test_push_help(self, runner) -> None:
        result = runner.invoke(cli, ["push", "--help"])
        assert result.exit_code == 0


class TestDotCommands:
    def test_status_success(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.status.status.CommandStatus")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=True, output="All clean")
        result = runner.invoke(cli, ["status"])
        assert result.exit_code == 0

    def test_status_with_warnings(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.status.status.CommandStatus")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=True, warnings=["file.txt was modified"])
        result = runner.invoke(cli, ["status"])
        assert result.exit_code == 0

    def test_status_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.status.status.CommandStatus")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(
            success=False, error="Git error", metadata={"details": "some details"}
        )
        result = runner.invoke(cli, ["status"])
        assert result.exit_code == 1

    def test_add_success(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.add.add.CommandAdd")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=True, output="Added")
        result = runner.invoke(cli, ["add", "/tmp/test.txt"])
        assert result.exit_code == 0

    def test_pull_success(self, mocker, runner) -> None:
        from dot.hostlinks.rescue import RescuePlan

        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.pull.pull.CommandPull")
        mock_cmd_cls.return_value.plan.return_value = RescuePlan()
        mock_cmd_cls.return_value.execute.return_value = CommandResult(
            success=True, output="Dotfiles pulled successfully"
        )
        result = runner.invoke(cli, ["pull"])
        assert result.exit_code == 0

    def test_pull_failure_from_rescue_plan_bypass_exits_nonzero(self, mocker, runner) -> None:
        from dot.hostlinks.rescue import RescuePlan

        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.pull.pull.CommandPull")
        mock_cmd_cls.return_value.plan.return_value = RescuePlan(error="planning failed")
        result = runner.invoke(cli, ["pull"])
        assert result.exit_code != 0
        assert "planning failed" in result.output
        mock_cmd_cls.return_value.execute.assert_not_called()

    def test_pull_skip_mise_passes_update_control_to_command(self, mocker, runner) -> None:
        from dot.hostlinks.rescue import RescuePlan

        mocker.patch("dot.cli.ShellAdapter")
        command = mocker.patch("dot.commands.pull.pull.CommandPull").return_value
        command.plan.return_value = RescuePlan()
        command.execute.return_value = CommandResult(success=True)

        result = runner.invoke(cli, ["pull", "--skip-mise"])

        assert result.exit_code == 0
        assert command.execute.call_args.kwargs["update_mise"] is False

    def test_pull_failure_reaching_execute_exits_nonzero(self, mocker, runner) -> None:
        from dot.hostlinks.rescue import RescuePlan

        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.pull.pull.CommandPull")
        mock_cmd_cls.return_value.plan.return_value = RescuePlan()
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Pull failed")
        result = runner.invoke(cli, ["pull"])
        assert result.exit_code != 0
        mock_cmd_cls.return_value.execute.assert_called_once()

    def test_pull_failure_prints_divergence_patch_and_error(self, mocker, runner) -> None:
        from dot.hostlinks.rescue import RescuePlan

        mock_shell_cls = mocker.patch("dot.cli.ShellAdapter")
        mock_shell_cls.return_value.is_command_available.return_value = False
        mock_cmd_cls = mocker.patch("dot.commands.pull.pull.CommandPull")
        mock_cmd_cls.return_value.plan.return_value = RescuePlan()
        mock_cmd_cls.return_value.execute.return_value = CommandResult(
            success=False,
            error="Submodule reset failed: boom",
            warnings=["divergence patch saved: /home/u/.local/share/dot/divergence/20261016T120000Z.patch"],
        )

        result = runner.invoke(cli, ["pull"])

        assert "/home/u/.local/share/dot/divergence/20261016T120000Z.patch" in result.output
        assert "Submodule reset failed: boom" in result.output

    def test_commit_success(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.commit.commit.CommandCommit")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=True, output="Changes committed")
        result = runner.invoke(cli, ["commit", "test msg"])
        assert result.exit_code == 0

    def test_commit_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.commit.commit.CommandCommit")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(
            success=False, error="Commit failed", warnings=["unstaged"]
        )
        result = runner.invoke(cli, ["commit", "test msg"])
        assert result.exit_code != 0

    def test_unstage_success(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.unstage.unstage.CommandUnstage")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=True, output="All files unstaged")
        result = runner.invoke(cli, ["unstage"])
        assert result.exit_code == 0

    def test_unstage_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.unstage.unstage.CommandUnstage")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Unstage failed")
        result = runner.invoke(cli, ["unstage"])
        assert result.exit_code != 0

    def test_push_success(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.push.push.CommandPush")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=True, output="Changes pushed")
        result = runner.invoke(cli, ["push"])
        assert result.exit_code == 0

    def test_push_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.push.push.CommandPush")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Push failed")
        result = runner.invoke(cli, ["push"])
        assert result.exit_code != 0

    def test_rm_help(self, runner) -> None:
        result = runner.invoke(cli, ["rm", "--help"])
        assert result.exit_code == 0
        assert "FILE_PATH" in result.output

    def test_rm_success(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.rm.rm.CommandRm")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=True, output="Removed")
        result = runner.invoke(cli, ["rm", ".bashrc"])
        assert result.exit_code == 0

    def test_rm_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.rm.rm.CommandRm")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Remove failed")
        result = runner.invoke(cli, ["rm", ".bashrc"])
        assert result.exit_code != 0

    def test_add_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.add.add.CommandAdd")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Add failed")
        result = runner.invoke(cli, ["add", "/tmp/test.txt"])
        assert result.exit_code != 0

    def test_materialize_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.materialize.materialize.CommandMaterialize")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Materialize failed")
        result = runner.invoke(cli, ["materialize"])
        assert result.exit_code != 0

    def test_encrypt_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.encrypt.encrypt.CommandEncrypt")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Encrypt failed")
        result = runner.invoke(cli, ["encrypt", ".secret"])
        assert result.exit_code != 0

    def test_delete_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.delete.delete.CommandDelete")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Delete failed")
        result = runner.invoke(cli, ["delete", ".bashrc"])
        assert result.exit_code != 0

    def test_run_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.run.run.CommandRun")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Run failed")
        result = runner.invoke(cli, ["run", "status"])
        assert result.exit_code != 0

    @pytest.mark.parametrize("exit_code", [0, 1], ids=["success", "failure"])
    def test_run_prints_subprocess_text_literally(self, mocker, runner, monkeypatch, tmp_path, exit_code: int) -> None:
        message = "git-secret: [/some/path] :heart:"
        monkeypatch.setenv("DOTFILES_ROOT", str(tmp_path))
        shell = mocker.patch("dot.cli.ShellAdapter", autospec=True).return_value
        shell.exe.return_value = ("", message) if exit_code == 0 else (message, "")

        result = runner.invoke(cli, ["run", "secret", "list"])

        assert result.exit_code == exit_code
        assert message in result.output

    def test_localize_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.localize.localize.CommandLocalize")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Localize failed")
        result = runner.invoke(cli, ["localize", ".config/thing"])
        assert result.exit_code != 0

    def test_localize_shared_failure(self, mocker, runner) -> None:
        mocker.patch("dot.cli.ShellAdapter")
        mock_cmd_cls = mocker.patch("dot.commands.localize.share.CommandShare")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="Share failed")
        result = runner.invoke(cli, ["localize", ".config/thing", "--shared"])
        assert result.exit_code != 0


class TestDotSetupCli:
    @pytest.fixture(autouse=True)
    def _env(self, tmp_path, monkeypatch, mocker) -> None:
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.delenv("BUVIS_DOT_REMOTE_URL", raising=False)
        monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)
        monkeypatch.delenv("BUVIS_CONFIG_FILE", raising=False)
        mocker.patch("dot.cli.ShellAdapter")
        self.setup_cls = mocker.patch("dot.commands.setup.setup.CommandSetup")
        self.setup_cls.return_value.execute.return_value = CommandResult(success=True)

    def test_url_argument_wins_over_remote_url_setting(self, runner, monkeypatch) -> None:
        monkeypatch.setenv("BUVIS_DOT_REMOTE_URL", "https://setting.test/d.git")

        result = runner.invoke(cli, ["setup", "https://arg.test/d.git"])

        assert result.exit_code == 0
        assert self.setup_cls.call_args.kwargs["remote_url"] == "https://arg.test/d.git"

    def test_remote_url_setting_used_without_argument(self, runner, monkeypatch) -> None:
        monkeypatch.setenv("BUVIS_DOT_REMOTE_URL", "https://setting.test/d.git")

        result = runner.invoke(cli, ["setup"])

        assert result.exit_code == 0
        assert self.setup_cls.call_args.kwargs["remote_url"] == "https://setting.test/d.git"

    def test_missing_url_and_setting_panics_with_hint(self, runner) -> None:
        result = runner.invoke(cli, ["setup"])

        assert result.exit_code == 1
        assert "remote URL required: dot setup <url> or set BUVIS_DOT_REMOTE_URL" in result.output
        self.setup_cls.assert_not_called()
