from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from bim.cli import cli
from click.testing import CliRunner, Result

KEY_ERROR = "invalid backmatter key '{key}': use lowercase letters, digits and '-'"
VALUE_ERROR = "backmatter '{key}' needs a value on one line"
ITEM_ERROR = "invalid --backmatter '{item}': use key=value"
COMBINE_ERROR = "--backmatter cannot be combined with other changes; run bim edit twice"

EXISTING_BACKMATTER = "\n---\n\n- webx:: keep\n- web:: https://old\n- video:: v\n"


@pytest.fixture
def note(tmp_path: Path, minimal_zettel: str) -> Path:
    p = tmp_path / "202401151030 Test note.md"
    p.write_text(minimal_zettel, encoding="utf-8")
    return p


@pytest.fixture
def linked_note(tmp_path: Path, minimal_zettel: str) -> Path:
    p = tmp_path / "202401151031 Linked note.md"
    p.write_text(minimal_zettel + EXISTING_BACKMATTER, encoding="utf-8")
    return p


def frontmatter(content: str) -> dict:
    """Return the YAML between the first two ``---`` lines."""
    _, raw, _ = content.split("---\n", 2)
    return yaml.safe_load(raw)


def backmatter_lines(content: str) -> list[str]:
    """Return the non-blank lines after the last ``---`` rule of a note."""
    tail = content.rsplit("\n---\n", 1)[1]
    return [line for line in tail.splitlines() if line.strip()]


def edit(runner: CliRunner, path: Path, *args: str) -> Result:
    """Run ``bim edit PATH ARGS`` and prove the edit TUI never opened."""
    with patch("bim.tui.edit_note.EditNoteApp") as mock_app:
        result = runner.invoke(cli, ["edit", str(path), *args], catch_exceptions=False)
    mock_app.assert_not_called()
    return result


def output_text(result: Result) -> str:
    return " ".join(result.output.split())


