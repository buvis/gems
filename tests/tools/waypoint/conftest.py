from __future__ import annotations

import os

import pytest
from click.testing import CliRunner


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    """Keep every test away from the real store, config and terminal of the person."""
    home = tmp_path / "home"
    state_home = tmp_path / "state"
    home.mkdir()
    state_home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_STATE_HOME", str(state_home))

    monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)
    monkeypatch.delenv("HC_TERMINAL_ID", raising=False)
    for name in [name for name in os.environ if name.upper().startswith("BUVIS_WAYPOINT_")]:
        monkeypatch.delenv(name)


@pytest.fixture
def runner():
    return CliRunner()
