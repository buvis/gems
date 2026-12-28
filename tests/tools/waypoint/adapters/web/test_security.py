"""Host rule, origin rule, response headers and their order in the waypoint web app."""

from __future__ import annotations

from dataclasses import replace

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")
pytest.importorskip("uvicorn")

import anyio
from fastapi import FastAPI
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route, WebSocketRoute
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
from waypoint.adapters.web import _security
from waypoint.adapters.web._auth import make_cookie
from waypoint.adapters.web._security import install_security, security_headers
from waypoint.adapters.web.app import create_app
from waypoint.settings import WaypointSettings

from tests.tools.waypoint.adapters.web.conftest import log_in, make_client
from tests.tools.waypoint.adapters.web.test_auth import Body, body_of, exchange, set_cookie_of

BOX = "box.example"
SECOND_BOX = "Second-Box.example"
EVIL = "http://evil.example"
OWN_HOST = "127.0.0.1:8642"
OWN = f"http://{OWN_HOST}"
CHANGES = ["POST", "PUT", "PATCH", "DELETE"]
READS = ["GET", "HEAD", "OPTIONS"]
# A page of another site in the browser of the person reaches the server from one of the first two.
PEERS = ["127.0.0.1", "::1", "192.0.2.7"]
LOGIN_ERROR = {"error": "login"}
ORIGIN_ERROR = {"error": "origin"}
FIXED_HEADERS = {
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "content-security-policy": "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
}
API_HEADERS = {**FIXED_HEADERS, "cache-control": "no-store"}


def with_hosts(state, *hosts):
    settings = WaypointSettings(state_dir=state.settings.state_dir, allowed_hosts=list(hosts))
    return replace(state, settings=settings)


def assert_headers(response, expected):
    """Each expected header is in the answer exactly once."""
    assert {name: response.headers.get_list(name) for name in expected} == {
        name: [value] for name, value in expected.items()
    }


@pytest.fixture
def calls():
    """The method and path of each request that reached a route."""
    return []


@pytest.fixture
def app(state, token, api_routes, calls):
    """An app with two listed hosts, and with routes below and outside ``/api`` that record their calls."""

    async def change(request: Request):
        calls.append((request.method, request.url.path))
        return JSONResponse({"changed": True})

    async def fails(request: Request):
        raise RuntimeError("the route is broken")

    async def live(websocket):
        calls.append(("WEBSOCKET", websocket.url.path))
        await websocket.accept()
        await websocket.close()

    @api_routes.get("/typed/{number}")
    def typed(number: int):
        return {"number": number}

    api_routes.add_api_route("/change", change, methods=[*CHANGES, *READS])
    api_routes.add_api_route("/fails", fails)
    app = create_app(with_hosts(state, BOX, SECOND_BOX))
    app.router.routes[:0] = [
        Route("/change", change, methods=[*CHANGES, *READS]),
        Route("/fails", fails),
        WebSocketRoute("/live", live),
    ]
    return app


@pytest.fixture
def cookie(token):
    return {"cookie": f"waypoint_login={make_cookie(token)}"}


