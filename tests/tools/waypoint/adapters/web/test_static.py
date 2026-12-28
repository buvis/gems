"""Files of the build, the fallback to the index and the placeholder page of the waypoint web app."""

from __future__ import annotations

import json
import re
import shutil
from typing import NamedTuple

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

from waypoint.adapters.web.app import create_app

from tests.tools.waypoint.adapters.web.conftest import log_in, make_client, make_state
from tests.tools.waypoint.adapters.web.test_auth import Body, exchange
from tests.tools.waypoint.adapters.web.test_security import FIXED_HEADERS

INDEX = b"<!doctype html><title>first build</title>\r\n<p>caf\xc3\xa9</p>\n"
SECOND_INDEX = b"<!doctype html><title>second build</title>"
SECRET = b"private-content"
SCRIPT = b"console.log('caf\xc3\xa9');\r\n" * 8000
JAVASCRIPT = ("text/javascript", "application/javascript")  # Python 3.11 gives the second one.
FILES = {
    "index.html": INDEX,
    "about.html": b"<p>about</p>",
    "logo.svg": b"<svg xmlns='http://www.w3.org/2000/svg'/>",
    "assets/app.js": SCRIPT,
    "assets/app.css": b"body { color: red }",
    "assets/empty.css": b"",
    "assets/a b.js": b"let spaced;",
    "assets/logo.png": b"\x89PNG\r\n\x1a\n\x00\xff\xfe\x00\r\n",
    "_app/immutable/chunks/x.js": b"let deep;",
    "data.json": b'{"name": "caf\xc3\xa9"}',
    "robots.txt": b"caf\xc3\xa9\n",
    "help/index.html": b"<p>help</p>",
    "api/app.js": b"let below;",
    "api.js": b"let beside;",
    "apix/app.js": b"let longer;",
}


class Answer(NamedTuple):
    status: int
    headers: dict[str, str]
    body: bytes

    @property
    def media_type(self):
        return self.headers["content-type"].partition(";")[0]

    @property
    def is_utf8(self):
        """The browser reads the text as UTF-8 only when the content type says so."""
        _, *parameters = self.headers["content-type"].lower().split(";")
        return "charset=utf-8" in [parameter.strip() for parameter in parameters]

    @property
    def is_checked_again(self):
        """The browser may not go on using a stored copy without a new request."""
        value = self.headers.get("cache-control")
        return value is None or bool({"no-cache", "no-store"} & {part.strip() for part in value.lower().split(",")})


def ask(client, path, method="GET"):
    """Send the decoded path as it is. The test client cleans a path and hides the body of a HEAD answer."""
    sent = exchange(client.app, Body([], ends=True), path, type="http", method=method, scheme="http")
    headers = {name.decode().lower(): value.decode() for name, value in sent[0]["headers"]}
    return Answer(sent[0]["status"], headers, b"".join(message.get("body", b"") for message in sent[1:]))


def write_files(folder, files):
    for name, content in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(content)


