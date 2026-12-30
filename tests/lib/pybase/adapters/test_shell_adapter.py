import logging
import os
import shlex
import subprocess
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from buvis.pybase.adapters.shell.shell import ShellAdapter


@pytest.fixture
def shell_adapter() -> ShellAdapter:
    """Create a ShellAdapter instance for testing."""
    return ShellAdapter()


@pytest.fixture
def shell_adapter_no_logging() -> ShellAdapter:
    """Create a ShellAdapter instance with logging suppressed."""
    return ShellAdapter(suppress_logging=True)


class TestShellAdapterInit:
    """Test ShellAdapter initialization."""

    def test_init_default(self) -> None:
        """Test default initialization."""
        adapter = ShellAdapter()
        assert adapter.aliases == {}
        assert adapter.is_logging is True

    def test_init_suppress_logging(self) -> None:
        """Test initialization with logging suppressed."""
        adapter = ShellAdapter(suppress_logging=True)
        assert adapter.aliases == {}
        assert adapter.is_logging is False


class TestShellAdapterAlias:
    """Test alias functionality."""

    def test_alias_simple(self, shell_adapter: ShellAdapter) -> None:
        """Test setting a simple alias."""
        shell_adapter.alias("ll", "ls -la")
        assert shell_adapter.aliases["ll"] == "ls -la"

    def test_alias_multiple(self, shell_adapter: ShellAdapter) -> None:
        """Test setting multiple aliases."""
        shell_adapter.alias("ll", "ls -la")
        shell_adapter.alias("la", "ls -A")
        assert shell_adapter.aliases["ll"] == "ls -la"
        assert shell_adapter.aliases["la"] == "ls -A"

    def test_alias_override(self, shell_adapter: ShellAdapter) -> None:
        """Test overriding an existing alias."""
        shell_adapter.alias("ll", "ls -la")
        shell_adapter.alias("ll", "ls -l")
        assert shell_adapter.aliases["ll"] == "ls -l"


class TestShellAdapterExpandAlias:
    """Test alias expansion functionality."""

    def test_expand_alias_exact_match(self, shell_adapter: ShellAdapter) -> None:
        """Test expanding an alias that matches exactly."""
        shell_adapter.alias("ll", "ls -la")
        result = shell_adapter._expand_alias("ll")
        assert result == "ls -la"

    def test_expand_alias_prefix_match(self, shell_adapter: ShellAdapter) -> None:
        """Test expanding an alias that is a prefix."""
        shell_adapter.alias("ll", "ls -la")
        result = shell_adapter._expand_alias("ll /tmp")
        assert result == "ls -la /tmp"

    def test_expand_alias_no_match(self, shell_adapter: ShellAdapter) -> None:
        """Test that commands without aliases are unchanged."""
        shell_adapter.alias("ll", "ls -la")
        result = shell_adapter._expand_alias("pwd")
        assert result == "pwd"

    def test_expand_alias_partial_match(self, shell_adapter: ShellAdapter) -> None:
        """Test that partial matches get expanded (current behavior)."""
        shell_adapter.alias("ll", "ls -la")
        result = shell_adapter._expand_alias("llama")
        assert result == "ls -laama"

    def test_expand_alias_empty_command(self, shell_adapter: ShellAdapter) -> None:
        """Test expanding an empty command."""
        result = shell_adapter._expand_alias("")
        assert result == ""


class TestShellAdapterExpandEnvironmentVariables:
    """Test environment variable expansion."""

    @patch.dict(os.environ, {"TEST_VAR": "test_value"})
    def test_expand_env_var_simple(self, shell_adapter: ShellAdapter) -> None:
        """Test expanding a simple environment variable."""
        result = shell_adapter._expand_environment_variables("echo $TEST_VAR")
        assert result == "echo test_value"

    @patch.dict(os.environ, {"HOME": "/home/user"})
    def test_expand_env_var_braces(self, shell_adapter: ShellAdapter) -> None:
        """Test expanding environment variables with braces."""
        result = shell_adapter._expand_environment_variables("cd ${HOME}/documents")
        assert result == "cd /home/user/documents"

    @patch.dict(os.environ, {}, clear=True)
    def test_expand_env_var_nonexistent(self, shell_adapter: ShellAdapter) -> None:
        """An unset variable stays in the command as written."""
        result = shell_adapter._expand_environment_variables("echo $NONEXISTENT_VAR")
        assert result == "echo $NONEXISTENT_VAR"

    def test_expand_env_var_no_variables(self, shell_adapter: ShellAdapter) -> None:
        """Test command with no environment variables."""
        result = shell_adapter._expand_environment_variables("echo hello")
        assert result == "echo hello"