class TestResponseHeaders:
    @pytest.mark.parametrize("path", ["/api", "/api/", "/api/session", "/api/un/known"])
    def test_api_path_is_not_stored(self, path):
        assert {name.lower(): value for name, value in security_headers(path).items()} == API_HEADERS

    @pytest.mark.parametrize("path", ["", "/", "/ap", "/apix", "/api.html", "/apis/session", "/x/api/session"])
    def test_path_outside_the_api_has_no_cache_rule(self, path):
        assert {name.lower(): value for name, value in security_headers(path).items()} == FIXED_HEADERS

    @pytest.mark.parametrize(
        ("status", "method", "path", "headers"),
        [
            (200, "GET", "/api/session", {}),
            (200, "HEAD", "/api/change", {}),
            (200, "GET", "/%61pi/session", {}),
            (204, "POST", "/api/logout", {}),
            (400, "GET", "/api/session", {"host": "evil.example"}),
            (401, "GET", "/api/session", {"cookie": ""}),
            (401, "POST", "/api/login", {}),
            (403, "POST", "/api/change", {"origin": EVIL}),
            (404, "GET", "/api/unknown", {}),
            (404, "GET", "/api", {}),
            (405, "BREW", "/api/session", {}),
            (422, "GET", "/api/typed/x", {}),
            (500, "GET", "/api/fails", {}),
            (200, "GET", "/change", {}),
            (400, "GET", "/change", {"host": "evil.example"}),
            (403, "POST", "/change", {"origin": EVIL}),
            (500, "GET", "/fails", {}),
        ],
    )
    def test_each_response_has_the_headers(self, app, cookie, status, method, path, headers):
        client = make_client(app, raise_server_exceptions=False)

        response = client.request(method, path, headers={**cookie, **headers})

        assert response.status_code == status
        if path.startswith(("/api", "/%61pi")):
            assert_headers(response, API_HEADERS)
        else:
            assert_headers(response, FIXED_HEADERS)
            assert "cache-control" not in response.headers

    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    @pytest.mark.parametrize("path", ["/", "/settings", "/assets/app.js", "/apix"])
    def test_page_has_the_headers(self, app, method, path):
        response = make_client(app).request(method, path)

        assert response.status_code != 401
        assert_headers(response, FIXED_HEADERS)

    def test_header_of_a_route_does_not_replace_a_fixed_one(self, app, cookie):
        async def own(request):
            headers = {"cache-control": "public, max-age=3600", "content-security-policy": "default-src *"}
            return JSONResponse({"from": "own"}, headers=headers)

        app.router.routes[:0] = [Route("/api/own", own), Route("/own", own)]
        client = make_client(app)

        below, outside = client.get("/api/own", headers=cookie), client.get("/own")

        assert below.json() == outside.json() == {"from": "own"}
        assert_headers(below, API_HEADERS)
        assert_headers(outside, {**FIXED_HEADERS, "cache-control": "public, max-age=3600"})