def content_of(folder):
    return {str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def assert_index(answer, content=INDEX):
    assert (answer.status, answer.media_type, answer.body) == (200, "text/html", content)
    assert answer.is_utf8, answer.headers["content-type"]


def assert_placeholder(answer):
    assert (answer.status, answer.media_type) == (200, "text/html")
    assert answer.is_utf8, answer.headers["content-type"]
    text = " ".join(answer.body.decode().lower().split())
    assert "not built" in text
    assert SECRET.decode() not in text


@pytest.fixture
def build(state, token):
    """A build with files. Beside it are the token file, a private file and a folder with a similar name."""
    write_files(state.build_dir, FILES)
    secrets = {"secret.txt": SECRET, "build-secret/secret.txt": SECRET, "build-secret/index.html": SECRET}
    write_files(state.build_dir.parent, secrets)
    return state.build_dir


@pytest.fixture
def links(build):
    """Links in the build that lead out of it, or nowhere."""
    for name, target in {
        "out.txt": build.parent / "secret.txt",
        "relative.txt": "../secret.txt",
        "token.txt": build.parent / "serve-token",
        "out-folder": build.parent / "build-secret",
        "up": "..",
        "chain.txt": "out.txt",
        "loop": "loop",
        "one": "two",
        "two": "one",
        "broken": "no-such-file",
        "assets/token.txt": build.parent / "serve-token",
        "assets/out-folder": build.parent / "build-secret",
        "_app/immutable/up": "../../..",
    }.items():
        (build / name).symlink_to(target)


class TestFiles:
    @pytest.mark.parametrize(
        ("path", "media_types"),
        [
            ("/assets/app.js", JAVASCRIPT),
            ("/assets/a b.js", JAVASCRIPT),
            ("/assets/app.css", ("text/css",)),
            ("/assets/empty.css", ("text/css",)),
            ("/logo.svg", ("image/svg+xml",)),
            ("/about.html", ("text/html",)),
            ("/help/index.html", ("text/html",)),
            ("/index.html", ("text/html",)),
            ("/assets/logo.png", ("image/png",)),
            ("/_app/immutable/chunks/x.js", JAVASCRIPT),
            ("/data.json", ("application/json",)),
            ("/robots.txt", ("text/plain",)),
        ],
    )
    def test_file_of_the_build_gets_its_content_and_type(self, client, build, path, media_types):
        answer = ask(client, path)

        assert (answer.status, answer.body) == (200, FILES[path[1:]])
        assert answer.media_type in media_types
        if answer.media_type.startswith("text/"):
            assert answer.is_utf8, answer.headers["content-type"]

    def test_encoded_path_and_query_name_the_same_file(self, client, build):
        for path in ("/assets/a%20b.js", "/assets/%61%20b.js", "/assets/a%20b.js?v=../../secret.txt"):
            response = client.get(path)
            assert (response.status_code, response.content) == (200, FILES["assets/a b.js"])

    def test_link_inside_the_build_is_a_file(self, client, build):
        (build / "latest.js").symlink_to(build / "assets" / "app.js")
        (build / "styles").symlink_to("assets")

        assert ask(client, "/latest.js").body == SCRIPT
        assert ask(client, "/styles/app.css").body == FILES["assets/app.css"]
        assert_index(ask(client, "/styles/missing.css"))
        assert_index(ask(client, "/styles"))


class TestFallback:
    @pytest.mark.parametrize(
        "path",
        [
            "/",
            "/settings",
            "/plans/some plan/3",
            "/assets",
            "/assets/",
            "/help",
            "/help/",
            "/assets/missing.js",
            "/assets/app.j",
            "/assets/app.jsx",
            "/app.js",
            "/assets/app.js/more",
            "/placeholder.html",
            "/" + "x" * 5000,
            "/" + "x/" * 5000,
        ],
        ids=lambda path: path[:30],
    )
    def test_page_path_gets_index(self, client, build, tmp_path, path):
        other = make_state(tmp_path / "other")
        write_files(other.build_dir, {"index.html": SECOND_INDEX})

        assert_index(ask(client, path))
        assert_index(ask(make_client(create_app(other)), path), SECOND_INDEX)

    @pytest.mark.parametrize(
        "path",
        [
            "/..",
            "/../..",
            "/../secret.txt",
            "/assets/../../secret.txt",
            "/missing/../../secret.txt",
            "/./.././secret.txt",
            "/../serve-token",
            "/../build-secret",
            "/../build-secret/secret.txt",
            "/{folder}/secret.txt",
            "/{folder}/serve-token",
            "/{folder}/build-secret/secret.txt",
            "//etc/passwd",
            "/../../../../../../../../../../../../../../../../etc/passwd",
            "/%2e%2e/secret.txt",
            "/..%2fsecret.txt",
            "/..\\secret.txt",
            "/assets/..\\..\\secret.txt",
            "/\0",
            "/assets/app.js\0",
            "/../secret.txt\0",
            "/../secret.txt\0.js",
            "/out.txt",
            "/relative.txt",
            "/token.txt",
            "/chain.txt",
            "/out-folder",
            "/out-folder/secret.txt",
            "/out-folder/index.html",
            "/up/secret.txt",
            "/up/serve-token",
            "/loop",
            "/loop/more",
            "/one",
            "/broken",
            "/assets/token.txt",
            "/assets/out-folder",
            "/assets/out-folder/secret.txt",
            "/assets/out-folder/index.html",
            "/_app/immutable/up/secret.txt",
            "/_app/immutable/up/serve-token",
        ],
        ids=ascii,
    )
    def test_path_outside_build_gets_fallback(self, client, build, links, token, path):
        path = path.format(folder=build.parent)

        assert_index(ask(client, path))
        head = ask(client, path, "HEAD")
        assert (head.status, head.body, head.headers["content-length"]) == (200, b"", str(len(INDEX)))

        (build / "index.html").unlink()
        answer = ask(client, path)
        assert_placeholder(answer)
        assert token.encode() not in answer.body

    @pytest.mark.parametrize("path", ["/%2e%2e/secret.txt", "/..%2fsecret.txt", "/assets/%2e%2e%2f%2e%2e%2fsecret.txt"])
    def test_encoded_way_out_of_the_build_gets_index(self, client, build, path):
        response = client.get(path)

        assert response.request.url.raw_path == path.encode()
        assert (response.status_code, response.content) == (200, INDEX)

    def test_build_folder_can_be_a_link(self, client, state, build):
        releases = build.parent / "releases"
        build.rename(releases)
        write_files(build.parent / "newer" / "build", {"index.html": SECOND_INDEX, "new.js": b"let newer;"})
        write_files(build.parent / "newer", {"secret.txt": SECRET})
        build.symlink_to(releases)

        assert ask(client, "/assets/app.js").body == SCRIPT
        assert_index(ask(client, "/settings"))
        assert_index(ask(client, "/../secret.txt"))

        build.unlink()
        build.symlink_to(build.parent / "newer" / "build")

        assert ask(client, "/new.js").body == b"let newer;"
        assert_index(ask(client, "/assets/app.js"), SECOND_INDEX)
        assert_index(ask(client, "/../secret.txt"), SECOND_INDEX)


class TestPlaceholder:
    @pytest.mark.parametrize("kind", ["no folder", "empty folder", "a file in its place"])
    @pytest.mark.parametrize("path", ["/", "/index.html", "/settings/x", "/assets/app.js", "/../secret.txt", "/\0"])
    def test_no_build_gets_placeholder(self, client, state, kind, path):
        write_files(state.build_dir.parent, {"secret.txt": SECRET})
        if kind == "empty folder":
            state.build_dir.mkdir()
        elif kind == "a file in its place":
            state.build_dir.write_bytes(SECRET)

        answer = ask(client, path)

        assert_placeholder(answer)
        assert not re.search(rb"<script|javascript:|\son\w+\s*=", answer.body, re.IGNORECASE)

    @pytest.mark.parametrize(
        "target",
        [
            "../secret.txt",
            "../build-secret/index.html",
            "../serve-token",
            "{folder}/secret.txt",
            "{folder}/build-secret/index.html",
            "{folder}/serve-token",
            "index.html",
            "no-such-file",
            None,
        ],
    )
    def test_index_that_is_no_file_of_the_build_gets_placeholder(self, client, build, token, target):
        index = build / "index.html"
        index.unlink()
        if target is None:
            write_files(index, {"index.html": SECRET})
        else:
            index.symlink_to(target.format(folder=build.parent))

        for path in ("/", "/index.html", "/settings"):
            answer = ask(client, path)
            assert_placeholder(answer)
            assert token.encode() not in answer.body
        assert ask(client, "/assets/app.js").body == SCRIPT

    def test_index_that_links_inside_the_build_is_the_index(self, client, build):
        (build / "index.html").unlink()
        (build / "index.html").symlink_to("about.html")

        for path in ("/", "/settings", "/index.html"):
            assert_index(ask(client, path), FILES["about.html"])

    def test_build_is_looked_up_at_each_request(self, client, state):
        assert_placeholder(ask(client, "/"))
        assert_placeholder(ask(client, "/assets/app.js"))

        write_files(state.build_dir, {"index.html": INDEX})
        assert_index(ask(client, "/"))
        assert_index(ask(client, "/assets/app.js"))

        write_files(state.build_dir, {"index.html": SECOND_INDEX, "assets/app.js": SCRIPT})
        assert_index(ask(client, "/"), SECOND_INDEX)
        assert ask(client, "/assets/app.js").body == SCRIPT

        shutil.rmtree(state.build_dir)
        assert_placeholder(ask(client, "/"))
        assert_placeholder(ask(client, "/assets/app.js"))

    def test_new_content_of_the_same_length_is_served(self, client, build):
        contents = [(b"<p>one</p>", b"let a = 1;"), (b"<p>two</p>", b"let b = 2;"), (b"<p>six</p>", b"let c = 3;")]

        for index, script in contents:
            write_files(build, {"index.html": index, "assets/app.js": script})
            for path in ("/", "/settings", "/index.html"):
                assert_index(ask(client, path), index)
            assert ask(client, "/assets/app.js").body == script


class TestAnswer:
    @pytest.mark.parametrize("path", ["/assets/app.js", "/assets/empty.css", "/", "/settings"])
    @pytest.mark.parametrize("has_index", [True, False], ids=["index", "placeholder"])
    def test_head_has_the_headers_of_get_and_no_body(self, client, build, path, has_index):
        if not has_index:
            (build / "index.html").unlink()

        get, head = ask(client, path), ask(client, path, "HEAD")

        assert (get.status, head.status, head.body) == (200, 200, b"")
        assert head.headers["content-type"] == get.headers["content-type"]
        assert head.headers["content-length"] == get.headers["content-length"] == str(len(get.body))

    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    def test_file_index_and_placeholder_have_the_security_headers(self, client, build, method):
        def assert_fixed_headers(path):
            answer = ask(client, path, method)
            assert answer.status == 200
            assert {name: answer.headers.get(name) for name in FIXED_HEADERS} == FIXED_HEADERS

        assert_fixed_headers("/assets/app.js")
        assert_fixed_headers("/settings")
        (build / "index.html").unlink()
        assert_fixed_headers("/settings")

    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    @pytest.mark.parametrize("path", ["/", "/settings"])
    def test_index_and_placeholder_are_not_kept_by_the_browser(self, client, build, path, method):
        index = ask(client, path, method)
        (build / "index.html").unlink()
        placeholder = ask(client, path, method)

        for answer in (index, placeholder):
            assert answer.status == 200
            assert answer.is_checked_again, answer.headers["cache-control"]
        assert index.headers["content-length"] == str(len(INDEX))

    @pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    @pytest.mark.parametrize("path", ["/", "/settings", "/assets/app.js", "/new.js"])
    def test_other_method_on_a_page_path_gets_405_and_changes_nothing(self, client, build, method, path):
        before = content_of(build.parent)

        response = client.request(method, path, content=b"let changed;")

        assert response.status_code == 405
        ((key, message),) = response.json().items()
        assert key == "error"
        assert isinstance(message, str) and message
        assert content_of(build.parent) == before
        assert client.get("/assets/app.js").content == SCRIPT

    def test_page_needs_no_login_and_is_the_same_with_one(self, client, build, token):
        def pages():
            return [client.get(path) for path in ("/", "/settings", "/assets/app.js")]

        without = pages()
        client.cookies.set("waypoint_login", "wrong.value")
        with_wrong = pages()
        client.cookies.clear()
        log_in(client, token)

        for answers in (without, with_wrong, pages()):
            assert [answer.status_code for answer in answers] == [200, 200, 200]
            assert [answer.content for answer in answers] == [INDEX, INDEX, SCRIPT]
            assert [answer.headers.get("set-cookie") for answer in answers] == [None, None, None]

    def test_no_answer_holds_the_path_of_the_build(self, client, build, links):
        def assert_hidden(path, status, method="GET"):
            answer = ask(client, path, method)
            assert answer.status == status
            for folder in {str(build.parent), str(build.parent.resolve())}:
                assert folder not in f"{answer.headers} {answer.body.decode()}"

        def assert_all_hidden():
            for path in ("/", "/settings", "/assets/app.js", "/assets", "/loop", "/\0", "/../secret.txt"):
                assert_hidden(path, 200)
                assert_hidden(path, 200, "HEAD")
                assert_hidden(path, 405, "POST")

        assert_all_hidden()
        (build / "index.html").unlink()
        assert_all_hidden()
        shutil.rmtree(build)
        assert_all_hidden()


class TestApiPaths:
    @pytest.mark.parametrize("path", ["/api", "/api/", "/api/app.js", "/api/missing.js", "/api/../index.html"])
    def test_unknown_api_path_gets_404_json(self, client, build, token, path):
        response = client.get("/api.js")
        assert (response.status_code, response.content) == (200, FILES["api.js"])
        assert ask(client, "/apix/app.js").body == FILES["apix/app.js"]
        assert_index(ask(client, "/apix/missing.js"))

        refused = ask(client, path)
        assert (refused.status, refused.media_type) == (401, "application/json")
        assert json.loads(refused.body) == {"error": "login"}

        cookie = log_in(client, token).headers["set-cookie"].partition(";")[0]
        headers = [(b"host", b"127.0.0.1"), (b"cookie", cookie.encode())]
        for method in ("GET", "POST"):
            sent = exchange(
                client.app, Body([], ends=True), path, type="http", method=method, scheme="http", headers=headers
            )
            assert sent[0]["status"] == 404
            assert (b"content-type", b"application/json") in sent[0]["headers"]
            assert json.loads(b"".join(message.get("body", b"") for message in sent[1:])) == {"error": "Not found."}