class TestEditBackmatter:
    @pytest.mark.parametrize(
        ("items", "expected"),
        [
            (["--backmatter", "web=https://x"], ["- web:: https://x"]),
            (["--backmatter", "video=  https://y  "], ["- video:: https://y"]),
            (
                ["--backmatter", "web=https://x?a=b", "--backmatter", "src-2=s"],
                ["- web:: https://x?a=b", "- src-2:: s"],
            ),
        ],
        ids=["web", "stripped-video", "two-in-order"],
    )
    def test_edit_backmatter_adds_link_and_keeps_frontmatter(
        self, runner: CliRunner, note: Path, tmp_path: Path, minimal_zettel: str, items: list[str], expected: list[str]
    ) -> None:
        sibling = tmp_path / "202401151032 Other note.md"
        sibling.write_text(minimal_zettel, encoding="utf-8")

        result = edit(runner, note, *items)

        assert result.exit_code == 0, result.output
        content = note.read_text(encoding="utf-8")
        assert backmatter_lines(content) == expected
        meta = frontmatter(content)
        assert not {"web", "video", "src-2"} & set(meta)
        assert meta["title"] == "Original Title"
        assert meta["tags"] == ["alpha", "beta"]
        assert "Some body text." in content.rsplit("\n---\n", 1)[0]
        assert sibling.read_text(encoding="utf-8") == minimal_zettel

    def test_edit_backmatter_writes_every_given_path(self, runner: CliRunner, note: Path, linked_note: Path) -> None:
        with patch("bim.tui.edit_note.EditNoteApp") as mock_app:
            result = runner.invoke(
                cli, ["edit", str(note), str(linked_note), "--backmatter", "web=https://x"], catch_exceptions=False
            )

        mock_app.assert_not_called()
        assert result.exit_code == 0, result.output
        assert backmatter_lines(note.read_text(encoding="utf-8")) == ["- web:: https://x"]
        assert backmatter_lines(linked_note.read_text(encoding="utf-8")) == [
            "- webx:: keep",
            "- web:: https://x",
            "- video:: v",
        ]

    @pytest.mark.parametrize(
        ("items", "expected"),
        [
            (["--backmatter", "web=https://new"], ["- webx:: keep", "- web:: https://new", "- video:: v"]),
            (["--backmatter", "video=w"], ["- webx:: keep", "- web:: https://old", "- video:: w"]),
            (
                ["--backmatter", "video=w", "--backmatter", "src=s"],
                ["- webx:: keep", "- web:: https://old", "- video:: w", "- src:: s"],
            ),
        ],
        ids=["replace-middle", "replace-last", "replace-and-add"],
    )
    def test_edit_backmatter_replaces_existing_link(
        self, runner: CliRunner, linked_note: Path, items: list[str], expected: list[str]
    ) -> None:
        result = edit(runner, linked_note, *items)

        assert result.exit_code == 0, result.output
        content = linked_note.read_text(encoding="utf-8")
        assert backmatter_lines(content) == expected
        assert content.count("\n---\n") == 2
        assert not {"web", "webx", "video", "src"} & set(frontmatter(content))

    def test_edit_backmatter_with_set_fails(self, runner: CliRunner, linked_note: Path) -> None:
        before = linked_note.read_bytes()

        result = edit(runner, linked_note, "--backmatter", "web=x", "-s", "a=b")

        assert result.exit_code == 1
        assert COMBINE_ERROR in output_text(result)
        assert linked_note.read_bytes() == before

    @pytest.mark.parametrize(
        "other",
        [["--title", "X"], ["--tags", "a"], ["--type", "project"], ["--processed"], ["--publish"]],
        ids=["title", "tags", "type", "processed", "publish"],
    )
    def test_edit_backmatter_with_other_change_fails(self, runner: CliRunner, note: Path, other: list[str]) -> None:
        before = note.read_bytes()

        result = edit(runner, note, *other, "--backmatter", "web=x")

        assert result.exit_code == 1
        assert COMBINE_ERROR in output_text(result)
        assert note.read_bytes() == before

    @pytest.mark.parametrize(
        ("items", "message"),
        [
            (["--backmatter", "web"], ITEM_ERROR.format(item="web")),
            (["--backmatter", "web=https://x", "--backmatter", "video"], ITEM_ERROR.format(item="video")),
            (["--backmatter", "Web=x"], KEY_ERROR.format(key="Web")),
            (["--backmatter", "my_key=x"], KEY_ERROR.format(key="my_key")),
            (["--backmatter", "-web=x"], KEY_ERROR.format(key="-web")),
            (["--backmatter", "web=https://x", "--backmatter", "Video=y"], KEY_ERROR.format(key="Video")),
            (["--backmatter", "a::b=x"], KEY_ERROR.format(key="a::b")),
            (["--backmatter", "web/x=x"], KEY_ERROR.format(key="web/x")),
            (["--backmatter", "web.x=x"], KEY_ERROR.format(key="web.x")),
            (["--backmatter", "wéb=x"], KEY_ERROR.format(key="wéb")),
            (["--backmatter", "=x"], ITEM_ERROR.format(item="=x")),
            (["--backmatter", "web="], VALUE_ERROR.format(key="web")),
            (["--backmatter", "video=   "], VALUE_ERROR.format(key="video")),
            (["--backmatter", "web=a\nb"], VALUE_ERROR.format(key="web")),
            (["--backmatter", "web=a\rb"], VALUE_ERROR.format(key="web")),
            (["--backmatter", "web=https://x", "--backmatter", "src= "], VALUE_ERROR.format(key="src")),
        ],
        ids=[
            "no-equals",
            "second-no-equals",
            "uppercase-key",
            "underscore-key",
            "leading-dash-key",
            "second-bad-key",
            "double-colon-key",
            "slash-key",
            "dot-key",
            "accented-key",
            "empty-key",
            "empty-value",
            "blank-value",
            "multiline-value",
            "carriage-return-value",
            "second-blank-value",
        ],
    )
    def test_edit_bad_backmatter_fails_and_leaves_file(
        self, runner: CliRunner, linked_note: Path, items: list[str], message: str
    ) -> None:
        before = linked_note.read_bytes()

        result = edit(runner, linked_note, *items)

        assert result.exit_code == 1
        assert message in output_text(result)
        assert "Traceback" not in result.output
        assert linked_note.read_bytes() == before
