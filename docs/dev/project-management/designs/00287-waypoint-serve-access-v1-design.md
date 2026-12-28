# Design: Waypoint 2 of 11, server and its access rules

PRD: `docs/dev/project-management/prds/wip/00287-waypoint-serve-access-v1.md`

## Architecture fit

waypoint (`src/tools/waypoint/`) has a CLI adapter, command classes, params and a composition root
(`dependencies.py`) since PRD 00286. This PRD adds its second interface, REST, as a thin FastAPI
adapter in `adapters/web/`, and two command groups.

- Commands return `CommandResult`, get their ports by constructor, and import no Click and no
  FastAPI. `dependencies.py` builds the ports with lazy imports, so `waypoint decision` and
  `waypoint token` work without the extra `waypoint-web`.
- The request rules are ASGI middleware. The login rule is a dependency of the `/api` router, and a
  login gate in front of the routing applies the same check to each path below `/api`.
- Person-facing output goes through the console adapter. The four sanctioned `click.echo`
  exceptions of `AGENTS.md` do not grow.
- Later PRDs of the chain add routes to `api_router` (00288, 00295) and put the app's build into
  `adapters/web/frontend/build` (00289).

## Module placement

New:

| File | Content |
|---|---|
| `src/tools/waypoint/adapters/sandbox.py` | `Route`, `route`, `access_errno`, `account_home` |
| `src/tools/waypoint/adapters/token_file.py` | `TokenFile` (no FastAPI import) |
| `src/tools/waypoint/adapters/web/__init__.py` | exports `AppState`, `TokenFile`, `api_router`, `create_app` |
| `src/tools/waypoint/adapters/web/app.py` | `create_app`, `api_router`, the app files, the error shape |
| `src/tools/waypoint/adapters/web/_auth.py` | `AppState`, cookie, login, logout, session, `require_login` |
| `src/tools/waypoint/adapters/web/_security.py` | host rule, origin rule, response headers |
| `src/tools/waypoint/adapters/web/_protocol.py` | `BoundedProtocol`, the connection limits (imports uvicorn) |
| `src/tools/waypoint/adapters/web/placeholder.html` | page shown without a build |
| `src/tools/waypoint/params/serve.py` | `ServeParams` |
| `src/tools/waypoint/commands/serve/__init__.py`, `serve.py` | `CommandServe`, `MISSING_EXTRA_ERROR` |
| `src/tools/waypoint/commands/token/__init__.py`, `token.py` | `CommandTokenShow`, `CommandTokenRotate` |

Changed: `settings.py`, `dependencies.py`, `adapters/cli.py`, `params/__init__.py`, `manifest.toml`
(`rest = true`, `extras = ["waypoint-web"]`, the commands `serve` and `token`), `pyproject.toml`,
`uv.lock`, `CHANGELOG.md`, `docs/source/tools/waypoint.rst`, and the extras lists in `README.md` and
`AGENTS.md`.

Two files are not in the PRD's tree. `adapters/web/_protocol.py` keeps the uvicorn import out of the
app. The other is `adapters/token_file.py`. `waypoint token show` must not import
FastAPI, and `_auth.py` must. `_auth.py` and `adapters/web/__init__.py` re-export `TokenFile`, so
the PRD's export holds.

## Interfaces & contracts

### Settings (`settings.py`, class `WaypointSettings`)

```python
serve_host: str = Field(default="127.0.0.1", description="Address that waypoint serve binds to.")
serve_port: int = Field(default=8642, ge=1, le=65535, description="Port that waypoint serve listens on.")
allowed_hosts: list[str] = Field(default_factory=list, description="Host names that reach the server, besides loopback.")
sandbox_launcher: Path = Field(default_factory=default_sandbox_launcher, description="Program that starts a command in the agent sandbox.")

def default_sandbox_launcher() -> Path: ...  # Path(os.path.expanduser("~/bin/run-agent"))
```

- `sandbox_launcher` joins the existing validator `_require_absolute_path`.
- `serve_host` must not be empty (an empty host makes uvicorn bind each interface): `serve_host must not be empty`.
- Each entry of `allowed_hosts` must match `[A-Za-z0-9._-]+` or `\[[0-9A-Fa-f:.]+\]` in full. Any
  other entry (a wildcard, a port, a scheme, an empty text) is refused with
  `allowed_hosts takes host names without a port, scheme or wildcard, got '<entry>'`.