class TestHostRule:
    @pytest.mark.parametrize(
        "host",
        [
            "evil.example",
            "",
            "0.0.0.0",
            "127.0.0.2",
            "[::2]:8642",
            "[::1].evil.example",
            "127.0.0.1.evil.example",
            "localhost.evil.example:8642",
            "notlocalhost",
            "box.example.evil.example",
            "evil-box.example",
            "sub.box.example",
            "box.exampl",
            "ox.example",
            "boxxexample",
            "box-example",
        ],
    )
    def test_unknown_host_gets_400(self, app, token, cookie, calls, host):
        client = make_client(app)
        headers = {"host": host, "x-forwarded-host": BOX}

        for path in ("/", "/change", "/api/change", "/api/session"):
            for login in ({}, cookie):
                response = client.get(path, headers={**headers, **login})
                assert response.status_code == 400
                assert "location" not in response.headers
        login = client.post("/api/login", json={"token": token}, headers=headers)
        assert login.status_code == 400
        assert "set-cookie" not in login.headers
        assert calls == []

    @pytest.mark.parametrize("peer", PEERS)
    @pytest.mark.parametrize("method", [*CHANGES, *READS, "BREW"])
    def test_unknown_host_gets_400_for_each_method_and_peer(self, app, cookie, calls, method, peer):
        client = make_client(app, client=(peer, 50000))

        for path in ("/", "/change", "/api/change", "/api/logout"):
            for host in ("evil.example", "evil.example:8642"):
                assert client.request(method, path, headers={"host": host, **cookie}).status_code == 400
        assert calls == []
        assert client.get("/api/session", headers=cookie).status_code == 200

    @pytest.mark.parametrize("method", ["GET", "POST"])
    @pytest.mark.parametrize("path", ["/change", "/api/change"])
    def test_request_without_a_host_gets_400(self, app, cookie, calls, method, path):
        def status_with(*host):
            headers = [*host, (b"cookie", cookie["cookie"].encode())]
            body = Body([], ends=True)
            return exchange(app, body, path, type="http", method=method, scheme="http", headers=headers)[0]["status"]

        assert status_with() == 400
        assert calls == []
        assert status_with((b"host", b"127.0.0.1")) == 200
        assert calls == [(method, path)]

    @pytest.mark.parametrize("path", ["/", "/change", "/api/session"])
    def test_refusal_names_no_host(self, app, cookie, path):
        response = make_client(app).get(path, headers={"host": "evil.example:8642", **cookie})

        assert response.status_code == 400
        answer = f"{response.text} {response.headers.multi_items()}".lower()
        for name in ("127.0.0.1", "localhost", "::1", BOX, SECOND_BOX.lower(), "evil.example"):
            assert name not in answer

    @pytest.mark.parametrize(
        "host",
        [
            "127.0.0.1",
            "127.0.0.1:8642",
            "localhost",
            "LocalHost:8642",
            "[::1]",
            "[::1]:8642",
            "box.example",
            "box.example:8642",
            "BOX.Example",
            "Second-Box.example",
            "second-box.example:443",
        ],
    )
    def test_listed_host_passes(self, app, cookie, calls, host):
        client = make_client(app)

        for path in ("/change", "/api/change"):
            response = client.get(path, headers={"host": host, **cookie})
            assert (response.status_code, response.json()) == (200, {"changed": True})
        assert calls == [("GET", "/change"), ("GET", "/api/change")]

    def test_only_loopback_passes_without_listed_hosts(self, client, cookie):
        for host, status in [("127.0.0.1", 200), ("localhost", 200), ("[::1]", 200), (BOX, 400), (SECOND_BOX, 400)]:
            assert client.get("/api/session", headers={"host": host, **cookie}).status_code == status

    def test_name_is_not_redirected_to_its_www_form(self, state, cookie):
        client = make_client(create_app(with_hosts(state, "www.plain.example")))

        response = client.get("/api/session", headers={"host": "plain.example", **cookie})

        assert response.status_code == 400
        assert "location" not in response.headers
        assert client.get("/api/session", headers={"host": "www.plain.example", **cookie}).status_code == 200

    def test_websocket_with_an_unknown_host_is_refused(self, app, calls):
        def open_with(host):
            messages = iter([{"type": "websocket.connect"}])

            async def receive():
                return next(messages, {"type": "websocket.disconnect", "code": 1000})

            headers = [(b"host", host)]
            sent = exchange(app, receive, "/live", type="websocket", scheme="ws", headers=headers, subprotocols=[])
            return [message["type"] for message in sent]

        for host in (b"evil.example", b"box.example.evil.example"):
            sent = open_with(host)
            assert sent[0] in ("websocket.close", "websocket.http.response.start")
            assert "websocket.accept" not in sent
        assert calls == []

        assert open_with(b"box.example") == ["websocket.accept", "websocket.close"]
        assert calls == [("WEBSOCKET", "/live")]

    def test_rules_guard_any_app_with_hosts_from_any_iterable(self):
        async def change(request):
            return JSONResponse({"changed": True})

        app = FastAPI(routes=[Route("/change", change, methods=["POST"])])
        install_security(app, (name for name in (BOX, "last.example")))
        client = make_client(app)

        for host, origin, status in [
            ("localhost", None, 200),
            (BOX, f"http://{BOX}", 200),
            ("last.example", None, 200),
            ("last.example", EVIL, 403),
            ("evil.example", None, 400),
        ]:
            response = client.post("/change", headers={"host": host, **({"origin": origin} if origin else {})})
            assert response.status_code == status, (host, origin)
            assert_headers(response, FIXED_HEADERS)


