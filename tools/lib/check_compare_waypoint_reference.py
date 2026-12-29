"""Pin the output and exit contract of compare_waypoint_reference.py on a made-up plan.

Run with uv run python tools/lib/check_compare_waypoint_reference.py --herdr-home ~/.config/herdr-app.
Not part of the test suite.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import sys
import tempfile
from pathlib import Path

import compare_waypoint_reference as compare

PLAN = "# Made up\n\n1. First\n   detail\n>>> 2. Second\n"


def run(home: Path, path: Path) -> tuple[int, list[str]]:
    sys.argv = ["compare", "--herdr-home", str(home), str(path)]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        status = compare.main()
    return status, out.getvalue().splitlines()


def expect(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit(f"Check failed: {message}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--herdr-home", required=True, type=Path)
    home = parser.parse_args().herdr_home
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "plan.md"
        path.write_bytes(PLAN.encode())
        status, lines = run(home, path)
        expect(status == 0, "equal plan must exit 0")
        expect(lines == [f"{path} {name} equal" for name in compare.FUNCTIONS], "equal lines")
        original = compare.library
        compare.library = lambda text: {**original(text), "lint": ["different"]}
        try:
            status, lines = run(home, path)
        finally:
            compare.library = original
        expect(status == 1, "a difference must exit 1")
        expect(f"{path} lint different" in lines, "different line")
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