- `decision_store` must not resolve to `<state_dir>/serve-token`, also not through a link or in
  another letter case: a token command would replace the decisions with a token. Refused with `decision_store must not be the token file, got
  '<path>'`. (Added in review cycle 1.)
- Environment: `BUVIS_WAYPOINT_SERVE_HOST`, `_SERVE_PORT`, `_ALLOWED_HOSTS` (a JSON list), `_SANDBOX_LAUNCHER`.

### Sandbox (`adapters/sandbox.py`)

```python
@dataclass(frozen=True)
class Route:
    kind: Literal["direct", "through", "none"]
    launcher: Path | None = None          # set only for "through"

def account_home() -> Path: ...           # home of the process's user in the account database
def access_errno(path: Path, mode: int) -> int: ...
def route(home: Path, launcher: Path, access: Callable[[Path, int], int] = access_errno) -> Route: ...
```

- `access_errno` calls access(2) through `ctypes.CDLL(None, use_errno=True)` with
  `argtypes = [c_char_p, c_int]`, and returns 0 when allowed, else `ctypes.get_errno()`. On
  `sys.platform == "win32"` it returns 0 or `errno.EACCES` from `os.access`.
- `route`: `direct` when `access(home, os.W_OK)` and `access(launcher.parent, os.W_OK)` both give
  `errno.EPERM`. Else `through` with the launcher when `access(launcher, os.X_OK) == 0`
  and the launcher is not a folder. Else `none`.
- `account_home` gives `pwd.getpwuid(os.getuid()).pw_dir`, not `HOME`; `Path.home()` on win32 or when
  the account has no entry.
- Neither the setting nor `HOME` can switch the rule off: `get_sandbox_route` uses `account_home()` as
  the home folder, and when the configured launcher gives `none`, it asks `route` again with
  `account_home() / "bin/run-agent"` and returns that answer.

### Token file (`adapters/token_file.py`)

```python
class TokenFile:
    def __init__(self, path: Path) -> None: ...
    def read(self) -> str | None: ...     # None: no file, or no valid token in it
    def ensure(self) -> str: ...          # read(), or rotate() when it gives None
    def rotate(self) -> str: ...          # secrets.token_urlsafe(24), written, returned
```

- Path: `<state_dir>/serve-token`. Content: the token and a newline.
- `read` takes `os.lstat` each time. A path that is not a regular file (a symbolic link too), or a file
  that group or others can access (`st_mode & 0o077`, not checked on win32), holds no token: the
  server answers 401, and `token show` makes a new private one.
- Then it opens the file without following a link or waiting for a pipe (`O_NOFOLLOW`, `O_NONBLOCK`; Windows
  has neither), and applies the same rule to `os.fstat` of the open file, because another file can take the
  path after the first check. (Changed in review cycle 1.)
- It reads the content again when `(st_ino, st_mtime_ns, st_ctime_ns)` of the open file
  differs from the last read. It reads bytes: content that does not match the bytes pattern
  `[A-Za-z0-9_-]{32,}` in full after `strip()` is no token, also when it is not UTF-8. So an empty or damaged file never becomes a key that a client can guess.
  `FileNotFoundError` gives None; another `OSError` is raised (the request fails closed with 500).
- `rotate` makes each missing parent folder with mode 0700. It removes an existing path that is
  not a regular file with exactly mode 0600 (`atomic_write_text` keeps the mode of an existing file,
  and a `chmod` would change the target of a link), then calls
  `atomic_write_text(path, token + "\n", mode=0o600)`.

### Token commands (`commands/token/token.py`)

```python
class CommandTokenShow:
    def __init__(self, token_file: TokenFile) -> None: ...
    def execute(self) -> CommandResult: ...   # output = token_file.ensure()

class CommandTokenRotate:
    def __init__(self, token_file: TokenFile) -> None: ...
    def execute(self) -> CommandResult: ...   # output = token_file.rotate()
```

An `OSError` gives `CommandResult(success=False, error=f"Token file {path}: {exc.strerror}")`;
`TokenFile` has the read-only property `path` for this.

### Serve command (`commands/serve/serve.py`, `params/serve.py`)

