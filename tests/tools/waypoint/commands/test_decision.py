from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace

import pytest
import waypoint.commands.decision.decision as decision_module
import waypoint.params
from buvis.pybase.result import CommandResult
from waypoint.adapters.gitrepo import Root, project_root
from waypoint.adapters.store import DecisionStore
from waypoint.commands.decision import (
    CommandAppend,
    CommandAsk,
    CommandDismiss,
    CommandPending,
    CommandRead,
    CommandReply,
    CommandWait,
)
from waypoint.dependencies import get_decision_store, get_project_root
from waypoint.domain.decisions import CHANGED, NOT_FOUND, NOT_PENDING
from waypoint.params import (
    AppendParams,
    AskParams,
    DismissParams,
    PendingParams,
    ReadParams,
    ReplyParams,
    WaitParams,
)
from waypoint.settings import WaypointSettings

BAD_REVISION = "Invalid request revision."
BAD_SECONDS = "Wait must be 1 to 120 seconds."
MANY_LINES = "Line one\n\n  - item  two"


class FakeClock:
    # A real sleep lasts a little longer than asked. The surplus also keeps the clock off the exact
    # deadline, so each wait has one right number of sleeps.
    SURPLUS = 1 / 64

    def __init__(self):
        self.now = 5000.0
        self.sleeps = []
        self.reads = 0
        self.after_sleep = {}

    def monotonic(self):
        self.reads += 1
        assert self.reads < 2000, "the wait does not end"
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        assert len(self.sleeps) < 1000, "the wait does not end"
        self.now += seconds + self.SURPLUS
        self.after_sleep.get(len(self.sleeps), lambda: None)()


@pytest.fixture
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(decision_module, "time", SimpleNamespace(sleep=fake.sleep, monotonic=fake.monotonic))
    return fake


@pytest.fixture
def store(tmp_path):
    return DecisionStore(tmp_path / "decisions.sqlite")


def add_request(store, title="Pick a colour", question="Red or blue?"):
    return store.ask(title, question, terminal=None, project=None)


def damage(path):
    path.write_bytes(b"no database" * 100)


def no_root(folder):
    raise AssertionError(f"find_root was called with {folder!r}")


def value_of(result):
    assert result.success is True
    assert result.error is None
    assert list(result.metadata) == ["value"]
    return result.metadata["value"]


def refused(sentence):
    # Equality covers the metadata too: a refused command has no value.
    return CommandResult(success=False, error=sentence)


def assert_refused_by_store(result, path):
    # The end of the sentence is the text of SQLite, so only the start is fixed.
    assert result.error.startswith(f"Decision store {path}: ")
    assert result == refused(result.error)


class TestAsk:
    @pytest.mark.parametrize(
        ("title", "question", "folder", "root", "terminal"),
        [
            ("Pick a colour", "Red or blue?", Path("/work/alpha/src"), Root(Path("/work/alpha"), "git"), "7"),
            ("Pick a size", "Small or large?", Path("beta"), Root(Path("/work/beta"), "tree"), "pane-12"),
            ("Pick a shape", "Round or square?", Path("/work/gamma"), Root(Path("/work/gamma"), "folder"), None),
            ("Pick a plan", MANY_LINES, Path("/work/delta/src"), Root(Path("/work/delta"), "git"), "7"),
        ],
        ids=["git", "tree", "folder", "many lines"],
    )
    def test_ask_records_project_and_terminal(self, store, title, question, folder, root, terminal):
        folders = []

        def find_root(given):
            folders.append(given)
            return root

        value = value_of(CommandAsk(AskParams(title, question, folder, terminal), store, find_root).execute())

        [request] = store.pending()
        assert value == {"id": request.id, "state": "pending"}
        assert (request.title, request.messages) == (title, [question])
        assert (request.project, request.terminal) == (str(root.path), terminal)
        assert folders == [folder]

    def test_ask_without_a_folder_records_no_project(self, store):
        params = AskParams("Pick a colour", "Red or blue?", None, "7")

        value = value_of(CommandAsk(params, store, no_root).execute())

        request = store.read(value["id"])
        assert (request.project, request.terminal) == (None, "7")

    def test_ask_finds_the_root_before_it_writes_the_store(self, tmp_path, store):
        store_existed = []

        def find_root(folder):
            store_existed.append((tmp_path / "decisions.sqlite").exists())
            return Root(path=folder, kind="folder")

        params = AskParams("Pick a colour", "Red or blue?", Path("/work/alpha"), None)
        value_of(CommandAsk(params, store, find_root).execute())

        assert store_existed == [False]
        assert (tmp_path / "decisions.sqlite").exists()

    @pytest.mark.parametrize(
        ("title", "question", "sentence"),
        [
            ("", "Red or blue?", "Title must contain 1 to 120 characters of plain text."),
            ("Pick\na colour", "Red or blue?", "Title must fit on one line."),
            ("Pick a colour", " ", "Question must contain 1 to 8000 characters of plain text."),
        ],
    )
    def test_refused_ask_gives_the_sentence_and_records_nothing(self, store, title, question, sentence):
        result = CommandAsk(AskParams(title, question, None, None), store, no_root).execute()

        assert result == refused(sentence)
        assert store.pending() == []


