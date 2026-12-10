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

    def __init__(self, reference: dict[str, str] | None = None) -> None:
        self._reference = dict(reference or {})

    def questions(self) -> list[Any]:
        return []

    def hooks(self) -> list[Any]:
        return []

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


class TestBackmatterWrittenToFile:
    @pytest.mark.parametrize("url", ["https://x", "https://y.example/b"])
    def test_backmatter_is_written_after_rule(self, tmp_path: Path, url: str) -> None:
        path = _use_case(tmp_path).execute(_Template(), {}, backmatter={"web": url})

        assert path == tmp_path / f"{NOTE_ID}.md"
        assert path.read_text(encoding="utf-8").endswith(f"---\n\n- web:: {url}\n")

    def test_backmatter_replaces_template_key_in_place(self, tmp_path: Path) -> None:
        template = _Template({"parent": "p", "web": "old"})

        path = _use_case(tmp_path).execute(template, {}, backmatter={"web": "new"})

        assert _backmatter_lines(path.read_text(encoding="utf-8")) == ["- parent:: p", "- web:: new"]
        assert "old" not in path.read_text(encoding="utf-8")

    def test_new_keys_follow_template_keys_in_given_order(self, tmp_path: Path) -> None:
        template = _Template({"parent": "p"})

        path = _use_case(tmp_path).execute(template, {}, backmatter={"zeta": "z1", "alpha": "a1"})

        assert _backmatter_lines(path.read_text(encoding="utf-8")) == [
            "- parent:: p",
            "- zeta:: z1",
            "- alpha:: a1",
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

        path, zettel = _use_case(tmp_path).prepare(template, {}, backmatter={"web": "new", "source": "s"})

        reference = zettel.get_data().reference
        assert reference == {"parent": "p", "web": "new", "source": "s"}
        assert list(reference) == ["parent", "web", "source"]
        assert path == tmp_path / f"{NOTE_ID}.md"
        assert not path.exists()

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

    def test_backmatter_is_keyword_only(self, tmp_path: Path) -> None:
        positional: tuple[Any, ...] = (None, {"web": "https://x"})

        with pytest.raises(TypeError):
            _use_case(tmp_path).prepare(_Template(), {}, *positional)