class TestOriginRule:
    @pytest.mark.parametrize(
        "origin",
        [
            EVIL,
            "null",
            "",
            "http://127.0.0.1",
            "http://127.0.0.1:8643",
            "http://127.0.0.1:86420",
            "http://127.0.0.1:864",
            "https://127.0.0.1:8642",
            "http://localhost:8642",
            "http://box.example:8642",
            "http://127.0.0.1:8642.evil.example",
            "http://evil.example/http://127.0.0.1:8642",
            "127.0.0.1:8642",
        ],
    )
    def test_change_from_other_origin_gets_403(self, app, cookie, calls, origin):
        client = make_client(app)

        for method in CHANGES:
            for path in ("/change", "/api/change", "/%61pi/change", "/api/unknown"):
                response = client.request(method, path, headers={"host": OWN_HOST, "origin": origin, **cookie})
                assert (response.status_code, response.json()) == (403, ORIGIN_ERROR)
        assert calls == []

    @pytest.mark.parametrize("peer", PEERS)
    @pytest.mark.parametrize("sign", [{"origin": EVIL}, {"origin": "null"}, {"sec-fetch-site": "cross-site"}], ids=str)
    def test_change_from_other_origin_gets_403_for_each_peer(self, app, cookie, calls, sign, peer):
        client = make_client(app, client=(peer, 50000))

        for method in CHANGES:
            for path in ("/change", "/api/change", "/api/logout"):
                response = client.request(method, path, headers={"host": OWN_HOST, **sign, **cookie})
                assert (response.status_code, response.json()) == (403, ORIGIN_ERROR)
        assert calls == []

    @pytest.mark.parametrize(
        ("host", "origin"),
        [
            (BOX, "http://second-box.example"),
            (BOX, "http://localhost:3000"),
            (BOX, "http://127.0.0.1"),
            ("box.example:8642", "http://box.example:9999"),
        ],
    )
    def test_other_allowed_name_or_port_is_not_the_own_origin(self, app, cookie, calls, host, origin):
        client = make_client(app)

        for method in CHANGES:
            for path in ("/change", "/api/change"):
                response = client.request(method, path, headers={"host": host, "origin": origin, **cookie})
                assert (response.status_code, response.json()) == (403, ORIGIN_ERROR)
        assert calls == []

    @pytest.mark.parametrize("sign", [{"origin": EVIL}, {"sec-fetch-site": "cross-site"}], ids=str)
    def test_other_site_cannot_end_the_login(self, app, token, sign):
        client = make_client(app)
        log_in(client, token)

        response = client.post("/api/logout", headers=sign)

        assert (response.status_code, response.json()) == (403, ORIGIN_ERROR)
        assert "set-cookie" not in response.headers
        assert client.get("/api/session").status_code == 200
        assert client.post("/api/logout", headers={"origin": "http://127.0.0.1"}).status_code == 204
        assert client.get("/api/session").status_code == 401

    @pytest.mark.parametrize(
        ("scheme", "host", "origin"),
        [
            ("http", "127.0.0.1:8642", "http://127.0.0.1:8642"),
            ("http", "[::1]:8642", "http://[::1]:8642"),
            ("http", "box.example", "http://box.example"),
            ("http", "Box.Example:8642", "http://box.example:8642"),
            ("http", "box.example:8642", "HTTP://BOX.example:8642"),
            ("https", "box.example", "https://box.example"),
        ],
    )
    def test_change_from_own_origin_passes(self, app, cookie, calls, scheme, host, origin):
        client = make_client(app, base_url=f"{scheme}://127.0.0.1")
        headers = {"host": host, **cookie}

        for method in CHANGES:
            assert client.request(method, "/api/change", headers={**headers, "origin": origin}).status_code == 200
        assert calls == [(method, "/api/change") for method in CHANGES]

        other = origin.lower().replace("http", "https", 1) if scheme == "http" else origin.replace("https", "http", 1)
        assert client.post("/api/change", headers={**headers, "origin": other}).status_code == 403

    @pytest.mark.parametrize(
        ("site", "status"),
        [
            ("same-origin", 200),
            ("none", 200),
            ("cross-site", 403),
            ("same-site", 403),
            ("same-origin-x", 403),
            ("same", 403),
            ("", 403),
        ],
    )
    def test_fetch_site_header_decides_with_and_without_an_origin(self, app, cookie, calls, site, status):
        client = make_client(app)
        headers = {"host": OWN_HOST, "sec-fetch-site": site, **cookie}

        for method in CHANGES:
            for origin in ({}, {"origin": OWN}):
                assert client.request(method, "/api/change", headers={**headers, **origin}).status_code == status
        assert len(calls) == (8 if status == 200 else 0)

    @pytest.mark.parametrize("site", ["same-origin", "none"])
    def test_good_fetch_site_does_not_excuse_another_origin(self, app, cookie, calls, site):
        response = make_client(app).post("/api/change", headers={"origin": EVIL, "sec-fetch-site": site, **cookie})

        assert (response.status_code, response.json()) == (403, ORIGIN_ERROR)
        assert calls == []

    @pytest.mark.parametrize("origins", [[EVIL, OWN], [OWN, EVIL]], ids=["other first", "other last"])
    def test_other_origin_beside_the_own_one_gets_403(self, app, cookie, calls, origins):
        headers = [("host", OWN_HOST), *cookie.items(), *(("origin", origin) for origin in origins)]

        assert make_client(app).post("/api/change", headers=headers).status_code == 403
        assert calls == []

    def test_forwarded_host_is_not_the_own_origin(self, app, cookie, calls):
        headers = {"host": OWN_HOST, "x-forwarded-host": BOX, "origin": f"http://{BOX}", **cookie}

        assert make_client(app).post("/api/change", headers=headers).status_code == 403
        assert calls == []

    def test_read_from_other_origin_is_no_change(self, app, cookie, calls):
        client = make_client(app)
        headers = {"origin": EVIL, "sec-fetch-site": "cross-site"}

        for method in READS:
            assert client.request(method, "/api/change", headers={**headers, **cookie}).status_code == 200
            assert client.request(method, "/api/change", headers=headers).status_code == 401
        assert calls == [(method, "/api/change") for method in READS]
        assert client.request("BREW", "/api/change", headers={**headers, **cookie}).status_code == 405

    @pytest.mark.parametrize("method", ["post", "Delete"])
    def test_method_in_another_case_changes_nothing(self, app, cookie, calls, method):
        headers = [(b"host", b"127.0.0.1"), (b"origin", EVIL.encode()), (b"cookie", cookie["cookie"].encode())]

        sent = exchange(
            app, Body([], ends=True), "/api/change", type="http", method=method, scheme="http", headers=headers
        )

        assert sent[0]["status"] in (403, 405)
        assert calls == []


