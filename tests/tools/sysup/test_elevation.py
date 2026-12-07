"""Issue 319: unattended runs and the machine-local `elevation: never` policy."""

from __future__ import annotations

import subprocess
import sys
import textwrap
from datetime import datetime, timezone
from typing import TYPE_CHECKING

import pytest

from sysup.attention import exit_code, fold_results
from sysup.capabilities.sudo import SudoPrime
from sysup.cli import cli
from sysup.config import SysupConfig, load_config
from sysup.runner import Runner, _run

if TYPE_CHECKING:
    from pathlib import Path

    from click.testing import CliRunner

_NOW = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
_CASKS = "brew upgrade --cask"


def _cfg(commands: dict[str, dict[str, object]], *, elevation: str = "auto") -> SysupConfig:
    return SysupConfig.model_validate({"elevation": elevation, "commands": commands, "prime": ["sudo-prime"]})


def _brew() -> dict[str, object]:
    return {
        "order": 10,
        "steps": [
            "brew update",
            "brew upgrade --formula",
            {"argv": _CASKS, "sudo": True},
            "brew cleanup",
        ],
    }


@pytest.fixture
def tty_host(mocker):
    """A terminal is attached, every binary resolves, and priming is observable."""
    mocker.patch("sysup.runner.sys.stdin.isatty", return_value=True)
    mocker.patch("sysup.runner.shutil.which", side_effect=lambda name: "/bin/" + name)
    prime = mocker.MagicMock(spec=SudoPrime)
    prime.prime.return_value = lambda: None
    mocker.patch.dict("sysup.runner.CAPABILITIES", {"sudo-prime": prime})
    spawn = mocker.patch(
        "sysup.runner._run",
        side_effect=lambda argv, **_: subprocess.CompletedProcess(argv, 0, "", ""),
    )
    return prime, spawn


def _spawned(spawn) -> list[str]:
    return [call.args[0][-1] for call in spawn.call_args_list]


class TestUnattendedRunWithATerminal:
    def test_never_primes_sudo_even_with_a_tty(self, tty_host) -> None:
        prime, _ = tty_host
        cfg = _cfg({"brew": _brew()})

        list(Runner(cfg, unattended=True).run([("brew", cfg.commands["brew"])]))

        prime.prime.assert_not_called()

    def test_skips_sudo_and_terminal_entries_and_runs_the_rest(self, tty_host) -> None:
        _, spawn = tty_host
        cfg = _cfg(
            {
                "vpn": {"order": 1, "sudo": True, "steps": ["work-vpn-refresh"]},
                "npm-check": {"order": 2, "interactive": True, "steps": ["npm-check -gu"]},
                "apt": {"order": 3, "steps": ["sudo apt update"]},
                "herdr-mods": {"order": 4, "steps": ["hmod update --all"]},
            }
        )
        plan = sorted(cfg.commands.items(), key=lambda item: item[1].order)

        results = {r.command: r for r in Runner(cfg, unattended=True).run(plan)}

        assert _spawned(spawn) == ["hmod update --all"]
        assert results["vpn"].status == "skipped"
        assert "needs sudo (unattended run)" in results["vpn"].message
        assert results["npm-check"].status == "skipped"
        assert "needs a terminal" in results["npm-check"].message
        assert results["apt"].status == "skipped"
        assert results["herdr-mods"].status == "ok"
        assert exit_code(list(results.values())) == 0

    def test_skips_sudo_called_by_absolute_path(self, tty_host) -> None:
        _, spawn = tty_host
        cfg = _cfg({"os": {"steps": ["/usr/bin/sudo softwareupdate -i -a", "brew doctor"]}})

        (result,) = Runner(cfg, unattended=True).run([("os", cfg.commands["os"])])

        assert _spawned(spawn) == ["brew doctor"]
        assert result.status == "skipped"

    def test_capability_children_run_off_the_terminal(self, tty_host, mocker) -> None:
        seen: list[dict[str, object]] = []
        spawn = mocker.patch(
            "sysup.capabilities.helm.subprocess.run",
            side_effect=lambda argv, **kwargs: seen.append(kwargs) or subprocess.CompletedProcess(argv, 0, "[]", ""),
        )
        cfg = _cfg({"helm": {"use": "helm-repo-update"}})

        list(Runner(cfg, unattended=True).run([("helm", cfg.commands["helm"])]))
        list(Runner(cfg).run([("helm", cfg.commands["helm"])]))

        assert spawn.call_count == 2
        assert seen[0]["stdin"] is subprocess.DEVNULL
        assert seen[0]["start_new_session"] is True
        assert "start_new_session" not in seen[1]  # attended runs keep the terminal

    def test_captured_steps_run_detached_from_the_terminal(self, tty_host) -> None:
        _, spawn = tty_host
        cfg = _cfg({"uv": {"steps": ["uv tool upgrade --all"]}})

        list(Runner(cfg, unattended=True).run([("uv", cfg.commands["uv"])]))

        assert spawn.call_args.kwargs["detach"] is True

    def test_attended_run_keeps_the_terminal_and_primes(self, tty_host) -> None:
        prime, spawn = tty_host
        cfg = _cfg({"brew": _brew()})

        list(Runner(cfg).run([("brew", cfg.commands["brew"])]))

        prime.prime.assert_called_once()
        assert _CASKS in _spawned(spawn)
        cask_call = next(c for c in spawn.call_args_list if c.args[0][-1] == _CASKS)
        assert "capture_output" not in cask_call.kwargs  # the sudo prompt stays visible


