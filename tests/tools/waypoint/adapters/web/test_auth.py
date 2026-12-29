"""Login, session, login gate and error shape of the waypoint web app."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
from itertools import repeat
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

import anyio
import waypoint.adapters.web as web_package
from fastapi import FastAPI, HTTPException
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route, WebSocketRoute
from waypoint.adapters.token_file import TokenFile
from waypoint.adapters.web import _auth
from waypoint.adapters.web._auth import AppState, LoginGate, is_valid_cookie, make_cookie
from waypoint.adapters.web.app import api_router, create_app

from tests.tools.waypoint.adapters.web.conftest import log_in, make_client, make_state

FIRST = "first-token_0123456789-ABCDEFGHI"
SECOND = "other-token_9876543210-JKLMNOPQR"
LOGIN_ERROR = {"error": "login"}
KNOWN_METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
UNKNOWN_METHODS = ["BREW", "TRACE"]


def mac_of(nonce, token):
    return hmac.new(token.encode(), nonce.encode(), hashlib.sha256).hexdigest()


def body_of(token):
    return json.dumps({"token": token}).encode()


def set_cookie_of(response):
    """Give the name, the value and the lower-case attributes of the one cookie in the answer."""
    (header,) = response.headers.get_list("set-cookie")
    pair, *attributes = [part.strip() for part in header.split(";")]
    name, _, value = pair.partition("=")
    return name, value, sorted(attribute.lower() for attribute in attributes)


def assert_no_login(response):
    assert response.status_code == 401
    if response.request.method != "HEAD":
        assert response.json() == LOGIN_ERROR
    assert "set-cookie" not in response.headers


def session_with(app, cookie):
    """Ask for the session with exactly this Cookie header."""
    return make_client(app).get("/api/session", headers={"cookie": cookie})


def exchange(app, receive, path, **scope):
    """Give all messages that the app sends for one connection. Fail when it does not end in time."""
    sent = []
    scope = {
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"127.0.0.1")],
        "client": ("127.0.0.1", 50000),
        "server": ("127.0.0.1", 80),
        **scope,
    }

    async def send(message):
        sent.append(message)

    async def run():
        with anyio.fail_after(5):
            await app(scope, receive, send)

    anyio.run(run)
    return sent


def call(app, receive, *, method="POST", path="/api/login"):
    """Call the app with an own source of body messages."""
    sent = exchange(app, receive, path, type="http", method=method, scheme="http")
    content = b"".join(message.get("body", b"") for message in sent)
    return sent[0]["status"], json.loads(content) if content else None


def open_websocket(app, path, *, cookie="", **scope):
    """Open a WebSocket, leave it at once, and give the types of the messages that the app sent."""
    messages = iter([{"type": "websocket.connect"}])

    async def receive():
        return next(messages, {"type": "websocket.disconnect", "code": 1000})

    headers = [(b"host", b"127.0.0.1"), (b"cookie", cookie.encode())]
    sent = exchange(app, receive, path, type="websocket", scheme="ws", headers=headers, subprotocols=[], **scope)
    return [message["type"] for message in sent]


class Body:
    """A request body in chunks, with a pause before each one. It stalls after the last one unless it ends."""

    def __init__(self, chunks, *, pause=0.0, ends=False):
        self.chunks = iter(chunks)
        self.pause = pause
        self.ends = ends
        self.taken = 0

    async def __call__(self):
        await anyio.sleep(self.pause)
        chunk = next(self.chunks, None)
        if chunk is not None:
            self.taken += 1
            return {"type": "http.request", "body": chunk, "more_body": True}
        if not self.ends:
            await anyio.sleep_forever()
        return {"type": "http.request", "body": b"", "more_body": False}


class LostClient:
    """A client that sends some chunks and then goes away before the end of the body."""

    def __init__(self, chunks):
        self.chunks = iter(chunks)
        self.disconnects = 0

    async def __call__(self):
        chunk = next(self.chunks, None)
        if chunk is not None:
            return {"type": "http.request", "body": chunk, "more_body": True}
        self.disconnects += 1
        # A deadline cannot stop a loop that never suspends.
        assert self.disconnects < 10, "the app goes on reading after the client is gone"
        return {"type": "http.disconnect"}


class TestCookieValue:
    @pytest.mark.parametrize("token", [FIRST, SECOND])
    def test_cookie_is_a_new_nonce_and_its_mac(self, token):
        values = [make_cookie(token) for _ in range(3)]

        for value in values:
            nonce, mac = value.split(".")
            assert re.fullmatch(r"[A-Za-z0-9_-]{22}", nonce)
            assert mac == mac_of(nonce, token)
            assert token not in value
            assert is_valid_cookie(value, token) is True
        assert len(set(values)) == 3

    def test_cookie_counts_for_its_own_token_only(self):
        value = make_cookie(FIRST)

        assert is_valid_cookie(value, FIRST) is True
        for other in (SECOND, FIRST[:-1], FIRST + "x", FIRST.lower(), None):
            assert is_valid_cookie(value, other) is False
        assert is_valid_cookie(make_cookie("None"), None) is False

    @pytest.mark.parametrize(
        "damage",
        [
            pytest.param(lambda nonce, mac: None, id="no cookie"),
            pytest.param(lambda nonce, mac: "", id="empty"),
            pytest.param(lambda nonce, mac: ".", id="only a dot"),
            pytest.param(lambda nonce, mac: nonce, id="no mac"),
            pytest.param(lambda nonce, mac: f"{nonce}.", id="empty mac"),
            pytest.param(lambda nonce, mac: f".{mac}", id="no nonce"),
            pytest.param(lambda nonce, mac: f"{nonce}{mac}", id="no dot"),
            pytest.param(lambda nonce, mac: f"{mac}.{nonce}", id="other order"),
            pytest.param(lambda nonce, mac: f"{nonce}.{mac[:-1]}", id="mac too short"),
            pytest.param(lambda nonce, mac: f"{nonce}.{mac}0", id="mac too long"),
            pytest.param(lambda nonce, mac: f"x{nonce}.{mac}", id="other nonce"),
            pytest.param(lambda nonce, mac: f"{nonce}.{mac}.{mac}", id="three parts"),
            pytest.param(lambda nonce, mac: f"{nonce}.{mac[:-1]}\u00e9", id="mac outside ASCII"),
            pytest.param(lambda nonce, mac: f"{nonce}.{mac[:-1]}\ud800", id="mac with a lone surrogate"),
        ],
    )
    def test_damaged_cookie_is_not_valid(self, damage):
        value = make_cookie(FIRST)

        assert is_valid_cookie(damage(*value.split(".")), FIRST) is False
        assert is_valid_cookie(value, FIRST) is True

    def test_each_character_of_the_mac_counts(self):
        nonce, mac = make_cookie(FIRST).split(".")

        assert len(mac) == 64
        for index, character in enumerate(mac):
            changed = mac[:index] + ("1" if character == "0" else "0") + mac[index + 1 :]
            assert is_valid_cookie(f"{nonce}.{changed}", FIRST) is False, index
        assert is_valid_cookie(f"{nonce}.{mac}", FIRST) is True


class TestLogin:
    @pytest.mark.parametrize(
        ("base_url", "secure"), [("http://127.0.0.1", []), ("https://127.0.0.1", ["secure"])], ids=["http", "https"]
    )
    def test_right_token_gets_the_cookie_with_its_attributes(self, state, token, base_url, secure):
        client = make_client(create_app(state), base_url=base_url)

        response = log_in(client, token)

        name, value, attributes = set_cookie_of(response)
        assert response.content == b""
        assert name == "waypoint_login"
        assert is_valid_cookie(value, token)
        assert attributes == sorted(["httponly", "samesite=strict", "path=/", "max-age=34560000", *secure])
        assert client.get("/api/session").json() == {"ok": True}

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param(lambda token: "", id="empty"),
            pytest.param(lambda token: token[:-1], id="last character missing"),
            pytest.param(lambda token: token[1:], id="first character missing"),
            pytest.param(lambda token: token + "x", id="one character more"),
            pytest.param(lambda token: token + "\n", id="newline after it"),
            pytest.param(lambda token: token.swapcase(), id="other case"),
            pytest.param(lambda token: SECOND, id="other token"),
            pytest.param(lambda token: token[:-1] + "\u00e9", id="character outside ASCII"),
            pytest.param(lambda token: token + "\ud800", id="lone surrogate"),
        ],
    )
    def test_wrong_token_gets_401(self, client, token, change):
        # The client cannot encode a lone surrogate itself.
        body = body_of(change(token))

        assert_no_login(client.post("/api/login", content=body, headers={"content-type": "application/json"}))
        assert_no_login(client.get("/api/session"))

        log_in(client, token)

    def test_each_character_of_the_token_counts(self, client, token):
        assert len(token) == 32
        for index, character in enumerate(token):
            changed = token[:index] + ("B" if character == "A" else "A") + token[index + 1 :]
            assert_no_login(client.post("/api/login", json={"token": changed}))

        log_in(client, token)

    @pytest.mark.parametrize(
        "make_body",
        [
            pytest.param(lambda token: b"", id="empty"),
            pytest.param(lambda token: b"null", id="null"),
            pytest.param(lambda token: json.dumps(token).encode(), id="only the text"),
            pytest.param(lambda token: json.dumps([token]).encode(), id="list of the text"),
            pytest.param(lambda token: b"[" + body_of(token) + b"]", id="list of the object"),
            pytest.param(lambda token: b"{}", id="object without token"),
            pytest.param(lambda token: json.dumps({"Token": token}).encode(), id="other key"),
            pytest.param(lambda token: body_of(None), id="token is null"),
            pytest.param(lambda token: body_of(5), id="token is a number"),
            pytest.param(lambda token: body_of([token]), id="token is a list"),
            pytest.param(lambda token: body_of({"token": token}), id="token is an object"),
            pytest.param(lambda token: body_of(token)[:-1], id="JSON without its end"),
            pytest.param(lambda token: b"token=" + token.encode(), id="form"),
            pytest.param(lambda token: body_of(token)[:-1] + b', "x": "\xff"}', id="invalid UTF-8"),
            pytest.param(lambda token: b"[" * 4000, id="deep JSON without its end"),
            pytest.param(lambda token: b'{"token": ' + b"[" * 2000 + b"]" * 2000 + b"}", id="deep JSON"),
        ],
    )
    def test_body_without_a_text_token_gets_401(self, client, token, make_body):
        response = client.post("/api/login", content=make_body(token), headers={"content-type": "application/json"})

        assert_no_login(response)
        assert_no_login(client.get("/api/session"))

    def test_recursion_error_of_the_parser_gets_401(self, client, token, monkeypatch):
        def fail(*args, **options):
            raise RecursionError("maximum recursion depth exceeded")

        with monkeypatch.context() as patch:
            patch.setattr("json.loads", fail)
            response = client.post("/api/login", content=b"[" * 2000 + b"]" * 2000)

        assert_no_login(response)

    def test_object_with_more_keys_than_the_token_is_a_login(self, client, token):
        assert client.post("/api/login", json={"first": 1, "token": token, "last": [2]}).status_code == 204

    @pytest.mark.parametrize("sent", ["", "None", "null", None, FIRST])
    def test_no_token_file_means_no_login(self, state, sent):
        client = make_client(create_app(state))

        assert_no_login(client.post("/api/login", json={"token": sent}))
        for guess in ("None", FIRST):
            assert_no_login(session_with(client.app, f"waypoint_login={make_cookie(guess)}"))
        assert not state.token_file.path.exists()

    def test_removed_token_file_ends_the_login(self, logged_in, state, token):
        assert logged_in.get("/api/session").status_code == 200

        state.token_file.path.unlink()

        assert_no_login(logged_in.get("/api/session"))
        assert_no_login(logged_in.post("/api/login", json={"token": token}))

    def test_token_file_that_cannot_be_read_gives_no_login(self, state, tmp_path):
        (tmp_path / "file").write_text("no folder")
        broken = AppState(settings=state.settings, token_file=TokenFile(tmp_path / "file" / "serve-token"))
        client = make_client(create_app(broken), raise_server_exceptions=False)
        cookie = {"cookie": f"waypoint_login={make_cookie(FIRST)}"}

        for response in (
            client.post("/api/login", json={"token": FIRST}),
            client.get("/api/session", headers=cookie),
        ):
            assert response.status_code in (401, 500)
            assert list(response.json()) == ["error"]
            assert FIRST not in response.text
            assert "set-cookie" not in response.headers


class TestLoginBody:
    def test_limits_have_the_values_of_the_design(self):
        assert (_auth.LOGIN_BODY_LIMIT, _auth.LOGIN_BODY_SECONDS) == (4096, 10)

    def test_body_at_the_limit_is_read_and_one_byte_more_is_not(self, client, token):
        assert client.post("/api/login", content=body_of(token).ljust(4096)).status_code == 204
        client.cookies.clear()
        assert_no_login(client.post("/api/login", content=body_of(token).ljust(4097)))
        assert_no_login(client.get("/api/session"))

    def test_limit_counts_all_chunks_together(self, client, token):
        full = body_of(token).ljust(4096)
        chunks = [full[start : start + 512] for start in range(0, 4096, 512)]

        assert call(client.app, Body(chunks, ends=True)) == (204, None)
        assert call(client.app, Body([*chunks, b" "], ends=True)) == (401, LOGIN_ERROR)

    def test_endless_body_is_not_read_beyond_the_limit(self, client):
        body = Body(repeat(b" " * 1000))

        assert call(client.app, body) == (401, LOGIN_ERROR)
        assert body.taken <= 6

    @pytest.mark.parametrize("part", ["nothing", "half", "all"])
    def test_stalled_body_gets_401_at_the_deadline(self, client, token, monkeypatch, part):
        monkeypatch.setattr(_auth, "LOGIN_BODY_SECONDS", 0.1)
        full = body_of(token)
        chunks = {"nothing": [], "half": [full[:20]], "all": [full]}[part]

        assert call(client.app, Body(chunks)) == (401, LOGIN_ERROR)

    def test_deadline_is_for_the_whole_body(self, client, monkeypatch):
        monkeypatch.setattr(_auth, "LOGIN_BODY_SECONDS", 0.2)

        assert call(client.app, Body(repeat(b" "), pause=0.02)) == (401, LOGIN_ERROR)

    def test_slow_body_before_the_deadline_is_a_login(self, client, token, monkeypatch):
        monkeypatch.setattr(_auth, "LOGIN_BODY_SECONDS", 3)
        full = body_of(token)

        assert call(client.app, Body([full[:20], full[20:]], pause=0.05, ends=True)) == (204, None)

    @pytest.mark.parametrize("part", ["nothing", "half", "all"])
    def test_lost_client_ends_the_login(self, client, token, part):
        full = body_of(token)
        body = LostClient({"nothing": [], "half": [full[:20]], "all": [full]}[part])

        sent = exchange(client.app, body, "/api/login", type="http", method="POST", scheme="http")

        starts = [message for message in sent if message["type"] == "http.response.start"]
        assert [message["status"] for message in starts] in ([], [401])
        names = [name.lower() for message in starts for name, _ in message.get("headers", [])]
        assert b"set-cookie" not in names
        assert 1 <= body.disconnects <= 5


class TestSession:
    def test_session_route_needs_login(self, client, token):
        assert_no_login(client.get("/api/session"))

        log_in(client, token)

        response = client.get("/api/session")
        assert (response.status_code, response.json()) == (200, {"ok": True})

    def test_only_the_login_cookie_counts(self, client, token):
        value = make_cookie(token)
        app = client.app

        for cookie in (
            f"waypoint_login={token}",
            f"waypoint_login={make_cookie(SECOND)}",
            f"waypoint_login={value}0",
            f"waypoint_login2={value}",
            f"xwaypoint_login={value}",
            f"login={value}",
            f"waypoint_login={value[:-1]}".encode() + b"\xe9",
        ):
            assert_no_login(session_with(app, cookie))
        assert session_with(app, f"first=1; waypoint_login={value}; last=2").status_code == 200

    def test_login_survives_new_app_instance(self, state, token, tmp_path):
        _, value, _ = set_cookie_of(log_in(make_client(create_app(state)), token))
        other = make_state(tmp_path / "other")
        other.token_file.ensure()

        response = session_with(create_app(make_state(tmp_path / "waypoint")), f"waypoint_login={value}")

        assert (response.status_code, response.json()) == (200, {"ok": True})
        assert_no_login(session_with(create_app(other), f"waypoint_login={value}"))

    def test_rotation_ends_each_login(self, state, token):
        app = create_app(state)
        clients = [make_client(app), make_client(app), make_client(create_app(state))]
        for client in clients:
            log_in(client, token)
            assert client.get("/api/session").status_code == 200

        new_token = TokenFile(state.token_file.path).rotate()

        for client in clients:
            assert_no_login(client.get("/api/session"))
            assert_no_login(client.post("/api/login", json={"token": token}))
            log_in(client, new_token)
            assert client.get("/api/session").status_code == 200

    @pytest.mark.parametrize(
        ("base_url", "is_secure"), [("http://127.0.0.1", False), ("https://127.0.0.1", True)], ids=["http", "https"]
    )
    def test_logout_removes_the_cookie(self, state, token, base_url, is_secure):
        app = create_app(state)
        client, other = make_client(app, base_url=base_url), make_client(app, base_url=base_url)
        log_in(client, token)
        log_in(other, token)

        response = client.post("/api/logout")

        name, value, attributes = set_cookie_of(response)
        assert (response.status_code, response.content) == (204, b"")
        assert name == "waypoint_login"
        assert value.strip('"') == ""
        assert {"path=/", "httponly", "samesite=strict"} <= set(attributes)
        assert ("secure" in attributes) is is_secure
        assert [header for header in response.headers.multi_items() if token in "".join(header)] == []
        assert "waypoint_login" not in client.cookies
        assert_no_login(client.get("/api/session"))
        assert other.get("/api/session").status_code == 200
        assert state.token_file.read() == token

    def test_logout_needs_login(self, client):
        assert_no_login(client.post("/api/logout"))


class TestLoginGate:
    @pytest.mark.parametrize("method", [*KNOWN_METHODS, *UNKNOWN_METHODS])
    @pytest.mark.parametrize(
        "path",
        ["/api", "/api/", "/api?x=1", "/api/session", "/api/unknown", "/api/un/known", "/api/login/", "/api/loginx"],
    )
    def test_each_api_path_needs_login(self, client, method, path):
        assert_no_login(client.request(method, path))

    @pytest.mark.parametrize("method", [m for m in [*KNOWN_METHODS, *UNKNOWN_METHODS] if m != "POST"])
    def test_login_path_is_open_for_post_only(self, client, token, method):
        assert_no_login(client.request(method, "/api/login", content=body_of(token)))

    @pytest.mark.parametrize("path", ["/", "/ap", "/apix", "/apis/session", "/api.html", "/x/api/session"])
    def test_path_outside_the_api_needs_no_login(self, client, path):
        assert client.get(path).status_code != 401

    @pytest.mark.parametrize("path", ["/api/logout", "/api/session", "/api/unknown"])
    def test_body_is_not_read_without_a_login(self, client, token, path):
        body = Body([body_of(token)], ends=True)

        assert call(client.app, body, path=path) == (401, LOGIN_ERROR)
        assert body.taken == 0

    def test_raw_route_and_mounted_app_need_login(self, client, token):
        calls = []

        async def raw(request):
            calls.append("raw")
            return JSONResponse({"from": "raw"})

        async def mounted(scope, receive, send):
            calls.append("mounted")
            await JSONResponse({"from": "mounted"})(scope, receive, send)

        client.app.router.routes[:0] = [Route("/api/raw", raw), Mount("/api/mounted", app=mounted)]

        for path in ("/api/raw", "/api/mounted", "/api/mounted/below"):
            assert_no_login(client.get(path))
        assert calls == []

        log_in(client, token)
        assert client.get("/api/raw").json() == {"from": "raw"}
        assert client.get("/api/mounted/below").json() == {"from": "mounted"}
        assert calls == ["raw", "mounted"]

    def test_encoded_api_path_needs_login(self, client, token):
        calls = []

        async def raw(request):
            calls.append("raw")
            return JSONResponse({"from": "raw"})

        async def mounted(scope, receive, send):
            calls.append("mounted")
            await JSONResponse({"from": "mounted"})(scope, receive, send)

        client.app.router.routes[:0] = [Route("/api/raw", raw), Mount("/api/mounted", app=mounted)]
        paths = ["/%61pi/raw", "/ap%69/raw", "/%61%70%69/raw", "/api%2Fraw", "/%61pi/mounted/below"]

        for path in paths:
            response = client.get(path)
            assert response.request.url.raw_path == path.encode()
            assert_no_login(response)
        assert calls == []

        log_in(client, token)
        for path in paths:
            assert client.get(path).status_code == 200
        assert calls == ["raw", "raw", "raw", "raw", "mounted"]

    def test_websocket_below_the_api_needs_login(self, client, token):
        calls = []

        async def live(websocket):
            calls.append(websocket.url.path)
            await websocket.accept()
            await websocket.close()

        app = client.app
        app.router.routes[:0] = [WebSocketRoute(path, live) for path in ("/api/live", "/api/login", "/live", "/apix")]
        connected = ["websocket.accept", "websocket.close"]
        encoded = {"raw_path": b"/%61pi/live"}

        for path, options in [
            ("/api/live", {}),
            ("/api/live", encoded),
            ("/api/live", {"cookie": f"waypoint_login={make_cookie(SECOND)}"}),
            ("/api/login", {}),
        ]:
            sent = open_websocket(app, path, **options)
            assert sent[0] in ("websocket.close", "websocket.http.response.start")
            assert "websocket.accept" not in sent
        assert calls == []

        assert open_websocket(app, "/live") == connected
        assert open_websocket(app, "/apix") == connected
        assert open_websocket(app, "/api/live", cookie=f"waypoint_login={make_cookie(token)}") == connected
        assert calls == ["/live", "/apix", "/api/live"]

    def test_gate_alone_guards_an_app(self, state, token):
        async def raw(request):
            return JSONResponse({"from": "raw"})

        app = FastAPI(routes=[Route("/api/raw", raw), Route("/raw", raw)])
        app.state.waypoint = state
        app.add_middleware(LoginGate)

        assert_no_login(make_client(app).get("/api/raw"))
        assert make_client(app).get("/raw").json() == {"from": "raw"}
        cookie = {"cookie": f"waypoint_login={make_cookie(token)}"}
        assert make_client(app).get("/api/raw", headers=cookie).json() == {"from": "raw"}


class TestApiRouter:
    def test_route_added_to_api_router_needs_login(self, state, token, api_routes):
        calls = []

        @api_routes.get("/added/{name}")
        def added(name: str):
            calls.append(name)
            return {"name": name}

        client = make_client(create_app(state))

        assert_no_login(client.get("/api/added/one"))
        assert calls == []

        log_in(client, token)
        assert client.get("/api/added/one").json() == {"name": "one"}
        assert client.get("/api/added/two").json() == {"name": "two"}
        assert calls == ["one", "two"]

    def test_router_needs_login_also_without_the_gate(self, state, token, api_routes):
        calls = []

        @api_routes.get("/added")
        def added():
            calls.append("added")
            return {"added": True}

        app = FastAPI()
        app.state.waypoint = state
        app.include_router(api_router, prefix="/api")

        for path in ("/api/added", "/api/session"):
            response = make_client(app).get(path)
            assert (response.status_code, response.json()) == (401, {"detail": "login"})
        assert calls == []

        cookie = {"cookie": f"waypoint_login={make_cookie(token)}"}
        assert make_client(app).get("/api/added", headers=cookie).json() == {"added": True}

    def test_input_that_is_not_valid_is_not_repeated(self, state, token, api_routes):
        @api_routes.post("/typed/{number}")
        def typed(number: int, body: dict[str, int]):
            return {"sum": number + sum(body.values())}

        client = make_client(create_app(state))
        requests = [
            ("/api/typed/private-input", b'{"a": 1}'),
            ("/api/typed/1", b'{"a": "private-input"}'),
            ("/api/typed/1", b'{"private-input'),
        ]

        for path, content in requests:
            assert_no_login(client.post(path, content=content, headers={"content-type": "application/json"}))

        log_in(client, token)
        for path, content in requests:
            response = client.post(path, content=content, headers={"content-type": "application/json"})
            assert (response.status_code, response.json()) == (422, {"error": "The request is not valid."})
        assert client.post("/api/typed/1", json={"a": 2, "b": 3}).json() == {"sum": 6}


class TestErrorShape:
    @pytest.mark.parametrize("method", KNOWN_METHODS)
    @pytest.mark.parametrize("path", ["/api", "/api/", "/api/unknown", "/api/un/known", "/api/session/"])
    def test_unknown_api_path_gets_404(self, logged_in, method, path):
        response = logged_in.request(method, path)

        assert response.status_code == 404
        if method != "HEAD":
            assert response.json() == {"error": "Not found."}

    @pytest.mark.parametrize(
        ("method", "path"),
        [("POST", "/api/session"), ("GET", "/api/logout"), ("GET", "/api/login"), ("PUT", "/api/login")],
    )
    def test_other_method_of_a_known_path_gets_404(self, logged_in, method, path):
        response = logged_in.request(method, path)

        assert (response.status_code, response.json()) == (404, {"error": "Not found."})

    @pytest.mark.parametrize("method", UNKNOWN_METHODS)
    @pytest.mark.parametrize("path", ["/api", "/api/session", "/api/unknown"])
    def test_unknown_method_gets_405(self, logged_in, method, path):
        response = logged_in.request(method, path)

        assert response.status_code == 405
        ((key, message),) = response.json().items()
        assert key == "error"
        assert isinstance(message, str) and message

    @pytest.mark.parametrize(
        "error",
        [
            HTTPException(409, "taken", headers={"Retry-After": "7"}),
            StarletteHTTPException(503, "busy", headers={"Retry-After": "30"}),
            HTTPException(400, "bad words", headers={"Retry-After": "1"}),
            HTTPException(403, "not yours", headers={"Retry-After": "2"}),
            HTTPException(404, "no such item", headers={"Retry-After": "3"}),
            HTTPException(413, "too long", headers={"Retry-After": "4"}),
        ],
        ids=lambda error: f"{type(error).__module__.partition('.')[0]} {error.status_code}",
    )
    def test_http_exception_keeps_its_status_and_headers(self, state, token, api_routes, error):
        @api_routes.get("/fails")
        def fails():
            raise error

        client = make_client(create_app(state))
        log_in(client, token)
        response = client.get("/api/fails")

        assert (response.status_code, response.json()) == (error.status_code, {"error": error.detail})
        assert response.headers["retry-after"] == error.headers["Retry-After"]

    @pytest.mark.parametrize("error", [RuntimeError("private-input"), KeyError("private-input")], ids=repr)
    def test_other_exception_gets_500_without_its_text(self, state, token, api_routes, error):
        @api_routes.get("/fails")
        def fails():
            raise error

        client = make_client(create_app(state), raise_server_exceptions=False)
        log_in(client, token)
        response = client.get("/api/fails")

        assert (response.status_code, response.json()) == (500, {"error": "Internal error."})


class TestApp:
    def test_app_holds_its_state_and_has_no_docs(self, state):
        app = create_app(state)

        assert app.state.waypoint is state
        assert (app.docs_url, app.redoc_url, app.openapi_url) == (None, None, None)

    def test_build_dir_is_in_the_package_by_default(self, state):
        default = AppState(settings=state.settings, token_file=state.token_file).build_dir

        assert default == Path(_auth.__file__).parent / "frontend" / "build"

    def test_token_is_in_no_log_record(self, state, token, api_routes, caplog):
        caplog.set_level(logging.DEBUG)

        @api_routes.get("/fails")
        def fails():
            raise RuntimeError("the route is broken")

        client = make_client(create_app(state))
        _, cookie, _ = set_cookie_of(log_in(client, token))
        for content in (body_of(token + "x"), body_of([token]), body_of(token)[:-1]):
            client.post("/api/login", content=content, headers={"content-type": "application/json"})
        assert client.get("/api/session").status_code == 200
        try:
            client.get("/api/fails")
        except RuntimeError:
            # The server program logs what the app raises.
            logging.getLogger("server").exception("Exception in the app")
        client.post("/api/logout")

        records = [f"{caplog.handler.format(record)} {record.__dict__}" for record in caplog.records]
        assert any("the route is broken" in record for record in records)
        for secret in (token, cookie, cookie.partition(".")[2]):
            assert [record for record in records if secret in record] == []


def test_web_package_exports_the_app_its_state_and_the_token_file():
    expected = {"AppState": AppState, "TokenFile": TokenFile, "api_router": api_router, "create_app": create_app}

    assert sorted(web_package.__all__) == sorted(expected)
    assert {name: getattr(web_package, name) for name in web_package.__all__} == expected
    assert _auth.TokenFile is TokenFile
