from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from buvis.pybase.zettel.application.use_cases.create_zettel_use_case import CreateZettelUseCase
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)

NOTE_ID = 20231026120000


class _Template:
    name = "backmatter-test"

    def __init__(self, reference: dict[str, str] | None = None, hooks: list[Any] | None = None) -> None:
        self._reference = dict(reference or {})
        self._hooks = list(hooks or [])

    def questions(self) -> list[Any]:
        return []

    def hooks(self) -> list[Any]:
        return list(self._hooks)

    def build_data(self, answers: dict[str, Any]) -> ZettelData:
        return ZettelData(
            metadata={
                "id": NOTE_ID,
                "date": datetime(2023, 10, 26, 12, tzinfo=timezone.utc),
                "type": "note",
                "title": "Example Title",
            },
            reference=dict(self._reference),
            sections=[("# Example Title", "existing")],
        )


def _use_case(tmp_path: Path) -> CreateZettelUseCase:
    return CreateZettelUseCase(tmp_path, MarkdownZettelRepository(tmp_path))


def _backmatter_lines(text: str) -> list[str]:
    lines = text.splitlines()
    rule = len(lines) - 1 - lines[::-1].index("---")
    return [line for line in lines[rule + 1 :] if line]


def _text_before_rule(text: str) -> str:
    return text[: text.rindex("\n---\n")]


class _RecordingHookRunner:
    def __init__(self) -> None:
        self.calls: list[tuple[list[Any], dict[str, Any], Path]] = []

    def __call__(self, hooks: list[Any], data: ZettelData, zettelkasten_path: Path) -> None:
        self.calls.append((list(hooks), dict(data.reference), zettelkasten_path))


class TestBackmatterWrittenToFile:
    @pytest.mark.parametrize("url", ["https://x", "https://y.example/b"])
    def test_backmatter_is_written_after_rule(self, tmp_path: Path, url: str) -> None:
        backmatter = {"web": url}

        path = _use_case(tmp_path).execute(_Template(), {}, backmatter=backmatter)
        text = path.read_text(encoding="utf-8")

        assert path == tmp_path / f"{NOTE_ID}.md"
        assert text.endswith(f"---\n\n- web:: {url}\n")
        assert "web" not in _text_before_rule(text)
        assert backmatter == {"web": url}

    def test_mixed_case_keys_and_spaced_values_are_kept_verbatim(self, tmp_path: Path) -> None:
        template = _Template({"web": "old"})

        path = _use_case(tmp_path).execute(template, {}, backmatter={"Web": "https://X.example/A B"})

        assert _backmatter_lines(path.read_text(encoding="utf-8")) == [
            "- web:: old",
            "- Web:: https://X.example/A B",
        ]

    def test_empty_value_replaces_template_value(self, tmp_path: Path) -> None:
        template = _Template({"parent": "p", "web": "old"})

        path = _use_case(tmp_path).execute(template, {}, backmatter={"web": ""})
        lines = _backmatter_lines(path.read_text(encoding="utf-8"))

        assert lines[0] == "- parent:: p"
        assert [line.rstrip() for line in lines[1:]] == ["- web::"]
        assert "old" not in path.read_text(encoding="utf-8")

    def test_backmatter_replaces_template_key_in_place(self, tmp_path: Path) -> None:
        template = _Template({"parent": "p", "web": "old"})

        path = _use_case(tmp_path).execute(template, {}, backmatter={"web": "new"})

        assert _backmatter_lines(path.read_text(encoding="utf-8")) == ["- parent:: p", "- web:: new"]
        assert "old" not in path.read_text(encoding="utf-8")

    def test_new_keys_follow_template_keys_in_given_order(self, tmp_path: Path) -> None:
        template = _Template({"parent": "p"})

        path = _use_case(tmp_path).execute(
            template, {}, backmatter={"zeta": "z1", "alpha": "a1", "mid": "m1", "beta": "b1"}
        )

        assert _backmatter_lines(path.read_text(encoding="utf-8")) == [
            "- parent:: p",
            "- zeta:: z1",
            "- alpha:: a1",
            "- mid:: m1",
            "- beta:: b1",
        ]

    def test_body_stays_before_backmatter_rule(self, tmp_path: Path) -> None:
        path = _use_case(tmp_path).execute(_Template(), {}, body="body text here", backmatter={"web": "https://x"})
        text = path.read_text(encoding="utf-8")

        assert "body text here" in text
        assert text.index("body text here") < text.rindex("\n---\n")
        assert text.endswith("---\n\n- web:: https://x\n")

    @pytest.mark.parametrize("backmatter", [None, {}])
    def test_empty_backmatter_keeps_template_reference(self, tmp_path: Path, backmatter: dict[str, str] | None) -> None:
        template = _Template({"parent": "p", "web": "old"})

        path = _use_case(tmp_path).execute(template, {}, backmatter=backmatter)

        assert _backmatter_lines(path.read_text(encoding="utf-8")) == ["- parent:: p", "- web:: old"]