class TestHostWithSudoProhibited:
    def test_attended_run_on_a_tty_neither_primes_nor_runs_sudo_steps(self, tty_host) -> None:
        prime, spawn = tty_host
        cfg = _cfg({"brew": _brew(), "apt": {"order": 20, "steps": ["sudo apt update"]}}, elevation="never")
        plan = [("brew", cfg.commands["brew"]), ("apt", cfg.commands["apt"])]

        results = list(Runner(cfg).run(plan))

        prime.prime.assert_not_called()
        assert _spawned(spawn) == ["brew update", "brew upgrade --formula", "brew cleanup"]
        assert all(call.kwargs["detach"] is True for call in spawn.call_args_list)
        assert [r.status for r in results] == ["skipped", "skipped"]
        assert "needs sudo (elevation: never)" in results[1].message

    def test_attended_run_still_runs_interactive_entries(self, tty_host) -> None:
        _, spawn = tty_host
        cfg = _cfg({"npm-check": {"interactive": True, "steps": ["npm-check -gu"]}}, elevation="never")

        list(Runner(cfg).run([("npm-check", cfg.commands["npm-check"])]))

        assert _spawned(spawn) == ["npm-check -gu"]


class TestMixedPlan:
    def test_unprivileged_work_continues_after_an_elevated_step_is_skipped(self, tty_host) -> None:
        _, spawn = tty_host
        cfg = _cfg({"brew": _brew(), "mise": {"order": 20, "steps": ["mise upgrade"]}})
        plan = [("brew", cfg.commands["brew"]), ("mise", cfg.commands["mise"])]

        results = list(Runner(cfg, unattended=True).run(plan))

        assert _spawned(spawn) == ["brew update", "brew upgrade --formula", "brew cleanup", "mise upgrade"]
        brew, mise = results
        assert brew.status == "skipped"
        assert "other steps ran" in brew.message
        assert _CASKS in brew.message
        assert mise.status == "ok"

    def test_a_skip_never_hides_a_failure_in_the_same_entry(self, tty_host) -> None:
        _, spawn = tty_host
        spawn.side_effect = lambda argv, **_: subprocess.CompletedProcess(
            argv, 1 if argv[-1] == "brew cleanup" else 0, "", "cleanup broke"
        )
        cfg = _cfg({"brew": _brew()})

        (brew,) = Runner(cfg, unattended=True).run([("brew", cfg.commands["brew"])])

        assert brew.status == "failed"
        assert "cleanup broke" in brew.message
        assert _CASKS in brew.message

    def test_skip_keeps_old_attention_and_a_later_failure_still_shows(self, tty_host) -> None:
        _, spawn = tty_host
        spawn.side_effect = lambda argv, **_: subprocess.CompletedProcess(
            argv, 1 if argv[-1] == "hmod update --all" else 0, "", "mod needs review"
        )
        cfg = _cfg({"brew": _brew(), "herdr-mods": {"order": 78, "steps": ["hmod update --all"]}})
        plan = [("brew", cfg.commands["brew"]), ("herdr-mods", cfg.commands["herdr-mods"])]
        earlier = {
            "brew": {
                "kind": "command",
                "status": "failed",
                "details": ["brew failed: a cask broke"],
                "first_seen": "2026-11-30T08:00:00+00:00",
                "last_checked": "2026-11-30T08:00:00+00:00",
                "notified": True,
            }
        }

        results = list(Runner(cfg, unattended=True).run(plan))
        entries = fold_results(earlier, {"brew", "herdr-mods"}, results, _NOW)

        assert entries["brew"] == earlier["brew"]
        assert entries["herdr-mods"]["status"] == "failed"
        assert entries["herdr-mods"]["details"] == ["herdr-mods failed: mod needs review"]
        assert exit_code(results) == 1


