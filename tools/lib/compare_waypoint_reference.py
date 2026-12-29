"""Compare Waypoint's plan readers with Herdr's plan.js on plan files of this machine.

Run with uv run python tools/lib/compare_waypoint_reference.py --herdr-home ~/.config/herdr-app FILE...
It reads the given files and writes nothing. It prints only file, function and equal or different.
Not part of the test suite.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from waypoint.domain import plan

DRIVER = Path(__file__).resolve().with_name("waypoint_reference_driver.mjs")
FUNCTIONS = ("parse", "lint", "current", "outline", "waits")


def to_json(value: object) -> object:
    """Convert a plan record, or a list of them, to plain JSON data."""
    if isinstance(value, list):
        return [to_json(item) for item in value]
    to_dict = getattr(value, "to_json", None)
    return to_dict() if callable(to_dict) else value


def library(text: str) -> dict[str, object]:
    """Run the five functions of the library."""
    return {name: to_json(getattr(plan, name)(text)) for name in FUNCTIONS}


def reference(home: Path, text: str) -> dict[str, object]:
    """Run the five functions of Herdr's plan.js through the driver."""
    result = subprocess.run(
        ["node", str(DRIVER), "--compare", str(home.resolve())],
        input=text.encode("utf-8"),
        capture_output=True,
        timeout=60,
        check=False,
    )
    if result.returncode:
        raise SystemExit(f"Reference driver failed with exit code {result.returncode}")
    return json.loads(result.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--herdr-home", required=True, type=Path)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    status = 0
    for path in args.files:
        text = path.read_bytes().decode("utf-8")
        mine, theirs = library(text), reference(args.herdr_home, text)
        for name in FUNCTIONS:
            same = json.dumps(mine[name], sort_keys=True) == json.dumps(theirs[name], sort_keys=True)
            print(f"{path} {name} {'equal' if same else 'different'}")
            status |= not same
    return status


if __name__ == "__main__":
    sys.exit(main())
