"""Run explicitly with pytest to check the fixture recorder without Node or Herdr."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

_script = Path(__file__).resolve().parents[2] / "tools/lib/gen_waypoint_plan_fixtures.py"
_spec = importlib.util.spec_from_file_location(_script.stem, _script)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

RULES = b'["rule"]\n'
CORPUS = b'{"header":{},"entries":[]}\n'


class TestRecord:
    @pytest.mark.parametrize(
        ("status", "data", "hook", "error"),
        [
            (0, b"", "before", "missing input"),
            (0, RULES + CORPUS[:-2], "after", "truncated output"),
            (0, RULES + b"{]\n", "beforeEach", "neplatný záznam"),
            (0, RULES + b"{]\n", "afterEach", "invalid entry"),
            (0, RULES + CORPUS + CORPUS, "after", "extra record"),
            (7, b"", "beforeEach", "driver stopped"),
            (3, RULES + CORPUS, "after", "cleanup failed"),
        ],
    )
    def test_failed_recording_reports_the_hook_and_error(self, mocker, capsys, status, data, hook, error):
        tap = f"TAP version 13\nok 1 - sample\nnot ok 2 - {hook} hook\n  error: '{error}'\n# fail 1\n".encode()
        mocker.patch("subprocess.run", return_value=subprocess.CompletedProcess([], status, data, tap))
        with pytest.raises(SystemExit) as stop:
            _mod.record(Path("synthetic-home"))
        assert stop.value.code not in (0, None)
        if status:
            assert stop.value.code == status
        out, err = capsys.readouterr()
        assert out == ""
        assert f"not ok 2 - {hook} hook" in err
        assert error in err

    @pytest.mark.parametrize(
        ("rules", "corpus", "summary"),
        [
            (RULES, CORPUS, b"# tests 1\n# pass 1\n# fail 0\n# skipped 0\n"),
            (
                b'["one", "two"]\n',
                b'{"header":{}, "entries":[{},{}]}\n',
                b"# tests 3\n# pass 2\n# fail 0\n# skipped 1\n",
            ),
        ],
    )
    def test_success_preserves_bytes_and_reports_only_counts(self, mocker, capsys, rules, corpus, summary):
        home = Path("synthetic-home")
        tap = b"ok 1 - sample\n# tests_extra 9\n" + summary
        run = mocker.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, rules + corpus, tap))
        assert _mod.record(home) == (rules, corpus)
        assert run.call_args.args[0][-2:] == ["--record", str(home.resolve())]
        out, err = capsys.readouterr()
        assert out == ""
        assert err.splitlines() == summary.decode().splitlines()
