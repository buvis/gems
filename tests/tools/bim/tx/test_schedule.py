"""The pure launchd plist and cron fragment renderers for ``bim tx`` scheduling."""

from __future__ import annotations

import plistlib
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest
from bim.commands.tx.shared.schedule.cron import MANAGED_MARKER, render_cron_line
from bim.commands.tx.shared.schedule.launchd import LABEL, render_plist, scheduled_command

ODD_BINARY = "/opt/o'b tools/a&b/bim"
ODD_BINARY_QUOTED = "'/opt/o'\"'\"'b tools/a&b/bim'"
METACHAR_BINARIES = [
    "/opt/$HOME/bim",
    "/opt/a;b/bim",
    "/opt/`id`/bim",
    "/opt/a|b/bim",
    "/opt/*/bim",
    "/opt/(x)/bim",
]
PLIST_KEYS = {
    "Label",
    "ProgramArguments",
    "EnvironmentVariables",
    "StartCalendarInterval",
    "StandardOutPath",
    "StandardErrorPath",
}


def _parse_plist(**overrides: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "binary": "/usr/local/bin/bim",
        "hour": 3,
        "minute": 30,
        "path_env": "/usr/local/bin:/usr/bin",
        "log_path": "/tmp/bim-tx.log",
    }
    kwargs.update(overrides)
    return plistlib.loads(render_plist(**kwargs).encode("utf-8"))


def _cron(**overrides: Any) -> str:
    kwargs: dict[str, Any] = {
        "binary": "/usr/local/bin/bim",
        "hour": 5,
        "minute": 15,
        "path_env": "/usr/local/bin:/bin",
        "log_path": "/var/log/bim-tx.log",
    }
    kwargs.update(overrides)
    return render_cron_line(**kwargs)


class TestSchedulePackage:
    def test_schedule_package_exposes_both_renderer_modules(self) -> None:
        from bim.commands.tx.shared import schedule
        from bim.commands.tx.shared.schedule import cron, launchd

        assert schedule.launchd is launchd
        assert schedule.cron is cron
        assert launchd.render_plist is render_plist
        assert cron.render_cron_line is render_cron_line


