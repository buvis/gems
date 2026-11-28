from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_script = Path(__file__).resolve().parents[2] / "tools" / "lib" / "check_tool_wiring.py"
_spec = importlib.util.spec_from_file_location("check_tool_wiring", _script)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["check_tool_wiring"] = _mod
_spec.loader.exec_module(_mod)

check = _mod.check

MINIMAL_PYPROJECT = """\
[project.scripts]
alpha = "alpha.cli:cli"
bravo = "bravo.cli:cli"

[tool.hatch.build.targets.wheel]
packages = [
  "src/lib/buvis",
  "src/tools/alpha",
  "src/tools/bravo",
]
"""


def _make_tool(root: Path, snake: str) -> None:
    d = root / "src" / "tools" / snake
    d.mkdir(parents=True, exist_ok=True)
    (d / "__init__.py").touch()


def _pyproject_with_packages(*snakes: str) -> str:
    extra = "".join(f'  "src/tools/{s}",\n' for s in snakes)
    bravo = '  "src/tools/bravo",\n'
    return MINIMAL_PYPROJECT.replace(bravo, bravo + extra)


@pytest.fixture
def wired_repo(tmp_path):
    (tmp_path / "pyproject.toml").write_text(MINIMAL_PYPROJECT)
    _make_tool(tmp_path, "alpha")
    _make_tool(tmp_path, "bravo")
    return tmp_path


class TestCheckToolWiring:
    def test_all_wired_passes(self, wired_repo):
        assert check(wired_repo) == []

    def test_missing_scripts_entry(self, wired_repo):
        _make_tool(wired_repo, "charlie")
        errors = check(wired_repo)
        assert any("project.scripts" in e and "charlie" in e for e in errors)

    def test_missing_packages_entry(self, wired_repo):
        _make_tool(wired_repo, "charlie")
        errors = check(wired_repo)
        assert any("package" in e and "src/tools/charlie" in e for e in errors)

    def test_error_includes_exact_line_to_add(self, wired_repo):
        _make_tool(wired_repo, "my_tool")
        errors = check(wired_repo)
        assert any('my-tool = "my_tool.cli:cli"' in e for e in errors)
        assert any('"src/tools/my_tool"' in e for e in errors)

    def test_extra_pyproject_entry_no_error(self, wired_repo):
        """Extra entries in pyproject without matching dirs are OK."""
        text = MINIMAL_PYPROJECT.replace(
            "[project.scripts]",
            '[project.scripts]\norphan = "orphan.cli:cli"',
        )
        (wired_repo / "pyproject.toml").write_text(text)
        assert check(wired_repo) == []

    def test_pycache_ignored(self, wired_repo):
        pycache = wired_repo / "src" / "tools" / "__pycache__"
        pycache.mkdir(parents=True)
        assert check(wired_repo) == []

    def test_dir_without_init_ignored(self, wired_repo):
        bare = wired_repo / "src" / "tools" / "bare_dir"
        bare.mkdir(parents=True)
        assert check(wired_repo) == []

    def test_no_pyproject(self, tmp_path):
        errors = check(tmp_path)
        assert any("pyproject.toml not found" in e for e in errors)

    def test_deferred_tool_needs_no_script(self, wired_repo, monkeypatch):
        deferred = {"deferred-tool": "reason"}
        monkeypatch.setattr(_mod, "DEFERRED_SCRIPTS", deferred)
        _make_tool(wired_repo, "deferred_tool")
        (wired_repo / "pyproject.toml").write_text(_pyproject_with_packages("deferred_tool"))
        assert check(wired_repo) == []
        assert check(wired_repo) == []
        assert deferred == {"deferred-tool": "reason"}

    def test_deferred_tool_still_needs_package(self, wired_repo, monkeypatch):
        monkeypatch.setattr(_mod, "DEFERRED_SCRIPTS", {"deferred-tool": "reason"})
        _make_tool(wired_repo, "deferred_tool")
        errors = check(wired_repo)
        assert errors == ['Missing [tool.hatch.build.targets.wheel] package: "src/tools/deferred_tool"']
        assert not any("Missing [project.scripts]" in e for e in errors)

    def test_every_deferred_key_skips_its_script_error(self, wired_repo, monkeypatch):
        monkeypatch.setattr(
            _mod,
            "DEFERRED_SCRIPTS",
            {"deferred-tool": "reason", "late-bird": "other reason", "night-owl": "third reason"},
        )
        snakes = ("deferred_tool", "late_bird", "night_owl")
        for snake in snakes:
            _make_tool(wired_repo, snake)
        (wired_repo / "pyproject.toml").write_text(_pyproject_with_packages(*snakes))
        assert check(wired_repo) == []

    def test_non_deferred_tool_beside_deferred_still_needs_script(self, wired_repo, monkeypatch):
        """Near misses: longer, shorter, prefix, suffix and same-length names."""
        monkeypatch.setattr(_mod, "DEFERRED_SCRIPTS", {"deferred-tool": "reason"})
        snakes = ("deferred_tool", "deferred_tools", "tool", "my_deferred_tool", "deferred", "deferred_toot")
        for snake in snakes:
            _make_tool(wired_repo, snake)
        (wired_repo / "pyproject.toml").write_text(_pyproject_with_packages(*snakes))
        assert sorted(check(wired_repo)) == sorted(
            [
                'Missing [project.scripts] entry: deferred-tools = "deferred_tools.cli:cli"',
                'Missing [project.scripts] entry: tool = "tool.cli:cli"',
                'Missing [project.scripts] entry: my-deferred-tool = "my_deferred_tool.cli:cli"',
                'Missing [project.scripts] entry: deferred = "deferred.cli:cli"',
                'Missing [project.scripts] entry: deferred-toot = "deferred_toot.cli:cli"',
            ]
        )

    def test_deferred_tool_does_not_silence_other_package_errors(self, wired_repo, monkeypatch):
        monkeypatch.setattr(_mod, "DEFERRED_SCRIPTS", {"deferred-tool": "reason"})
        _make_tool(wired_repo, "deferred_tool")
        _make_tool(wired_repo, "charlie")
        text = _pyproject_with_packages("deferred_tool").replace(
            "[project.scripts]",
            '[project.scripts]\ncharlie = "charlie.cli:cli"',
        )
        (wired_repo / "pyproject.toml").write_text(text)
        assert check(wired_repo) == ['Missing [tool.hatch.build.targets.wheel] package: "src/tools/charlie"']

    def test_empty_deferral_map_keeps_missing_script_error(self, wired_repo, monkeypatch):
        monkeypatch.setattr(_mod, "DEFERRED_SCRIPTS", {})
        snakes = ("deferred_tool", "engram", "engram_web")
        for snake in snakes:
            _make_tool(wired_repo, snake)
        (wired_repo / "pyproject.toml").write_text(_pyproject_with_packages(*snakes))
        assert sorted(check(wired_repo)) == sorted(
            [
                'Missing [project.scripts] entry: deferred-tool = "deferred_tool.cli:cli"',
                'Missing [project.scripts] entry: engram = "engram.cli:cli"',
                'Missing [project.scripts] entry: engram-web = "engram_web.cli:cli"',
            ]
        )

    def test_engram_script_deferral_carries_a_reason(self):
        assert set(_mod.DEFERRED_SCRIPTS) == {"engram"}
        reason = _mod.DEFERRED_SCRIPTS["engram"]
        assert isinstance(reason, str)
        assert reason.strip()
