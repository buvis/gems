from __future__ import annotations

import json
import re

import pytest
from waypoint.adapters.runner_guard import owning_group


@pytest.fixture
def state_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    root = tmp_path / "check out"
    return root, tmp_path / "state" / "herdr-plan-runner" / re.sub("[^A-Za-z0-9]+", "-", str(root)) / "state.json"


class TestOwningGroup:
    def test_gives_the_name_of_a_saved_group_also_after_a_stop(self, state_file):
        root, file = state_file
        file.parent.mkdir(parents=True)
        file.write_text(json.dumps({"status": "stopped", "batch": {"name": "panels"}}), encoding="utf-8")

        assert owning_group(root) == "panels"

    @pytest.mark.parametrize("state", [{"status": "running"}, {"batch": None}, [], "text"])
    def test_gives_nothing_without_a_group(self, state_file, state):
        root, file = state_file
        file.parent.mkdir(parents=True)
        file.write_text(json.dumps(state), encoding="utf-8")

        assert owning_group(root) is None

    def test_gives_nothing_without_a_runner_state(self, state_file):
        assert owning_group(state_file[0]) is None

    def test_refuses_a_state_that_is_not_json(self, state_file):
        root, file = state_file
        file.parent.mkdir(parents=True)
        file.write_text("{", encoding="utf-8")

        with pytest.raises(ValueError, match="state.json"):
            owning_group(root)