class TestMachineLocalPolicy:
    @staticmethod
    def _layers(tmp_path: Path) -> list[Path]:
        shared = tmp_path / "config" / "buvis-sysup.yaml"
        local = tmp_path / "local" / "buvis-sysup.yaml"
        shared.parent.mkdir()
        local.parent.mkdir()
        shared.write_text(
            textwrap.dedent(
                """
                commands:
                  vpn:
                    order: 1
                    steps:
                      - sudo work-vpn-refresh
                  mods:
                    order: 2
                    steps:
                      - hmod update --all
                """
            ),
            encoding="utf-8",
        )
        local.write_text("elevation: never\n", encoding="utf-8")
        return [shared, local]

    def test_local_layer_sets_the_policy_over_the_shared_one(self, mocker, tmp_path: Path) -> None:
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=self._layers(tmp_path))

        cfg = load_config()

        assert cfg.elevation == "never"
        assert {"vpn", "mods"} <= set(cfg.commands)

    @pytest.mark.parametrize("args", [[], ["--unattended"]], ids=["manual", "shell-hook"])
    def test_policy_applies_to_both_entry_points(
        self, runner: CliRunner, mocker, tmp_path: Path, tty_host, args: list[str]
    ) -> None:
        prime, spawn = tty_host
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=self._layers(tmp_path))
        mocker.patch("sysup.config.sys.platform", "linux")
        # One `shutil` serves config and runner: only our step's binaries resolve,
        # so no bundled entry applies.
        mocker.patch("shutil.which", side_effect=lambda name: f"/bin/{name}" if name in ("bash", "hmod") else None)

        result = runner.invoke(cli, args)

        assert result.exit_code == 0, result.output
        prime.prime.assert_not_called()
        assert _spawned(spawn) == ["hmod update --all"]
        assert "vpn skipped" in result.output


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX sessions only")
class TestDetachedSpawn:
    def test_child_has_no_terminal_and_empty_stdin(self) -> None:
        probe = (
            "import os, sys\n"
            "try:\n"
            "    os.close(os.open('/dev/tty', os.O_RDWR))\n"
            "    tty = 'tty'\n"
            "except OSError:\n"
            "    tty = 'none'\n"
            "print(tty, repr(sys.stdin.read()), os.getsid(0) == os.getpid())\n"
        )

        proc = _run([sys.executable, "-c", probe], capture_output=True, text=True, detach=True)

        assert proc.stdout.split() == ["none", "''", "True"]
