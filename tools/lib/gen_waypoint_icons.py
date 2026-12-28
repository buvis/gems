"""Make the home screen icons of the Waypoint web app.

Draws a white map pin with a round hole on a full background, and writes the PNG
files into the static folder of the frontend. Uses the standard library only.

    python tools/lib/gen_waypoint_icons.py          # write the icons
    python tools/lib/gen_waypoint_icons.py --check  # write nothing, exit 1 when an icon differs
"""

from __future__ import annotations

import argparse
import math
import struct
import sys
import zlib
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[2] / "src/tools/waypoint/adapters/web/frontend/static"
ICONS = {"icon-192.png": 192, "icon-512.png": 512, "apple-touch-icon.png": 180}

SIGNATURE = b"\x89PNG\r\n\x1a\n"
BACKGROUND = (0x0B, 0x5C, 0x7A)
WHITE = (255, 255, 255)

# Shares of the icon size. A phone can cut the icon to a circle of 80 percent, so both ends of the pin
# stay less than 0.4 from the middle of the icon.
HEAD_Y = 0.37
HEAD_RADIUS = 0.25
HOLE_RADIUS = 0.11
TIP_Y = 0.88

# Each pixel on an edge is the mean of SAMPLES x SAMPLES points.
SAMPLES = 4


def measure_distance(x: float, y: float) -> float:
    """Return how far a point is outside the mark, negative inside. All values are shares of the size."""
    x, y = abs(x - 0.5), y - HEAD_Y
    from_centre = math.hypot(x, y)
    # The side of the pin is the tangent from the tip to the head, and (cos, sin) is its normal.
    sin = HEAD_RADIUS / (TIP_Y - HEAD_Y)
    cos = math.sqrt(1 - sin * sin)
    along_normal = cos * x + sin * y if cos * y > sin * x else from_centre
    return max(along_normal - HEAD_RADIUS, HOLE_RADIUS - from_centre)


def measure_cover(column: int, row: int, size: int) -> float:
    """Return the share of a pixel that the mark covers."""
    distance = measure_distance((column + 0.5) / size, (row + 0.5) / size)
    if abs(distance) * size > 1:
        return float(distance < 0)
    steps = [(step + 0.5) / SAMPLES for step in range(SAMPLES)]
    inside = sum(measure_distance((column + dx) / size, (row + dy) / size) < 0 for dy in steps for dx in steps)
    return inside / SAMPLES**2


def make_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def draw_icon(size: int) -> bytes:
    """Return the icon as a PNG file, 8-bit RGB without alpha."""
    raw = bytearray()
    for row in range(size):
        raw.append(0)  # row filter "none"
        for column in range(size):
            cover = measure_cover(column, row, size)
            raw.extend(round(low + cover * (high - low)) for low, high in zip(BACKGROUND, WHITE, strict=True))
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    chunks = [(b"IHDR", header), (b"IDAT", zlib.compress(bytes(raw), 9)), (b"IEND", b"")]
    return SIGNATURE + b"".join(make_chunk(kind, data) for kind, data in chunks)


def read_chunks(png: bytes) -> list[tuple[bytes, bytes]]:
    """Return the chunks with the image data decompressed. Raise ValueError or zlib.error for a damaged file."""
    if not png.startswith(SIGNATURE):
        raise ValueError("not a PNG file")
    chunks = []
    position = len(SIGNATURE)
    while position < len(png):
        end = position + 12 + int.from_bytes(png[position : position + 4], "big")
        kind, data = png[position + 4 : position + 8], png[position + 8 : end - 4]
        if png[position:end] != make_chunk(kind, data):
            raise ValueError("damaged chunk")
        chunks.append((kind, zlib.decompress(data) if kind == b"IDAT" else data))
        position = end
    return chunks


def find_changed(folder: Path) -> list[str]:
    """Return the names of the icons that are missing or different.

    The compressed bytes can differ between zlib versions, so the comparison uses the decompressed image data.
    """
    changed = []
    for name, size in ICONS.items():
        try:
            same = read_chunks((folder / name).read_bytes()) == read_chunks(draw_icon(size))
        except (FileNotFoundError, ValueError, zlib.error):
            same = False
        if not same:
            changed.append(name)
    return changed


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Make the home screen icons of the Waypoint web app.")
    parser.add_argument("--check", action="store_true", help="write nothing, exit 1 when an icon differs")
    if parser.parse_args(arguments).check:
        changed = find_changed(FOLDER)
        for name in changed:
            print(f"missing or different: {name}")
        return 1 if changed else 0
    for name, size in ICONS.items():
        (FOLDER / name).write_bytes(draw_icon(size))
        print(f"wrote {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
