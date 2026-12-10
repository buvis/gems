from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from bim.shared.mirrors import build_mirror_roots
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.domain.templates import Question
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from textual.widgets import Button, Input, Select, Static


def _make_template(name: str = "note", questions: list[Question] | None = None):
    tmpl = MagicMock()
    tmpl.name = name
    tmpl.questions.return_value = questions or []
    tmpl.build_data.return_value = ZettelData(
        metadata={"title": "T", "type": name, "tags": []},
    )
    return tmpl


class TestCreateNoteApp:
    @pytest.mark.anyio
    async def test_compose_renders_form(self, mocker):
        mocker.patch(
            "bim.tui.create_note.get_templates",
            return_value={"note": _make_template()},
        )
        mocker.patch("bim.tui.create_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.create_note.PrintZettelUseCase").return_value.execute.return_value = "preview"

        from bim.tui.create_note import CreateNoteApp

        app = CreateNoteApp(path_zettelkasten=Path("/tmp/zk"))
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.pause()
            assert app.query_one("#template-select", Select) is not None
            assert app.query_one("#title-input", Input) is not None
            assert app.query_one("#tags-input", Input) is not None
            # Create button disabled by default (no title)
            btn = app.query_one("#create-btn", Button)
            assert btn.disabled is True

    @pytest.mark.anyio
    async def test_preselected_type_populates(self, mocker):
        mocker.patch(
            "bim.tui.create_note.get_templates",
            return_value={"note": _make_template()},
        )
        mocker.patch("bim.tui.create_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.create_note.PrintZettelUseCase").return_value.execute.return_value = "preview"
        mocker.patch(
            "buvis.pybase.zettel.domain.services.zettel_factory.ZettelFactory"
        ).create.return_value = MagicMock()
        mocker.patch(
            "buvis.pybase.zettel.domain.entities.zettel.zettel.Zettel"
        ).return_value.get_data.return_value = ZettelData()

        from bim.tui.create_note import CreateNoteApp

        app = CreateNoteApp(
            path_zettelkasten=Path("/tmp/zk"),
            preselected_type="note",
            preselected_title="My Title",
        )
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.pause()
            title_input = app.query_one("#title-input", Input)
            assert title_input.value == "My Title"

    @pytest.mark.anyio
    async def test_cancel_exits(self, mocker):
        mocker.patch(
            "bim.tui.create_note.get_templates",
            return_value={"note": _make_template()},
        )
        mocker.patch("bim.tui.create_note.get_formatter").return_value = MagicMock()

        from bim.tui.create_note import CreateNoteApp

        app = CreateNoteApp(path_zettelkasten=Path("/tmp/zk"))
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.pause()
            await pilot.click("#cancel-btn")
            await pilot.pause()
        assert app.return_code == 0

    @pytest.mark.anyio
    async def test_gather_answers_collects_form_values(self, mocker):
        mocker.patch(
            "bim.tui.create_note.get_templates",
            return_value={"note": _make_template()},
        )
        mocker.patch("bim.tui.create_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.create_note.PrintZettelUseCase").return_value.execute.return_value = "preview"

        from bim.tui.create_note import CreateNoteApp

        app = CreateNoteApp(path_zettelkasten=Path("/tmp/zk"))
        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.pause()
            title_input = app.query_one("#title-input", Input)
            title_input.value = "My Note"
            await pilot.pause()
            tags_input = app.query_one("#tags-input", Input)
            tags_input.value = "tag1, tag2"
            await pilot.pause()
            answers = app._gather_answers()
            assert answers["title"] == "My Note"
            assert answers["tags"] == "tag1, tag2"

    @pytest.mark.anyio
    async def test_preview_merges_template_default_tags_first(self, mocker):
        template = _make_template(name="contact")
        template.default_tags = ["person"]
        mocker.patch("bim.tui.create_note.get_templates", return_value={"contact": template})
        mocker.patch("bim.tui.create_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.create_note.PrintZettelUseCase").return_value.execute.return_value = "preview"

        from bim.tui.create_note import CreateNoteApp

        app = CreateNoteApp(path_zettelkasten=Path("/tmp/zk"), preselected_type="contact", preselected_title="Ada")
        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.pause()
            app.query_one("#tags-input", Input).value = "work, person"
            await pilot.pause()

        assert template.build_data.call_args.args[0]["tags"] == "person,work"

    @pytest.mark.anyio
    async def test_create_with_blank_required_answer_notifies_error_and_stays_open(self, mocker, tmp_path):
        template = _make_template(questions=[Question(key="status", prompt="Status", required=True)])
        mocker.patch(
            "bim.tui.create_note.get_templates",
            return_value={"note": template},
        )
        mocker.patch("bim.tui.create_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.create_note.PrintZettelUseCase").return_value.execute.return_value = "preview"
        mocker.patch("bim.tui.create_note.get_repo").return_value = MagicMock()
        mocker.patch("bim.tui.create_note.get_hook_runner").return_value = MagicMock()

        from bim.tui.create_note import CreateNoteApp

        app = CreateNoteApp(path_zettelkasten=tmp_path)
        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.pause()
            template_select = app.query_one("#template-select", Select)
            template_select.value = "note"
            await pilot.pause()
            title_input = app.query_one("#title-input", Input)
            title_input.value = "My Title"
            await pilot.pause()

            notify = mocker.spy(app, "notify")

            await pilot.click("#create-btn")
            await pilot.pause()
            await app.workers.wait_for_complete()

            assert notify.call_count == 1
            assert notify.call_args.args[0] == "Missing required answer: status"
            assert notify.call_args.kwargs["severity"] == "error"
            assert app.is_running is True

    @pytest.mark.anyio
    async def test_create_filters_blank_answers_from_extra_answers(self, mocker, tmp_path):
        template = _make_template(
            questions=[
                Question(key="status", prompt="Status"),
                Question(key="priority", prompt="Priority"),
            ]
        )
        mocker.patch(
            "bim.tui.create_note.get_templates",
            return_value={"note": template},
        )
        mocker.patch("bim.tui.create_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.create_note.PrintZettelUseCase").return_value.execute.return_value = "preview"
        mocker.patch("bim.tui.create_note.get_repo").return_value = MagicMock()
        mocker.patch("bim.tui.create_note.get_hook_runner").return_value = MagicMock()
        mock_command_cls = mocker.patch("bim.commands.create_note.create_note.CommandCreateNote")
        mock_command_cls.return_value.execute.return_value = CommandResult(success=True, output="Created my-title.md")

        from bim.tui.create_note import CreateNoteApp

        app = CreateNoteApp(path_zettelkasten=tmp_path)
        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.pause()
            template_select = app.query_one("#template-select", Select)
            template_select.value = "note"
            await pilot.pause()
            title_input = app.query_one("#title-input", Input)
            title_input.value = "My Title"
            await pilot.pause()
            priority_input = app.query_one("#q-priority", Input)
            priority_input.value = "high"
            await pilot.pause()

            await pilot.click("#create-btn")
            await pilot.pause()
            await app.workers.wait_for_complete()

            assert mock_command_cls.call_count == 1
            params = mock_command_cls.call_args.kwargs["params"]
            assert params.zettel_type == "note"
            assert params.title == "My Title"
            assert params.tags is None
            assert params.extra_answers == {"priority": "high"}
            assert mock_command_cls.call_args.kwargs["mirror_articles_root"] == "git"
            assert "path_articles" not in mock_command_cls.call_args.kwargs

    @pytest.mark.anyio
    async def test_create_passes_mirror_roots_and_articles_root_to_the_command(self, mocker, tmp_path):
        mocker.patch("bim.tui.create_note.get_templates", return_value={"article": _make_template("article")})
        mocker.patch("bim.tui.create_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.create_note.PrintZettelUseCase").return_value.execute.return_value = "preview"
        mocker.patch("bim.tui.create_note.get_repo").return_value = MagicMock()
        mocker.patch("bim.tui.create_note.get_hook_runner").return_value = MagicMock()
        mock_command_cls = mocker.patch("bim.commands.create_note.create_note.CommandCreateNote")
        mock_command_cls.return_value.execute.return_value = CommandResult(success=True, output="Created t.md")
        roots = build_mirror_roots({"git": str(tmp_path / "git"), "lab": str(tmp_path / "lab")})

        from bim.tui.create_note import CreateNoteApp

        app = CreateNoteApp(path_zettelkasten=tmp_path, mirrors=roots, mirror_articles_root="lab")
        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.pause()
            app.query_one("#template-select", Select).value = "article"
            await pilot.pause()
            app.query_one("#title-input", Input).value = "T"
            await pilot.pause()
            await pilot.click("#create-btn")
            await pilot.pause()
            await app.workers.wait_for_complete()

            assert mock_command_cls.call_count == 1
            kwargs = mock_command_cls.call_args.kwargs
            assert kwargs["params"].zettel_type == "article"
            assert kwargs["mirrors"] is roots
            assert kwargs["mirror_articles_root"] == "lab"
            assert "path_articles" not in kwargs


