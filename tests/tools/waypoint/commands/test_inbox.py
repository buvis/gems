from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from buvis.pybase.result import CommandResult
from waypoint.adapters.gitrepo import describe as describe_folder
from waypoint.adapters.store import DecisionStore
from waypoint.commands.inbox import CommandInbox, CommandShowDecision
from waypoint.dependencies import get_project_describer
from waypoint.domain.decisions import NOT_FOUND
from waypoint.domain.inbox import ProjectRef
from waypoint.params import InboxParams, ReadParams

ALPHA = Path("/work/alpha")
ALPHA_TWO = Path("/work/alpha-two")
BETA = Path("/work/beta")
REFS = {
    ALPHA: ProjectRef(id="a1a1a1a1a1a1a1a1", repository="alpha", branch="feature/one", name="alpha"),
    # The same repository in another folder is another project.
    ALPHA_TWO: ProjectRef(id="a2a2a2a2a2a2a2a2", repository="alpha", branch="feature/two", name="alpha-two"),
    BETA: ProjectRef(id="b1b1b1b1b1b1b1b1", repository="beta", branch=None, name="beta"),
}
NO_PROJECT_OBJECT = {"id": "none", "repository": None, "branch": None, "name": None}


class FakeDescribe:
    # A folder that is not a known Path is a KeyError.
    def __init__(self):
        self.calls = []

    def __call__(self, folder):
        self.calls.append(folder)
        return REFS[folder]


@pytest.fixture
def path(tmp_path):
    return tmp_path / "decisions.sqlite"


@pytest.fixture
def store(path):
    return DecisionStore(path)


@pytest.fixture
def describe():
    return FakeDescribe()


@pytest.fixture
def add(path, store):
    def add_request(title, project, created):
        request_id = store.ask(title, "Red or blue?", terminal="7", project=None if project is None else str(project))
        with closing(sqlite3.connect(path)) as database, database:
            database.execute("UPDATE requests SET created = ? WHERE id = ?", (created, request_id))
        return request_id

    return add_request


def value_of(result):
    assert result.success is True
    assert result.error is None
    assert list(result.metadata) == ["value"]
    return result.metadata["value"]


def inbox(store, describe):
    return value_of(CommandInbox(InboxParams(), store, describe).execute())


def titles(value):
    return [(group["project"]["id"], [item["title"] for item in group["items"]]) for group in value["groups"]]


def item_of(request_id, title, created, project, revision=1):
    return {
        "id": f"decision:{request_id}",
        "kind": "decision",
        "title": title,
        "created": created,
        "step": None,
        "project": project,
        "decision": {"id": request_id, "revision": revision},
    }


def assert_refused_by_store(result, path):
    # The end of the sentence is the text of SQLite, so only the start is fixed.
    assert result.error.startswith(f"Decision store {path}: ")
    assert result == CommandResult(success=False, error=result.error)


