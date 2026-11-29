from __future__ import annotations

import asyncio
import os
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import bim
import pytest
import tomllib
from bim.cli import cli
from bim.commands.migrate_articles.plan import MigrateArticlesServices
from bim.settings import BimSettings
from buvis.pybase.configuration.resolver import ConfigResolver
from buvis.pybase.result import CommandResult
from click.testing import CliRunner

COMMAND = "bim.commands.migrate_articles.migrate_articles.CommandMigrateArticles"


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolated HOME and config dir, so neither the real vault nor real config is read."""
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    for name in [name for name in os.environ if name.upper().startswith("BUVIS_BIM_")]:
        monkeypatch.delenv(name)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("HOME", str(home_dir))
    monkeypatch.setenv("BUVIS_CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    (tmp_path / "gitconfig").write_text("", encoding="utf-8")
    return home_dir


def _settings(home: Path, **overrides: object) -> MagicMock:
    values: dict[str, object] = {
        "path_articles": "~/legacy-a",
        "path_zettelkasten": "~/notes",
        "path_archive": "~/archive",
        "mirrors": {},
        "mirror_articles_root": "git",
    }
    values.update(overrides)
    (home / "notes").mkdir(exist_ok=True)
    return MagicMock(**values)


def _built(mock_command: MagicMock) -> tuple[MigrateArticlesServices, bool]:
    call = mock_command.call_args
    services = call.args[0] if call.args else call.kwargs["services"]
    return services, call.kwargs.get("dry_run", False)


def _invoke(runner: CliRunner, settings: MagicMock, args: list[str], result: CommandResult) -> tuple:
    with (
        patch("bim.note_write_cli.get_settings", return_value=settings),
        patch(COMMAND) as mock_command,
    ):
        mock_command.return_value.execute.return_value = result
        outcome = runner.invoke(cli, ["migrate-articles", *args])
    return outcome, mock_command


class TestMigrateArticlesCli:
    def test_legacy_root_defaults_to_expanded_path_articles(self, runner: CliRunner, home: Path) -> None:
        (home / "real-legacy-a").mkdir()
        (home / "legacy-a").symlink_to(home / "real-legacy-a")

        outcome, command = _invoke(runner, _settings(home), [], CommandResult(success=True))

        assert outcome.exit_code == 0, outcome.output
        services, _ = _built(command)
        assert isinstance(services, MigrateArticlesServices)
        assert services.legacy_root == home / "legacy-a"

    def test_from_option_overrides_path_articles(self, runner: CliRunner, home: Path) -> None:
        (home / "real-legacy-b").mkdir()
        (home / "legacy-b").symlink_to(home / "real-legacy-b")

        outcome, command = _invoke(runner, _settings(home), ["--from", "~/legacy-b"], CommandResult(success=True))

        assert outcome.exit_code == 0, outcome.output
        assert _built(command)[0].legacy_root == home / "legacy-b"

    def test_zettelkasten_is_expanded_and_resolved(self, runner: CliRunner, home: Path) -> None:
        real = home / "real-notes"
        real.mkdir()
        (home / "linked-notes").symlink_to(real)
        settings = _settings(home, path_zettelkasten="~/linked-notes")

        outcome, command = _invoke(runner, settings, [], CommandResult(success=True))

        assert outcome.exit_code == 0, outcome.output
        assert _built(command)[0].zettelkasten == real.resolve()

    @pytest.mark.parametrize(
        ("mirrors", "root_name", "names"),
        [({"lab": "lab", "git": "git"}, "lab", ("git", "lab")), ({}, "git", ())],
        ids=["two-mirrors", "no-mirrors"],
    )
    def test_mirrors_and_mirror_name_come_from_settings(
        self, runner: CliRunner, home: Path, mirrors: dict[str, str], root_name: str, names: tuple[str, ...]
    ) -> None:
        for name in mirrors.values():
            (home / name).mkdir()
        configured = {name: str(home / path) for name, path in mirrors.items()}
        settings = _settings(home, mirrors=configured, mirror_articles_root=root_name)

        outcome, command = _invoke(runner, settings, [], CommandResult(success=True))

        assert outcome.exit_code == 0, outcome.output
        services = _built(command)[0]
        assert services.mirror_name == root_name
        assert services.mirrors.names() == names
        for name in names:
            assert services.mirrors.root_path(name) == home / name

    def test_existing_archive_directory_is_resolved_and_readable(self, runner: CliRunner, home: Path) -> None:
        real = home / "real-archive"
        real.mkdir()
        (home / "archive").symlink_to(real)

        outcome, command = _invoke(runner, _settings(home, path_archive="~/archive"), [], CommandResult(success=True))

        assert outcome.exit_code == 0, outcome.output
        services = _built(command)[0]
        assert services.archive == real.resolve()
        assert services.archive_unreadable is False

    @pytest.mark.parametrize("kind", ["missing", "file", "empty"])
    def test_unusable_archive_gives_no_archive_and_marks_it_unreadable(
        self, runner: CliRunner, home: Path, kind: str
    ) -> None:
        if kind == "file":
            (home / "archive").write_text("not a directory", encoding="utf-8")
        path_archive = "" if kind == "empty" else "~/archive"

        outcome, command = _invoke(runner, _settings(home, path_archive=path_archive), [], CommandResult(success=True))

        assert outcome.exit_code == 0, outcome.output
        services = _built(command)[0]
        assert services.archive is None
        assert services.archive_unreadable is True

    @pytest.mark.parametrize(("args", "expected"), [([], False), (["--dry-run"], True)], ids=["real", "dry-run"])
    def test_dry_run_flag_reaches_the_command(
        self, runner: CliRunner, home: Path, args: list[str], expected: bool
    ) -> None:
        outcome, command = _invoke(runner, _settings(home), args, CommandResult(success=True))

        assert outcome.exit_code == 0, outcome.output
        assert _built(command)[1] is expected
        command.return_value.execute.assert_called_once_with()

    def test_success_exits_zero_and_prints_output_literally(self, runner: CliRunner, home: Path) -> None:
        result = CommandResult(success=True, output="Copied articles/[bracket] note.md")

        outcome, _ = _invoke(runner, _settings(home), [], result)

        assert outcome.exit_code == 0
        assert "Copied articles/[bracket] note.md" in outcome.output

    def test_failure_exits_one_and_prints_the_error(self, runner: CliRunner, home: Path) -> None:
        result = CommandResult(success=False, error="cannot copy [draft] note.md")

        outcome, _ = _invoke(runner, _settings(home), [], result)

        assert outcome.exit_code == 1
        assert "cannot copy [draft] note.md" in outcome.output

    def test_empty_path_articles_without_from_refuses_instead_of_using_cwd(self, runner: CliRunner, home: Path) -> None:
        outcome, mock_command = _invoke(runner, _settings(home, path_articles=""), [], CommandResult(success=True))

        assert outcome.exit_code == 1
        assert "path_articles is not configured; pass --from" in outcome.output
        mock_command.assert_not_called()

    @pytest.mark.parametrize(
        ("args", "overrides"),
        [
            (["--from", "~nosuchuser-bim/x"], {}),
            ([], {"path_zettelkasten": "~nosuchuser-bim/notes"}),
            ([], {"path_archive": "~nosuchuser-bim/archive"}),
        ],
        ids=["from", "zettelkasten", "archive"],
    )
    def test_unknown_home_user_in_a_path_reports_an_error_not_a_traceback(
        self, runner: CliRunner, home: Path, args: list[str], overrides: dict[str, str]
    ) -> None:
        outcome, mock_command = _invoke(runner, _settings(home, **overrides), args, CommandResult(success=True))

        assert outcome.exit_code == 1
        assert "nosuchuser-bim" in outcome.output
        assert "Traceback" not in outcome.output
        assert not isinstance(outcome.exception, RuntimeError)
        mock_command.assert_not_called()


class TestLegacyConfigReachability:
    def _write_legacy_config(self, tmp_path: Path) -> None:
        config = tmp_path / "config" / "buvis-bim.yaml"
        config.write_text("path_articles: ~/old/articles\n", encoding="utf-8")

    def test_old_config_with_only_path_articles_loads(self, tmp_path: Path, home: Path) -> None:
        self._write_legacy_config(tmp_path)

        settings = ConfigResolver().resolve(BimSettings)

        assert settings.path_articles == "~/old/articles"
        assert settings.mirrors == {}
        assert settings.mirror_articles_root == "git"

    def test_migrate_dry_run_reaches_command_with_legacy_root(
        self, runner: CliRunner, tmp_path: Path, home: Path
    ) -> None:
        self._write_legacy_config(tmp_path)

        with patch(COMMAND) as mock_command:
            mock_command.return_value.execute.return_value = CommandResult(success=True, output="Planned")
            outcome = runner.invoke(cli, ["migrate-articles", "--dry-run"])

        assert outcome.exit_code == 0, outcome.output
        services, dry_run = _built(mock_command)
        assert dry_run is True
        assert services.legacy_root == home / "old" / "articles"
        assert services.archive is None
        assert services.archive_unreadable is True


class _State(SimpleNamespace):
    def __getattr__(self, name: str) -> None:
        return None


PLANNED = CommandResult(success=True, output="planned")


def _run_handler(file_path: str, args: dict, state: object) -> tuple[dict, MagicMock]:
    from bim.commands.serve._actions import handle_migrate_articles

    with patch(COMMAND) as mock_command:
        mock_command.return_value.execute.return_value = PLANNED
        result = asyncio.run(handle_migrate_articles(file_path, args, state))
    return result, mock_command


def _state(tmp_path: Path, **overrides: object) -> _State:
    (tmp_path / "vault").mkdir(exist_ok=True)
    values: dict[str, object] = {
        "default_directory": str(tmp_path / "vault"),
        "path_articles": str(tmp_path / "legacy"),
        "archive_directory": None,
    }
    values.update(overrides)
    return _State(**values)


class TestMigrateArticlesServeHandler:
    def test_action_is_registered(self) -> None:
        from bim.commands.serve._actions import ACTION_HANDLERS, handle_migrate_articles

        assert ACTION_HANDLERS["migrate_articles"] is handle_migrate_articles

    @pytest.mark.parametrize(("args", "expected"), [({}, True), ({"dry_run": False}, False), ({"dry_run": True}, True)])
    def test_dry_run_defaults_to_true_over_http(self, tmp_path: Path, args: dict, expected: bool) -> None:
        result, command = _run_handler("", args, _state(tmp_path))

        assert result == PLANNED.to_dict()
        assert _built(command)[1] is expected

    @pytest.mark.parametrize("state_kind", ["absent", "none", "empty"])
    def test_refuses_without_path_articles(self, tmp_path: Path, state_kind: str) -> None:
        state = _state(tmp_path, path_articles="" if state_kind == "empty" else None)
        if state_kind == "absent":
            del state.path_articles

        result, command = _run_handler("", {"dry_run": False}, state)

        assert result == CommandResult(success=False, error="path_articles is not configured").to_dict()
        command.assert_not_called()

    def test_ignores_file_path_and_request_legacy_root(self, tmp_path: Path) -> None:
        args = {"legacy_root": "/evil", "from": "/evil", "path_articles": "/evil", "dry_run": True}

        _, command = _run_handler(str(tmp_path / "elsewhere"), args, _state(tmp_path))

        services = _built(command)[0]
        assert services.legacy_root == tmp_path / "legacy"
        assert "evil" not in str(services.legacy_root)
        assert services.zettelkasten == (tmp_path / "vault").resolve()

    def test_zettelkasten_resolves_default_directory(self, tmp_path: Path) -> None:
        real = tmp_path / "real-vault"
        real.mkdir()
        (tmp_path / "linked-vault").symlink_to(real)

        _, command = _run_handler("", {}, _state(tmp_path, default_directory=str(tmp_path / "linked-vault")))

        assert _built(command)[0].zettelkasten == real.resolve()

    def test_tilde_paths_from_state_are_expanded(self, tmp_path: Path, home: Path) -> None:
        (home / "vault").mkdir()
        (home / "archive").mkdir()
        state = _state(tmp_path, path_articles="~/legacy", default_directory="~/vault", archive_directory="~/archive")

        _, command = _run_handler("", {}, state)

        services = _built(command)[0]
        assert services.legacy_root == home / "legacy"
        assert services.zettelkasten == (home / "vault").resolve()
        assert services.archive == (home / "archive").resolve()
        assert services.archive_unreadable is False

    def test_existing_archive_directory_is_resolved_and_readable(self, tmp_path: Path) -> None:
        real = tmp_path / "real-archive"
        real.mkdir()
        (tmp_path / "archive").symlink_to(real)

        _, command = _run_handler("", {}, _state(tmp_path, archive_directory=str(tmp_path / "archive")))

        services = _built(command)[0]
        assert services.archive == real.resolve()
        assert services.archive_unreadable is False

    @pytest.mark.parametrize("kind", ["none", "missing", "file", "empty"])
    def test_unusable_archive_directory_is_marked_unreadable(self, tmp_path: Path, kind: str) -> None:
        if kind == "file":
            (tmp_path / "archive").write_text("not a directory", encoding="utf-8")
        archive = {"none": None, "empty": ""}.get(kind, str(tmp_path / "archive"))

        _, command = _run_handler("", {}, _state(tmp_path, archive_directory=archive))

        services = _built(command)[0]
        assert services.archive is None
        assert services.archive_unreadable is True

    def test_mirrors_come_from_app_state(self, tmp_path: Path) -> None:
        (tmp_path / "git").mkdir()
        (tmp_path / "lab").mkdir()
        mirrors = {"git": str(tmp_path / "git"), "lab": str(tmp_path / "lab")}

        _, command = _run_handler("", {}, _state(tmp_path, mirrors=mirrors, mirror_articles_root="lab"))

        services = _built(command)[0]
        assert services.mirror_name == "lab"
        assert services.mirrors.names() == ("git", "lab")
        assert services.mirrors.root_path("lab") == tmp_path / "lab"

    def test_mirror_name_falls_back_to_git_when_state_has_none(self, tmp_path: Path) -> None:
        _, command = _run_handler("", {}, _state(tmp_path))

        assert _built(command)[0].mirror_name == "git"

    def test_execute_does_not_block_the_event_loop(self, tmp_path: Path) -> None:
        from bim.commands.serve._actions import handle_migrate_articles

        released = threading.Event()
        saw_release: list[bool] = []

        def execute() -> CommandResult:
            saw_release.append(released.wait(timeout=5))
            return PLANNED

        async def release() -> None:
            await asyncio.sleep(0)
            released.set()

        async def both() -> list:
            return await asyncio.gather(handle_migrate_articles("", {}, _state(tmp_path)), release())

        with patch(COMMAND) as mock_command:
            mock_command.return_value.execute.side_effect = execute
            handled, _ = asyncio.run(both())

        assert saw_release == [True]
        assert handled == PLANNED.to_dict()


class TestMigrateArticlesServeEndpoint:
    def test_endpoint_without_path_articles_returns_422(self, client) -> None:
        pytest.importorskip("fastapi")
        with patch(COMMAND) as mock_command:
            response = client.post(
                "/api/actions/migrate_articles",
                json={"file_path": "", "args": {"dry_run": False}, "row": {}},
                headers={"X-Buvis-Token": client.app.state.buvis_token},
            )

        assert response.status_code == 422
        assert response.json()["error"] == "path_articles is not configured"
        mock_command.assert_not_called()

    def test_endpoint_with_path_articles_runs_a_dry_run(self, client, tmp_path: Path) -> None:
        pytest.importorskip("fastapi")
        client.app.state.path_articles = str(tmp_path / "legacy")
        with patch(COMMAND) as mock_command:
            mock_command.return_value.execute.return_value = CommandResult(success=True, output="planned 2")
            response = client.post(
                "/api/actions/migrate_articles",
                json={"file_path": "", "args": {}, "row": {}},
                headers={"X-Buvis-Token": client.app.state.buvis_token},
            )

        assert response.status_code == 200
        assert response.json()["output"] == "planned 2"
        services, dry_run = _built(mock_command)
        assert dry_run is True
        assert services.legacy_root == tmp_path / "legacy"


class TestManifest:
    def test_manifest_lists_migrate_articles(self) -> None:
        manifest = Path(bim.__file__).parent / "manifest.toml"
        commands = tomllib.loads(manifest.read_text(encoding="utf-8"))["tool"]["commands"]

        assert commands["migrate_articles"] == "Move article originals into the git mirror"
        assert commands["migrate_articles"] != commands["create_note"]
