from __future__ import annotations

import functools
import importlib.util
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import zlib
from itertools import groupby, pairwise
from pathlib import Path

import pytest

_root = Path(__file__).resolve().parents[2]
_script = _root / "tools" / "lib" / "gen_waypoint_icons.py"
_spec = importlib.util.spec_from_file_location("gen_waypoint_icons", _script)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["gen_waypoint_icons"] = _mod
_spec.loader.exec_module(_mod)

find_changed = _mod.find_changed
main = _mod.main
draw_icon_again = _mod.draw_icon
# A size of 512 takes time, and the same size always gives the same bytes.
draw_icon = functools.cache(_mod.draw_icon)

FRONTEND = Path("src/tools/waypoint/adapters/web/frontend")
STATIC = _root / FRONTEND / "static"
SIZES = {"icon-192.png": 192, "icon-512.png": 512, "apple-touch-icon.png": 180}

SIGNATURE = b"\x89PNG\r\n\x1a\n"
BACKGROUND = (0x0B, 0x5C, 0x7A)
WHITE = (255, 255, 255)

Colour = tuple[int, int, int]
Chunk = tuple[bytes, bytes]

each_size = pytest.mark.parametrize("size", SIZES.values())
each_name = pytest.mark.parametrize("name", SIZES)


def read_chunks(png: bytes) -> list[Chunk]:
    assert png[:8] == SIGNATURE
    chunks = []
    position = 8
    while position < len(png):
        (length,) = struct.unpack_from(">I", png, position)
        kind = png[position + 4 : position + 8]
        data = png[position + 8 : position + 8 + length]
        (crc,) = struct.unpack_from(">I", png, position + 8 + length)
        assert crc == zlib.crc32(kind + data), f"wrong CRC of {kind!r}"
        chunks.append((kind, data))
        position += 12 + length
    return chunks


def join_chunks(chunks: list[Chunk]) -> bytes:
    parts = [
        struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data)) for kind, data in chunks
    ]
    return SIGNATURE + b"".join(parts)


def read_size(png: bytes) -> tuple[int, int]:
    assert png[:8] == SIGNATURE
    assert png[12:16] == b"IHDR"
    return struct.unpack_from(">II", png, 16)


def read_image_data(png: bytes) -> bytes:
    return zlib.decompress(b"".join(data for kind, data in read_chunks(png) if kind == b"IDAT"))


def replace_image_data(png: bytes, raw: bytes, level: int = 6) -> bytes:
    """Put other image data into a PNG and keep all its other chunks."""
    chunks = []
    for kind, data in read_chunks(png):
        if kind != b"IDAT":
            chunks.append((kind, data))
        elif all(known != b"IDAT" for known, _ in chunks):
            chunks.append((kind, zlib.compress(raw, level)))
    return join_chunks(chunks)


def _paeth(left: int, up: int, corner: int) -> int:
    guess = left + up - corner
    return min((left, up, corner), key=lambda value: abs(guess - value))