class TestSingleRequest:
    @pytest.mark.parametrize("text", ["Green is also possible.", "Blue costs more.", MANY_LINES])
    def test_append_gives_the_request_with_the_added_text(self, store, text):
        other = add_request(store, "Pick a size")
        request_id = add_request(store)

        value = value_of(CommandAppend(AppendParams(request_id, text), store).execute())

        assert value == store.read(request_id).to_dict()
        assert (value["id"], value["messages"], value["revision"]) == (request_id, ["Red or blue?", text], 2)
        assert store.read(other).messages == ["Red or blue?"]

    def test_read_gives_the_request_with_the_given_id(self, store):
        ids = {title: add_request(store, title) for title in ["Pick a colour", "Pick a size", "Pick a shape"]}

        for title, request_id in ids.items():
            value = value_of(CommandRead(ReadParams(request_id), store).execute())
            assert value == store.read(request_id).to_dict()
            assert (value["id"], value["title"], value["state"]) == (request_id, title, "pending")

    @pytest.mark.parametrize(("revision", "text"), [(2, "Red"), ("2", "Blue, please"), (2, MANY_LINES)])
    def test_reply_gives_the_answered_request(self, store, revision, text):
        other = add_request(store, "Pick a size")
        request_id = add_request(store)
        store.append(request_id, "Green is also possible.")

        value = value_of(CommandReply(ReplyParams(request_id, revision, text), store).execute())

        assert value == store.read(request_id).to_dict()
        assert (value["id"], value["state"], value["reply"]) == (request_id, "answered", text)
        assert store.read(other).state == "pending"

    @pytest.mark.parametrize("revision", [2, "2"])
    def test_dismiss_gives_the_dismissed_request(self, store, revision):
        other = add_request(store, "Pick a size")
        request_id = add_request(store)
        store.append(request_id, "Green is also possible.")

        value = value_of(CommandDismiss(DismissParams(request_id, revision), store).execute())

        assert value == store.read(request_id).to_dict()
        assert (value["id"], value["state"], value["reply"]) == (request_id, "dismissed", None)
        assert store.read(other).state == "pending"


class TestPending:
    def test_pending_without_a_store_is_an_empty_list(self, tmp_path, store):
        assert value_of(CommandPending(PendingParams(), store).execute()) == []
        assert not (tmp_path / "decisions.sqlite").exists()

    def test_pending_with_a_damaged_store_is_refused(self, tmp_path, store):
        damage(tmp_path / "decisions.sqlite")

        assert_refused_by_store(CommandPending(PendingParams(), store).execute(), tmp_path / "decisions.sqlite")

    def test_pending_gives_every_open_request_and_no_closed_one(self, store):
        open_ids = [add_request(store, title) for title in ["Pick a colour", "Pick a size", "Pick a shape"]]
        store.reply(add_request(store, "Pick a colour again"), 1, "Red")
        store.dismiss(add_request(store, "Pick a size again"), 1)

        value = value_of(CommandPending(PendingParams(), store).execute())

        assert value == [request.to_dict() for request in store.pending()]
        assert sorted(request["id"] for request in value) == sorted(open_ids)