```python
@dataclass(frozen=True)
class ServeParams:
    host: str
    port: int

MISSING_EXTRA_ERROR = "waypoint-web extra is not installed"
WebServer = Callable[[str, int], None]

class CommandServe:
    def __init__(self, params: ServeParams, route: Route, load_server: Callable[[], WebServer]) -> None: ...
    def execute(self) -> CommandResult: ...
```

Order in `execute`:

1. `route.kind == "through"`: failure with the error
   `waypoint serve runs in the agent sandbox only. Start it with: <launcher> waypoint serve`.
   Nothing of FastAPI or uvicorn is imported before this.
2. An empty host: failure `The host must not be empty.` A port outside 1 to 65535: failure
   `The port must be from 1 to 65535.`
3. `load_server()`; an `ImportError` gives `error=MISSING_EXTRA_ERROR`.
4. `server(host, port)` blocks. `OSError`, `UnicodeError` (a malformed host name such as `a..b`) or
   `SystemExit` (uvicorn exits this way when it cannot bind, after it logged the reason) gives failure `The server did not start on <host>:<port>.`
5. A normal end: success, output `waypoint serve stopped`.

### Composition root (`dependencies.py`)

```python
def get_sandbox_route(settings: WaypointSettings) -> Route: ...       # route(account_home(), launcher), configured launcher, then the account's own
def get_token_file(settings: WaypointSettings) -> TokenFile: ...      # settings.state_dir / "serve-token"
def get_web_server(settings: WaypointSettings) -> Callable[[str, int], None]: ...
```

`get_web_server` imports uvicorn and `create_app`, then returns a function that calls

```python
uvicorn.run(create_app(AppState(settings, get_token_file(settings))), host=host, port=port, log_level="info",
            proxy_headers=True, forwarded_allow_ips="127.0.0.1", ws="none", http=BoundedProtocol, workers=1)
```

`forwarded_allow_ips` is explicit because uvicorn's default reads `FORWARDED_ALLOW_IPS` from the
environment and also trusts `::1`. `workers=1` is explicit because uvicorn's default reads `WEB_CONCURRENCY`, and
it exits when it gets an app object and more than one worker. uvicorn's `limit_concurrency` is not used: it counts only when a
request is complete, and its 503 has none of the response headers.

```python
# adapters/web/_protocol.py
MAX_CONNECTIONS = 100
HEADER_SECONDS = 10
class BoundedProtocol(H11Protocol): ...   # uvicorn.protocols.http.h11_impl
```

- `connection_made` calls the base method, then aborts the transport when `len(self.connections)` is
  above `MAX_CONNECTIONS`: no HTTP answer. Else it starts a timer that closes a connection whose first
  request headers are not complete (`self.cycle is None`) after `HEADER_SECONDS`.
- A long answer (server-sent events of 00288) has a cycle, so the timer does not touch it.
- `data_received` calls the base method, then starts the same deadline once per answered cycle: the first
  data after a complete answer (the next headers, or the rest of a body that the app did not read) must lead
  to a new cycle in `HEADER_SECONDS`, or the connection is closed. An idle connection has no such data; the
  keep-alive timeout of uvicorn closes it. (Added in review cycle 1.)

### CLI (`adapters/cli.py`)

- `waypoint serve [--host TEXT] [--port INTEGER]`. An option that is not given takes
  `serve_host` or `serve_port`; the test is `is None`, so `--host ""` is refused and not replaced.
  `MISSING_EXTRA_ERROR` goes to `console.require_import("waypoint-web", tool_name="waypoint serve")`.
  Each other failure goes to `console.panic(escape(error), stderr=True, soft_wrap=True)`.
- `waypoint token show` and `waypoint token rotate` print the token alone on stdout with
  `console.console.print(token, soft_wrap=True, markup=False, highlight=False)`, because
  `console.print` breaks a line at the terminal width. A failure goes to `console.panic` as above.

### Web app (`adapters/web/`)

