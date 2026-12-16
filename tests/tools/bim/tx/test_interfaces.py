"""The shared ``bim tx`` command composition and its CLI wiring.

``build_tx_command`` (``bim.dependencies``) owns every status, validate, ingest
and maintain command construction; the CLI, action handlers and TUI call it.
Command classes are replaced by recording subclasses whose ``execute`` returns
a canned result, the tx backend builder by a fake (no LLM is ever called), and
the schedule installer's subprocess seam ``_run`` by a recording host.
``HOME`` and ``XDG_STATE_HOME`` point under ``tmp_path`` (the package conftest).
"""

from __future__ import annotations

import datetime as dt
import importlib
import inspect
import json
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import bim.dependencies
import pytest
from bim.cli import cli
from bim.commands.tx.ingest import CommandTxIngest, IngestLimits
from bim.commands.tx.maintain import CommandTxMaintain
from bim.commands.tx.schedule import CommandTxScheduleStatus
from bim.commands.tx.shared.git import tx_identity
from bim.commands.tx.shared.schedule import installer
from bim.commands.tx.status import CommandTxStatus
from bim.commands.tx.validate import CommandTxValidate
from bim.dependencies import build_tx_command, get_tiromex_paths, get_tx_backend
from bim.settings import BimSettings
from bim.shared.llm import LLMConfigError
from buvis.pybase.result import CommandResult
from click.testing import CliRunner, Result

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxVault

MAINTAIN = ("bim.commands.tx.maintain", "CommandTxMaintain")
INGEST = ("bim.commands.tx.ingest", "CommandTxIngest")
STATUS = ("bim.commands.tx.status", "CommandTxStatus")
VALIDATE = ("bim.commands.tx.validate", "CommandTxValidate")
NEVER = "maintenance has never run"


# ---------------------------------------------------------------- helpers


def _invoke(*args: str) -> Result:
    return CliRunner().invoke(cli, list(args), catch_exceptions=False)


def _flat(text: str) -> str:
    """Drop all whitespace, so Rich line wrapping cannot hide a match."""
    return "".join(text.split())


def _listed(help_text: str) -> list[str]:
    return [line.split()[0] for line in help_text.splitlines() if line.startswith("  ") and line.split()]


def _value_error(call: Callable[[], object]) -> str:
    """Run ``call``; return the message of the ``ValueError`` it must raise."""
    try:
        call()
    except ValueError as exc:
        return str(exc)
    raise AssertionError("expected a ValueError")


def _command_backend(*, unattended: bool) -> dict[str, Any]:
    return {"kind": "command", "argv": ["/bin/false"], "unattended": unattended}


def _settings(*, tx: dict[str, Any] | None = None, llm: dict[str, Any] | None = None, **extra: Any) -> BimSettings:
    return BimSettings(tx=tx or {}, llm=llm or {}, **extra)


def _configure(vault: TxVault, **config: Any) -> None:
    """Write ``buvis-bim.yaml`` (JSON is valid YAML) into the isolated config dir."""
    (vault.config_dir / "buvis-bim.yaml").write_text(json.dumps(config), encoding="utf-8")


@dataclass
class Built:
    """Every construction of one command class, as bound arguments, and the canned result."""

    calls: list[dict[str, Any]] = field(default_factory=list)
    result: CommandResult = field(default_factory=lambda: CommandResult(success=True, output="ok"))


def _record(monkeypatch: pytest.MonkeyPatch, target: tuple[str, str]) -> Built:
    """Replace a command class with a subclass that records its arguments and returns ``Built.result``."""
    module_name, class_name = target
    module = importlib.import_module(module_name)
    real: Any = getattr(module, class_name)
    signature = inspect.signature(real)
    built = Built()

    class Recording(real):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            built.calls.append(dict(bound.arguments))
            super().__init__(*args, **kwargs)

        def execute(self) -> CommandResult:
            return built.result

    monkeypatch.setattr(module, class_name, Recording)
    monkeypatch.setattr(bim.dependencies, class_name, Recording, raising=False)
    return built


@dataclass(frozen=True)
class FakeBackend:
    name: str


