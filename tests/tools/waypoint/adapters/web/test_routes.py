"""Read routes of the waypoint web app: the inbox and one decision."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

from waypoint.adapters.cli import cli
from waypoint.adapters.web.app import create_app
from waypoint.commands.inbox import CommandInbox, CommandShowDecision
from waypoint.dependencies import get_decision_store, get_project_describer
from waypoint.domain.decisions import NOT_FOUND
from waypoint.params import InboxParams, ReadParams

from tests.tools.waypoint.adapters.web.conftest import log_in, make_client, make_state, set_messages, store_path


def ask(store, title="Colour", question="Which colour?", *, terminal=None, project=None):
    return store.ask(title, question, terminal=terminal, project=project)


def show(store, request_id):
    return CommandShowDecision(ReadParams(request_id), store, get_project_describer()).execute()


@pytest.fixture
def folders(tmp_path):
    """Two project folders. The name of one is the start of the name of the other."""
    pair = [tmp_path / "alpha", tmp_path / "alphabet"]
    for folder in pair:
        folder.mkdir()
    return [str(folder) for folder in pair]


class TestInboxRoute:
    def test_inbox_route_equals_command_json(self, logged_in, state, store, folders, runner):
        first = ask(store, "Größe", project=folders[0])
        second = ask(store, "Colour", project=folders[1])
        third = ask(store, "Shape")
        settled = ask(store, "Old", project=folders[0])
        store.dismiss(settled, 1)
        store.append(second, "Red or blue?")

        response = logged_in.get("/api/inbox")
        printed = runner.invoke(
            cli, ["inbox", "--json"], env={"BUVIS_WAYPOINT_STATE_DIR": str(state.settings.state_dir)}
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/json"
        assert printed.exit_code == 0
        assert response.content == printed.stdout_bytes.rstrip(b"\n")
        value = response.json()
        decisions = {item["decision"]["id"]: item for group in value["groups"] for item in group["items"]}
        assert value["count"] == 3
        assert {key: item["title"] for key, item in decisions.items()} == {
            first: "Größe",
            second: "Colour",
            third: "Shape",
        }
        assert {key: item["decision"]["revision"] for key, item in decisions.items()} == {first: 1, second: 2, third: 1}

    def test_inbox_without_a_store_is_empty_and_makes_none(self, logged_in, state):
        response = logged_in.get("/api/inbox")

        assert (response.status_code, response.json()) == (200, {"count": 0, "groups": []})
        assert not store_path(state).exists()

    def test_inbox_shows_a_request_that_came_after_the_start(self, logged_in, store):
        ask(store)
        assert logged_in.get("/api/inbox").json()["count"] == 1
        ask(store)
        assert logged_in.get("/api/inbox").json()["count"] == 2

    def test_damaged_store_gives_500_with_the_sentence_of_the_command(self, logged_in, state, store):
        ask(store)
        store_path(state).write_bytes(b"no database, only text")

        response = logged_in.get("/api/inbox")

        sentence = CommandInbox(InboxParams(), store, get_project_describer()).execute().error
        assert str(store_path(state)) in sentence
        assert (response.status_code, response.json()) == (500, {"error": sentence})


class TestDecisionRoute:
    def test_decision_has_its_project(self, logged_in, store, folders):
        ids = [ask(store, project=folder) for folder in folders]

        answers = [logged_in.get(f"/api/decisions/{request_id}") for request_id in ids]

        assert [answer.status_code for answer in answers] == [200, 200]
        assert [answer.json()["project"]["repository"] for answer in answers] == ["alpha", "alphabet"]
        assert [answer.json() for answer in answers] == [show(store, key).metadata["value"] for key in ids]

    def test_decision_has_the_ten_fields_of_its_request(self, logged_in, store):
        first = ask(store, "Colour", "Which colour?", terminal="left")
        second = ask(store, "Größe", "Which size?", terminal="right")
        store.append(second, "Small or large?")
        store.reply(second, 2, "Large")
        third = ask(store, "Shape", "Which shape?", terminal="middle")
        store.dismiss(third, 1)
        assert [store.read(key).state for key in (first, second, third)] == ["pending", "answered", "dismissed"]

        for request_id, title, messages, terminal, revision, reply in [
            (first, "Colour", ["Which colour?"], "left", 1, None),
            (second, "Größe", ["Which size?", "Small or large?"], "right", 2, "Large"),
            (third, "Shape", ["Which shape?"], "middle", 1, None),
        ]:
            response = logged_in.get(f"/api/decisions/{request_id}")
            assert response.status_code == 200
            value = response.json()
            request = store.read(request_id)
            assert response.headers["content-type"] == "application/json"
            assert list(value) == list(request.to_dict())
            assert (value["id"], value["title"], value["messages"]) == (request_id, title, messages)
            assert (value["terminal"], value["revision"], value["reply"]) == (terminal, revision, reply)
            assert (value["state"], value["created"], value["answered"]) == (
                request.state,
                request.created,
                request.answered,
            )
            assert value["project"] == {"id": "none", "repository": None, "branch": None, "name": None}

    def test_unknown_decision_gets_404(self, logged_in, store):
        known = ask(store)

        for unknown in [known[:-1], f"{known}0", "00000000-0000-4000-8000-000000000000"]:
            response = logged_in.get(f"/api/decisions/{unknown}")
            assert (response.status_code, response.json()) == (404, {"error": NOT_FOUND})
        assert logged_in.get(f"/api/decisions/{known}").status_code == 200

    def test_message_with_a_lone_surrogate_is_sent_as_an_escape(self, logged_in, state, store):
        request_id = ask(store)
        messages = ["half \ud800 pair", "größer", "\U0001f600"]
        set_messages(state, request_id, messages)

        response = logged_in.get(f"/api/decisions/{request_id}")

        assert response.status_code == 200
        assert json.loads(response.content)["messages"] == messages
        assert response.content == json.dumps(show(store, request_id).metadata["value"], separators=(",", ":")).encode()

    def test_damaged_store_gives_500_and_not_404(self, logged_in, state, store):
        request_id = ask(store)
        store_path(state).write_bytes(b"no database, only text")

        response = logged_in.get(f"/api/decisions/{request_id}")

        sentence = show(store, request_id).error
        assert str(store_path(state)) in sentence
        assert (response.status_code, response.json()) == (500, {"error": sentence})


class TestReadRoutes:
    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", "/api/inbox"),
            ("GET", "/api/decisions/{id}"),
            ("POST", "/api/actions/decision_reply"),
            ("POST", "/api/actions/decision_dismiss"),
            ("POST", "/api/actions/unknown"),
        ],
    )
    def test_each_route_of_this_prd_needs_login(self, client, token, store, method, path):
        request_id = ask(store)
        before = store.read(request_id)
        path = path.format(id=request_id)
        body = {"id": request_id, "revision": 1, "text": "Blue"} if method == "POST" else None

        response = client.request(method, path, json=body)

        assert (response.status_code, response.json()) == (401, {"error": "login"})
        assert store.read(request_id) == before
        log_in(client, token)
        answer = client.request(method, path, json=body)
        assert answer.status_code == (404 if path.endswith("unknown") else 200)
        assert answer.json() != {"error": "Not found."}

    def test_reading_changes_nothing(self, logged_in, state, store):
        ids = [ask(store), ask(store)]
        store.reply(ids[1], 1, "Blue")
        before = [store.read(request_id) for request_id in ids]
        content = store_path(state).read_bytes()

        for path in ["/api/inbox", *(f"/api/decisions/{request_id}" for request_id in ids)]:
            assert logged_in.get(path).status_code == 200

        assert [store.read(request_id) for request_id in ids] == before
        assert store_path(state).read_bytes() == content

    @pytest.mark.parametrize("path", ["/api/inbox", "/api/decisions/{id}"])
    def test_store_and_git_are_read_away_from_the_event_loop(
        self, logged_in, store, folders, store_threads, process_threads, path
    ):
        request_id = ask(store, project=folders[0])
        store_threads.clear()
        process_threads.clear()

        assert logged_in.get(path.format(id=request_id)).status_code == 200
        for threads in (store_threads, process_threads):
            assert threads
            assert not any(threads)

    def test_each_app_reads_its_own_store(self, tmp_path):
        states = [make_state(tmp_path / name) for name in ("one", "two")]
        clients = [make_client(create_app(state)) for state in states]
        ids = [
            ask(get_decision_store(state.settings), title) for state, title in zip(states, ["One", "Two"], strict=True)
        ]
        for client, state in zip(clients, states, strict=True):
            log_in(client, state.token_file.ensure())

        for own, other, title in [(0, 1, "One"), (1, 0, "Two")]:
            inbox = clients[own].get("/api/inbox").json()
            assert [item["title"] for group in inbox["groups"] for item in group["items"]] == [title]
            assert clients[own].get(f"/api/decisions/{ids[own]}").json()["title"] == title
            assert clients[own].get(f"/api/decisions/{ids[other]}").status_code == 404