class TestInbox:
    def test_json_has_count_and_groups(self, store, describe, add):
        colour = add("Pick a colour", ALPHA, 2000)
        size = add("Pick a size", BETA, 1000)
        shape = add("Pick a shape", None, 3000)
        store.append(colour, "Green is also possible.")

        value = inbox(store, describe)

        expected = {
            "count": 3,
            "groups": [
                {"project": REFS[BETA].to_dict(), "items": [item_of(size, "Pick a size", 1000, REFS[BETA].id)]},
                {
                    "project": REFS[ALPHA].to_dict(),
                    "items": [item_of(colour, "Pick a colour", 2000, REFS[ALPHA].id, revision=2)],
                },
                {"project": NO_PROJECT_OBJECT, "items": [item_of(shape, "Pick a shape", 3000, "none")]},
            ],
        }
        # The text of the JSON also fixes the order of the keys.
        assert json.dumps(value) == json.dumps(expected)

    @pytest.mark.parametrize(
        "projects",
        [[None], [ALPHA], [ALPHA, ALPHA, ALPHA], [ALPHA, BETA], [ALPHA, None, BETA, ALPHA, None]],
        ids=["one without a project", "one", "three in one group", "two groups", "three groups"],
    )
    def test_count_is_the_number_of_items(self, store, describe, add, projects):
        for number, project in enumerate(projects):
            add(f"Question {number}", project, 1000 + number)

        value = inbox(store, describe)

        assert value["count"] == len(projects)
        assert sum(len(group["items"]) for group in value["groups"]) == len(projects)

    def test_new_requests_keep_the_time_of_the_store_and_stay_pending(self, store, describe):
        for title, project in [("Pick a colour", str(ALPHA)), ("Pick a size", None)]:
            store.ask(title, "Red or blue?", terminal="7", project=project)
        before = store.pending()

        value = inbox(store, describe)

        items = [item for group in value["groups"] for item in group["items"]]
        expected = {
            request.id: item_of(
                request.id, request.title, request.created, "none" if request.project is None else REFS[ALPHA].id
            )
            for request in before
        }
        assert len(expected) == 2
        assert {item["decision"]["id"]: item for item in items} == expected
        assert store.pending() == before

    def test_each_of_many_requests_is_listed_also_with_an_equal_title(self, store, describe, add):
        # Three titles over four projects: equal titles are in one project and also in different projects.
        ids = {ALPHA: [], ALPHA_TWO: [], BETA: [], None: []}
        for number in range(60):
            project = list(ids)[number % 4]
            ids[project].append(add(f"Question {number % 3}", project, 1000 + number))

        value = inbox(store, describe)

        assert value["count"] == 60
        assert [[item["decision"]["id"] for item in group["items"]] for group in value["groups"]] == list(ids.values())

    @pytest.mark.parametrize(
        "projects", [[ALPHA] * 5, [ALPHA, BETA, ALPHA_TWO]], ids=["inside one group", "between groups"]
    )
    def test_requests_of_an_equal_time_keep_the_order_of_the_store(self, store, describe, add, projects):
        for number, project in enumerate(projects):
            add(f"Question {number}", project, 1000)

        value = inbox(store, describe)

        listed = [item["decision"]["id"] for group in value["groups"] for item in group["items"]]
        assert listed == [request.id for request in store.pending()]
        assert len(listed) == len(projects)

    def test_oldest_project_is_first_and_items_without_a_project_are_last(self, store, describe, add):
        add("newest", BETA, 6000)
        add("late in alpha", ALPHA, 5000)
        add("late without", None, 4000)
        add("oldest in beta", BETA, 2000)
        add("early in alpha", ALPHA, 3000)
        add("oldest without", None, 1000)

        assert titles(inbox(store, describe)) == [
            (REFS[BETA].id, ["oldest in beta", "newest"]),
            (REFS[ALPHA].id, ["early in alpha", "late in alpha"]),
            ("none", ["oldest without", "late without"]),
        ]

    def test_two_folders_of_one_repository_are_two_groups(self, store, describe, add):
        add("one", ALPHA, 1000)
        add("two", ALPHA_TWO, 2000)

        value = inbox(store, describe)

        assert titles(value) == [(REFS[ALPHA].id, ["one"]), (REFS[ALPHA_TWO].id, ["two"])]
        assert [group["project"]["branch"] for group in value["groups"]] == ["feature/one", "feature/two"]

    def test_folder_is_described_once_for_all_its_requests(self, store, describe, add):
        for number, project in enumerate([ALPHA, BETA, ALPHA, None, ALPHA_TWO, BETA, ALPHA, None]):
            add(f"Question {number}", project, 1000 + number)

        inbox(store, describe)

        assert sorted(describe.calls) == [ALPHA, ALPHA_TWO, BETA]

    def test_requests_without_a_project_need_no_description(self, store, describe, add):
        add("one", None, 1000)
        add("two", None, 2000)

        value = inbox(store, describe)

        assert [group["project"] for group in value["groups"]] == [NO_PROJECT_OBJECT]
        assert describe.calls == []

    def test_closed_requests_are_not_listed(self, store, describe, add):
        store.reply(add("Pick a colour again", ALPHA, 1000), 1, "Red")
        store.dismiss(add("Pick a colour once", BETA, 2000), 1)
        add("Pick a colour", ALPHA, 3000)

        value = inbox(store, describe)

        assert value["count"] == 1
        assert titles(value) == [(REFS[ALPHA].id, ["Pick a colour"])]

    def test_store_with_only_closed_requests_has_no_groups(self, store, describe, add):
        store.reply(add("Pick a colour", ALPHA, 1000), 1, "Red")
        store.dismiss(add("Pick a size", None, 2000), 1)

        assert inbox(store, describe) == {"count": 0, "groups": []}

    def test_no_store_file_has_no_groups_and_creates_no_file(self, path, store, describe):
        assert inbox(store, describe) == {"count": 0, "groups": []}
        assert not path.exists()

    def test_damaged_store_is_refused(self, path, store, describe):
        path.write_bytes(b"no database" * 100)

        assert_refused_by_store(CommandInbox(InboxParams(), store, describe).execute(), path)