class TestRefusals:
    @pytest.mark.parametrize("has_store", [True, False], ids=["other request", "no store file"])
    @pytest.mark.parametrize(
        "command",
        [
            pytest.param(lambda key, store: CommandAppend(AppendParams(key, "More"), store), id="append"),
            pytest.param(lambda key, store: CommandRead(ReadParams(key), store), id="read"),
            pytest.param(lambda key, store: CommandWait(WaitParams(key), store), id="wait"),
            pytest.param(lambda key, store: CommandReply(ReplyParams(key, 1, "Red"), store), id="reply"),
            pytest.param(lambda key, store: CommandDismiss(DismissParams(key, 1), store), id="dismiss"),
        ],
    )
    def test_unknown_request_is_not_found(self, store, clock, command, has_store):
        # One character less than a real id: a prefix must not match.
        key = add_request(store)[:-1] if has_store else "missing"

        assert command(key, store).execute() == refused(NOT_FOUND)
        assert clock.sleeps == []

    @pytest.mark.parametrize(
        ("command", "sentence"),
        [
            pytest.param(
                lambda key, store: CommandAppend(AppendParams(key, ""), store),
                "Follow-up must contain 1 to 8000 characters of plain text.",
                id="append without text",
            ),
            pytest.param(
                lambda key, store: CommandReply(ReplyParams(key, 2, ""), store),
                "Reply must contain 1 to 8000 characters of plain text.",
                id="reply without text",
            ),
            pytest.param(
                lambda key, store: CommandReply(ReplyParams(key, 1, "Red"), store), CHANGED, id="reply to old revision"
            ),
            pytest.param(
                lambda key, store: CommandReply(ReplyParams(key, "two", "Red"), store), BAD_REVISION, id="reply to text"
            ),
            pytest.param(
                lambda key, store: CommandDismiss(DismissParams(key, "1"), store), CHANGED, id="dismiss old revision"
            ),
            pytest.param(
                lambda key, store: CommandDismiss(DismissParams(key, 0), store), BAD_REVISION, id="dismiss revision 0"
            ),
        ],
    )
    def test_refused_change_gives_the_sentence_and_keeps_the_request(self, store, command, sentence):
        request_id = add_request(store)
        before = store.append(request_id, "Green is also possible.")

        assert command(request_id, store).execute() == refused(sentence)
        assert store.read(request_id) == before

    @pytest.mark.parametrize(
        "close",
        [
            pytest.param(lambda key, store: store.reply(key, 1, "Red"), id="answered"),
            pytest.param(lambda key, store: store.dismiss(key, 1), id="dismissed"),
        ],
    )
    @pytest.mark.parametrize(
        ("command", "sentence"),
        [
            pytest.param(lambda key, store: CommandAppend(AppendParams(key, "More"), store), NOT_PENDING, id="append"),
            pytest.param(lambda key, store: CommandReply(ReplyParams(key, 1, "Blue"), store), CHANGED, id="reply"),
            pytest.param(lambda key, store: CommandDismiss(DismissParams(key, 1), store), CHANGED, id="dismiss"),
        ],
    )
    def test_change_of_a_closed_request_is_refused(self, store, command, sentence, close):
        request_id = add_request(store)
        closed = close(request_id, store)

        assert command(request_id, store).execute() == refused(sentence)
        assert store.read(request_id) == closed

    def test_defect_of_the_program_is_not_reported_as_a_refusal(self, store):
        def find_root(folder):
            raise RuntimeError("boom")

        params = AskParams("Pick a colour", "Red or blue?", Path("/work/alpha"), None)

        with pytest.raises(RuntimeError, match="boom"):
            CommandAsk(params, store, find_root).execute()
        assert store.pending() == []


