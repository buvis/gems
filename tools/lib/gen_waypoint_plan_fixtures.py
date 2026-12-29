"""Record Herdr's synthetic plan tests, or compare the committed bytes with --check.

Run with uv run python tools/lib/gen_waypoint_plan_fixtures.py --herdr-home ~/.config/herdr-app.
Use a trusted checkout. The suite creates scratch Git repos, runs a temporary launcher
and executes shell probes inside its tests.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from buvis.pybase.filesystem.atomic_write import atomic_write_bytes

DRIVER = Path(__file__).resolve().with_name("waypoint_reference_driver.mjs")
REFERENCE = DRIVER.parents[2] / "tests/tools/waypoint/fixtures/reference"


def record(home: Path) -> tuple[bytes, bytes]:
    """Keep TAP on stderr and read the rules and corpus as raw JS JSON on stdout."""
    command = [
        "node",
        "--test-reporter=tap",
        "--test-reporter-destination=stderr",
        str(DRIVER),
        "--record",
        str(home.resolve()),
    ]
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    with TemporaryDirectory(dir="/tmp") as work:
        result = subprocess.run(
            command, cwd=work, env={**env, "TMPDIR": work}, capture_output=True, timeout=300, check=False
        )
        tap = result.stderr.splitlines(keepends=True)
        if result.returncode or any(line.lstrip().startswith(b"not ok ") for line in tap):
            sys.stderr.buffer.write(result.stderr)
            raise SystemExit(result.returncode or 1)
        if os.fsencode(work) in result.stdout:
            raise SystemExit("Temporary path in reference data")
    rules, _, corpus = result.stdout.partition(b"\n")
    if not rules.startswith(b"[") or not corpus.startswith(b'{"header":'):
        sys.stderr.buffer.write(result.stderr)
        raise SystemExit("Unexpected output from the reference driver")
    for line in tap:
        if line.startswith((b"# tests ", b"# pass ", b"# fail ", b"# skipped ")):
            sys.stderr.buffer.write(line)
    return rules + b"\n", corpus


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--herdr-home", required=True, type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rules, corpus = record(args.herdr_home)
    if not args.check:
        REFERENCE.mkdir(parents=True, exist_ok=True)
    status = 0
    for path, data in [(REFERENCE / "rules.json", rules), (REFERENCE / "plan_corpus.json", corpus)]:
        if not args.check:
            atomic_write_bytes(path, data)
        elif not path.is_file() or path.read_bytes() != data:
            print(f"Reference drift: {path}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