```python
# _auth.py
COOKIE = "waypoint_login"
COOKIE_MAX_AGE = 400 * 24 * 60 * 60
LOGIN_BODY_LIMIT = 4096
LOGIN_BODY_SECONDS = 10

@dataclass
class AppState:
    settings: WaypointSettings
    token_file: TokenFile
    build_dir: Path = BUILD_DIR            # Path(__file__).parent / "frontend" / "build"

def make_cookie(token: str) -> str: ...                       # "<nonce>.<mac>", nonce = secrets.token_urlsafe(16)
def is_valid_cookie(value: str | None, token: str | None) -> bool: ...
def has_login(request: Request) -> bool: ...                   # the one check: cookie against the token file
async def require_login(request: Request) -> None: ...        # HTTPException(401, "login") without has_login
class LoginGate: ...                                          # ASGI middleware, uses has_login
login_router: APIRouter      # POST /login, without the login rule
session_router: APIRouter    # POST /logout, GET /session

# _security.py
def security_headers(path: str) -> dict[str, str]: ...
def install_security(app: FastAPI, allowed_hosts: Iterable[str]) -> None: ...

# app.py
api_router = APIRouter(dependencies=[Depends(require_login)])
def create_app(state: AppState) -> FastAPI: ...               # app.state.waypoint = state
```

Routes, in the order in which `create_app` includes them, each with the prefix `/api` where named:

| Route | Answer |
|---|---|
| `POST /api/login` | 204 and the cookie, or 401 `{"error": "login"}` |
| `api_router`: `POST /api/logout` | 204 and the cookie removed |
| `api_router`: `GET /api/session` | 200 `{"ok": true}` |
| each other method and path at `/api` or below it, in a last router with the same `require_login` | 401 without a login, else 404 `{"error": "Not found."}`; a method outside GET, HEAD, POST, PUT, PATCH, DELETE and OPTIONS gets 405 in the same error shape |
| `GET`, `HEAD` of each other path | a file of the build, `index.html`, or `placeholder.html` |

- mac: `hmac.new(token.encode(), nonce.encode(), hashlib.sha256).hexdigest()`. Token and mac are
  compared with `hmac.compare_digest` on bytes (`encode("utf-8", "surrogatepass")`), because the
  text form raises on a character outside ASCII.
- Login reads the body itself: at most `LOGIN_BODY_LIMIT` bytes within `LOGIN_BODY_SECONDS`
  (`anyio.fail_after`; a `TimeoutError` is a 401 too), `json.loads`, an object with a
  text `token`. Each other body is a 401, also one that raises `ValueError` (which includes
  `UnicodeDecodeError`) or `RecursionError`. A FastAPI body model would repeat the input, and with it
  the token, in its 422 answer.
- Cookie attributes: `HttpOnly`, `SameSite=Strict`, `Path=/`, `Max-Age=34560000`, and `Secure` when
  `request.url.scheme == "https"`.
- Error shape: a handler for Starlette's `HTTPException` answers `{"error": <detail>}` with the
  status and headers of the exception. A handler for `RequestValidationError` answers 422
  `{"error": "The request is not valid."}`; FastAPI's own answer repeats the input. A handler for
  `Exception` answers 500
  `{"error": "Internal error."}` with `security_headers(path)`, because Starlette runs it outside
  the middleware. The traceback goes to the server log and holds no token.
- `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)`.
- App files: `(build_dir / path).resolve()` must be a file below `build_dir.resolve()`; else
  `index.html`, confined by the same check; without it, `placeholder.html`. `OSError`, `ValueError` (a null byte)
  and `RuntimeError` (a loop of links on Python 3.11 and 3.12) give the fallback. The build is looked up at each request.

Middleware, outermost first:

1. Response headers: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
   `Content-Security-Policy: frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'`,
   and `Cache-Control: no-store` when the path is `/api` or starts with `/api/`.
2. Host rule: Starlette's `TrustedHostMiddleware` with `["127.0.0.1", "localhost", "[::1]", *allowed_hosts]`
   and `www_redirect=False` (the default redirects a name to its `www.` form). Answer 400.
3. Origin rule for POST, PUT, PATCH, DELETE: 403 `{"error": "origin"}` when `Origin` is present and
   differs from `<scheme>://<Host header>` (without regard to case), or when `Sec-Fetch-Site` is
   present and is neither `same-origin` nor `none`.
4. Login gate (`LoginGate`): a request to `/api` or a path that starts with `/api/`, without
   `has_login`, gets 401 `{"error": "login"}` before the routing and before its body is read. The
   only exception is the method POST with the path `/api/login`. The gate covers what the router
   dependency does not: a raw Starlette route, a mount, a malformed body (FastAPI parses the body
   before it runs dependencies) and an unknown method.