class TestBackmatterOnPrepare:
    def test_prepare_merges_backmatter_without_saving(self, tmp_path: Path) -> None:
        template = _Template({"parent": "p", "web": "old"})

        backmatter = {"web": "new", "source": "s", "via": "v", "ref": "r"}

        path, zettel = _use_case(tmp_path).prepare(template, {}, backmatter=backmatter)

        reference = zettel.get_data().reference
        assert reference == {"parent": "p", "web": "new", "source": "s", "via": "v", "ref": "r"}
        assert list(reference) == ["parent", "web", "source", "via", "ref"]
        assert not {"web", "source", "via", "ref"} & set(zettel.get_data().metadata)
        assert backmatter == {"web": "new", "source": "s", "via": "v", "ref": "r"}
        assert path == tmp_path / f"{NOTE_ID}.md"
        assert not path.exists()

    def test_prepare_keeps_keys_and_values_verbatim(self, tmp_path: Path) -> None:
        template = _Template({"web": "old"})

        _, zettel = _use_case(tmp_path).prepare(template, {}, backmatter={"Web": "https://X.example/A B", "web": ""})

        reference = zettel.get_data().reference
        assert reference == {"web": "", "Web": "https://X.example/A B"}
        assert list(reference) == ["web", "Web"]

    def test_near_miss_key_is_not_replaced(self, tmp_path: Path) -> None:
        template = _Template({"website": "https://keep", "web": "old"})

        _, zettel = _use_case(tmp_path).prepare(template, {}, backmatter={"web": "new"})

        reference = zettel.get_data().reference
        assert reference == {"website": "https://keep", "web": "new"}
        assert list(reference) == ["website", "web"]

    def test_omitted_backmatter_keeps_template_reference(self, tmp_path: Path) -> None:
        template = _Template({"parent": "p", "web": "old"})

        _, zettel = _use_case(tmp_path).prepare(template, {})

        assert zettel.get_data().reference == {"parent": "p", "web": "old"}

    @pytest.mark.parametrize("method", ["prepare", "execute"])
    def test_backmatter_is_keyword_only(self, tmp_path: Path, method: str) -> None:
        positional: tuple[Any, ...] = (None, {"web": "https://x"})

        with pytest.raises(TypeError):
            getattr(_use_case(tmp_path), method)(_Template(), {}, *positional)

        assert not (tmp_path / f"{NOTE_ID}.md").exists()


class TestBackmatterWithHooksAndCollisions:
    def test_hook_runner_sees_merged_backmatter_and_file_keeps_it(self, tmp_path: Path) -> None:
        runner = _RecordingHookRunner()
        hooks = ["hook-sentinel"]
        template = _Template({"parent": "p", "web": "old"}, hooks=hooks)
        backmatter = {"web": "new", "source": "s"}

        path = CreateZettelUseCase(tmp_path, MarkdownZettelRepository(tmp_path), runner).execute(
            template, {}, backmatter=backmatter
        )

        assert runner.calls == [(hooks, {"parent": "p", "web": "new", "source": "s"}, tmp_path)]
        assert _backmatter_lines(path.read_text(encoding="utf-8")) == [
            "- parent:: p",
            "- web:: new",
            "- source:: s",
        ]
        assert backmatter == {"web": "new", "source": "s"}

    def test_prepare_keeps_backmatter_on_collision_path(self, tmp_path: Path) -> None:
        (tmp_path / f"{NOTE_ID}.md").write_text("taken\n", encoding="utf-8")

        path, zettel = _use_case(tmp_path).prepare(_Template({"web": "old"}), {}, backmatter={"web": "new"})

        assert path == tmp_path / "20231026120060.md"
        assert zettel.get_data().reference == {"web": "new"}

    def test_execute_keeps_backmatter_on_collision_path(self, tmp_path: Path) -> None:
        (tmp_path / f"{NOTE_ID}.md").write_text("taken\n", encoding="utf-8")

        path = _use_case(tmp_path).execute(_Template({"web": "old"}), {}, backmatter={"web": "new", "src": "s"})

        assert path == tmp_path / "20231026120060.md"
        assert _backmatter_lines(path.read_text(encoding="utf-8")) == ["- web:: new", "- src:: s"]
        assert (tmp_path / f"{NOTE_ID}.md").read_text(encoding="utf-8") == "taken\n"
