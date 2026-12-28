from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from contextlib import closing
from importlib.metadata import version
from pathlib import Path

import click
import pytest
import waypoint
import waypoint.commands.decision.decision as decision_module
from buvis.pybase.manifest import ToolManifest
from click.testing import CliRunner
from waypoint.adapters.cli import cli
from waypoint.adapters.gitrepo import PROJECT_TREE, project_root
from waypoint.adapters.store import DecisionStore
from waypoint.domain.decisions import (
    CHANGED,
    NOT_FOUND,
    NOT_PENDING,
    TEXT_LIMIT,
    TITLE_LIMIT,
    DecisionError,
    Request,
    require_revision,
    require_text,
    require_title,
    require_wait_seconds,
)

LONG_TEXT = 'Příliš žluťoučký kůň 東京 🚲 [bold]sign[/bold] "quoted" back\\slash\n\tnext line, ' * 12 + "end"

SIGNATURES = {
    "ask": "TITLE QUESTION",
    "append": "ID TEXT",
    "read": "ID",
    "wait": "ID [SECONDS]",
    "pending": "",
    "reply": "ID REVISION TEXT",
    "dismiss": "ID REVISION",
}


def compact_line(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def run(runner, *args):
    # Every success is one compact JSON line, so each call checks the whole output.
    result = runner.invoke(cli, ["decision", *args])

    assert result.exit_code == 0, result.output
    value = json.loads(result.stdout_bytes.decode("utf-8"))
    assert result.stdout_bytes == compact_line(value)
    return value


def fail(runner, *args) -> str:
    result = runner.invoke(cli, ["decision", *args])

    assert result.exit_code == 1, result.output
    assert result.stdout_bytes == b""
    return result.stderr


def ask(runner, *args) -> dict:
    # The stored request that this call added.
    before = {request["id"] for request in run(runner, "pending")}
    run(runner, "ask", *args)
    added = [request for request in run(runner, "pending") if request["id"] not in before]
    assert len(added) == 1
    return added[0]


def run_and_read(runner, command, request_id, *rest) -> dict:
    # append, reply, dismiss and wait print the record that read prints directly after.
    printed = run(runner, command, request_id, *rest)
    assert compact_line(printed) == compact_line(run(runner, "read", request_id))
    return printed


def rule_sentence(rule, *args) -> str:
    with pytest.raises(DecisionError) as caught:
        rule(*args)
    return f"{caught.value}\n"


class StandInTime:
    # A clock that only a sleep moves, by the next of the given steps. One sleep too many is an error.
    def __init__(self, *steps, during_sleep=lambda: None):
        self.now = 1000.0
        self.sleeps = 0
        self._steps = steps
        self._during_sleep = during_sleep

    def monotonic(self) -> float:
        return self.now

    def sleep(self, _seconds) -> None:
        self.now += self._steps[self.sleeps]
        self.sleeps += 1
        self._during_sleep()


class TestCliScaffold:
    def test_help_exits_zero_and_shows_usage(self, runner):
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0, result.output
        assert "Usage:" in result.output
        assert "--version" in result.output
        assert re.search(r"^\s+Worktree plans and agent decisions\.?$", result.output, re.MULTILINE)

    def test_version_exits_zero_and_prints_the_installed_package_version(self, runner):
        result = runner.invoke(cli, ["--version"])

        assert result.exit_code == 0, result.output
        assert result.output.strip() == f"buvis-gems, version {version('buvis-gems')}"

    @pytest.mark.parametrize("option", ["--versions-of-nothing", "--no-such-thing", "--example", "-Z"])
    def test_unknown_option_is_rejected(self, runner, option):
        result = runner.invoke(cli, [option])

        assert result.exit_code == 2
        assert "No such option" in result.output
        assert option in result.output

    def test_help_names_no_example_command(self, runner):
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0, result.output
        assert not re.search(r"^\s+example\b", result.output, re.MULTILINE)

    def test_group_has_no_command_other_than_decision(self):
        assert isinstance(cli, click.Group)
        assert set(cli.commands) <= {"decision"}

    def test_example_command_is_rejected(self, runner):
        result = runner.invoke(cli, ["example"])

        assert result.exit_code == 2
        assert "No such command 'example'" in result.output
        assert "example" not in cli.commands


class TestManifest:
    def test_manifest_offers_cli_and_no_other_interface(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert manifest.name == "waypoint"
        assert manifest.module_name == "waypoint"
        assert manifest.interfaces == {"cli": True, "rest": False, "tui": False, "web": False}

    def test_manifest_describes_the_tool_and_its_requirements(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert manifest.display_name == "Waypoint"
        assert manifest.description == "Worktree plans and agent decisions"
        assert manifest.category == "productivity"
        assert manifest.requirements == {"python": ">=3.11", "extras": []}

    def test_manifest_lists_only_the_decision_command(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert manifest.commands == {"decision": "Ask the person a question and get the reply"}
        assert set(cli.commands) <= set(manifest.commands)


class TestDecisionOutput:
    @pytest.mark.parametrize("question", ["Red or blue?", LONG_TEXT])
    def test_prints_one_json_line(self, runner, question):
        asked = ask(runner, "Colour of the door", question)
        expected = Request(
            id=asked["id"],
            terminal=None,
            title="Colour of the door",
            messages=[question],
            created=asked["created"],
            revision=1,
            state="pending",
            reply=None,
            project=str(project_root(Path.cwd()).path),
            answered=None,
        ).to_dict()

        read = runner.invoke(cli, ["decision", "read", asked["id"]])
        pending = runner.invoke(cli, ["decision", "pending"])

        assert (read.exit_code, pending.exit_code) == (0, 0)
        assert read.stdout_bytes == compact_line(expected)
        assert pending.stdout_bytes == compact_line([expected])
        assert read.stdout_bytes.count(b"\n") == 1

    def test_pending_without_store_prints_empty_list(self, runner):
        result = runner.invoke(cli, ["decision", "pending"])

        assert result.exit_code == 0, result.output
        assert result.stdout_bytes == b"[]\n"

    def test_ask_prints_the_id_of_the_new_request(self, runner):
        first = runner.invoke(cli, ["decision", "ask", "Door", "Red or blue?"])
        first_id = run(runner, "pending")[0]["id"]
        second = runner.invoke(cli, ["decision", "ask", "Gate", "Open or shut?"])
        second_id = next(request["id"] for request in run(runner, "pending") if request["title"] == "Gate")

        assert first_id != second_id
        assert first.stdout_bytes == compact_line({"id": first_id, "state": "pending"})
        assert second.stdout_bytes == compact_line({"id": second_id, "state": "pending"})

    def test_output_is_utf8_when_the_terminal_has_another_encoding(self):
        runner = CliRunner(charset="latin-1")
        text = "Café in 東京 🚲"
        asked = ask(runner, text, text)

        result = runner.invoke(cli, ["decision", "read", asked["id"]])

        assert result.exit_code == 0
        assert result.stdout_bytes == compact_line(asked)
        assert result.stdout_bytes.count(text.encode("utf-8")) == 2

    def test_lone_surrogate_in_a_stored_message_is_printed_as_its_json_escape(self, runner, tmp_path):
        # Only another writer can store one: every command of this tool replaces it.
        asked = ask(runner, "Door", "Red or blue?")
        store = tmp_path / "state" / "waypoint" / "decisions.sqlite"
        with closing(sqlite3.connect(store, isolation_level=None)) as connection:
            connection.execute("UPDATE requests SET messages = ?", (r'["Red \ud800 or blue?"]',))

        result = runner.invoke(cli, ["decision", "read", asked["id"]])

        assert result.exit_code == 0, result.output
        assert rb'"messages":["Red \ud800 or blue?"]' in result.stdout_bytes


class TestDecisionFailure:
    def test_rule_error_exits_1_on_stderr(self, runner):
        result = runner.invoke(cli, ["decision", "read", "no-such-request"])

        assert result.exit_code == 1
        assert result.stdout_bytes == b""
        assert result.stderr_bytes == f"{NOT_FOUND}\n".encode()

    @pytest.mark.parametrize(
        ("command", "rest"),
        [("read", []), ("wait", ["1"]), ("append", ["More"]), ("reply", ["1", "Blue"]), ("dismiss", ["1"])],
    )
    def test_id_that_only_resembles_a_stored_id_is_not_found(self, runner, command, rest):
        asked = ask(runner, "Door", "Red or blue?")

        assert fail(runner, command, asked["id"][:-1], *rest) == f"{NOT_FOUND}\n"
        assert run(runner, "pending") == [asked]

    @pytest.mark.parametrize(("command", "rest"), [("reply", ["Blue"]), ("dismiss", [])])
    def test_old_revision_is_rejected_and_changes_nothing(self, runner, command, rest):
        asked = ask(runner, "Door", "Red or blue?")
        run(runner, "append", asked["id"], "Or green?")
        latest = run(runner, "read", asked["id"])

        assert fail(runner, command, asked["id"], "1", *rest) == f"{CHANGED}\n"
        assert run(runner, "read", asked["id"]) == latest

    def test_append_to_an_answered_request_is_rejected(self, runner):
        asked = ask(runner, "Door", "Red or blue?")
        run(runner, "reply", asked["id"], "1", "Blue")

        assert fail(runner, "append", asked["id"], "Or green?") == f"{NOT_PENDING}\n"
        assert run(runner, "read", asked["id"])["messages"] == ["Red or blue?"]

    @pytest.mark.parametrize("blank", ["", "  "])
    def test_blank_text_is_rejected_with_the_sentence_of_its_rule(self, runner, blank):
        asked = ask(runner, "Door", "Red or blue?")

        assert fail(runner, "ask", blank, "Why?") == rule_sentence(require_title, blank)
        for label, args in {
            "Question": ["ask", "Gate", blank],
            "Follow-up": ["append", asked["id"], blank],
            "Reply": ["reply", asked["id"], "1", blank],
        }.items():
            assert fail(runner, *args) == rule_sentence(require_text, blank, label, TEXT_LIMIT)
        assert run(runner, "pending") == [asked]

    def test_text_over_its_limit_is_refused_and_not_cut(self, runner):
        asked = ask(runner, "Door", "Red or blue?")
        title, text = "x" * (TITLE_LIMIT + 1), "x" * (TEXT_LIMIT + 1)

        assert fail(runner, "ask", title, "Why?") == rule_sentence(require_title, title)
        for label, args in {
            "Question": ["ask", "Gate", text],
            "Follow-up": ["append", asked["id"], text],
            "Reply": ["reply", asked["id"], "1", text],
        }.items():
            assert fail(runner, *args) == rule_sentence(require_text, text, label, TEXT_LIMIT)
        assert run(runner, "pending") == [asked]

    @pytest.mark.parametrize("first", [["reply", "Blue"], ["dismiss"]])
    @pytest.mark.parametrize("second", [["reply", "Red"], ["dismiss"]])
    def test_closed_request_takes_no_second_answer(self, runner, first, second):
        asked = ask(runner, "Door", "Red or blue?")
        run(runner, first[0], asked["id"], "1", *first[1:])
        closed = run(runner, "read", asked["id"])

        assert fail(runner, second[0], asked["id"], str(closed["revision"]), *second[1:]) == f"{CHANGED}\n"
        assert run(runner, "read", asked["id"]) == closed

    @pytest.mark.parametrize(("command", "rest"), [("reply", ["Blue"]), ("dismiss", [])])
    def test_revision_that_the_request_never_had_is_rejected(self, runner, command, rest):
        asked = ask(runner, "Door", "Red or blue?")

        assert fail(runner, command, asked["id"], "99", *rest) == f"{CHANGED}\n"
        for revision in ("abc", "-3"):
            assert fail(runner, command, asked["id"], revision, *rest) == rule_sentence(require_revision, revision)
        assert run(runner, "pending") == [asked]


class TestDecisionLife:
    def test_question_is_followed_up_and_answered(self, runner):
        door = ask(runner, "Door", "Red or blue?")
        gate = ask(runner, "Gate", "Open or shut?")
        assert (door["title"], door["messages"]) == ("Door", ["Red or blue?"])
        assert (gate["title"], gate["messages"]) == ("Gate", ["Open or shut?"])
        assert run(runner, "pending") == [door, gate]

        followed_up = {**door, "messages": ["Red or blue?", "Or green?"], "revision": 2}
        assert run_and_read(runner, "append", door["id"], "Or green?") == followed_up

        answered = run_and_read(runner, "reply", door["id"], "2", "Green")
        assert answered["answered"] >= door["created"]
        assert answered == {**followed_up, "state": "answered", "reply": "Green", "answered": answered["answered"]}
        assert run(runner, "pending") == [gate]

    def test_question_is_dismissed_without_a_reply(self, runner):
        door = ask(runner, "Door", "Red or blue?")
        gate = ask(runner, "Gate", "Open or shut?")

        dismissed = run_and_read(runner, "dismiss", gate["id"], "1")

        assert dismissed["answered"] >= gate["created"]
        assert dismissed == {**gate, "state": "dismissed", "answered": dismissed["answered"]}
        assert run(runner, "pending") == [door]

    def test_long_texts_are_stored_in_full(self, runner):
        title = ("colour-" * TITLE_LIMIT)[:TITLE_LIMIT]
        question = ("red-or-blue-" * TEXT_LIMIT)[:TEXT_LIMIT]
        follow_up, reply = f"Follow-up: {LONG_TEXT}", f"Reply: {LONG_TEXT}"

        asked = ask(runner, title, question)
        run(runner, "append", asked["id"], follow_up)
        run(runner, "reply", asked["id"], "2", reply)

        stored = run(runner, "read", asked["id"])
        assert stored["title"] == title
        assert stored["messages"] == [question, follow_up]
        assert stored["reply"] == reply


class TestDecisionWait:
    @pytest.mark.parametrize("seconds", [[], ["1"], ["120"]])
    def test_wait_prints_the_record_of_the_answered_request(self, runner, seconds):
        door = ask(runner, "Door", "Red or blue?")
        gate = ask(runner, "Gate", "Open or shut?")
        run(runner, "reply", door["id"], "1", "Crimson")
        run(runner, "reply", gate["id"], "1", "Ajar")

        door_record = run_and_read(runner, "wait", door["id"], *seconds)
        gate_record = run_and_read(runner, "wait", gate["id"], *seconds)

        assert (door_record["id"], door_record["reply"]) == (door["id"], "Crimson")
        assert (gate_record["id"], gate_record["reply"]) == (gate["id"], "Ajar")

    @pytest.mark.parametrize(("seconds", "limit"), [([], 30), (["1"], 1), (["120"], 120)])
    def test_wait_without_an_answer_ends_after_its_seconds(self, runner, monkeypatch, seconds, limit):
        asked = ask(runner, "Door", "Red or blue?")
        clock = StandInTime(limit - 0.25, 0.5)
        monkeypatch.setattr(decision_module, "time", clock)

        assert run_and_read(runner, "wait", asked["id"], *seconds) == asked
        assert clock.sleeps == 2

    def test_wait_ends_when_the_answer_arrives(self, runner, monkeypatch):
        asked = ask(runner, "Door", "Red or blue?")
        clock = StandInTime(0.5, during_sleep=lambda: run(runner, "reply", asked["id"], "1", "Blue"))
        monkeypatch.setattr(decision_module, "time", clock)

        record = run_and_read(runner, "wait", asked["id"])

        assert record == {**asked, "state": "answered", "reply": "Blue", "answered": record["answered"]}
        assert clock.sleeps == 1

    @pytest.mark.parametrize("seconds", ["0", "121", "-5", "1.5", "soon", ""])
    def test_wait_rejects_bad_seconds(self, runner, seconds):
        asked = ask(runner, "Door", "Red or blue?")
        run(runner, "reply", asked["id"], "1", "Blue")

        assert fail(runner, "wait", asked["id"], seconds) == rule_sentence(require_wait_seconds, seconds)


class TestDecisionTextWithDash:
    @pytest.mark.parametrize("text", ["- item", "-x", "--flag text", "--helpful hint", "- one\n- two"])
    def test_text_that_starts_with_a_dash_is_kept(self, runner, text):
        title = text.splitlines()[0]
        asked = ask(runner, title, text)
        run(runner, "append", asked["id"], text)
        run(runner, "reply", asked["id"], "2", text)

        stored = run(runner, "read", asked["id"])

        assert asked["title"] == title
        assert stored["messages"] == [text, text]
        assert stored["reply"] == text

    def test_title_of_two_lines_is_refused(self, runner):
        title = "- one\n- two"

        assert fail(runner, "ask", title, "Why?") == rule_sentence(require_title, title)
        assert run(runner, "pending") == []

    @pytest.mark.parametrize("text", ["--help", "--update", "--"])
    def test_option_name_after_a_double_dash_is_text(self, runner, text):
        asked = ask(runner, "--", text, "Red or blue?")
        run(runner, "append", "--", asked["id"], text)
        run(runner, "reply", "--", asked["id"], "2", text)

        stored = run(runner, "read", asked["id"])

        assert stored["title"] == text
        assert stored["messages"] == ["Red or blue?", text]
        assert stored["reply"] == text


class TestDecisionOrigin:
    @pytest.mark.parametrize(
        ("value", "expected"), [("term-7", "term-7"), ("pane 12", "pane 12"), ("", None), (None, None)]
    )
    def test_terminal_comes_from_the_environment(self, runner, monkeypatch, value, expected):
        if value is not None:
            monkeypatch.setenv("HC_TERMINAL_ID", value)

        assert ask(runner, "Door", "Red or blue?")["terminal"] == expected

    @pytest.mark.parametrize("name", ["orchard", "harbour"])
    def test_project_is_the_root_above_the_working_folder(self, runner, monkeypatch, tmp_path, name):
        root = tmp_path / name
        folder = root / "src" / "deep"
        (root / PROJECT_TREE).mkdir(parents=True)
        folder.mkdir(parents=True)
        monkeypatch.chdir(folder)

        assert ask(runner, "Door", "Red or blue?")["project"] == str(root.resolve())

    @pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps the working folder of a process")
    def test_question_from_a_removed_folder_is_kept_without_a_project(self, runner, monkeypatch, tmp_path):
        folder = tmp_path / "gone"
        folder.mkdir()
        monkeypatch.chdir(folder)
        os.rmdir(folder)

        asked = ask(runner, "Door", "Red or blue?")

        assert asked["project"] is None
        assert (asked["title"], asked["messages"]) == ("Door", ["Red or blue?"])


class TestDecisionStoreFile:
    def test_request_is_kept_in_the_state_folder_by_default(self, runner, tmp_path):
        asked = ask(runner, "Door", "Red or blue?")
        store = tmp_path / "state" / "waypoint" / "decisions.sqlite"

        assert store.is_file()
        assert [request.to_dict() for request in DecisionStore(store).pending()] == [asked]

    def test_request_is_kept_in_the_file_of_the_settings(self, runner, monkeypatch, tmp_path):
        store = tmp_path / "elsewhere" / "answers.sqlite"
        monkeypatch.setenv("BUVIS_WAYPOINT_DECISION_STORE", str(store))

        asked = ask(runner, "Door", "Red or blue?")

        assert store.is_file()
        assert [request.to_dict() for request in DecisionStore(store).pending()] == [asked]
        assert not (tmp_path / "state" / "waypoint" / "decisions.sqlite").exists()

    def test_first_request_through_a_link_makes_its_missing_target(self, runner, monkeypatch, tmp_path):
        target = tmp_path / "elsewhere" / "answers.sqlite"
        target.parent.mkdir()
        link = tmp_path / "linked.sqlite"
        link.symlink_to(target)
        monkeypatch.setenv("BUVIS_WAYPOINT_DECISION_STORE", str(link))

        asked = ask(runner, "Door", "Red or blue?")

        assert link.is_symlink()
        assert target.stat().st_mode & 0o777 == 0o600
        assert [request.to_dict() for request in DecisionStore(target).pending()] == [asked]


class TestDecisionUsage:
    def test_group_has_exactly_the_seven_commands(self, runner):
        result = runner.invoke(cli, ["decision", "--help"])

        assert result.exit_code == 0, result.output
        assert "Usage:" in result.output
        assert set(cli.commands["decision"].commands) == set(SIGNATURES)

    @pytest.mark.parametrize(("command", "signature"), SIGNATURES.items())
    def test_help_of_each_command_shows_its_arguments(self, runner, command, signature):
        result = runner.invoke(cli, ["decision", command, "--help"])

        assert result.exit_code == 0, result.output
        usage = result.output.splitlines()[0]
        assert re.search(rf"^Usage: .*\bdecision {command}\b", usage)
        assert usage.replace("[OPTIONS]", "").split(command, 1)[1].split() == signature.split()

    @pytest.mark.parametrize(
        ("command", "count"),
        [
            *[("ask", count) for count in (0, 1, 3)],
            *[("append", count) for count in (0, 1, 3)],
            *[("read", count) for count in (0, 2)],
            *[("wait", count) for count in (0, 3)],
            ("pending", 1),
            *[("reply", count) for count in (0, 1, 2, 4)],
            *[("dismiss", count) for count in (0, 1, 3)],
        ],
    )
    def test_wrong_number_of_arguments_exits_2_with_usage(self, runner, command, count):
        result = runner.invoke(cli, ["decision", command, *["1"] * count])

        assert result.exit_code == 2
        assert result.stdout_bytes == b""
        assert re.search(rf"^Usage: .*\bdecision {command}\b", result.stderr)
        assert run(runner, "pending") == []
