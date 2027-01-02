from __future__ import annotations

import os
import subprocess

import pytest

from sysup.config import applicable_commands, load_config


def _plan_names(platform: str, mocker) -> list[str]:
    mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
    mocker.patch("sysup.config.sys.platform", platform)
    # Every candidate binary resolves, so the plan is the full host set.
    mocker.patch("sysup.config.shutil.which", side_effect=lambda name: "/usr/local/bin/" + name)
    cfg = load_config()
    return [name for name, _ in applicable_commands(cfg)]


class TestDefaultConfigEquivalence:
    def test_darwin_plan_matches_old_sysup_mac(self, mocker) -> None:
        """Zero-config darwin plan == today's `sysup mac` plus the former
        standalone `sysup nvim`: brew, npm-check, pip (python-packages),
        uv-tool-python, uv,
        helm, mise — mise last among the tool managers — then pipx-python
        (needs mise's new global python), then nvim (mason)."""
        names = _plan_names("darwin", mocker)
        assert names == [
            "brew",
            "npm-check",
            "python-packages",
            "uv-tool-python",
            "uv",
            "helm",
            "rustup",
            "mise",
            "pipx-python",
            "nvim",
            "obsidian-plugins",
            "herdr-mods",
        ]
        assert names.index("rustup") < names.index("mise") < names.index("pipx-python") < names.index("nvim")

    def test_linux_plan_matches_old_sysup_wsl(self, mocker) -> None:
        """Zero-config linux plan == today's `sysup wsl` (apt then snap) plus the
        former standalone `sysup nvim`, which had no platform guard."""
        names = _plan_names("linux", mocker)
        assert names == ["apt", "snap", "nvim"]

    def test_nvim_is_a_cross_platform_mason_capability(self, mocker) -> None:
        """The former standalone `sysup nvim` is restored as a `use: nvim-mason`
        entry with no `os` guard (only `check: nvim`), so it applies on any host
        where nvim resolves — matching the old subcommand's behaviour."""
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        nvim = cfg.commands["nvim"]
        assert nvim.use == "nvim-mason"
        assert nvim.when.os is None
        assert nvim.when.check == "nvim"

    def test_darwin_does_not_include_linux_entries(self, mocker) -> None:
        names = _plan_names("darwin", mocker)
        assert "apt" not in names
        assert "snap" not in names

    def test_linux_does_not_include_darwin_entries(self, mocker) -> None:
        names = _plan_names("linux", mocker)
        for mac_entry in ("brew", "npm-check", "python-packages", "uv-tool-python", "uv", "helm", "rustup", "mise"):
            assert mac_entry not in names

    def test_uv_tool_python_runs_before_unchanged_uv_upgrades(self, mocker) -> None:
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        entry = cfg.commands["uv-tool-python"]
        assert entry.order == 35
        assert entry.when.os == "darwin"
        assert entry.when.check == "uv"
        assert entry.use == "uv-tool-python"
        uv = cfg.commands["uv"]
        assert uv.order == 40
        assert [s.label for s in uv.steps] == ["uv python upgrade", "uv tool upgrade --all"]

    def test_pip_runs_between_npm_check_and_uv_on_darwin(self, mocker) -> None:
        """1.4: the former mac->pip in-code delegation is now an independent entry
        ordered between npm-check and uv."""
        names = _plan_names("darwin", mocker)
        assert names.index("npm-check") < names.index("python-packages") < names.index("uv")

    def test_default_primes_sudo(self, mocker) -> None:
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        assert cfg.prime == ("sudo-prime",)

    def test_brew_is_a_run_entry_with_early_abort_sequence(self, mocker) -> None:
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        assert [s.label for s in cfg.commands["brew"].steps] == [
            "brew update",
            "brew upgrade --formula --quiet --no-ask",
            "HOMEBREW_NO_UPGRADE_AUTO_UPDATES_CASKS=1 brew upgrade --cask --quiet --no-ask",
            "brew cleanup",
        ]

    def test_brew_upgrade_leaves_self_updating_casks_alone(self, mocker) -> None:
        """Casks that update themselves (browsers, editors) are skipped by
        `brew upgrade` through Homebrew's own switch, set as a shell prefix on
        the cask step only."""
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        update, formulae, casks, cleanup = cfg.commands["brew"].steps
        assert casks.label.startswith("HOMEBREW_NO_UPGRADE_AUTO_UPDATES_CASKS=1 brew upgrade --cask")
        assert "HOMEBREW_NO_UPGRADE_AUTO_UPDATES_CASKS" not in update.label + formulae.label + cleanup.label

    def test_bundled_steps_are_shell_lines(self, mocker) -> None:
        """The bundled default shows the preferred spelling: every step is one
        `bash -eo pipefail -c` line, never an argv array."""
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        for name, command in cfg.commands.items():
            for step in command.steps or ():
                assert step.argv[:4] == ("bash", "-eo", "pipefail", "-c"), name

    def test_mise_self_update_never_waits_for_a_prompt(self, mocker) -> None:
        """sysup captures mise's output, so a confirmation prompt can never be
        answered and the step fails with "self-update cancelled"."""
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        assert cfg.commands["mise"].steps[0].label == "mise self-update --yes"

    @pytest.mark.parametrize(("has_dotfiles", "dot_exit"), [(False, 0), (True, 0), (True, 7)])
    def test_mise_pulls_dotfiles_first_and_stops_on_pull_failure(
        self, mocker, tmp_path, has_dotfiles, dot_exit
    ) -> None:
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        _, pull, upgrade = cfg.commands["mise"].steps
        assert upgrade.label == "mise upgrade --global"
        root = tmp_path / "host with spaces"
        root.mkdir()
        if has_dotfiles:
            (root / ".buvis").mkdir()
        dot = tmp_path / "dot"
        dot.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*"\nexit {dot_exit}\n')
        dot.chmod(0o755)
        env = {**os.environ, "DOTFILES_ROOT": str(root), "PATH": f"{tmp_path}{os.pathsep}{os.defpath}"}

        result = subprocess.run(pull.argv, env=env, capture_output=True, text=True, check=False)

        assert result.stdout.splitlines() == (["pull --skip-mise"] if has_dotfiles else [])
        assert result.returncode == dot_exit
        assert not cfg.commands["mise"].continue_on_error

    def test_rustup_updates_before_mise_builds_cargo_tools(self, mocker) -> None:
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        entry = cfg.commands["rustup"]
        assert [s.label for s in entry.steps] == ["rustup update"]
        assert entry.when.check == "rustup"
        assert entry.order < cfg.commands["mise"].order

    def test_herdr_mods_skips_without_hmod_or_window_and_runs_after_mise(self, mocker) -> None:
        """hmod updates Herdr app mods, but only where the shim exists and the
        window is open (`herdr-app check` needs it); bun comes from mise, so the
        step sorts after `mise upgrade`."""
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        entry = cfg.commands["herdr-mods"]
        assert entry.when.os == "darwin"
        assert entry.when.check == "herdr-app"
        assert entry.order > cfg.commands["mise"].order
        (step,) = entry.steps
        assert '[ -x "$hmod" ] || { echo "hmod not installed, skipping"; exit 0; }' in step.label
        assert "herdr-app status >/dev/null 2>&1 ||" in step.label
        assert step.label.rstrip().endswith('"$hmod" update --all')

    def test_npm_check_is_interactive(self, mocker) -> None:
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        assert cfg.commands["npm-check"].interactive is True

    def test_only_the_brew_cask_step_needs_sudo(self, mocker) -> None:
        """Homebrew resets the sudo ticket before a cask's sudo call, so only the
        cask step is sudo-marked: it runs on the terminal where the prompt shows,
        and a run without elevation skips it while formulae still upgrade."""
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        brew = cfg.commands["brew"]
        assert brew.sudo is False
        assert brew.interactive is False
        assert [s.sudo for s in brew.steps] == [False, False, True, False]

    def test_default_elevation_is_auto(self, mocker) -> None:
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        assert load_config().elevation == "auto"

    def test_apt_invokes_sudo_in_every_step(self, mocker) -> None:
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        assert [s.label for s in cfg.commands["apt"].steps] == [
            "sudo apt update",
            "sudo apt upgrade -y",
            "sudo apt autoremove -y",
        ]

    def test_apt_and_snap_do_not_set_sudo_flag(self, mocker) -> None:
        """apt/snap invoke sudo inside their steps, not via the flag — the flag stays default."""
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        assert cfg.commands["apt"].sudo is False
        assert cfg.commands["snap"].sudo is False


class TestDefaultExpiryTemplate:
    def test_gh_agent_template_is_disabled_and_has_no_probe(self, mocker) -> None:
        """The bundled gh-agent item ships disabled with no probe, so it adds no
        command and loads without the enabled-item required-input rule firing."""
        mocker.patch("sysup.config.ConfigurationLoader.find_config_files_ranked", return_value=[])
        cfg = load_config()
        item = cfg.expiry["gh-agent"]
        assert item.enabled is False
        assert item.use == "gh-token-expiry"
        assert item.with_ == {"config_dir": "~/.config/gh-agent"}
        assert "probe" not in item.with_
        assert item.refresh is not None
        assert item.refresh.commands[0].stdin == "secret"
        assert item.refresh.commands[0].label == "gh auth login --hostname github.com --with-token --insecure-storage"
        assert "gh-agent" not in cfg.commands