def _fake_backends(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace the tx backend builder; return the list of names it was asked for."""
    asked: list[str] = []

    def fake(settings: BimSettings, name: str | None = None) -> FakeBackend:
        chosen = name or settings.tx.backend
        asked.append(chosen)
        return FakeBackend(chosen)

    monkeypatch.setattr(bim.dependencies, "get_tx_backend", fake)
    return asked


class FakeHost:
    """Record every installer ``_run`` call and answer like a host with launchd."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.loaded = False

    def run(self, args: Any, *, check: bool, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
        argv = [str(a) for a in args]
        self.calls.append(argv)
        rc = 0
        if argv[:2] == ["launchctl", "bootstrap"]:
            self.loaded = True
        elif argv[:2] == ["launchctl", "bootout"]:
            rc, self.loaded = (0 if self.loaded else 3), False
        elif argv[:2] == ["launchctl", "print"]:
            rc = 0 if self.loaded else 113
        elif argv[0] != "launchctl":
            raise AssertionError(f"unexpected command {argv}")
        if check and rc != 0:
            raise subprocess.CalledProcessError(rc, argv)
        return subprocess.CompletedProcess(args=argv, returncode=rc, stdout="", stderr="")


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> FakeHost:
    fake = FakeHost()
    monkeypatch.setattr(installer, "_run", fake.run)
    monkeypatch.setattr(os, "getuid", lambda: 501, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    return fake


def _plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / "net.buvis.bim.tx.plist"


def _roots(mirrors: Any) -> dict[str, Path | None]:
    """Return a comparable view of a ``MirrorRoots`` (it has no ``__eq__``)."""
    return {name: mirrors.root_path(name) for name in mirrors.names()}


def _mirror_dirs(tmp_path: Path) -> dict[str, str]:
    """Create two mirror root directories; return the ``mirrors`` setting for them."""
    mirrors = {"git": tmp_path / "mirror-git", "web": tmp_path / "mirror-web"}
    for path in mirrors.values():
        path.mkdir()
    return {name: str(path) for name, path in mirrors.items()}


def _write_stale_state(vault: TxVault) -> None:
    """Record a last maintain run 40 days ago, so a staleness warning would fire."""
    stamp = (dt.datetime.now().astimezone() - dt.timedelta(days=40)).isoformat()
    state_file = vault.state_home / "bim" / "tx" / "state.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({"last_maintain": stamp}), encoding="utf-8")


def _spy_build(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Wrap ``build_tx_command``; return the list of verbs it was called with."""
    verbs: list[str] = []
    real = bim.dependencies.build_tx_command

    def spy(verb: str, settings: BimSettings, args: Any) -> Any:
        verbs.append(verb)
        return real(verb, settings, args)

    monkeypatch.setattr(bim.dependencies, "build_tx_command", spy)
    return verbs


# ------------------------------------------------------- build_tx_command


class TestBuildTxCommandVerbs:
    @pytest.mark.parametrize(
        ("verb", "args", "cls"),
        [
            ("status", {}, CommandTxStatus),
            ("validate", {}, CommandTxValidate),
            ("ingest", {"dry_run": True}, CommandTxIngest),
            ("maintain", {"dry_run": True}, CommandTxMaintain),
        ],
    )
    def test_build_tx_command_each_verb_builds_its_command_and_execute_returns_a_result(
        self, verb: str, args: dict[str, Any], cls: type
    ) -> None:
        command = build_tx_command(verb, _settings(), args)

        assert not isinstance(command, CommandResult)
        assert isinstance(command, cls)
        assert isinstance(command.execute(), CommandResult)

    @pytest.mark.parametrize("verb", ["new", "export-claims", "", "Status", "maintains", "validat"])
    def test_build_tx_command_unknown_verb_raises_value_error(self, verb: str) -> None:
        message = _value_error(lambda: build_tx_command(verb, _settings(), {}))

        assert isinstance(message, str)

    @pytest.mark.parametrize("verb", ["new", "bogus"])
    def test_build_tx_command_unknown_verb_raises_even_with_a_bad_folder_setting(self, verb: str) -> None:
        settings = _settings(tiromex_folder="../tiromex")

        message = _value_error(lambda: build_tx_command(verb, settings, {}))

        assert isinstance(message, str)

    def test_build_tx_command_is_typed_by_the_tx_command_protocol(self) -> None:
        protocol = bim.dependencies.TxCommand

        assert isinstance(protocol, type)
        assert getattr(protocol, "_is_protocol", False) is True
        assert callable(getattr(protocol, "execute", None))
        annotation = str(inspect.signature(build_tx_command).return_annotation)
        assert "TxCommand" in annotation
        assert "CommandResult" in annotation

    @pytest.mark.parametrize("verb", ["status", "validate", "ingest", "maintain"])
    @pytest.mark.parametrize("folder", ["../tiromex", "a/b"])
    def test_build_tx_command_bad_folder_setting_returns_failed_result_with_its_message(
        self, verb: str, folder: str
    ) -> None:
        settings = _settings(tiromex_folder=folder)
        expected = _value_error(lambda: get_tiromex_paths(settings))

        result = build_tx_command(verb, settings, {"dry_run": True} if verb in {"ingest", "maintain"} else {})

        assert isinstance(result, CommandResult)
        assert result.success is False
        assert result.error == expected


class TestBuildTxCommandStatusValidate:
    TX = {
        "maintenance_window_days": 11,
        "prune_window_days": 45,
        "pruning_enabled": True,
        "mirror_settle_minutes": 6,
        "max_sources_per_run": 9,
        "max_zettel_body_lines": 33,
    }

    def test_build_tx_command_status_takes_every_tx_setting_and_the_mirrors(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        built = _record(monkeypatch, STATUS)
        settings = _settings(tx=self.TX, mirrors=_mirror_dirs(tmp_path))

        command = build_tx_command("status", settings, {})

        assert not isinstance(command, CommandResult)
        [call] = built.calls
        assert call["paths"] == get_tiromex_paths(settings)
        assert call["maintenance_window_days"] == 11
        assert call["prune_window_days"] == 45
        assert call["pruning_enabled"] is True
        assert call["settle_minutes"] == 6
        assert call["max_sources"] == 9
        assert _roots(call["mirrors"]) == {"git": tmp_path / "mirror-git", "web": tmp_path / "mirror-web"}

    @pytest.mark.parametrize(("args", "as_json"), [({"json": True}, True), ({}, False)])
    def test_build_tx_command_validate_takes_body_lines_json_and_mirrors(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, args: dict[str, Any], as_json: bool
    ) -> None:
        built = _record(monkeypatch, VALIDATE)
        settings = _settings(tx=self.TX, mirrors=_mirror_dirs(tmp_path))

        command = build_tx_command("validate", settings, args)

        assert not isinstance(command, CommandResult)
        [call] = built.calls
        assert call["paths"] == get_tiromex_paths(settings)
        assert call["max_body_lines"] == 33
        assert call["as_json"] is as_json
        assert _roots(call["mirrors"]) == {"git": tmp_path / "mirror-git", "web": tmp_path / "mirror-web"}


class TestBuildTxCommandMaintain:
    @pytest.mark.parametrize(
        ("tx", "dry_run"),
        [
            ({"prune_window_days": 30, "pruning_enabled": False, "max_zettel_body_lines": 40}, True),
            (
                {
                    "prune_window_days": 90,
                    "pruning_enabled": True,
                    "max_zettel_body_lines": 80,
                    "git_identity_name": "x",
                },
                False,
            ),
        ],
    )
    def test_build_tx_command_maintain_takes_its_settings_and_dry_run(
        self, monkeypatch: pytest.MonkeyPatch, tx: dict[str, Any], dry_run: bool
    ) -> None:
        built = _record(monkeypatch, MAINTAIN)
        settings = _settings(tx=tx)

        command = build_tx_command("maintain", settings, {"dry_run": dry_run, "colour": "red"})

        assert not isinstance(command, CommandResult)
        assert command.execute() is built.result
        [call] = built.calls
        assert call["paths"] == get_tiromex_paths(settings)
        assert call["identity"] == tx_identity(settings.tx)
        assert call["max_body_lines"] == tx["max_zettel_body_lines"]
        assert call["prune_window_days"] == tx["prune_window_days"]
        assert call["pruning_enabled"] is tx["pruning_enabled"]
        assert call["dry_run"] is dry_run


class TestBuildTxCommandIngest:
    LLM = {"alpha": _command_backend(unattended=True), "beta": _command_backend(unattended=True)}
    TX = {
        "backend": "alpha",
        "max_sources_per_run": 7,
        "source_timeout_seconds": 111,
        "max_zettel_body_lines": 33,
        "mirror_settle_minutes": 4,
    }

    @pytest.mark.parametrize(
        ("args", "backend", "limits", "path"),
        [
            ({"backend": "beta", "max_sources": 3}, "beta", IngestLimits(3, 111, 33, 4), None),
            ({}, "alpha", IngestLimits(7, 111, 33, 4), None),
            (
                {"max_sources": 1, "timeout": 50, "path": Path("/m/a.md")},
                "alpha",
                IngestLimits(1, 50, 33, 4),
                "/m/a.md",
            ),
            ({"max_sources": 100, "backend": "claude", "colour": 1}, "claude", IngestLimits(100, 111, 33, 4), None),
        ],
    )
    def test_build_tx_command_ingest_selects_backend_and_limits(
        self,
        monkeypatch: pytest.MonkeyPatch,
        args: dict[str, Any],
        backend: str,
        limits: IngestLimits,
        path: str | None,
    ) -> None:
        built, asked = _record(monkeypatch, INGEST), _fake_backends(monkeypatch)

        command = build_tx_command("ingest", _settings(tx=self.TX, llm=self.LLM), args)

        assert not isinstance(command, CommandResult)
        [call] = built.calls
        assert asked == [backend]
        assert call["backend"] == FakeBackend(backend)
        assert call["limits"] == limits
        assert call["path"] == (None if path is None else Path(path))
        assert call["dry_run"] is False

    def test_build_tx_command_ingest_dry_run_builds_no_backend_even_when_unsafe(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        built = _record(monkeypatch, INGEST)
        settings = _settings(tx={"backend": "cli"}, llm={"cli": _command_backend(unattended=False)})

        command = build_tx_command("ingest", settings, {"dry_run": True})

        assert not isinstance(command, CommandResult)
        [call] = built.calls
        assert call["backend"] is None
        assert call["dry_run"] is True

    @pytest.mark.parametrize("unattended", [False, True])
    def test_build_tx_command_unsafe_backend_returns_failed_result_not_exception(
        self, monkeypatch: pytest.MonkeyPatch, unattended: bool
    ) -> None:
        built = _record(monkeypatch, INGEST)
        settings = _settings(llm={"cli": _command_backend(unattended=unattended)})

        result = build_tx_command("ingest", settings, {"backend": "cli"})

        if unattended:
            assert not isinstance(result, CommandResult)
            assert len(built.calls) == 1
            return
        with pytest.raises(LLMConfigError) as raised:
            get_tx_backend(settings, "cli")
        assert isinstance(result, CommandResult)
        assert result.success is False
        assert result.error == str(raised.value)
        assert built.calls == []


class TestBuildTxCommandValidation:
    @pytest.mark.parametrize(
        ("verb", "args"),
        [
            ("maintain", {"dry_run": "yes"}),
            ("maintain", {"dry_run": 1}),
            ("ingest", {"dry_run": 0}),
            ("ingest", {"backend": 5}),
            ("ingest", {"backend": ["alpha"]}),
            ("ingest", {"backend": "alph"}),
            ("ingest", {"backend": "alphas"}),
            ("ingest", {"backend": "claude-cli"}),
            ("ingest", {"max_sources": 0}),
            ("ingest", {"max_sources": 101}),
            ("ingest", {"max_sources": -1}),
            ("ingest", {"max_sources": True}),
            ("ingest", {"max_sources": False}),
            ("ingest", {"max_sources": 2.0}),
            ("ingest", {"max_sources": "3"}),
            ("ingest", {"dry_run": True, "backend": 5}),
            ("ingest", {"dry_run": True, "backend": "alph"}),
            ("ingest", {"dry_run": True, "max_sources": 101}),
        ],
    )
    def test_build_tx_command_rejects_bad_args_and_builds_nothing(
        self, monkeypatch: pytest.MonkeyPatch, verb: str, args: dict[str, Any]
    ) -> None:
        built = _record(monkeypatch, INGEST if verb == "ingest" else MAINTAIN)
        asked = _fake_backends(monkeypatch)
        settings = _settings(tx={"backend": "alpha"}, llm={"alpha": _command_backend(unattended=True)})

        result = build_tx_command(verb, settings, args)

        assert isinstance(result, CommandResult)
        assert result.success is False
        assert isinstance(result.error, str) and result.error.strip()
        assert asked == []
        assert built.calls == []


# ---------------------------------------------------------- CLI: maintain


class TestCliMaintain:
    @pytest.mark.parametrize(
        ("env", "flags"),
        [
            ({"PRUNE_WINDOW_DAYS": "30", "PRUNING_ENABLED": "false", "MAX_ZETTEL_BODY_LINES": "40"}, []),
            (
                {
                    "PRUNE_WINDOW_DAYS": "90",
                    "PRUNING_ENABLED": "true",
                    "MAX_ZETTEL_BODY_LINES": "80",
                    "GIT_IDENTITY_NAME": "sweeper",
                },
                ["--dry-run"],
            ),
        ],
    )
    def test_cli_maintain_builds_the_same_command_as_build_tx_command(
        self, monkeypatch: pytest.MonkeyPatch, env: dict[str, str], flags: list[str]
    ) -> None:
        for key, value in env.items():
            monkeypatch.setenv(f"BUVIS_BIM_TX__{key}", value)
        built = _record(monkeypatch, MAINTAIN)

        result = _invoke("tx", "maintain", *flags)
        build_tx_command("maintain", BimSettings(), {"dry_run": bool(flags)})

        assert result.exit_code == 0, result.output
        cli_call, shared_call = built.calls
        assert cli_call == shared_call
        assert cli_call["dry_run"] is bool(flags)
        assert cli_call["prune_window_days"] == int(env["PRUNE_WINDOW_DAYS"])
        assert cli_call["pruning_enabled"] is (env["PRUNING_ENABLED"] == "true")
        assert cli_call["max_body_lines"] == int(env["MAX_ZETTEL_BODY_LINES"])
        assert cli_call["identity"] == tx_identity(BimSettings().tx)

    @pytest.mark.parametrize(
        ("output", "warning"),
        [("lint: 0\npruned: notes/tiromex/a.md", "skipped note notes/tiromex/b.md"), ("lint: 2", "recovered apply 7")],
    )
    @pytest.mark.parametrize("flags", [[], ["--dry-run"]])
    @pytest.mark.parametrize("stale", [False, True])
    def test_cli_maintain_success_prints_output_on_stdout_warnings_on_stderr_and_no_staleness(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tx_vault: TxVault,
        output: str,
        warning: str,
        flags: list[str],
        stale: bool,
    ) -> None:
        if stale:
            _write_stale_state(tx_vault)
        built = _record(monkeypatch, MAINTAIN)
        built.result = CommandResult(success=True, output=output, warnings=[warning])

        result = _invoke("tx", "maintain", *flags)

        assert result.exit_code == 0, result.output
        assert _flat(output) in _flat(result.stdout)
        assert _flat(warning) in _flat(result.stderr)
        assert _flat(warning) not in _flat(result.stdout)
        assert NEVER not in " ".join(result.output.split())
        assert "maintenance" not in result.stderr
        assert "maintenance" not in result.stdout

    @pytest.mark.parametrize("error", ["tiromex vault lock is busy", "not a git work tree: /v"])
    @pytest.mark.parametrize("stale", [False, True])
    def test_cli_maintain_failed_result_prints_error_warnings_on_stderr_and_exits_1(
        self, monkeypatch: pytest.MonkeyPatch, tx_vault: TxVault, error: str, stale: bool
    ) -> None:
        if stale:
            _write_stale_state(tx_vault)
        built = _record(monkeypatch, MAINTAIN)
        built.result = CommandResult(success=False, error=error, warnings=["w1-recovered-apply"])

        result = _invoke("tx", "maintain", "--dry-run")

        assert result.exit_code == 1
        assert _flat(error) in _flat(result.output)
        assert "w1-recovered-apply" in _flat(result.stderr)
        assert "w1-recovered-apply" not in _flat(result.stdout)
        assert "maintenance" not in result.output
        assert built.calls[0]["dry_run"] is True


class TestCliRoutesThroughBuildTxCommand:
    @pytest.mark.parametrize(
        ("args", "verb"),
        [
            (["status"], "status"),
            (["validate"], "validate"),
            (["validate", "--json"], "validate"),
            (["ingest", "--dry-run"], "ingest"),
            (["maintain", "--dry-run"], "maintain"),
        ],
    )
    def test_cli_handler_builds_its_command_through_build_tx_command(
        self, monkeypatch: pytest.MonkeyPatch, args: list[str], verb: str
    ) -> None:
        verbs = _spy_build(monkeypatch)

        _invoke("tx", *args)

        assert verbs == [verb]

    @pytest.mark.parametrize(("max_sources", "timeout"), [("3", "50"), ("8", "120")])
    def test_cli_ingest_builds_the_same_command_as_build_tx_command(
        self, monkeypatch: pytest.MonkeyPatch, max_sources: str, timeout: str
    ) -> None:
        built = _record(monkeypatch, INGEST)
        flags = ["--dry-run", "--max-sources", max_sources, "--timeout", timeout]

        result = _invoke("tx", "ingest", *flags)
        shared = {"dry_run": True, "max_sources": int(max_sources), "timeout": int(timeout)}
        build_tx_command("ingest", BimSettings(), shared)

        assert result.exit_code == 0, result.output
        cli_call, shared_call = built.calls
        assert _roots(cli_call.pop("mirrors")) == _roots(shared_call.pop("mirrors"))
        assert cli_call == shared_call
        assert cli_call["limits"].max_sources == int(max_sources)
        assert cli_call["limits"].timeout_seconds == int(timeout)
        assert cli_call["backend"] is None


# ---------------------------------------------------------- CLI: schedule


class TestCliSchedule:
    @pytest.mark.parametrize(("args", "expected"), [([], "03:00"), (["--at", "04:30"], "04:30")])
    def test_cli_schedule_install_passes_the_time_to_the_installer(
        self, host: FakeHost, args: list[str], expected: str
    ) -> None:
        result = _invoke("tx", "schedule", "install", *args)

        assert result.exit_code == 0, result.output
        assert any(call[:2] == ["launchctl", "bootstrap"] for call in host.calls)
        assert CommandTxScheduleStatus().execute().metadata["scheduled_time"] == expected

    @pytest.mark.parametrize("at", ["25:00", "4:30"])
    def test_cli_schedule_install_invalid_at_exits_1_without_installer_call(self, host: FakeHost, at: str) -> None:
        result = _invoke("tx", "schedule", "install", "--at", at)

        assert result.exit_code == 1
        assert _flat(at) in _flat(result.output)
        assert host.calls == []
        assert not _plist().exists()

    @pytest.mark.parametrize("at", [[], ["--at", "04:30"]])
    @pytest.mark.parametrize("unattended", [False, True])
    def test_cli_schedule_install_refuses_unsafe_backend_before_any_platform_call(
        self, tx_vault: TxVault, host: FakeHost, unattended: bool, at: list[str]
    ) -> None:
        llm = {"cli": _command_backend(unattended=unattended)}
        _configure(tx_vault, llm=llm, tx={"backend": "cli"})

        result = _invoke("tx", "schedule", "install", *at)

        if unattended:
            assert result.exit_code == 0, result.output
            assert host.calls != []
            return
        with pytest.raises(LLMConfigError) as raised:
            get_tx_backend(_settings(llm=llm, tx={"backend": "cli"}))
        assert result.exit_code == 1
        assert _flat(str(raised.value)) in _flat(result.output)
        assert host.calls == []
        assert not _plist().exists()

    def test_cli_schedule_status_renders_the_installed_schedule(self, host: FakeHost) -> None:
        _invoke("tx", "schedule", "install", "--at", "05:15")

        result = _invoke("tx", "schedule", "status")

        assert result.exit_code == 0, result.output
        assert "05:15" in result.output
        assert _flat(str(_plist())) in _flat(result.output)

    def test_cli_schedule_status_failure_exits_1(self, host: FakeHost, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "platform", "win32")
        expected = CommandTxScheduleStatus().execute()

        result = _invoke("tx", "schedule", "status")

        assert expected.success is False
        assert result.exit_code == 1
        assert _flat(expected.error or "") in _flat(result.output)
        assert host.calls == []

    def test_cli_schedule_uninstall_removes_the_owned_plist(self, host: FakeHost) -> None:
        _invoke("tx", "schedule", "install")

        result = _invoke("tx", "schedule", "uninstall")

        assert result.exit_code == 0, result.output
        assert not _plist().exists()

    def test_cli_schedule_uninstall_refusal_exits_1_and_keeps_the_file(self, host: FakeHost) -> None:
        _invoke("tx", "schedule", "install")
        _plist().write_text(_plist().read_text(encoding="utf-8") + "<!-- mine -->\n", encoding="utf-8")
        edited = _plist().read_bytes()

        result = _invoke("tx", "schedule", "uninstall")

        assert result.exit_code == 1
        assert _flat(str(_plist())) in _flat(result.output)
        assert _plist().read_bytes() == edited


class TestCliHelp:
    def test_cli_tx_help_lists_maintain_and_schedule_beside_the_old_commands(self) -> None:
        result = _invoke("tx", "--help")

        assert result.exit_code == 0
        listed = _listed(result.stdout)
        for name in ("maintain", "schedule", "new", "validate", "ingest", "status", "export-claims"):
            assert name in listed
        assert "install" not in listed

    def test_cli_schedule_help_lists_install_status_uninstall(self) -> None:
        result = _invoke("tx", "schedule", "--help")

        assert result.exit_code == 0
        listed = _listed(result.stdout)
        assert sorted(name for name in listed if not name.startswith("-")) == ["install", "status", "uninstall"]

    def test_cli_maintain_and_install_help_show_their_options(self) -> None:
        maintain = _invoke("tx", "maintain", "--help")
        install = _invoke("tx", "schedule", "install", "--help")

        assert maintain.exit_code == 0 and "--dry-run" in maintain.stdout
        assert "--at" not in maintain.stdout
        assert install.exit_code == 0 and "--at" in install.stdout
        assert "--dry-run" not in install.stdout


# ------------------------------------------------ CLI: existing behaviour


class TestCliExistingCommandsUnchanged:
    def test_cli_validate_json_still_prints_a_clean_report(self) -> None:
        result = _invoke("tx", "validate", "--json")

        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        assert payload["clean"] is True
        assert payload["errors"] == []

    def test_cli_status_still_prints_the_dashboard(self, tx_vault: TxVault) -> None:
        result = _invoke("tx", "status")

        assert result.exit_code == 0
        assert result.stdout.splitlines()[0] == f"tiromex: {tx_vault.folder}"

    @pytest.mark.parametrize(("flags", "refused"), [(["--dry-run"], False), ([], True)])
    def test_cli_ingest_only_a_real_run_builds_the_unsafe_backend(
        self, tx_vault: TxVault, flags: list[str], refused: bool
    ) -> None:
        llm = {"cli": _command_backend(unattended=False)}
        _configure(tx_vault, llm=llm, tx={"backend": "cli"})
        with pytest.raises(LLMConfigError) as raised:
            get_tx_backend(_settings(llm=llm, tx={"backend": "cli"}))

        result = _invoke("tx", "ingest", *flags)

        assert (_flat(str(raised.value)) in _flat(result.output)) is refused
        if refused:
            assert result.exit_code == 1

    @pytest.mark.parametrize(("option", "value"), [("--max-sources", "0"), ("--timeout", "-2")])
    def test_cli_ingest_still_rejects_limits_below_one(self, option: str, value: str) -> None:
        result = _invoke("tx", "ingest", "--dry-run", option, value)

        assert result.exit_code == 1
        assert _flat(f"{option} must be at least 1, got {value}") in _flat(result.output)