class TestLoginRule:
    def test_change_without_origin_headers_needs_cookie(self, app, token, cookie, calls):
        client = make_client(app)

        for method in CHANGES:
            for wrong in ({}, {"cookie": f"waypoint_login={make_cookie(token + 'x')}"}):
                response = client.request(method, "/api/change", headers=wrong)
                assert (response.status_code, response.json()) == (401, LOGIN_ERROR)
        assert calls == []

        for method in CHANGES:
            assert client.request(method, "/api/change", headers=cookie).status_code == 200
        assert calls == [(method, "/api/change") for method in CHANGES]
        log_in(client, token)

    @pytest.mark.parametrize("peer", ["127.0.0.1", "::1"])
    @pytest.mark.parametrize("host", ["127.0.0.1:8642", "localhost:8642", "[::1]:8642"])
    def test_api_needs_login_on_loopback(self, app, cookie, calls, host, peer):
        client = make_client(app, client=(peer, 50000))
        own = {"host": host, "origin": f"http://{host}", "sec-fetch-site": "same-origin"}

        for method in ("GET", "POST"):
            response = client.request(method, "/api/change", headers=own)
            assert (response.status_code, response.json()) == (401, LOGIN_ERROR)
        assert calls == []

        for method in ("GET", "POST"):
            assert client.request(method, "/api/change", headers={**own, **cookie}).status_code == 200
        assert calls == [("GET", "/api/change"), ("POST", "/api/change")]