DATE_RANGE_MESSAGES = pytest.mark.parametrize(
    "message",
    [
        "date 9999-12-31T23:59:59+00:00 is outside the calendar range of time zone Europe/Prague",
        "date 0001-01-01T00:00:00+00:00 is outside the calendar range of time zone America/Chicago",
    ],
    ids=["prague-upper", "chicago-lower"],
)


def _preview_text(app) -> str:
    return str(app.query_one("#preview", Static).render())


def _execute_failing_for(bad_title: str, error: Exception):
    def execute(data):
        if data.metadata.get("title") == bad_title:
            raise error
        return f"formatted {data.metadata.get('title')}"

    return execute


def _assert_other_controls_enabled(app) -> None:
    for selector in ("#template-select", "#title-input", "#tags-input", "#cancel-btn"):
        widget = app.query_one(selector)
        assert widget.disabled is False, selector
        assert widget.is_disabled is False, selector


class TestCreateNoteAppDateRange:
    @DATE_RANGE_MESSAGES
    @pytest.mark.anyio
    async def test_date_range_error_shows_message_and_disables_create(self, mocker, message):
        template = _make_template()
        template.build_data.side_effect = lambda answers: ZettelData(
            metadata={"title": answers["title"], "type": "note", "tags": []},
        )
        mocker.patch("bim.tui.create_note.get_templates", return_value={"note": template})
        mocker.patch("bim.tui.create_note.get_formatter").return_value = MagicMock()
        use_case = mocker.patch("bim.tui.create_note.PrintZettelUseCase").return_value
        use_case.execute.side_effect = _execute_failing_for("Far Future", ValueError(message))

        from bim.tui.create_note import CreateNoteApp

        app = CreateNoteApp(path_zettelkasten=Path("/tmp/zk"), preselected_type="note")
        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.pause()
            title_input = app.query_one("#title-input", Input)
            create_btn = app.query_one("#create-btn", Button)

            notify = mocker.spy(app, "notify")

            title_input.value = "Near Future"
            await pilot.pause()
            assert "formatted Near Future" in _preview_text(app)
            assert create_btn.disabled is False

            title_input.value = "Far Future"
            await pilot.pause()
            assert _preview_text(app) == message
            assert create_btn.disabled is True
            _assert_other_controls_enabled(app)
            assert app.is_running is True

            title_input.value = "Near Future Again"
            await pilot.pause()
            assert "formatted Near Future Again" in _preview_text(app)
            assert message not in _preview_text(app)
            assert create_btn.disabled is False
            _assert_other_controls_enabled(app)
            assert notify.call_count == 0

    @pytest.mark.parametrize("error_type", [RuntimeError, TypeError, KeyError, AttributeError])
    @pytest.mark.anyio
    async def test_date_range_guard_lets_non_value_errors_propagate(self, mocker, error_type):
        template = _make_template()
        template.build_data.side_effect = lambda answers: ZettelData(
            metadata={"title": answers["title"], "type": "note", "tags": []},
        )
        mocker.patch("bim.tui.create_note.get_templates", return_value={"note": template})
        mocker.patch("bim.tui.create_note.get_formatter").return_value = MagicMock()
        use_case = mocker.patch("bim.tui.create_note.PrintZettelUseCase").return_value
        use_case.execute.side_effect = _execute_failing_for("Broken", error_type("formatter exploded"))

        from bim.tui.create_note import CreateNoteApp

        app = CreateNoteApp(path_zettelkasten=Path("/tmp/zk"), preselected_type="note")
        with pytest.raises(error_type, match="formatter exploded"):
            async with app.run_test(size=(80, 40)) as pilot:
                await pilot.pause()
                preview = app.query_one("#preview", Static)
                app.query_one("#title-input", Input).value = "Broken"
                await pilot.pause()

        assert "formatter exploded" not in str(preview.render())