### Extra (`pyproject.toml`)

`waypoint-web = ["fastapi>=0.115,<1", "uvicorn[standard]>=0.34,<1"]`, and `waypoint-web` in `all`.

## Data flow

1. Start: CLI → settings → `get_sandbox_route` → `CommandServe`. `through` ends here, with no
   import of uvicorn and no port. Else `get_web_server` → uvicorn → `create_app`.
2. Login: device → headers → host → origin → `POST /api/login` → `TokenFile.read` → compare →
   cookie.
3. API request: headers → host → origin → `LoginGate` → `TokenFile.read` (one `stat`) → the mac of
   the cookie's nonce → routing → `require_login` (the same check) → route.
4. Rotation: `waypoint token rotate` replaces the file. The next request of the running server sees
   a new inode, reads the new token, and each old cookie fails.

## Reuse inventory

- `src/lib/buvis/pybase/filesystem/atomic_write.py` `atomic_write_text`: writes the token file. It
  keeps an existing file's mode, hence the removal of a file that is not private before it.
- `src/tools/waypoint/adapters/store.py:137` `_create_file`: the pattern for private parent
  folders (one `mkdir` for each, because `parents=True` ignores the mode). Three lines are
  repeated; the store's method also creates the store file and stays as it is.
- `src/tools/waypoint/settings.py` `_require_absolute_path`: takes `sandbox_launcher` too.
- `src/tools/postup/commands/serve/serve.py`: the shape of the serve command and of
  `MISSING_EXTRA_ERROR`. Not its host rule or its token (the PRD names their faults).
- `buvis.pybase.adapters.console` `require_import`, `panic`, `print`.
- Starlette `TrustedHostMiddleware`: locked version 1.10.0 parses `[::1]:8642` correctly.
- `~/.config/herdr-app/bin/sandbox.mjs` `route`: the reference of the sandbox rule.
- `src/tools/muc/shared/dir_tree/merge_mac_metadata.py:26`: the pattern for a libc call through
  `ctypes.CDLL(None, use_errno=True)`. A tool cannot import another tool, so only the pattern is used.
- Nothing found for access(2) itself, greps tried: `ctypes`, `os.access`, `EPERM` in `src/`.

## Alternatives considered

1. **Chosen: rules as middleware, login as a router dependency and as a gate, token file outside
   the web package.** Each rule is one unit with its own tests. The PRD asks for the dependency; the
   gate makes "a later route cannot be without it" true for each kind of route. Both use one check.
2. **Smallest diff: copy `postup`'s `_security.py` and add a cookie.** Rejected: its host rule is a
   wildcard on another bind address, it puts the token into the page, and it lives per process, so
   a login does not survive a restart. The larger design buys the PRD's rules.
3. **Login as a router dependency only.** Rejected after a measurement in review: a raw route or a
   mount on the router answered 200 without a login, a malformed body 422, an unknown method 405.
4. **A server-side session table.** It would allow one device to be logged out. Rejected: the PRD
   asks for no login state; `token rotate` ends all logins.

## Risks & edge cases

- **Lost or leaked token**: `waypoint token rotate`. The file holds nothing else, so it needs no
  backup and no migration. To undo this feature, stop the server and delete `serve-token`.
- **Logout ends the login on that device only.** A copied cookie stays valid until a rotation. This
  follows from the PRD's stateless cookie; the documentation says so.
- **Guessing**: the token has 192 random bits. There is no rate limit; uvicorn's access log shows
  each 401. The login body is limited to 4096 bytes.
- **A wrong `sandbox_launcher`** (a path that does not exist) does not open the server: the default
  launcher is checked too. Only a machine with neither launcher gives `none`.
- **Stalled clients**: the login body has a size limit and a deadline, and the server a connection
  limit and a deadline for the headers of each request, below the HTTP layer. 100 stalled connections block new
  ones for at most that time. A request that is not HTTP gets uvicorn's own 400 without our headers.
- **The cookie is not bound to a port**: another server on the same host name receives it. The
  documentation recommends an own HTTPS name and a rotation when a cookie may be known.
- **A proxy that does not send `X-Forwarded-Proto`** while the page is HTTPS: the origins differ and
  the login answers 403. `tailscale serve` is expected to send it; the first run on the phone checks it.