class TestLaunchdRender:
    def test_render_label_is_the_bim_tx_namespace(self) -> None:
        assert LABEL == "net.buvis.bim.tx"
        assert _parse_plist()["Label"] == "net.buvis.bim.tx"

    def test_render_scheduled_command_runs_ingest_then_maintain_with_semicolon(self) -> None:
        assert scheduled_command("bim") == "bim tx ingest; bim tx maintain"
        assert scheduled_command("/opt/bin/bim") == "/opt/bin/bim tx ingest; /opt/bin/bim tx maintain"
        assert "&&" not in scheduled_command("bim")

    def test_render_scheduled_command_quotes_odd_binary_in_both_commands(self) -> None:
        assert scheduled_command("/opt/my bim") == "'/opt/my bim' tx ingest; '/opt/my bim' tx maintain"
        assert scheduled_command(ODD_BINARY) == (f"{ODD_BINARY_QUOTED} tx ingest; {ODD_BINARY_QUOTED} tx maintain")
        assert shlex.split(scheduled_command(ODD_BINARY)) == [ODD_BINARY, "tx", "ingest;", ODD_BINARY, "tx", "maintain"]

    def test_render_plist_program_arguments_are_exactly_sh_c_command(self) -> None:
        parsed = _parse_plist(binary="/usr/local/bin/bim")
        assert parsed["ProgramArguments"] == [
            "/bin/sh",
            "-c",
            "/usr/local/bin/bim tx ingest; /usr/local/bin/bim tx maintain",
        ]
        other = _parse_plist(binary="/opt/homebrew/bin/bim")
        assert other["ProgramArguments"] == ["/bin/sh", "-c", scheduled_command("/opt/homebrew/bin/bim")]
        assert other["ProgramArguments"][2] == "/opt/homebrew/bin/bim tx ingest; /opt/homebrew/bin/bim tx maintain"

    def test_render_plist_quotes_and_escapes_odd_binary(self) -> None:
        parsed = _parse_plist(binary=ODD_BINARY)
        assert parsed["ProgramArguments"] == [
            "/bin/sh",
            "-c",
            f"{ODD_BINARY_QUOTED} tx ingest; {ODD_BINARY_QUOTED} tx maintain",
        ]

    def test_render_plist_carries_schedule_log_and_path_values(self) -> None:
        first = _parse_plist(hour=3, minute=30, path_env="/usr/local/bin:/usr/bin", log_path="/tmp/a.log")
        assert first["StartCalendarInterval"] == {"Hour": 3, "Minute": 30}
        assert first["StandardOutPath"] == "/tmp/a.log"
        assert first["StandardErrorPath"] == "/tmp/a.log"
        assert first["EnvironmentVariables"]["PATH"] == "/usr/local/bin:/usr/bin"

        second = _parse_plist(hour=17, minute=4, path_env="/opt/x & y/bin", log_path="/var/log/b <tx>.log")
        assert second["StartCalendarInterval"] == {"Hour": 17, "Minute": 4}
        assert second["StandardOutPath"] == "/var/log/b <tx>.log"
        assert second["StandardErrorPath"] == "/var/log/b <tx>.log"
        assert second["EnvironmentVariables"]["PATH"] == "/opt/x & y/bin"

    @pytest.mark.parametrize("binary", METACHAR_BINARIES)
    def test_render_scheduled_command_and_plist_quote_shell_metacharacters(self, binary: str) -> None:
        q = shlex.quote(binary)
        assert q != binary
        expected = f"{q} tx ingest; {q} tx maintain"
        assert scheduled_command(binary) == expected
        assert shlex.split(scheduled_command(binary))[0] == binary
        assert _parse_plist(binary=binary)["ProgramArguments"] == ["/bin/sh", "-c", expected]

    def test_render_plist_has_only_the_contract_keys(self) -> None:
        for path_env in ("/usr/local/bin:/usr/bin", "/opt/bin"):
            parsed = _parse_plist(path_env=path_env)
            assert set(parsed) - {"RunAtLoad"} == PLIST_KEYS
            assert parsed.get("RunAtLoad", False) is False
            assert "KeepAlive" not in parsed
            assert parsed["EnvironmentVariables"] == {"PATH": path_env}
            assert set(parsed["StartCalendarInterval"]) == {"Hour", "Minute"}

    def test_render_plist_hour_and_minute_are_plist_integers(self) -> None:
        xml = render_plist(binary="/usr/local/bin/bim", hour=3, minute=30, path_env="/bin", log_path="/tmp/l.log")
        interval = plistlib.loads(xml.encode("utf-8"))["StartCalendarInterval"]
        assert type(interval["Hour"]) is int
        assert type(interval["Minute"]) is int
        assert "<integer>3</integer>" in xml
        assert "<integer>30</integer>" in xml
        assert "<real>" not in xml

    @pytest.mark.parametrize(("hour", "minute"), [(0, 0), (23, 59), (0, 59), (23, 0)])
    def test_render_plist_accepts_boundary_hour_and_minute(self, hour: int, minute: int) -> None:
        parsed = _parse_plist(hour=hour, minute=minute)
        assert parsed["StartCalendarInterval"] == {"Hour": hour, "Minute": minute}

    @pytest.mark.parametrize(("hour", "minute"), [(24, 0), (-1, 0), (0, 60), (0, -1)])
    def test_render_plist_rejects_out_of_range_hour_or_minute(self, hour: int, minute: int) -> None:
        with pytest.raises(ValueError):
            _parse_plist(hour=hour, minute=minute)


