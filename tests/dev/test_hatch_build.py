"""The custom hatch build hook: which wheels build which frontends."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest
import tomllib
import yaml

if importlib.util.find_spec("hatchling") is None:
    # hatchling is a build requirement, not a test dependency: stand in for the
    # two attributes the hook reads from its base class.
    class _BuildHookInterface:
        def __init__(self, root, config, build_config, metadata, directory, target_name, app=None) -> None:
            self.root = root
            self.target_name = target_name

    for _name in ("hatchling", "hatchling.builders", "hatchling.builders.hooks", "hatchling.builders.hooks.plugin"):
        sys.modules.setdefault(_name, types.ModuleType(_name))
    _interface = types.ModuleType("hatchling.builders.hooks.plugin.interface")
    _interface.BuildHookInterface = _BuildHookInterface
    sys.modules["hatchling.builders.hooks.plugin.interface"] = _interface

_script = Path(__file__).resolve().parents[2] / "hatch_build.py"
_spec = importlib.util.spec_from_file_location("hatch_build", _script)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["hatch_build"] = _mod
_spec.loader.exec_module(_mod)

RustBuildHook = _mod.RustBuildHook

ROOT = _script.parent

BIM_FRONTEND = Path("src/tools/bim/commands/serve/frontend")
POSTUP_FRONTEND = Path("src/tools/postup/adapters/web/frontend")
WAYPOINT_FRONTEND = Path("src/tools/waypoint/adapters/web/frontend")


def _hook(root: Path, target_name: str = "wheel") -> object:
    return RustBuildHook(str(root), {}, None, None, str(root), target_name)


class TestFrontendBuilds:
    """The frontend builds are gitignored, so every wheel, editable or not,
    builds all of them; nothing tracked can go stale."""

    @pytest.mark.parametrize("version", ["editable", "standard"])
    def test_every_wheel_builds_every_frontend(self, mocker, monkeypatch, tmp_path: Path, version: str) -> None:
        expected = [BIM_FRONTEND, POSTUP_FRONTEND, WAYPOINT_FRONTEND]
        monkeypatch.delenv("BUVIS_SKIP_FRONTEND", raising=False)
        mocker.patch.object(_mod.shutil, "which", return_value="/bin/npm")
        mocker.patch.object(RustBuildHook, "_build_rust")
        one = mocker.patch.object(RustBuildHook, "_build_one_frontend")
        build_data: dict = {}

        _hook(tmp_path).initialize(version, build_data)

        assert [call.args[1] for call in one.call_args_list] == [tmp_path / path for path in expected]
        assert build_data == {"infer_tag": True, "pure_python": False}

    def test_skip_env_still_silences_every_frontend_on_release_wheels(
        self, mocker, monkeypatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv("BUVIS_SKIP_FRONTEND", "1")
        mocker.patch.object(_mod.shutil, "which", return_value="/bin/npm")
        mocker.patch.object(RustBuildHook, "_build_rust")
        one = mocker.patch.object(RustBuildHook, "_build_one_frontend")

        _hook(tmp_path).initialize("standard", {})

        one.assert_not_called()

    def test_non_wheel_targets_build_nothing(self, mocker, tmp_path: Path) -> None:
        rust = mocker.patch.object(RustBuildHook, "_build_rust")
        one = mocker.patch.object(RustBuildHook, "_build_one_frontend")

        _hook(tmp_path, target_name="sdist").initialize("standard", {})

        rust.assert_not_called()
        one.assert_not_called()


class TestFrontendWiring:
    """A frontend that the hook builds must also reach the wheel and the CI.

    The expected folders come from the hook, so a later frontend is covered.
    Waypoint is named as well: without it, a hook that lacks the entry agrees
    with a config that lacks it.
    """

    def test_wheel_artifacts_ship_the_output_of_every_frontend(self) -> None:
        outputs = {Path(*(static or (*frontend, "build"))) for frontend, static in RustBuildHook._FRONTENDS}
        expected = {f"{folder.as_posix()}/**" for folder in outputs | {WAYPOINT_FRONTEND / "build"}}
        pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        artifacts = pyproject["tool"]["hatch"]["build"]["targets"]["wheel"]["artifacts"]

        assert expected - set(artifacts) == set()

    def test_ci_frontend_job_covers_every_frontend(self) -> None:
        frontends = {Path(*frontend) for frontend, _ in RustBuildHook._FRONTENDS} | {WAYPOINT_FRONTEND}
        workflow = yaml.safe_load((ROOT / ".github/workflows/test.yml").read_text(encoding="utf-8"))
        matrix = workflow["jobs"]["frontend"]["strategy"]["matrix"]["include"]

        assert {entry["directory"] for entry in matrix} == {folder.as_posix() for folder in frontends}

    def test_waypoint_manifest_declares_the_web_interface(self) -> None:
        manifest = tomllib.loads((ROOT / "src/tools/waypoint/manifest.toml").read_text(encoding="utf-8"))

        assert manifest["tool"]["interfaces"]["web"] is True