- **`--host` with an address of the machine**: a request to that address needs the address in
  `allowed_hosts`.
- **Where the server is started**: `~/bin/run-agent` refuses the home folder as working folder, and
  it makes the current checkout writable for the server. The documentation says to start it from a
  project folder.
- **Operation**: one person owns and runs the server on their own machine. The API has one client,
  the app in the same wheel, so it has no version number.
- **Likely next changes**: routes on `api_router` (00288) with `AppState` fields for the store and
  the poll interval; server-sent events (00288), which the pure ASGI middleware passes on without
  buffering; the app's build (00289), which needs no change here because the build folder is read at
  each request.

## Test strategy outline

- `test_sandbox.py`: `route` with a fake `access` for the four named rules, a missing configured
  launcher beside an existing default one (through), another `HOME` (through), and one test of
  `access_errno` on a real folder and a missing path.
- `test_settings.py`: the defaults, the refused `allowed_hosts` entries, the empty host, YAML and
  environment for each field.
- `test_token.py`: make, show again, rotate, a 0644 file and a link are no token and
  rotation leaves the target of the link unchanged, a damaged file (also
  bytes that are not UTF-8), an `OSError`, no FastAPI import, one line at `COLUMNS=20`.
- `web/test_auth.py`, `web/test_security.py`, `web/test_static.py`: Starlette `TestClient` with a
  loopback base URL and the PRD's named tests. Also: a non-ASCII token, a body over the limit, a stalled body,
  an `index.html` that links out of the build, uvicorn's `ProxyHeadersMiddleware` with a trusted and an
  untrusted peer, 405 with a login,
  deep JSON, no token file, the Secure flag, an unknown path without a login, the headers of a 400,
  403, 404, 422 and 500 answer; and without a cookie a raw route, a mounted app, a malformed body and an unknown
  method. A test that adds a route to `api_router` removes it again, and each test makes its own app
  (FastAPI keeps a removed route in an app that already served it).
- `web/test_protocol.py`: a real server on a free loopback port: a connection above the limit is closed
  without an answer, stalled headers are closed after the deadline, and a normal request works again.
- `test_serve.py`: `CommandServe` with a fake loader that records calls: `through` calls nothing.
- `test_cli_serve.py`: `uvicorn.run` replaced; the exit codes, the streams, the arguments of
  `uvicorn.run`. No test opens a public port or reads the person's real state folder.

## Review log

- Dispatch 1 blocker, fixed: the router dependency alone let a raw route, a mount, a malformed body
  and an unknown method answer without a login. `LoginGate` added.
- Dispatch 1 non-blockers, all taken into the design: the 422 answer repeated the input; a malformed
  `--host` ended in a traceback; a token file that is not UTF-8; a token split at the terminal width;
  a test that removes its route needs a new app.
- Dispatch 1 question, answered in Risks: where the printed start command works.

dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 5, question 1

- Dispatch 2 cardinal sin, fixed: a stalled login body held a request open without a limit.
- Dispatch 2 blockers, fixed: a wrong `sandbox_launcher` switched the sandbox rule off; `index.html`
  could link out of the build; a token file that others can read stayed valid.
- Dispatch 2 non-blockers taken into the design: the `chmod` through a link; the cookie without a port
  boundary (documented); a test of the proxy headers.
- Dispatch 2 non-blockers recorded only: two first `token show` calls at the same time can print
  different tokens (the later one is valid, a second `show` prints it); an `Origin` without the default
  port differs from a `Host` that names it (browsers and `tailscale serve` leave it out); the lower
  bound of FastAPI does not fix the Starlette version that parses `[::1]` (the lock file does).
- Dispatch 2 question, answered in the route table: an unlisted method with a login gets 405.

dispatch 2 (codex): cardinal-sin 1, blocker 3, non-blocker 6, question 1

- Dispatch 3 cardinal sin, fixed after it: `limit_concurrency` did not bound idle connections.
- Dispatch 3 blockers, fixed after it: another `HOME` hid the launcher; rotation kept a mode such as
  0400; uvicorn's 503 had no response headers.
- Dispatch 3 non-blockers, taken into the design: a loop of links; a test with a mounted app.
- No further dispatch checked these last fixes (limit of three). The tests named above must prove them.

dispatch 3 (codex): cardinal-sin 1, blocker 3, non-blocker 2, question 0
