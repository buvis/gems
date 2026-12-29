from __future__ import annotations

import os
import statistics
import subprocess
import sys
import time

import pytest

from tests.tools.waypoint.adapters.test_gitrepo import make_checkout

RUNS = 5


def median_seconds(arguments, folder):
    environment = {**os.environ, "HOME": str(folder)}
    times = []
    for _ in range(RUNS):
        started = time.perf_counter()
        subprocess.run(
            [sys.executable, "-m", "waypoint", *arguments], cwd=folder, env=environment, check=True, capture_output=True
        )
        times.append(time.perf_counter() - started)
    return statistics.median(times)


@pytest.mark.skipif(bool(os.environ.get("CI")), reason="timings on a shared runner say nothing")
def test_view_adds_at_most_150_ms_to_version(tmp_path):
    root = make_checkout(tmp_path / "checkout", "feature/x")
    plan = root / "docs/dev/project-management/plans/next-feature-x.md"
    plan.parent.mkdir(parents=True)
    plan.write_text("".join(f"{n}. [ ] Step {n}\n   detail line\n" for n in range(1, 101)), encoding="utf-8")

    version = median_seconds(["--version"], root)
    view = median_seconds(["view", "--json"], root)

    assert view - version <= 0.15, (view, version)


def test_a_plan_command_imports_no_web_or_sqlite_module(tmp_path):
    root = make_checkout(tmp_path / "checkout", "feature/x")
    code = (
        "import sys\nfrom click.testing import CliRunner\nfrom waypoint.adapters.cli import cli\n"
        "CliRunner().invoke(cli, ['view', '--json'])\n"
        "print(sorted(m for m in sys.modules if m.split('.')[0] in {'sqlite3', 'fastapi', 'uvicorn', 'starlette'} "
        "or m.startswith('waypoint.adapters.web') or m == 'waypoint.adapters.store'))"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=root, check=True, capture_output=True, text=True)

    assert result.stdout.strip() == "[]"
