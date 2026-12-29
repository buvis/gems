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


def check_change(
    home: Path, path: Path, change: tuple[str, object, str], *, library: bool = False, equal: bool = False
) -> None:
    name, value, case = change
    mine, theirs = compare.library, compare.reference
    if library:
        compare.library = lambda text: {**mine(text), name: value}
    else:
        compare.reference = lambda root, text: {**theirs(root, text), name: value}
    try:
        status, lines = run(home, path)
    finally:
        compare.library, compare.reference = mine, theirs
    expected = [f"{path} {key} {'different' if key == name and not equal else 'equal'}" for key in compare.FUNCTIONS]
    expect(status == int(not equal) and lines == expected, f"{case} returned {status}: {lines}")


def check_nested_types(home: Path, path: Path) -> None:
    data = compare.reference(home, PLAN)
    parse, outline = data["parse"], data["outline"]
    if not isinstance(parse, list) or not isinstance(outline, list):
        raise SystemExit("Check failed: parse and outline must be lists")
    check_change(home, path, ("parse", [dict(reversed(row.items())) for row in parse], "reversed keys"), equal=True)
    check_change(home, path, ("outline", outline[::-1], "reversed rows"))
    current = next(i for i, row in enumerate(parse) if i and row.get("here") is True)
    other = next(i for i, row in enumerate(parse) if i and row.get("here") is False)
    for name, rows, index, field, value, library in (
        ("parse", parse, current, "here", 1, False),
        ("parse", parse, other, "here", 0, False),
        ("parse", parse, 0, "here", int(parse[0]["here"]), False),
        ("parse", parse, current, "here", 1, True),
        ("parse", parse, current, "here", False, False),
        ("parse", parse, current, "done", int(parse[current]["done"]), False),
        ("outline", outline, 0, "done", int(outline[0]["done"]), False),
    ):
        changed = {**rows[index], field: value}
        case = f"{name}[{index}].{field}={value!r} ({library=})"
        check_change(home, path, (name, [*rows[:index], changed, *rows[index + 1 :]], case), library=library)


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
        check_change(home, path, ("lint", ["different"], "lint difference"), library=True)
        empty = Path(work) / "plan-empty.md"
        empty.touch()
        expect(run(home, empty) == (0, [f"{empty} {name} equal" for name in compare.FUNCTIONS]), "empty plan")
        check_change(home, empty, ("lint", ["different"], "empty plan lint difference"), library=True)
        check_nested_types(home, path)
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