class TestCronRender:
    def test_render_cron_marker_constant_is_exact(self) -> None:
        assert MANAGED_MARKER == "# bim-tx-managed"

    def test_render_cron_fragment_is_three_lines_with_trailing_newline(self) -> None:
        fragment = _cron()
        assert fragment.endswith("\n")
        assert not fragment.endswith("\n\n")
        lines = fragment.split("\n")
        assert len(lines) == 4
        assert lines[3] == ""
        assert lines[0] == "# bim-tx-managed begin"
        assert lines[2] == "# bim-tx-managed end"
        assert lines[0].startswith(MANAGED_MARKER)
        assert lines[2].startswith(MANAGED_MARKER)
        assert "bim-tx-managed" not in lines[1]

    def test_render_cron_entry_exact_text(self) -> None:
        entry = _cron().split("\n")[1]
        assert entry == (
            "15 5 * * * { PATH=/usr/local/bin:/bin /usr/local/bin/bim tx ingest; "
            "PATH=/usr/local/bin:/bin /usr/local/bin/bim tx maintain; } >> /var/log/bim-tx.log 2>&1"
        )
        assert "&&" not in entry

    def test_render_cron_entry_tracks_each_argument(self) -> None:
        entry = _cron(
            binary="/opt/homebrew/bin/bim",
            hour=23,
            minute=7,
            path_env="/opt/homebrew/bin:/usr/bin:/bin",
            log_path="/home/u/.local/state/tx.log",
        ).split("\n")[1]
        assert entry == (
            "7 23 * * * { PATH=/opt/homebrew/bin:/usr/bin:/bin /opt/homebrew/bin/bim tx ingest; "
            "PATH=/opt/homebrew/bin:/usr/bin:/bin /opt/homebrew/bin/bim tx maintain; } "
            ">> /home/u/.local/state/tx.log 2>&1"
        )

    @pytest.mark.parametrize(
        ("hour", "minute", "prefix"),
        [(0, 0, "0 0 * * * "), (23, 59, "59 23 * * * "), (9, 5, "5 9 * * * "), (0, 59, "59 0 * * * ")],
    )
    def test_render_cron_fields_are_minute_first_and_unpadded(self, hour: int, minute: int, prefix: str) -> None:
        entry = _cron(hour=hour, minute=minute).split("\n")[1]
        assert entry.startswith(prefix + "{ PATH=")

    def test_render_cron_quotes_binary_path_and_log_with_spaces(self) -> None:
        entry = _cron(
            binary="/opt/my tools/bim",
            path_env="/opt/my tools:/usr/bin",
            log_path="/var/log/bim tx.log",
        ).split("\n")[1]
        assert entry == (
            "15 5 * * * { PATH='/opt/my tools:/usr/bin' '/opt/my tools/bim' tx ingest; "
            "PATH='/opt/my tools:/usr/bin' '/opt/my tools/bim' tx maintain; } >> '/var/log/bim tx.log' 2>&1"
        )

    def test_render_cron_quotes_shell_metacharacters_in_binary(self) -> None:
        entry = _cron(binary=ODD_BINARY).split("\n")[1]
        assert entry == (
            f"15 5 * * * {{ PATH=/usr/local/bin:/bin {ODD_BINARY_QUOTED} tx ingest; "
            f"PATH=/usr/local/bin:/bin {ODD_BINARY_QUOTED} tx maintain; }} >> /var/log/bim-tx.log 2>&1"
        )

    @pytest.mark.parametrize("binary", METACHAR_BINARIES)
    def test_render_cron_quotes_shell_metacharacters_in_every_binary(self, binary: str) -> None:
        q = shlex.quote(binary)
        assert q != binary
        entry = _cron(binary=binary).split("\n")[1]
        assert entry == (
            f"15 5 * * * {{ PATH=/usr/local/bin:/bin {q} tx ingest; "
            f"PATH=/usr/local/bin:/bin {q} tx maintain; }} >> /var/log/bim-tx.log 2>&1"
        )

    @pytest.mark.parametrize(
        ("path_env", "log_path"),
        [("/opt/a;b:/usr/bin", "/var/log/$USER.log"), ("/opt/$X/bin:/bin", "/var/log/a;rm.log")],
    )
    def test_render_cron_quotes_metacharacters_in_path_and_log(self, path_env: str, log_path: str) -> None:
        qp, ql = shlex.quote(path_env), shlex.quote(log_path)
        assert qp != path_env
        assert ql != log_path
        entry = _cron(path_env=path_env, log_path=log_path).split("\n")[1]
        assert entry == (
            f"15 5 * * * {{ PATH={qp} /usr/local/bin/bim tx ingest; "
            f"PATH={qp} /usr/local/bin/bim tx maintain; }} >> {ql} 2>&1"
        )

    @pytest.mark.parametrize("field", ["binary", "path_env", "log_path"])
    @pytest.mark.parametrize(
        "value", ["/opt/50%/x", "/opt/x%", "%/opt/x", "%"], ids=["middle", "end", "start", "alone"]
    )
    def test_render_cron_refuses_percent_sign(self, field: str, value: str) -> None:
        with pytest.raises(ValueError):
            _cron(**{field: value})
        assert _cron(**{field: value.replace("%", "p")}).count("\n") == 3

    @pytest.mark.parametrize(("hour", "minute"), [(24, 0), (-1, 0), (0, 60), (0, -1)])
    def test_render_cron_rejects_out_of_range_hour_or_minute(self, hour: int, minute: int) -> None:
        with pytest.raises(ValueError):
            _cron(hour=hour, minute=minute)


class TestCronEntryRedirectsBothCommands:
    """Regression for review finding: the Linux entry must retain ingest output too."""

    def test_cron_entry_captures_both_ingest_and_maintain_output_in_the_log(self, tmp_path: Path) -> None:
        bim = tmp_path / "bim"
        bim.write_text('#!/bin/sh\nif [ "$2" = "ingest" ]; then echo INGEST-OUT; else echo MAINTAIN-OUT; fi\n')
        bim.chmod(0o755)
        log = tmp_path / "tx.log"

        entry = render_cron_line(binary=str(bim), hour=5, minute=15, path_env="/usr/bin:/bin", log_path=str(log)).split(
            "\n"
        )[1]
        command = entry.split("* * * ", 1)[1]
        done = subprocess.run(["/bin/sh", "-c", command], capture_output=True, text=True, timeout=5)

        assert done.returncode == 0
        contents = log.read_text() if log.exists() else ""
        assert "MAINTAIN-OUT" in contents
        assert "INGEST-OUT" in contents