class TestShellAdapterExe:
    """Test command execution functionality."""

    @patch("subprocess.run")
    def test_exe_successful_command(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test executing a successful command."""
        mock_result = Mock()
        mock_result.stdout = "Hello World"
        mock_result.stderr = ""
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        stderr, stdout = shell_adapter.exe("echo 'Hello World'", None)

        assert stdout == "Hello World"
        assert stderr == ""
        mock_run.assert_called_once()

    @patch("subprocess.run")
    def test_exe_command_with_stderr(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test executing a command that produces stderr output."""
        mock_result = Mock()
        mock_result.stdout = ""
        mock_result.stderr = "Warning message"
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        stderr, stdout = shell_adapter.exe("some_command", None)

        assert stdout == ""
        assert stderr == ""

    @patch("subprocess.run")
    def test_exe_failed_command(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test executing a failed command."""
        error = subprocess.CalledProcessError(1, "false", "output", "error")
        mock_run.side_effect = error

        stderr, stdout = shell_adapter.exe("false", None)

        assert stderr == "error"
        assert stdout == ""

    @patch("subprocess.run")
    def test_exe_with_working_directory(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test executing a command with a valid working directory."""
        mock_result = Mock()
        mock_result.stdout = "success"
        mock_result.stderr = ""
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        working_dir = Path("/tmp")

        with patch.object(Path, "is_dir", return_value=True):
            stderr, stdout = shell_adapter.exe("pwd", working_dir)

        call_args = mock_run.call_args
        assert call_args[1]["cwd"] == working_dir

    @patch("subprocess.run")
    def test_exe_with_invalid_working_directory(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test executing a command with a nonexistent working directory falls back to cwd."""
        mock_result = Mock()
        mock_result.stdout = "success"
        mock_result.stderr = ""
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        working_dir = Path("/nonexistent")

        stderr, stdout = shell_adapter.exe("pwd", working_dir)

        call_args = mock_run.call_args
        assert call_args[1]["cwd"] == Path.cwd()

    @patch("subprocess.run")
    def test_exe_expands_aliases(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test that exe expands aliases before execution."""
        mock_result = Mock()
        mock_result.stdout = ""
        mock_result.stderr = ""
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        shell_adapter.alias("ll", "ls -la")
        shell_adapter.exe("ll", None)

        # Check that the expanded command was passed to subprocess.run
        call_args = mock_run.call_args
        assert call_args[0][0] == "ls -la"

    @patch("subprocess.run")
    @patch.dict(os.environ, {"TEST_VAR": "test_value"})
    def test_exe_does_not_expand_env_vars_in_caller_text(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """A ``$VAR`` in caller-supplied command text is passed through LITERALLY.

        The previous assertion here required ``exe("echo $TEST_VAR")`` to reach the
        shell as ``echo test_value`` — i.e. ShellAdapter ran ``os.path.expandvars``
        over the WHOLE command. That was the security bug PRD 00078 fixes: it is
        quote-unaware, so it expanded ``$VAR`` *inside* the single quotes that
        ``shlex.quote`` had added at the call site, defeating quoting everywhere and
        enabling injection (a filename ``my$EVIL file`` with a crafted ``EVIL`` would
        execute). Env-var expansion now happens ONLY inside a registered alias body
        (see ``test_exe_expands_env_vars_in_alias_body``), never over caller text, so
        the command must reach the shell byte-for-byte as given.
        """
        mock_result = Mock()
        mock_result.stdout = ""
        mock_result.stderr = ""
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        shell_adapter.exe("echo $TEST_VAR", None)

        call_args = mock_run.call_args
        assert call_args[0][0] == "echo $TEST_VAR"

    @patch("subprocess.run")
    @patch.dict(os.environ, {"TEST_VAR": "test_value"})
    def test_exe_expands_env_vars_in_alias_body(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Env vars in the ALIAS BODY still expand; caller text after it does not.

        This is the one legitimate use of expansion. The alias body expands; a
        ``$OTHER`` in the caller-supplied remainder is left literal.
        """
        mock_result = Mock()
        mock_result.stdout = ""
        mock_result.stderr = ""
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        shell_adapter.alias("cfg", "git --dir=${TEST_VAR}")
        shell_adapter.exe("cfg add $OTHER", None)

        call_args = mock_run.call_args
        assert call_args[0][0] == "git --dir=test_value add $OTHER"

    @patch("subprocess.run")
    @patch("buvis.pybase.adapters.shell.shell.console")
    def test_exe_logging_enabled(
        self,
        mock_console: Mock,
        mock_run: Mock,
    ) -> None:
        """Test that logging works when enabled."""
        adapter = ShellAdapter(suppress_logging=False)

        mock_result = Mock()
        mock_result.stdout = "stdout content"
        mock_result.stderr = "stderr content"
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        adapter.exe("echo test", None)

        mock_console.info.assert_called_once_with("stdout content")
        mock_console.warning.assert_called_once_with("stderr content")

    @patch("subprocess.run")
    @patch("buvis.pybase.adapters.shell.shell.console")
    def test_exe_logging_disabled(
        self,
        mock_console: Mock,
        mock_run: Mock,
    ) -> None:
        """Test that logging is disabled when suppress_logging=True."""
        adapter = ShellAdapter(suppress_logging=True)

        mock_result = Mock()
        mock_result.stdout = "stdout content"
        mock_result.stderr = "stderr content"
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        adapter.exe("echo test", None)

        mock_console.info.assert_not_called()
        mock_console.warning.assert_not_called()


class TestShellAdapterInteract:
    """Test interactive command functionality."""

    @patch("subprocess.run")
    def test_interact_simple_session(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test a simple interactive session."""
        shell_adapter.interact("python", None)

        mock_run.assert_called_once()
        call_args = mock_run.call_args
        assert call_args[0][0] == "python"
        assert call_args[1]["shell"] is True
        assert call_args[1]["check"] is False

    @patch("subprocess.run")
    @patch("buvis.pybase.adapters.shell.shell.console")
    def test_interact_os_error(
        self,
        mock_console: Mock,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test interactive session with OSError."""
        mock_run.side_effect = OSError("Test error")

        shell_adapter.interact("python", None)

        mock_console.failure.assert_called_once_with("An error occurred")

    @patch("subprocess.run")
    def test_interact_with_working_directory(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test interactive session with valid working directory."""
        working_dir = Path("/tmp")
        with patch.object(Path, "is_dir", return_value=True):
            shell_adapter.interact("python", working_dir)

        call_args = mock_run.call_args
        assert call_args[1]["cwd"] == working_dir

    @patch("subprocess.run")
    def test_interact_expands_aliases(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test that interact expands aliases."""
        shell_adapter.alias("py", "python3")
        shell_adapter.interact("py", None)

        call_args = mock_run.call_args
        assert call_args[0][0] == "python3"


class TestShellAdapterIsCommandAvailable:
    """Test command availability checking."""

    @patch("shutil.which")
    def test_is_command_available_true(
        self,
        mock_which: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test checking for an available command."""
        mock_which.return_value = "/usr/bin/python"
        result = shell_adapter.is_command_available("python")
        assert result is True
        mock_which.assert_called_once_with("python")

    @patch("shutil.which")
    def test_is_command_available_false(
        self,
        mock_which: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test checking for an unavailable command."""
        mock_which.return_value = None
        result = shell_adapter.is_command_available("nonexistent_command")
        assert result is False
        mock_which.assert_called_once_with("nonexistent_command")


class TestShellAdapterLogging:
    """Test logging functionality."""

    @patch("buvis.pybase.adapters.shell.shell.console")
    def test_log_normal_output_both(
        self,
        mock_console: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test logging both stdout and stderr."""
        shell_adapter._log_normal_output("stdout content", "stderr content")
        mock_console.info.assert_called_once_with("stdout content")
        mock_console.warning.assert_called_once_with("stderr content")

    @patch("buvis.pybase.adapters.shell.shell.console")
    def test_log_normal_output_stdout_only(
        self,
        mock_console: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test logging only stdout."""
        shell_adapter._log_normal_output("stdout content", None)
        mock_console.info.assert_called_once_with("stdout content")
        mock_console.warning.assert_not_called()

    @patch("buvis.pybase.adapters.shell.shell.console")
    def test_log_normal_output_stderr_only(
        self,
        mock_console: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test logging only stderr."""
        shell_adapter._log_normal_output(None, "stderr content")
        mock_console.info.assert_not_called()
        mock_console.warning.assert_called_once_with("stderr content")

    @patch("buvis.pybase.adapters.shell.shell.console")
    def test_log_normal_output_neither(
        self,
        mock_console: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test logging when both outputs are None."""
        shell_adapter._log_normal_output(None, None)
        mock_console.info.assert_not_called()
        mock_console.warning.assert_not_called()

    @patch("buvis.pybase.adapters.shell.shell.console")
    def test_log_error_output(
        self,
        mock_console: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test logging error output."""
        error = subprocess.CalledProcessError(1, "false", "stdout", "stderr")
        shell_adapter._log_error_output(error)

        assert mock_console.failure.call_count == 3
        mock_console.failure.assert_any_call("Command failed with return code 1")
        mock_console.failure.assert_any_call("STDOUT: stdout")
        mock_console.failure.assert_any_call("STDERR: stderr")

    @patch("buvis.pybase.adapters.shell.shell.console")
    def test_log_error_output_no_output(
        self,
        mock_console: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test logging error output when stdout/stderr are None."""
        error = subprocess.CalledProcessError(1, "false", None, None)
        shell_adapter._log_error_output(error)

        # Should only log the return code
        mock_console.failure.assert_called_once_with("Command failed with return code 1")


class TestShellAdapterIntegration:
    """Integration tests combining multiple features."""

    @patch("subprocess.run")
    def test_full_command_processing(
        self,
        mock_run: Mock,
        shell_adapter: ShellAdapter,
    ) -> None:
        """Test complete command processing with aliases and env vars."""
        mock_result = Mock()
        mock_result.stdout = "processed output"
        mock_result.stderr = ""
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        # Set up alias and environment variable
        shell_adapter.alias("test_cmd", "echo $TEST_VAR")

        with patch.dict(os.environ, {"TEST_VAR": "hello"}):
            stderr, stdout = shell_adapter.exe("test_cmd", None)

        assert stdout == "processed output"
        assert stderr == ""

        # Verify the command was properly expanded
        call_args = mock_run.call_args
        assert call_args[0][0] == "echo hello"

    def test_multiple_aliases_chaining(self, shell_adapter: ShellAdapter) -> None:
        """Test that only the first matching alias is expanded."""
        shell_adapter.alias("a", "b")
        shell_adapter.alias("b", "c")

        # Should only expand 'a' to 'b', not chain to 'c'
        result = shell_adapter._expand_alias("a")
        assert result == "b"


class TestShellAdapterQuotingHolds:
    """End-to-end quoting/injection regression tests (PRD 00078).

    These drive the REAL ShellAdapter through a real ``/bin/sh`` — no ``subprocess``
    mock — because the earlier suite mocked the adapter and re-derived the expected
    command with ``shlex.quote`` itself, so it could never catch the whole-command
    ``expandvars`` that expanded ``$VAR`` back inside the quotes. Here the shell's own
    behaviour is the oracle.
    """

    def test_dollar_var_in_quoted_arg_is_literal(
        self,
        shell_adapter_no_logging: ShellAdapter,
    ) -> None:
        """A ``$VAR`` inside a ``shlex.quote``d argument is NOT expanded."""
        evil = "my$TEST_INJECT file"
        with patch.dict(os.environ, {"TEST_INJECT": "PWNED"}):
            err, out = shell_adapter_no_logging.exe(f"printf %s {shlex.quote(evil)}", None)
        assert err == ""
        assert out == evil  # literal, not "myPWNED file"

    def test_command_substitution_in_quoted_arg_does_not_execute(
        self,
        shell_adapter_no_logging: ShellAdapter,
        tmp_path: Path,
    ) -> None:
        """A ``$(...)`` / ``;`` payload in a quoted arg is data, never executed.

        Proven by a side effect: the payload would ``touch`` a sentinel file if the
        shell ran it. The file must not appear, and the argument must reach ``printf``
        as its exact literal self.
        """
        sentinel = tmp_path / "pwned"
        evil = f"x'; touch {sentinel}; :'$(touch {sentinel})"
        err, out = shell_adapter_no_logging.exe(f"printf %s {shlex.quote(evil)}", None)
        assert err == ""
        assert out == evil  # passed through verbatim
        assert not sentinel.exists()  # nothing was executed

    def test_alias_body_env_var_still_expands_end_to_end(
        self,
        shell_adapter_no_logging: ShellAdapter,
    ) -> None:
        """The one legitimate expansion — the alias body — still works through /bin/sh."""
        with patch.dict(os.environ, {"DOTFILES_ROOT": "/tmp/dotfiles"}):
            shell_adapter_no_logging.alias("cfg", "printf %s ${DOTFILES_ROOT}")
            err, out = shell_adapter_no_logging.exe("cfg", None)
        assert err == ""
        assert out == "/tmp/dotfiles"

    def test_alias_without_expansion_keeps_dollar_names_literal(
        self,
        shell_adapter_no_logging: ShellAdapter,
        tmp_path: Path,
    ) -> None:
        """``expand_env=False`` makes the body final text, for that alias only."""
        adapter = shell_adapter_no_logging
        out_file = tmp_path / "interact.txt"
        body = "printf '%s|' '$TEST_INJECT' '${TEST_INJECT}'"
        adapter.alias("final", body, expand_env=False)
        adapter.alias("open", body)

        with patch.dict(os.environ, {"TEST_INJECT": "PWNED"}):
            final = adapter.exe("final '$TEST_INJECT'", None)
            expanded = adapter.exe("open", None)
            adapter.interact(f"final > {shlex.quote(str(out_file))}", None)

        assert final == ("", "$TEST_INJECT|${TEST_INJECT}|$TEST_INJECT|")
        assert expanded == ("", "PWNED|PWNED|")
        assert out_file.read_text() == "$TEST_INJECT|${TEST_INJECT}|"

    def test_alias_registered_again_without_the_flag_expands_again(
        self,
        shell_adapter_no_logging: ShellAdapter,
    ) -> None:
        """Registering an alias again drops its earlier ``expand_env=False``."""
        adapter = shell_adapter_no_logging
        body = "printf '%s|' '$TEST_INJECT' '${TEST_INJECT}'"
        adapter.alias("final", body, expand_env=False)
        adapter.alias("final", body)

        with patch.dict(os.environ, {"TEST_INJECT": "PWNED"}):
            redefined = adapter.exe("final", None)

        assert redefined == ("", "PWNED|PWNED|")


_SHELL_LOGGER = "buvis.pybase.adapters.shell.shell"


def _debug_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == _SHELL_LOGGER and r.levelno == logging.DEBUG]


class TestShellAdapterDebugRecords:
    """Each command run is logged at DEBUG with its working directory."""

    @pytest.fixture(autouse=True)
    def _capture(self, caplog: pytest.LogCaptureFixture):
        with caplog.at_level(logging.DEBUG, logger=_SHELL_LOGGER):
            yield

    @patch("subprocess.run")
    def test_exe_logs_the_command_and_cwd_at_debug(
        self, mock_run: Mock, shell_adapter: ShellAdapter, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        seen_before_run: list[list[str]] = []

        def run(*_args: object, **_kwargs: object) -> Mock:
            seen_before_run.append(_debug_messages(caplog))
            return Mock(stdout="", stderr="")

        mock_run.side_effect = run

        shell_adapter.exe("echo hi", tmp_path)
        shell_adapter.exe("ls -a", tmp_path / "missing")

        first = f"running command: echo hi (cwd: {tmp_path})"
        second = f"running command: ls -a (cwd: {Path.cwd()})"
        assert seen_before_run == [[first], [first, second]]
        assert _debug_messages(caplog) == [first, second]

    @patch("subprocess.run")
    def test_interact_logs_the_command_and_cwd_at_debug(
        self, mock_run: Mock, shell_adapter: ShellAdapter, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        seen_before_run: list[list[str]] = []
        mock_run.side_effect = lambda *_args, **_kwargs: seen_before_run.append(_debug_messages(caplog))
        shell_adapter.alias("py", "python3")

        shell_adapter.interact("py -V", tmp_path)
        shell_adapter.interact("echo py", None)

        first = f"running command: python3 -V (cwd: {tmp_path})"
        second = f"running command: echo py (cwd: {Path.cwd()})"
        assert seen_before_run == [[first], [first, second]]
        assert _debug_messages(caplog) == [first, second]

    @pytest.mark.parametrize("method", ["exe", "interact"])
    @patch("subprocess.run")
    @patch.dict(os.environ, {"ROOT_7C1E": "/secret-root"})
    def test_debug_record_keeps_alias_env_variables_unexpanded(
        self, mock_run: Mock, method: str, shell_adapter: ShellAdapter, caplog: pytest.LogCaptureFixture
    ) -> None:
        mock_run.return_value = Mock(stdout="", stderr="")
        shell_adapter.alias("cfg", "git --git-dir=${ROOT_7C1E}/.buvis/")

        getattr(shell_adapter, method)("cfg status", None)

        assert _debug_messages(caplog) == [
            f"running command: git --git-dir=${{ROOT_7C1E}}/.buvis/ status (cwd: {Path.cwd()})"
        ]
        assert "/secret-root" not in caplog.text
        assert mock_run.call_args[0][0] == "git --git-dir=/secret-root/.buvis/ status"

    @pytest.mark.parametrize("method", ["exe", "interact"])
    @patch("subprocess.run")
    def test_command_is_logged_when_console_echo_is_suppressed(
        self,
        mock_run: Mock,
        method: str,
        shell_adapter_no_logging: ShellAdapter,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        mock_run.return_value = Mock(stdout="out", stderr="")

        getattr(shell_adapter_no_logging, method)("git log", tmp_path)

        assert _debug_messages(caplog) == [f"running command: git log (cwd: {tmp_path})"]

    @pytest.mark.parametrize("method", ["exe", "interact"])
    @pytest.mark.parametrize(
        ("url", "logged"),
        [
            ("https://TOKEN-MARKER@git.test/me/dots.git", "https://***@git.test/me/dots.git"),
            ("https://me:TOKEN-MARKER@git.test/me/dots.git", "https://***@git.test/me/dots.git"),
            ("https://me:TOKEN-MARKER@x@git.test/d.git", "https://***@git.test/d.git"),
            ("https://me:it's-TOKEN-MARKER@git.test/d.git", "https://***@git.test/d.git"),
            ("https://git.test/me/dots.git", "https://git.test/me/dots.git"),
            ("git@git.test:me/dots.git", "git@git.test:me/dots.git"),
        ],
    )
    @patch("subprocess.run")
    def test_debug_record_masks_the_credentials_of_a_url(
        self,
        mock_run: Mock,
        url: str,
        logged: str,
        method: str,
        shell_adapter_no_logging: ShellAdapter,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        mock_run.return_value = Mock(stdout="", stderr="")
        command = f"git clone --bare -- {shlex.quote(url)} /dots/.buvis"

        getattr(shell_adapter_no_logging, method)(command, None)

        assert "TOKEN-MARKER" not in caplog.text
        assert logged in caplog.text
        assert "/dots/.buvis" in caplog.text
        assert mock_run.call_args[0][0] == command