class TestOrder:
    @pytest.mark.parametrize("path", ["/change", "/api/change", "/api/login", "/api/unknown"])
    def test_unknown_host_wins_over_the_other_rules(self, app, token, path):
        client = make_client(app)
        headers = {"host": "evil.example", "origin": "http://other.example", "sec-fetch-site": "cross-site"}

        response = client.post(path, json={"token": token}, headers=headers)

        assert response.status_code == 400
        assert "set-cookie" not in response.headers
        assert client.post(path, json={"token": token}, headers={**headers, "host": BOX}).status_code == 403

    @pytest.mark.parametrize("path", ["/api/change", "/api/login", "/api/unknown"])
    def test_other_origin_wins_over_the_missing_login(self, app, token, path):
        client = make_client(app)

        response = client.post(path, json={"token": token}, headers={"origin": EVIL})

        assert (response.status_code, response.json()) == (403, ORIGIN_ERROR)
        assert "set-cookie" not in response.headers
        own = client.post(path, json={"token": token}, headers={"origin": "http://127.0.0.1"})
        assert own.status_code == (204 if path == "/api/login" else 401)

    @pytest.mark.parametrize(
        ("host", "origin", "status", "taken"),
        [("evil.example", OWN, 400, 0), (OWN_HOST, EVIL, 403, 0), (OWN_HOST, OWN, 204, 1)],
        ids=["unknown host", "other origin", "accepted"],
    )
    def test_body_of_a_refused_request_is_not_read(self, app, token, host, origin, status, taken):
        body = Body([body_of(token)], ends=True)
        headers = [(b"host", host.encode()), (b"origin", origin.encode())]

        sent = exchange(app, body, "/api/login", type="http", method="POST", scheme="http", headers=headers)

        assert sent[0]["status"] == status
        assert body.taken == taken


class TestBehindProxy:
    @pytest.mark.parametrize(
        ("peer", "scheme", "other", "is_secure"),
        [("10.0.0.2", "https", "http", True), ("10.0.0.3", "http", "https", False)],
        ids=["trusted", "untrusted"],
    )
    def test_forwarded_scheme_counts_from_a_trusted_peer_only(self, app, token, peer, scheme, other, is_secure):
        client = make_client(ProxyHeadersMiddleware(app, trusted_hosts="10.0.0.2"), client=(peer, 50000))
        headers = {"host": BOX, "x-forwarded-proto": "https", "x-forwarded-for": "192.0.2.7"}

        refused = client.post("/api/login", json={"token": token}, headers={**headers, "origin": f"{other}://{BOX}"})
        accepted = client.post("/api/login", json={"token": token}, headers={**headers, "origin": f"{scheme}://{BOX}"})

        assert (refused.status_code, refused.json()) == (403, ORIGIN_ERROR)
        assert accepted.status_code == 204
        _, _, attributes = set_cookie_of(accepted)
        assert ("secure" in attributes) is is_secure


class TestStream:
    def test_answer_reaches_the_client_part_by_part(self, app, cookie):
        parts = [b"data: one\n\n", b"data: two\n\n", b"data: three\n\n"]
        arrived = []

        async def events(scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/plain")]})
            for part in parts:
                await send({"type": "http.response.body", "body": part, "more_body": True})
                # A middleware that collects the answer never lets the part arrive, and the exchange times out.
                while part not in arrived:
                    await anyio.sleep(0.001)
            await send({"type": "http.response.body", "body": b"", "more_body": False})

        async def outside(scope, receive, send):
            async def note(message):
                arrived.append(message.get("body"))
                await send(message)

            await app(scope, receive, note)

        app.router.routes[:0] = [Mount("/api/events", app=events)]
        headers = [(b"host", b"127.0.0.1"), (b"cookie", cookie["cookie"].encode())]

        sent = exchange(
            outside, Body([], ends=True), "/api/events/all", type="http", method="GET", scheme="http", headers=headers
        )

        assert sent[0]["status"] == 200
        assert [message["body"] for message in sent[1:] if message["body"]] == parts
        assert (b"cache-control", b"no-store") in [(name.lower(), value) for name, value in sent[0]["headers"]]


class TestDocumentation:
    def test_documentation_routes_are_off(self, app, cookie):
        client = make_client(app)
        unknown = client.get("/no-such-page")

        for path in ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"):
            page = client.get(path)
            assert (page.status_code, page.content) == (unknown.status_code, unknown.content)
            below = client.get(f"/api{path}", headers=cookie)
            assert (below.status_code, below.json()) == (404, {"error": "Not found."})


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/api", True),
        ("/api/session", True),
        ("/api/events/all", True),
        ("/", False),
        ("", False),
        ("/apix", False),
        ("/api-docs", False),
        ("/x/api", False),
        ("/x/api/session", False),
        ("/API", False),
    ],
)
def test_api_path_is_api_and_each_path_below_it(path, expected):
    assert _security.is_api_path(path) is expected
