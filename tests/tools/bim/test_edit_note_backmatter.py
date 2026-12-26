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
COMBINE_ERROR = (
    "use one kind of change per call: --backmatter, --backmatter-add, --backmatter-del or the frontmatter flags"
)

EXISTING_BACKMATTER = "\n---\n\n- webx:: keep\n- web:: https://old\n- video:: v\n"
FIELD_NOTE = "---\ntitle: P\ntype: note\n---\n\n# P\n\nBody.\n\n---\n\n- us:: A\n- psd::\n"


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


@pytest.fixture
def field_note(tmp_path: Path) -> Path:
    p = tmp_path / "202401151033 Field note.md"
    p.write_text(FIELD_NOTE, encoding="utf-8")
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
    @pytest.mark.usefixtures("parser")
    @pytest.mark.parametrize("value", ["{x", "*todo*"])
    def test_unreadable_reference_leaves_the_original_note(
        self, runner: CliRunner, linked_note: Path, value: str
    ) -> None:
        before = linked_note.read_bytes()

        result = edit(runner, linked_note, "--backmatter", f"web={value}")

        assert linked_note.read_bytes() == before
        assert result.exit_code == 1
        assert "Failed to parse reference:" in output_text(result)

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
            (["--backmatter", "us=A", "--backmatter", "us=a\nb"], VALUE_ERROR.format(key="us")),
            (["--backmatter", "us=a\nb", "--backmatter", "us=A"], VALUE_ERROR.format(key="us")),
            (["--backmatter", "us=A", "--backmatter", "us= ", "--backmatter", "us=B"], VALUE_ERROR.format(key="us")),
            (["--backmatter", "us=A", "--backmatter", "us=B", "--backmatter", "us=a\rb"], VALUE_ERROR.format(key="us")),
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
            "repeated-key-multiline-second",
            "repeated-key-multiline-first",
            "repeated-key-blank-middle",
            "repeated-key-carriage-return-third",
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


def stripped_backmatter(content: str) -> list[str]:
    return [line.rstrip() for line in backmatter_lines(content)]


