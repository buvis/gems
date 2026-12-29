"""Actions of the waypoint web app, and the reader of a request body."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from itertools import repeat

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

import anyio
from starlette.requests import Request
from waypoint.adapters.web import _actions
from waypoint.adapters.web._security import read_body
from waypoint.adapters.web.app import create_app
from waypoint.commands.decision import CommandDismiss, CommandReply, CommandWait
from waypoint.dependencies import get_decision_store
from waypoint.domain.decisions import CHANGED, NOT_FOUND, TEXT_LIMIT
from waypoint.params import DismissParams, ReplyParams, WaitParams

from tests.tools.waypoint.adapters.web.conftest import log_in, make_client, make_state, set_messages, store_path
from tests.tools.waypoint.adapters.web.test_auth import Body, LostClient, exchange

REPLY = "/api/actions/decision_reply"
DISMISS = "/api/actions/decision_dismiss"
ACTIONS = [REPLY, DISMISS]
LIMIT = 64 * 1024
UNKNOWN_ACTION = {"error": "Unknown action."}
BODY_ERROR = {"error": "The request body is too large or too slow."}
NO_OBJECT = "The body must be a JSON object."
WRONG_REVISION = "Invalid request revision."


def ask(store, title="Colour"):
    return store.ask(title, "Which one?", terminal=None, project=None)


def failure(sentence):
    """Give the envelope of a failed command."""
    return {"success": False, "output": None, "error": sentence, "info": [], "warnings": [], "metadata": {}}


def success(request):
    return {
        "success": True,
        "output": None,
        "error": None,
        "info": [],
        "warnings": [],
        "metadata": {"value": request.to_dict()},
    }


def send(client, receive, path=REPLY):
    """Post an own source of body messages with the login of the client."""
    cookie = "; ".join(f"{name}={value}" for name, value in client.cookies.items())
    headers = [(b"host", b"127.0.0.1"), (b"cookie", cookie.encode())]
    sent = exchange(client.app, receive, path, type="http", method="POST", scheme="http", headers=headers)
    return sent[0]["status"], json.loads(b"".join(message.get("body", b"") for message in sent))


def read(receive, limit, seconds):
    async def run():
        with anyio.fail_after(5):
            return await read_body(Request({"type": "http", "method": "POST", "headers": []}, receive), limit, seconds)

    return anyio.run(run)


@pytest.fixture
def pending(store):
    """The id of a request that waits, with revision 1."""
    return ask(store)


class TestReply:
    @pytest.mark.parametrize("text", ["Blue", "Größer, please\nand \U0001f600"])
    def test_reply_answers_its_request_only(self, logged_in, store, text):
        ids = [ask(store, title) for title in ("One", "Two", "Three")]
        others = [store.read(ids[0]), store.read(ids[2])]

        response = logged_in.post(REPLY, json={"id": ids[1], "revision": 1, "text": text})

        answered = store.read(ids[1])
        assert (answered.state, answered.reply) == ("answered", text)
        assert (response.status_code, response.json()) == (200, success(answered))
        assert response.headers["content-type"] == "application/json"
        assert [store.read(ids[0]), store.read(ids[2])] == others

    def test_reply_reaches_waiting_agent(self, logged_in, state, store, pending):
        ask(store, "Another")
        wait = CommandWait(WaitParams(pending, seconds=10), get_decision_store(state.settings))

        with ThreadPoolExecutor(max_workers=1) as pool:
            waiting = pool.submit(wait.execute)
            with pytest.raises(TimeoutError):
                waiting.result(timeout=0.3)
            response = logged_in.post(REPLY, json={"id": pending, "revision": 1, "text": "Blue"})
            result = waiting.result(timeout=15)

        assert response.status_code == 200
        assert result.success
        value = result.metadata["value"]
        assert (value["id"], value["state"], value["reply"]) == (pending, "answered", "Blue")

    def test_longest_reply_fits_and_one_character_more_does_not(self, logged_in, store, pending):
        longest = "é" * TEXT_LIMIT
        content = json.dumps({"id": pending, "revision": 1, "text": longest + "é"})
        assert len(content) > 48_000

        refused = logged_in.post(REPLY, content=content)
        assert refused.status_code == 422
        assert refused.json() == failure(refused.json()["error"])
        assert refused.json()["error"].startswith("Reply must contain")
        assert store.read(pending).state == "pending"

        assert logged_in.post(REPLY, json={"id": pending, "revision": 1, "text": longest}).status_code == 200
        assert store.read(pending).reply == longest

    def test_empty_reply_gets_422_with_envelope(self, logged_in, store, pending):
        before = store.read(pending)

        response = logged_in.post(REPLY, json={"id": pending, "revision": 1, "text": ""})

        sentence = CommandReply(ReplyParams(pending, 1, ""), store).execute().error
        assert sentence.startswith("Reply must contain")
        assert (response.status_code, response.json()) == (422, failure(sentence))
        assert store.read(pending) == before

    def test_second_reply_does_not_replace_the_first(self, logged_in, store, pending):
        assert logged_in.post(REPLY, json={"id": pending, "revision": 1, "text": "Blue"}).status_code == 200
        before = store.read(pending)

        response = logged_in.post(REPLY, json={"id": pending, "revision": 1, "text": "Red"})

        assert store.read(pending) == before
        assert before.reply == "Blue"
        sentence = CommandReply(ReplyParams(pending, 1, "Red"), store).execute().error
        assert sentence
        assert (response.status_code, response.json()) == (422, failure(sentence))

    def test_reply_from_other_origin_gets_403(self, logged_in, store, pending):
        before = store.read(pending)
        body = {"id": pending, "revision": 1, "text": "Blue"}

        for origin in ["https://example.com", "http://127.0.0.1.example.com"]:
            response = logged_in.post(REPLY, json=body, headers={"origin": origin})
            assert (response.status_code, response.json()) == (403, {"error": "origin"})
        assert store.read(pending) == before
        assert logged_in.post(REPLY, json=body, headers={"origin": "http://127.0.0.1"}).status_code == 200


class TestDismiss:
    def test_dismiss_settles_its_request_only(self, logged_in, store):
        ids = [ask(store, title) for title in ("One", "Two", "Three")]
        others = [store.read(ids[0]), store.read(ids[2])]

        response = logged_in.post(DISMISS, json={"id": ids[1], "revision": 1})

        dismissed = store.read(ids[1])
        assert (dismissed.state, dismissed.reply) == ("dismissed", None)
        assert (response.status_code, response.json()) == (200, success(dismissed))
        assert [store.read(ids[0]), store.read(ids[2])] == others

    def test_dismiss_ignores_the_text_of_a_reply(self, logged_in, store, pending):
        assert logged_in.post(DISMISS, json={"id": pending, "revision": 1, "text": 5}).status_code == 200
        assert store.read(pending).state == "dismissed"

    @pytest.mark.parametrize("first", ["reply", "dismiss"])
    def test_dismiss_of_a_settled_request_gets_422_with_envelope(self, logged_in, store, pending, first):
        body = {"id": pending, "revision": 1}
        path = {"reply": REPLY, "dismiss": DISMISS}[first]
        assert logged_in.post(path, json={**body, "text": "Blue"}).status_code == 200
        before = store.read(pending)
        assert before.state == {"reply": "answered", "dismiss": "dismissed"}[first]

        response = logged_in.post(DISMISS, json=body)

        assert store.read(pending) == before
        sentence = CommandDismiss(DismissParams(pending, 1), store).execute().error
        assert sentence
        assert (response.status_code, response.json()) == (422, failure(sentence))


class TestBothActions:
    @pytest.mark.parametrize("path", ACTIONS)
    def test_old_revision_gets_422_with_envelope(self, logged_in, store, pending, path):
        store.append(pending, "Or green?")
        before = store.read(pending)
        body = {"id": pending, "text": "Blue"}

        for revision in [1, "1", 3, "3"]:
            response = logged_in.post(path, json={**body, "revision": revision})
            assert (response.status_code, response.json()) == (422, failure(CHANGED))
            assert store.read(pending) == before
        assert logged_in.post(path, json={**body, "revision": 2}).status_code == 200
        assert store.read(pending).state != "pending"

    @pytest.mark.parametrize("path", ACTIONS)
    def test_reply_to_unknown_id_gets_422(self, logged_in, store, pending, path):
        before = store.read(pending)

        for unknown in [pending[:-1], f"{pending}0", "00000000-0000-4000-8000-000000000000"]:
            response = logged_in.post(path, json={"id": unknown, "revision": 1, "text": "Blue"})
            assert (response.status_code, response.json()) == (422, failure(NOT_FOUND))
        assert store.read(pending) == before

    @pytest.mark.parametrize("path", ACTIONS)
    @pytest.mark.parametrize("revision", [None, True, 1.0, 0, "one", [1], {"revision": 1}])
    def test_wrong_revision_gets_422_with_envelope(self, logged_in, store, pending, path, revision):
        before = store.read(pending)

        response = logged_in.post(path, json={"id": pending, "revision": revision, "text": "Blue"})

        assert (response.status_code, response.json()) == (422, failure(WRONG_REVISION))
        assert store.read(pending) == before

    @pytest.mark.parametrize("path", ACTIONS)
    def test_revision_as_text_and_other_keys_are_accepted(self, logged_in, store, pending, path):
        body = {"id": pending, "revision": "1", "text": "Blue", "colour": ["red"], "seconds": None}

        assert logged_in.post(path, json=body).status_code == 200
        assert store.read(pending).state != "pending"

    @pytest.mark.parametrize("path", ACTIONS)
    def test_message_with_a_lone_surrogate_is_sent_as_an_escape(self, logged_in, state, store, pending, path):
        messages = ["half \ud800 pair", "größer"]
        set_messages(state, pending, messages)

        response = logged_in.post(path, json={"id": pending, "revision": 1, "text": "Blue"})

        assert response.status_code == 200
        assert json.loads(response.content)["metadata"]["value"]["messages"] == messages
        assert response.content == json.dumps(success(store.read(pending)), separators=(",", ":")).encode()

    def test_damaged_store_gets_422_with_envelope(self, logged_in, state, store, pending):
        store_path(state).write_bytes(b"no database, only text")
        commands = {
            REPLY: CommandReply(ReplyParams(pending, 1, "Blue"), store),
            DISMISS: CommandDismiss(DismissParams(pending, 1), store),
        }

        for path, command in commands.items():
            response = logged_in.post(path, json={"id": pending, "revision": 1, "text": "Blue"})
            sentence = command.execute().error
            assert str(store_path(state)) in sentence
            assert (response.status_code, response.json()) == (422, failure(sentence))

    @pytest.mark.parametrize("path", ACTIONS)
    def test_store_is_changed_away_from_the_event_loop(self, logged_in, pending, store_threads, path):
        store_threads.clear()

        assert logged_in.post(path, json={"id": pending, "revision": 1, "text": "Blue"}).status_code == 200
        assert store_threads
        assert not any(store_threads)

    def test_each_app_changes_its_own_store(self, tmp_path):
        states = [make_state(tmp_path / name) for name in ("one", "two")]
        clients = [make_client(create_app(state)) for state in states]
        stores = [get_decision_store(state.settings) for state in states]
        ids = [ask(store) for store in stores]
        for client, state in zip(clients, states, strict=True):
            log_in(client, state.token_file.ensure())

        for own, other in [(0, 1), (1, 0)]:
            body = {"revision": 1, "text": f"Reply {own}"}
            assert clients[own].post(REPLY, json={"id": ids[other], **body}).json() == failure(NOT_FOUND)
            assert clients[own].post(REPLY, json={"id": ids[own], **body}).status_code == 200
        assert [store.read(key).reply for store, key in zip(stores, ids, strict=True)] == ["Reply 0", "Reply 1"]


class TestActionName:
    @pytest.mark.parametrize(
        "name", ["decision_repl", "decision_reply2", "DECISION_REPLY", "reply", "decision-dismiss"]
    )
    def test_unknown_action_gets_404(self, logged_in, store, pending, name):
        before = store.read(pending)

        response = logged_in.post(f"/api/actions/{name}", json={"id": pending, "revision": 1, "text": "Blue"})

        assert (response.status_code, response.json()) == (404, UNKNOWN_ACTION)
        assert store.read(pending) == before

    def test_body_of_an_unknown_action_is_not_read(self, logged_in):
        body = Body(repeat(b" " * 1000))

        assert send(logged_in, body, "/api/actions/unknown") == (404, UNKNOWN_ACTION)
        assert body.taken == 0

    @pytest.mark.parametrize("path", ACTIONS)
    def test_action_with_get_gets_404_and_changes_nothing(self, logged_in, store, pending, path):
        before = store.read(pending)

        response = logged_in.get(path, params={"id": pending, "revision": "1", "text": "Blue"})

        assert (response.status_code, response.json()) == (404, {"error": "Not found."})
        assert store.read(pending) == before


class TestActionHandlers:
    def test_names_belong_to_the_two_functions(self):
        assert _actions.ACTION_HANDLERS == {
            "decision_reply": _actions.decision_reply,
            "decision_dismiss": _actions.decision_dismiss,
        }

    def test_direct_reply_changes_the_store_and_gives_the_envelope(self, state, store, pending):
        arguments = {"id": pending, "revision": 1, "text": "Blue"}

        envelope = _actions.decision_reply(arguments, state)

        answered = store.read(pending)
        assert (answered.state, answered.reply) == ("answered", "Blue")
        assert envelope == success(answered)
        assert _actions.decision_reply({**arguments, "id": "x"}, state) == failure(NOT_FOUND)
        assert _actions.decision_reply({"id": pending, "revision": 1}, state) == failure("Missing key: text")

    def test_direct_dismiss_changes_the_store_and_gives_the_envelope(self, state, store, pending):
        arguments = {"id": pending, "revision": 1}

        envelope = _actions.decision_dismiss(arguments, state)

        dismissed = store.read(pending)
        assert dismissed.state == "dismissed"
        assert envelope == success(dismissed)
        assert _actions.decision_dismiss({**arguments, "id": "x"}, state) == failure(NOT_FOUND)
        assert _actions.decision_dismiss({"id": pending}, state) == failure("Missing key: revision")

    @pytest.mark.parametrize("name", ["decision_reply", "decision_dismiss"])
    def test_route_calls_the_function_of_the_name(self, logged_in, state, store, pending, monkeypatch, name):
        calls = []
        answers = [success(store.read(pending)), failure("Refused.")]

        def handler(arguments, app_state):
            calls.append((arguments, app_state))
            return answers[len(calls) - 1]

        monkeypatch.setitem(_actions.ACTION_HANDLERS, name, handler)
        body = {"id": pending, "revision": 1, "text": "Blue", "colour": "red"}
        responses = [logged_in.post(f"/api/actions/{name}", json=body) for _ in answers]

        assert [(response.status_code, response.json()) for response in responses] == [
            (200, answers[0]),
            (422, answers[1]),
        ]
        assert [arguments for arguments, _ in calls] == [body, body]
        assert [app_state for _, app_state in calls] == [state, state]
        assert store.read(pending).state == "pending"


class TestActionKeys:
    @pytest.mark.parametrize(
        ("path", "body", "sentence"),
        [
            (REPLY, {}, "Missing key: id"),
            (REPLY, {"ID": "x", "revision": 1, "text": "Blue"}, "Missing key: id"),
            (REPLY, {"id": "x"}, "Missing key: revision"),
            (REPLY, {"id": "x", "text": 5}, "Missing key: revision"),
            (REPLY, {"id": "x", "revision": "wrong"}, "Missing key: text"),
            (REPLY, {"id": 5, "revision": 1, "text": 5}, "The key id must be a text."),
            (REPLY, {"id": None, "revision": 1, "text": "Blue"}, "The key id must be a text."),
            (REPLY, {"id": "x", "revision": "wrong", "text": None}, "The key text must be a text."),
            (REPLY, {"id": "x", "revision": 1, "text": ["Blue"]}, "The key text must be a text."),
            (DISMISS, {}, "Missing key: id"),
            (DISMISS, {"id": "x", "text": "Blue"}, "Missing key: revision"),
            (DISMISS, {"id": ["x"], "revision": 1}, "The key id must be a text."),
        ],
    )
    def test_body_without_key_gets_422(self, logged_in, path, body, sentence):
        response = logged_in.post(path, json=body)

        assert (response.status_code, response.json()) == (422, failure(sentence))

    @pytest.mark.parametrize("path", ACTIONS)
    def test_refused_keys_leave_the_request(self, logged_in, store, pending, path):
        before = store.read(pending)

        assert logged_in.post(path, json={"id": pending, "text": "Blue"}).json() == failure("Missing key: revision")
        assert logged_in.post(path, json={"id": [pending], "revision": 1, "text": "Blue"}).json() == failure(
            "The key id must be a text."
        )
        assert store.read(pending) == before


class TestActionBody:
    def test_limits_have_the_values_of_the_design(self):
        assert (_actions.ACTION_BODY_LIMIT, _actions.ACTION_BODY_SECONDS) == (LIMIT, 30)

    @pytest.mark.parametrize(
        "content",
        [
            b"",
            b"{",
            b"null",
            b"1",
            b'"id"',
            b"[]",
            b'[{"id": "x", "revision": 1, "text": "Blue"}]',
            b'{"id": "\xff"}',
            b'{"id": "x", "revision": ' + b"1" * 5000 + b"}",
            b"[" * LIMIT,
        ],
        ids=["empty", "cut", "null", "number", "text", "list", "object in list", "no UTF-8", "huge number", "deep"],
    )
    @pytest.mark.parametrize("path", ACTIONS)
    def test_body_that_is_no_object_gets_422(self, logged_in, path, content):
        response = logged_in.post(path, content=content)

        assert (response.status_code, response.json()) == (422, failure(NO_OBJECT))

    def test_body_at_the_limit_is_read_and_one_byte_more_is_not(self, logged_in, store, pending):
        before = store.read(pending)
        content = json.dumps({"id": pending, "revision": 1, "text": "Blue"}).encode()

        refused = logged_in.post(REPLY, content=content.ljust(LIMIT + 1))
        assert (refused.status_code, refused.json()) == (413, BODY_ERROR)
        assert store.read(pending) == before
        assert logged_in.post(REPLY, content=content.ljust(LIMIT)).status_code == 200
        assert store.read(pending).reply == "Blue"

    def test_endless_body_is_not_read_beyond_the_limit(self, logged_in):
        body = Body(repeat(b" " * 8192))

        assert send(logged_in, body) == (413, BODY_ERROR)
        assert body.taken <= 10

    def test_stalled_body_gets_413_and_changes_nothing(self, logged_in, store, pending, monkeypatch):
        monkeypatch.setattr(_actions, "ACTION_BODY_SECONDS", 0.1)
        before = store.read(pending)
        content = json.dumps({"id": pending, "revision": 1, "text": "Blue"}).encode()

        assert send(logged_in, Body([content])) == (413, BODY_ERROR)
        assert store.read(pending) == before
        assert send(logged_in, Body([content], ends=True))[0] == 200

    def test_body_of_a_lost_client_changes_nothing(self, logged_in, store, pending):
        before = store.read(pending)
        content = json.dumps({"id": pending, "revision": 1, "text": "Blue"}).encode()

        assert send(logged_in, LostClient([content])) == (413, BODY_ERROR)
        assert store.read(pending) == before

    @pytest.mark.parametrize("path", ACTIONS)
    def test_body_that_ends_after_a_rotation_changes_nothing(self, logged_in, state, store, pending, path):
        before = store.read(pending)
        content = json.dumps({"id": pending, "revision": 1, "text": "Blue"}).encode()

        def chunks():
            yield content[:9]
            state.token_file.rotate()
            yield content[9:]

        assert send(logged_in, Body(chunks(), ends=True), path) == (401, {"error": "login"})
        assert store.read(pending) == before


class TestReadBody:
    @pytest.mark.parametrize(
        ("chunks", "content"), [([], b""), ([b"one"], b"one"), ([b"a", b"", b"bc", b"d"], b"abcd")]
    )
    def test_gives_all_chunks_in_order(self, chunks, content):
        assert read(Body(chunks, ends=True), 100, 5) == content

    @pytest.mark.parametrize("limit", [4, 9])
    def test_limit_counts_all_chunks_together(self, limit):
        assert read(Body([b"x"] * limit, ends=True), limit, 5) == b"x" * limit
        assert read(Body([b"x"] * (limit + 1), ends=True), limit, 5) is None
        assert read(Body([b"x" * (limit + 1)], ends=True), limit, 5) is None

    def test_stops_at_the_first_chunk_above_the_limit(self):
        body = Body(repeat(b"xx"))

        assert read(body, 5, 5) is None
        assert body.taken == 3

    @pytest.mark.parametrize("chunks", [[], [b"{}"]])
    def test_stalled_body_gives_none(self, chunks):
        assert read(Body(chunks), 100, 0.1) is None

    def test_deadline_is_for_the_whole_body(self):
        assert read(Body(repeat(b" "), pause=0.02), 10_000, 0.2) is None
        assert read(Body([b"a", b"b", b"c"], pause=0.02, ends=True), 10_000, 4) == b"abc"

    @pytest.mark.parametrize("chunks", [[], [b"{}"]])
    def test_lost_client_gives_none(self, chunks):
        assert read(LostClient(chunks), 100, 5) is None