class TestWait:
    @pytest.mark.parametrize(("sleeps", "reply"), [(0, "Red"), (1, "Blue"), (3, "Green")])
    def test_wait_returns_when_answered(self, store, clock, sleeps, reply):
        request_id = add_request(store)
        if sleeps:
            clock.after_sleep[sleeps] = lambda: store.reply(request_id, 1, reply)
        else:
            store.reply(request_id, 1, reply)

        value = value_of(CommandWait(WaitParams(request_id), store).execute())

        assert value == store.read(request_id).to_dict()
        assert (value["id"], value["state"], value["reply"]) == (request_id, "answered", reply)
        assert clock.sleeps == [0.5] * sleeps

    def test_wait_returns_when_dismissed(self, store, clock):
        request_id = add_request(store)
        clock.after_sleep[2] = lambda: store.dismiss(request_id, 1)

        value = value_of(CommandWait(WaitParams(request_id), store).execute())

        assert value == store.read(request_id).to_dict()
        assert value["state"] == "dismissed"
        assert clock.sleeps == [0.5, 0.5]

    def test_wait_goes_on_after_a_follow_up_or_another_answer(self, store, clock):
        request_id = add_request(store)
        other = add_request(store, "Pick a size")
        clock.after_sleep[1] = lambda: store.append(request_id, "Green is also possible.")
        clock.after_sleep[2] = lambda: store.reply(other, 1, "Small")
        clock.after_sleep[3] = lambda: store.reply(request_id, 2, "Green")

        value = value_of(CommandWait(WaitParams(request_id), store).execute())

        assert (value["id"], value["revision"], value["reply"]) == (request_id, 2, "Green")
        assert clock.sleeps == [0.5] * 3

    @pytest.mark.parametrize(
        ("seconds", "sleeps"),
        [
            pytest.param((), 59, id="default"),
            pytest.param((30,), 59, id="30"),
            pytest.param((1,), 2, id="1"),
            pytest.param(("1",), 2, id="text 1"),
            pytest.param((2,), 4, id="2"),
            pytest.param(("2",), 4, id="text 2"),
            pytest.param((" 2 ",), 4, id="text 2 with spaces"),
            pytest.param(("1e1",), 20, id="text 1e1"),
            pytest.param(("0x10",), 32, id="text 0x10"),
            pytest.param((120,), 233, id="longest"),
        ],
    )
    def test_wait_returns_pending_at_deadline(self, store, clock, seconds, sleeps):
        request_id = add_request(store)

        value = value_of(CommandWait(WaitParams(request_id, *seconds), store).execute())

        assert value == store.read(request_id).to_dict()
        assert (value["id"], value["state"], value["reply"]) == (request_id, "pending", None)
        assert clock.sleeps == [0.5] * sleeps

    def test_wait_ends_at_the_first_read_after_a_clock_jump_over_the_deadline(self, store, clock):
        request_id = add_request(store)

        def jump():
            clock.now += 60

        clock.after_sleep[1] = jump

        value = value_of(CommandWait(WaitParams(request_id, 30), store).execute())

        assert value == store.read(request_id).to_dict()
        assert (value["id"], value["state"]) == (request_id, "pending")
        assert clock.sleeps == [0.5]

    def test_wait_is_refused_when_the_store_fails_between_two_reads(self, tmp_path, store, clock):
        request_id = add_request(store)
        clock.after_sleep[1] = lambda: damage(tmp_path / "decisions.sqlite")

        result = CommandWait(WaitParams(request_id), store).execute()

        assert_refused_by_store(result, tmp_path / "decisions.sqlite")
        assert clock.sleeps == [0.5]

    def test_wait_gives_an_answer_that_came_during_the_last_sleep(self, store, clock):
        request_id = add_request(store)
        clock.after_sleep[2] = lambda: store.reply(request_id, 1, "Red")

        value = value_of(CommandWait(WaitParams(request_id, 1), store).execute())

        assert (value["state"], value["reply"]) == ("answered", "Red")
        assert clock.sleeps == [0.5, 0.5]

    @pytest.mark.parametrize("seconds", [0, 121, -5, True, 1.5, "0", "121", "-5", "1_0", "1.5", "soon", ""])
    def test_wait_refuses_invalid_seconds(self, store, clock, seconds):
        request_id = add_request(store)

        # The seconds come before the read, so an unknown id gets the same sentence.
        for key in (request_id, "missing"):
            assert CommandWait(WaitParams(key, seconds), store).execute() == refused(BAD_SECONDS)
        assert clock.sleeps == []

    @pytest.mark.parametrize("seconds", [30, 0, "soon"])
    def test_wait_without_a_store_is_not_found_before_the_seconds_count(self, tmp_path, store, clock, seconds):
        assert CommandWait(WaitParams("missing", seconds), store).execute() == refused(NOT_FOUND)
        assert clock.sleeps == []
        assert not (tmp_path / "decisions.sqlite").exists()


class TestParams:
    @pytest.mark.parametrize(
        ("params", "field"),
        [
            (AskParams(title="T", question="Q", folder=None, terminal=None), "title"),
            (AppendParams(request_id="a", text="T"), "text"),
            (ReadParams(request_id="a"), "request_id"),
            (WaitParams(request_id="a"), "seconds"),
            (PendingParams(), "request_id"),
            (ReplyParams(request_id="a", revision=1, text="T"), "revision"),
            (DismissParams(request_id="a", revision=1), "revision"),
        ],
        ids=lambda value: type(value).__name__ if not isinstance(value, str) else value,
    )
    def test_params_refuse_a_change(self, params, field):
        with pytest.raises(FrozenInstanceError):
            setattr(params, field, "changed")

    def test_wait_is_30_seconds_by_default(self):
        assert WaitParams("a") == WaitParams("a", 30)


class TestDependencies:
    @pytest.mark.parametrize("name", ["one.sqlite", "two.sqlite"])
    def test_store_is_the_file_of_the_settings(self, tmp_path, name):
        settings = WaypointSettings(state_dir=tmp_path / "unused", decision_store=tmp_path / name)

        request_id = add_request(get_decision_store(settings))

        assert DecisionStore(tmp_path / name).read(request_id).title == "Pick a colour"
        assert not (tmp_path / "unused").exists()

    def test_store_is_in_the_state_dir_when_unset(self, tmp_path):
        request_id = add_request(get_decision_store(WaypointSettings(state_dir=tmp_path / "mine")))

        assert DecisionStore(tmp_path / "mine" / "decisions.sqlite").read(request_id).id == request_id

    def test_root_finder_is_the_project_root_rule(self):
        assert get_project_root() is project_root


class TestLayers:
    @pytest.mark.parametrize(
        "folder",
        [Path(decision_module.__file__).parents[1], Path(waypoint.params.__file__).parent],
        ids=["commands", "params"],
    )
    def test_imports_no_interface_and_no_database_module(self, folder):
        files = sorted(folder.rglob("*.py"))
        imported = set()
        for node in (node for file in files for node in ast.walk(ast.parse(file.read_text()))):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])

        assert "decision.py" in [file.name for file in files]
        assert imported.isdisjoint({"click", "fastapi", "sqlite3"})