class TestEditBackmatterKinds:
    def test_backmatter_add_appends_once(self, runner: CliRunner, field_note: Path) -> None:
        first = edit(runner, field_note, "--backmatter-add", "us=B")
        second = edit(runner, field_note, "--backmatter-add", "us=B")

        assert first.exit_code == 0, first.output
        assert second.exit_code == 0, second.output
        content = field_note.read_text(encoding="utf-8")
        assert "- us:: A\n- us:: B\n- psd::" in content
        assert content.count("- us:: B") == 1
        meta = frontmatter(content)
        assert meta["title"] == "P"
        assert meta["type"] == "note"
        assert not {"us", "psd", "web"} & set(meta)

        third = edit(
            runner, field_note, "--backmatter-add", "us= B ", "--backmatter-add", "us=C", "--backmatter-add", "web=W"
        )

        assert third.exit_code == 0, third.output
        content = field_note.read_text(encoding="utf-8")
        assert stripped_backmatter(content) == ["- us:: A", "- us:: B", "- us:: C", "- psd::", "- web:: W"]
        assert "Body." in content.rsplit("\n---\n", 1)[0]

    def test_backmatter_add_appends_values_in_given_order(self, runner: CliRunner, field_note: Path) -> None:
        result = edit(
            runner, field_note, "--backmatter-add", "us=Z", "--backmatter-add", "us=Y", "--backmatter-add", "us=X"
        )

        assert result.exit_code == 0, result.output
        content = field_note.read_text(encoding="utf-8")
        assert stripped_backmatter(content) == ["- us:: A", "- us:: Z", "- us:: Y", "- us:: X", "- psd::"]

    def test_backmatter_add_edits_every_given_path(self, runner: CliRunner, field_note: Path, tmp_path: Path) -> None:
        other = tmp_path / "202401151034 Other field note.md"
        other.write_text(FIELD_NOTE, encoding="utf-8")

        result = edit(runner, field_note, str(other), "--backmatter-add", "us=B")

        assert result.exit_code == 0, result.output
        for path in (field_note, other):
            assert stripped_backmatter(path.read_text(encoding="utf-8")) == ["- us:: A", "- us:: B", "- psd::"]

    def test_backmatter_del_edits_every_given_path(self, runner: CliRunner, field_note: Path, tmp_path: Path) -> None:
        other = tmp_path / "202401151034 Other field note.md"
        other.write_text(FIELD_NOTE, encoding="utf-8")

        result = edit(runner, field_note, str(other), "--backmatter-del", "psd")

        assert result.exit_code == 0, result.output
        for path in (field_note, other):
            content = path.read_text(encoding="utf-8")
            assert "psd::" not in content
            assert stripped_backmatter(content) == ["- us:: A"]

    @pytest.mark.parametrize("value", ["PSD-1", "PSD-2"])
    def test_backmatter_add_fills_empty_field(self, runner: CliRunner, field_note: Path, value: str) -> None:
        result = edit(runner, field_note, "--backmatter-add", f"psd={value}")

        assert result.exit_code == 0, result.output
        content = field_note.read_text(encoding="utf-8")
        assert f"- psd:: {value}" in content
        assert "- psd::\n" not in content
        assert content.count("psd::") == 1
        assert stripped_backmatter(content) == ["- us:: A", f"- psd:: {value}"]

    @pytest.mark.parametrize(
        ("items", "gone", "kept", "rules"),
        [
            (["--backmatter-del", "psd"], "psd::", ["- us:: A"], 2),
            (["--backmatter-del", "us"], "us::", ["- psd::"], 2),
            (["--backmatter-del", "us", "--backmatter-del", "psd"], "::", [], 1),
        ],
        ids=["psd", "us", "all-fields"],
    )
    def test_backmatter_del_removes_field(
        self, runner: CliRunner, field_note: Path, items: list[str], gone: str, kept: list[str], rules: int
    ) -> None:
        result = edit(runner, field_note, *items)

        assert result.exit_code == 0, result.output
        content = field_note.read_text(encoding="utf-8")
        assert gone not in content
        assert content.count("\n---\n") == rules
        assert "Body." in content
        meta = frontmatter(content)
        assert meta["title"] == "P"
        assert meta["type"] == "note"
        assert not {"us", "psd", "web"} & set(meta)
        if kept:
            assert stripped_backmatter(content) == kept

    def test_backmatter_set_repeated_key_writes_lines(self, runner: CliRunner, field_note: Path) -> None:
        result = edit(runner, field_note, "--backmatter", "us=X", "--backmatter", "us=Y", "--backmatter", "us= X ")

        assert result.exit_code == 0, result.output
        content = field_note.read_text(encoding="utf-8")
        assert "- us:: X\n- us:: Y" in content
        assert "- us:: A" not in content
        assert content.count("- us:: X") == 1
        assert stripped_backmatter(content) == ["- us:: X", "- us:: Y", "- psd::"]

    @pytest.mark.parametrize(
        ("items", "expected"),
        [
            (["--backmatter", "us=Y", "--backmatter", "us=X"], ["- us:: Y", "- us:: X", "- psd::"]),
            (
                ["--backmatter", "us=X", "--backmatter", "us=Y", "--backmatter", "us=Z"],
                ["- us:: X", "- us:: Y", "- us:: Z", "- psd::"],
            ),
            (
                ["--backmatter", "us=Z", "--backmatter", "us=Y", "--backmatter", "us=X", "--backmatter", "us=W"],
                ["- us:: Z", "- us:: Y", "- us:: X", "- us:: W", "- psd::"],
            ),
        ],
        ids=["given-order", "three-values", "four-reversed"],
    )
    def test_backmatter_set_keeps_every_value_in_given_order(
        self, runner: CliRunner, field_note: Path, items: list[str], expected: list[str]
    ) -> None:
        result = edit(runner, field_note, *items)

        assert result.exit_code == 0, result.output
        assert stripped_backmatter(field_note.read_text(encoding="utf-8")) == expected

    @pytest.mark.parametrize(
        "items",
        [
            ["--backmatter-add", "us=B", "--backmatter-del", "psd"],
            ["--backmatter", "us=X", "--backmatter-add", "us=B"],
            ["--backmatter", "us=X", "--backmatter-del", "psd"],
            ["--backmatter-add", "us=B", "-s", "a=b"],
            ["--title", "X", "--backmatter-del", "psd"],
            ["--backmatter", "us=X", "-s", "a=b"],
            ["--backmatter", "us=X", "--tags", "a"],
            ["--tags", "a", "--backmatter-add", "us=B"],
            ["--backmatter-add", "us=B", "--publish"],
            ["--backmatter-del", "psd", "-s", "a=b"],
            ["--backmatter-del", "psd", "--processed"],
            ["--type", "project", "--backmatter-del", "psd"],
        ],
        ids=[
            "add-del",
            "set-add",
            "set-del",
            "add-set-flag",
            "title-del",
            "set-set-flag",
            "set-tags",
            "tags-add",
            "add-publish",
            "del-set-flag",
            "del-processed",
            "type-del",
        ],
    )
    def test_two_kinds_of_change_fail(self, runner: CliRunner, field_note: Path, items: list[str]) -> None:
        before = field_note.read_bytes()

        result = edit(runner, field_note, *items)

        assert result.exit_code == 1
        assert COMBINE_ERROR in output_text(result)
        assert field_note.read_bytes() == before

    @pytest.mark.parametrize(
        ("items", "message"),
        [
            (["--backmatter-del", "Psd"], KEY_ERROR.format(key="Psd")),
            (["--backmatter-del", "us", "--backmatter-del", "Psd"], KEY_ERROR.format(key="Psd")),
            (["--backmatter-del", "my_key"], KEY_ERROR.format(key="my_key")),
            (["--backmatter-add", "us"], "invalid --backmatter-add 'us': use key=value"),
            (["--backmatter-add", "Us=B"], KEY_ERROR.format(key="Us")),
            (["--backmatter-add", "us=B", "--backmatter-add", "psd= "], VALUE_ERROR.format(key="psd")),
            (["--backmatter-del", "web/x"], KEY_ERROR.format(key="web/x")),
            (["--backmatter-del", "a::b"], KEY_ERROR.format(key="a::b")),
            (["--backmatter-del", "-web"], KEY_ERROR.format(key="-web")),
            (["--backmatter-del", "wéb"], KEY_ERROR.format(key="wéb")),
            (["--backmatter-add", "us=a\nb"], VALUE_ERROR.format(key="us")),
            (["--backmatter-add", "us=a\rb"], VALUE_ERROR.format(key="us")),
        ],
        ids=[
            "del-uppercase",
            "del-second-bad",
            "del-underscore",
            "add-no-equals",
            "add-bad-key",
            "add-blank-value",
            "del-slash",
            "del-double-colon",
            "del-leading-dash",
            "del-accented",
            "add-multiline-value",
            "add-carriage-return-value",
        ],
    )
    def test_invalid_del_key_fails(self, runner: CliRunner, field_note: Path, items: list[str], message: str) -> None:
        before = field_note.read_bytes()

        result = edit(runner, field_note, *items)

        assert result.exit_code == 1
        assert message in output_text(result)
        assert "Traceback" not in result.output
        assert field_note.read_bytes() == before