def read_rows(png: bytes) -> list[bytes]:
    """Undo the row filters of an 8-bit RGB image without interlace."""
    width, height = read_size(png)
    assert read_chunks(png)[0][1][8:] == bytes([8, 2, 0, 0, 0])
    raw = read_image_data(png)
    stride = width * 3
    assert len(raw) == height * (stride + 1)
    rows = []
    above = bytes(stride)
    for start in range(0, len(raw), stride + 1):
        method = raw[start]
        assert method <= 4
        row = bytearray(raw[start + 1 : start + 1 + stride])
        for i in range(stride if method else 0):
            left = row[i - 3] if i >= 3 else 0
            corner = above[i - 3] if i >= 3 else 0
            up = above[i]
            predicted = (0, left, up, (left + up) // 2, _paeth(left, up, corner) if method == 4 else 0)[method]
            row[i] = (row[i] + predicted) & 0xFF
        above = bytes(row)
        rows.append(above)
    return rows


@functools.cache
def drawn_rows(size: int) -> list[bytes]:
    return read_rows(draw_icon(size))


def pixel(rows: list[bytes], x: int, y: int) -> Colour:
    red, green, blue = rows[y][3 * x : 3 * x + 3]
    return red, green, blue


def middle_column(rows: list[bytes]) -> list[Colour]:
    return [pixel(rows, len(rows) // 2, y) for y in range(len(rows))]


def hole_centre(rows: list[bytes]) -> int:
    """The row in the middle of the hole."""
    column = middle_column(rows)
    start = column.index(BACKGROUND, column.index(WHITE))
    stop = next(y for y in range(start, len(column)) if column[y] != BACKGROUND)
    return (start + stop) // 2


def mark_ends(rows: list[bytes]) -> tuple[int, int]:
    """The first and the last row that the mark touches."""
    touched = [y for y, row in enumerate(rows) if row != bytes(BACKGROUND) * len(rows)]
    return touched[0], touched[-1]


def mark_widths(rows: list[bytes]) -> list[int]:
    """The width of the mark in each row that it touches, the hole included."""
    widths = []
    for y in range(len(rows)):
        inside = [x for x in range(len(rows)) if pixel(rows, x, y) != BACKGROUND]
        if inside:
            widths.append(inside[-1] - inside[0] + 1)
    return widths


def write_icons(folder: Path, without: tuple[str, ...] = ()) -> Path:
    for name, size in SIZES.items():
        if name not in without:
            (folder / name).write_bytes(draw_icon(size))
    return folder


def change_byte(png: bytes, offset: int) -> bytes:
    raw = bytearray(read_image_data(png))
    raw[offset] ^= 1
    return replace_image_data(png, bytes(raw))


def folder_state(folder: Path) -> dict[str, tuple[bytes, int]]:
    return {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.iterdir()}


@pytest.fixture(autouse=True)
def draw_each_size_once(monkeypatch):
    monkeypatch.setattr(_mod, "draw_icon", draw_icon)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """An empty folder that the command uses in place of the real one."""
    static = tmp_path / "static"
    static.mkdir()
    monkeypatch.setattr(_mod, "FOLDER", static)
    return static


class TestPngFile:
    def test_icons_are_the_three_home_screen_files(self):
        assert list(_mod.ICONS.items()) == list(SIZES.items())

    @each_size
    def test_header_gives_the_size_and_rgb_with_8_bits(self, size):
        kind, header = read_chunks(draw_icon(size))[0]
        assert kind == b"IHDR"
        assert struct.unpack(">IIBB", header[:10]) == (size, size, 8, 2)

    @each_size
    def test_file_has_only_the_header_the_image_data_and_the_end(self, size):
        kinds = [kind for kind, _ in groupby(kind for kind, _ in read_chunks(draw_icon(size)))]
        assert kinds == [b"IHDR", b"IDAT", b"IEND"]

    def test_same_size_gives_the_same_bytes_again(self):
        assert draw_icon_again(180) == draw_icon(180)


class TestPicture:
    @each_size
    def test_only_background_outside_the_middle_80_percent(self, size):
        rows = drawn_rows(size)
        margin = size // 10
        edge = bytes(BACKGROUND) * margin
        assert all(row == bytes(BACKGROUND) * size for row in rows[:margin] + rows[-margin:])
        assert all(row.startswith(edge) and row.endswith(edge) for row in rows)

    @each_size
    def test_mark_fills_at_least_half_of_the_height_around_the_middle(self, size):
        first, last = mark_ends(drawn_rows(size))
        assert (last - first + 1) / size >= 0.5
        assert abs((first + last) / 2 - size / 2) <= 0.05 * size

    @each_size
    def test_middle_column_crosses_the_mark_and_its_hole(self, size):
        pure = [colour for colour in middle_column(drawn_rows(size)) if colour in (BACKGROUND, WHITE)]
        assert [colour for colour, _ in groupby(pure)] == [BACKGROUND, WHITE, BACKGROUND, WHITE, BACKGROUND]

    @each_size
    def test_hole_is_round(self, size):
        rows = drawn_rows(size)
        x, y = size // 2, hole_centre(rows)
        reaches = []
        for dx, dy in [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]:
            steps = next(k for k in range(1, size // 2) if pixel(rows, x + k * dx, y + k * dy) != BACKGROUND)
            reaches.append(steps * math.hypot(dx, dy))
        # Three pixels for the pixel grid: a square hole reaches 1.4 times as far to its corners.
        assert max(reaches) - min(reaches) <= 3
        assert min(reaches) >= 0.05 * size

    @each_size
    def test_mark_is_the_same_left_and_right(self, size):
        for y, row in enumerate(drawn_rows(size)):
            for channel in range(3):
                values = row[channel::3]
                assert all(abs(a - b) <= 1 for a, b in zip(values, reversed(values), strict=True)), f"row {y}"

    @each_size
    def test_lower_end_is_narrower_than_the_head(self, size):
        widths = mark_widths(drawn_rows(size))
        depth = len(widths) // 10
        # Same distance from both ends, so that a plain ring does not pass.
        assert widths[-1 - depth] + 2 < widths[depth]
        assert widths.index(max(widths)) < len(widths) // 2

    @each_size
    def test_outline_has_no_barbs(self, size):
        rows = drawn_rows(size)
        widths = mark_widths(rows)
        assert all(below <= above for above, below in pairwise(widths[widths.index(max(widths)) :]))
        # A barb can be the widest row itself. It is a sudden step, but a drop shape grows by a pixel per side at most.
        below_hole = widths[hole_centre(rows) - mark_ends(rows)[0] :]
        assert all(below - above <= 2 for above, below in pairwise(below_hole))

    @each_size
    def test_edges_are_smooth_mixes_of_the_two_colours(self, size):
        rows = drawn_rows(size)
        pixels = [pixel(rows, x, y) for y in range(size) for x in range(size)]
        between = [colour for colour in pixels if colour not in (BACKGROUND, WHITE)]
        assert len(set(between)) >= 3
        # A staircase outline has too few mixed pixels, a blur has too many.
        assert size <= len(between) <= 5 * size
        for colour in set(between):
            share = (colour[0] - BACKGROUND[0]) / (WHITE[0] - BACKGROUND[0])
            assert 0 <= share <= 1
            mixed = [low + share * (high - low) for low, high in zip(BACKGROUND, WHITE, strict=True)]
            assert all(abs(a - b) <= 1 for a, b in zip(colour, mixed, strict=True)), colour


class TestFindChanged:
    def test_good_icons_are_no_change(self, folder):
        assert find_changed(write_icons(folder)) == []

    def test_other_compression_is_no_change(self, folder):
        write_icons(folder)
        same_bytes = []
        for level in (0, 1, 9):
            for name, size in SIZES.items():
                png = replace_image_data(draw_icon(size), read_image_data(draw_icon(size)), level)
                same_bytes.append(png == draw_icon(size))
                (folder / name).write_bytes(png)
            assert find_changed(folder) == [], f"level {level}"
        assert not all(same_bytes)

    @each_name
    def test_names_a_missing_icon(self, folder, name):
        write_icons(folder, without=(name,))
        (folder / f"old-{name}").write_bytes(draw_icon(SIZES[name]))
        assert find_changed(folder) == [name]

    @pytest.mark.parametrize(
        ("name", "offset"),
        [("icon-192.png", 1), ("icon-512.png", 256 * (512 * 3 + 1) + 768), ("apple-touch-icon.png", -1)],
        ids=["first pixel", "middle", "last pixel"],
    )
    def test_names_an_icon_with_a_changed_pixel(self, folder, name, offset):
        write_icons(folder)
        (folder / name).write_bytes(change_byte(draw_icon(SIZES[name]), offset))
        assert find_changed(folder) == [name]

    @pytest.mark.parametrize(
        ("name", "other"), [("icon-192.png", 180), ("icon-512.png", 192), ("apple-touch-icon.png", 192)]
    )
    def test_names_an_icon_of_the_wrong_size(self, folder, name, other):
        write_icons(folder)
        (folder / name).write_bytes(draw_icon(other))
        assert find_changed(folder) == [name]

    @pytest.mark.parametrize(
        "header",
        [struct.pack(">IIBBBBB", 192, 192, 8, 2, 0, 0, 1), struct.pack(">IIBBBBB", 96, 384, 8, 2, 0, 0, 0)],
        ids=["interlace", "width and height"],
    )
    def test_names_an_icon_with_only_another_header(self, folder, header):
        write_icons(folder)
        chunks = read_chunks(draw_icon(192))
        (folder / "icon-192.png").write_bytes(join_chunks([(b"IHDR", header), *chunks[1:]]))
        assert find_changed(folder) == ["icon-192.png"]

    @pytest.mark.parametrize(
        "extra",
        [(b"tRNS", struct.pack(">HHH", *BACKGROUND)), (b"gAMA", struct.pack(">I", 45455))],
        ids=["tRNS", "gAMA"],
    )
    def test_names_an_icon_with_one_more_chunk(self, folder, extra):
        write_icons(folder)
        chunks = read_chunks(draw_icon(192))
        (folder / "icon-192.png").write_bytes(join_chunks([chunks[0], extra, *chunks[1:]]))
        assert find_changed(folder) == ["icon-192.png"]

    @pytest.mark.parametrize(
        "damage",
        [
            lambda png: b"",
            lambda png: b"no picture",
            lambda png: SIGNATURE,
            lambda png: png[:20],
            lambda png: png[: len(png) // 2],
            lambda png: png[:-12],
            lambda png: png[:-1],
            lambda png: png[:29] + bytes([png[29] ^ 1]) + png[30:],
            lambda png: png[:-13] + bytes([png[-13] ^ 1]) + png[-12:],
        ],
        ids=[
            "empty",
            "text",
            "signature only",
            "cut in header",
            "cut in the middle",
            "no end chunk",
            "last byte cut",
            "wrong CRC of the header",
            "wrong CRC of the image data",
        ],
    )
    def test_names_a_damaged_file(self, folder, damage):
        write_icons(folder)
        (folder / "icon-512.png").write_bytes(damage(draw_icon(512)))
        assert find_changed(folder) == ["icon-512.png"]

    def test_names_all_in_the_order_of_the_icons(self, folder):
        assert find_changed(folder) == list(SIZES)
        write_icons(folder, without=("apple-touch-icon.png",))
        (folder / "icon-192.png").write_bytes(b"")
        assert find_changed(folder) == ["icon-192.png", "apple-touch-icon.png"]


class TestCommand:
    def test_writes_the_three_icons(self, folder):
        (folder / "icon-192.png").write_bytes(b"old")
        assert main([]) == 0
        written = {path.name: path.read_bytes() for path in folder.iterdir()}
        assert written == {name: draw_icon(size) for name, size in SIZES.items()}

    def test_check_accepts_good_icons_and_leaves_them(self, folder):
        before = folder_state(write_icons(folder))
        assert main(["--check"]) == 0
        assert folder_state(folder) == before

    def test_check_names_the_bad_icons_and_leaves_them(self, folder, capsys):
        write_icons(folder, without=("icon-512.png",))
        (folder / "apple-touch-icon.png").write_bytes(change_byte(draw_icon(180), -1))
        before = folder_state(folder)
        assert main(["--check"]) == 1
        output = capsys.readouterr().out
        assert [name for name in SIZES if name in output] == ["icon-512.png", "apple-touch-icon.png"]
        assert folder_state(folder) == before

    def test_check_makes_no_folder(self, folder, monkeypatch, capsys):
        absent = folder / "absent"
        monkeypatch.setattr(_mod, "FOLDER", absent)
        assert main(["--check"]) == 1
        assert not absent.exists()
        output = capsys.readouterr().out
        assert all(name in output for name in SIZES)

    @pytest.mark.parametrize("argument", ["--chek", "check"])
    def test_refuses_an_unknown_argument_and_writes_nothing(self, folder, argument):
        before = folder_state(write_icons(folder))
        try:
            code = main([argument])
        except SystemExit as stop:
            code = stop.code
        assert code not in (0, None)
        assert folder_state(folder) == before

    def test_process_exits_0_for_the_committed_icons_from_any_folder(self, tmp_path):
        command = [sys.executable, str(_script), "--check"]
        result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, timeout=120, check=False)
        assert result.returncode == 0, result.stdout + result.stderr

    def test_process_exits_1_in_a_checkout_without_icons(self, tmp_path):
        copy = tmp_path / "tools" / "lib" / _script.name
        copy.parent.mkdir(parents=True)
        shutil.copyfile(_script, copy)
        command = [sys.executable, str(copy), "--check"]
        result = subprocess.run(command, cwd=_root, capture_output=True, text=True, timeout=120, check=False)
        assert result.returncode == 1, result.stdout + result.stderr
        assert all(name in result.stdout for name in SIZES)


class TestCommittedFiles:
    def test_command_uses_the_static_folder_of_the_frontend(self):
        assert _mod.FOLDER.resolve() == STATIC

    def test_committed_icons_equal_the_output_of_the_script(self):
        assert find_changed(STATIC) == []

    def test_manifest_has_exactly_the_agreed_values(self):
        manifest = json.loads((STATIC / "manifest.webmanifest").read_text(encoding="utf-8"))
        icon = {"type": "image/png", "purpose": "any maskable"}
        assert manifest == {
            "name": "Waypoint",
            "short_name": "Waypoint",
            "id": "/",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#f7f8fa",
            "theme_color": "#f7f8fa",
            "icons": [
                {"src": "/icon-192.png", "sizes": "192x192", **icon},
                {"src": "/icon-512.png", "sizes": "512x512", **icon},
            ],
        }

    def test_manifest_sizes_equal_the_headers_of_the_files(self):
        manifest = json.loads((STATIC / "manifest.webmanifest").read_text(encoding="utf-8"))
        assert manifest["icons"]
        for icon in manifest["icons"]:
            width, height = read_size((STATIC / icon["src"].removeprefix("/")).read_bytes())
            assert icon["sizes"] == f"{width}x{height}"

    def test_page_links_only_files_that_exist(self):
        page = (_root / FRONTEND / "src" / "app.html").read_text(encoding="utf-8")
        linked = re.findall(r'href="%sveltekit\.assets%/([^"]+)"', page)
        assert set(linked) == {"manifest.webmanifest", "icon-192.png", "apple-touch-icon.png"}
        assert [name for name in linked if not (STATIC / name).is_file()] == []