class TestShowDecision:
    @pytest.mark.parametrize("project", [ALPHA, BETA, None], ids=["alpha", "beta", "without a project"])
    @pytest.mark.parametrize(
        ("change", "state", "reply"),
        [
            pytest.param(lambda key, store: None, "pending", None, id="pending"),
            pytest.param(lambda key, store: store.reply(key, 2, "Red"), "answered", "Red", id="answered"),
            pytest.param(lambda key, store: store.reply(key, 2, "Blue"), "answered", "Blue", id="answered otherwise"),
            pytest.param(lambda key, store: store.dismiss(key, 2), "dismissed", None, id="dismissed"),
        ],
    )
    def test_decision_of_each_state_has_the_project_object(self, store, describe, add, project, change, state, reply):
        request_id = add("Pick a colour", project, 1000)
        add("Pick a size", ALPHA_TWO, 2000)
        store.append(request_id, "Green is also possible.")
        change(request_id, store)

        value = value_of(CommandShowDecision(ReadParams(request_id), store, describe).execute())

        project_object = NO_PROJECT_OBJECT if project is None else REFS[project].to_dict()
        # The text of the JSON also fixes the order of the ten keys.
        assert json.dumps(value) == json.dumps({**store.read(request_id).to_dict(), "project": project_object})
        assert (value["id"], value["state"], value["reply"]) == (request_id, state, reply)
        assert value["messages"] == ["Red or blue?", "Green is also possible."]
        assert describe.calls == ([] if project is None else [project])

    def test_each_decision_shows_its_own_fields_and_every_request_stays_pending(self, path, store, describe):
        colour = store.ask("Pick a colour", "Red or blue?", terminal="7", project=str(ALPHA))
        size = store.ask("Pick a size", "Small or large?", terminal="pane-12", project=str(BETA))
        with closing(sqlite3.connect(path)) as database, database:
            database.execute("UPDATE requests SET created = 1000 WHERE id = ?", (size,))
        store.append(size, "Medium is also possible.")
        before = store.pending()
        stored = {request.id: request.to_dict() for request in before}

        shown = {
            key: value_of(CommandShowDecision(ReadParams(key), store, describe).execute()) for key in (colour, size)
        }

        assert shown == {
            colour: {**stored[colour], "project": REFS[ALPHA].to_dict()},
            size: {**stored[size], "project": REFS[BETA].to_dict()},
        }
        assert [name for name in stored[size] if shown[size][name] == shown[colour][name]] == [
            "state",
            "reply",
            "answered",
        ]
        assert store.pending() == before

    @pytest.mark.parametrize("has_store", [True, False], ids=["other request", "no store file"])
    def test_unknown_decision_is_not_found(self, path, store, describe, add, has_store):
        # One character less than a real id: a prefix must not match.
        key = add("Pick a colour", ALPHA, 1000)[:-1] if has_store else "missing"

        result = CommandShowDecision(ReadParams(key), store, describe).execute()

        assert result == CommandResult(success=False, error=NOT_FOUND)
        assert path.exists() is has_store

    def test_damaged_store_is_refused(self, path, store, describe, add):
        request_id = add("Pick a colour", ALPHA, 1000)
        path.write_bytes(b"no database" * 100)

        assert_refused_by_store(CommandShowDecision(ReadParams(request_id), store, describe).execute(), path)


class TestWiring:
    def test_inbox_params_refuse_a_change(self):
        with pytest.raises(FrozenInstanceError):
            InboxParams().kind = "decision"

    def test_describer_is_the_rule_for_the_project_of_a_folder(self):
        assert get_project_describer() is describe_folder
