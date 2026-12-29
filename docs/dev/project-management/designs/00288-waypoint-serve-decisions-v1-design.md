# Design: Waypoint 3 of 11, decisions over HTTP

PRD: `docs/dev/project-management/prds/wip/00288-waypoint-serve-decisions-v1.md`

## Architecture fit

waypoint (`src/tools/waypoint/`) has the decision store with its command classes (PRD 00286) and a
FastAPI adapter with a login and no data (PRD 00287). This PRD joins the two and adds one CLI command.

- The seam is `docs/dev/architecture/all-interface-architecture.md`: command classes return
  `CommandResult`; the CLI and the API are thin. The API is a name-based transport, so it gets an
  action registry (`ACTION_HANDLERS`) behind one route, with 200 and 422 around the envelope.
- `domain/inbox.py` is pure. `adapters/gitrepo.py` is the only place that runs Git. `dependencies.py`
  gives both to the interfaces, with lazy imports.
- All new routes hang below `api_router`, so the login gate, the host rule, the origin rule and the
  response headers of PRD 00287 hold for them without new code.
- The four sanctioned `click.echo` exceptions of `AGENTS.md` do not grow: `waypoint inbox` prints
  through the console adapter, also its JSON.

## Module placement

New:

| File | Content |
|---|---|
| `src/tools/waypoint/domain/inbox.py` | `ProjectRef`, `NO_PROJECT`, `InboxItem`, `project_id`, `group_inbox` |
| `src/tools/waypoint/params/inbox.py` | `InboxParams` |
| `src/tools/waypoint/commands/inbox/__init__.py`, `inbox.py` | `CommandInbox`, `CommandShowDecision` |
| `src/tools/waypoint/adapters/web/_routes.py` | `decisions_router`, `AsciiJsonResponse` |
| `src/tools/waypoint/adapters/web/_actions.py` | `ACTION_HANDLERS`, `decision_reply`, `decision_dismiss`, `actions_router` |
| `src/tools/waypoint/adapters/web/_sse.py` | `ChangeEvents` with `notify`, `events_router` |

Changed:

| File | Change |
|---|---|
| `adapters/gitrepo.py` | `describe`; the Git call moves from `_git_top_level` into `_git`, used by both |
| `adapters/cli.py` | the command `inbox` |
| `adapters/web/app.py` | includes the three routers; sets `app.state.changes` |
| `adapters/web/_auth.py` | `AppState.poll_seconds`; the login reads its body with `read_body` |
| `adapters/web/_security.py` | `read_body`, moved out of `_auth.py` |
| `adapters/web/_protocol.py` | `shutdown` closes the connection of an event stream |
| `dependencies.py` | `get_project_describer`; `timeout_graceful_shutdown` for uvicorn |
| `params/__init__.py`, `manifest.toml` | `InboxParams`; the command `inbox` |
| `docs/source/tools/waypoint.rst`, `CHANGELOG.md` | the new command, routes, actions and event |

Tests are in the files that the PRD names, in new classes. `tests/tools/waypoint/adapters/test_gitrepo.py`
exists and grows. `tests/tools/waypoint/adapters/test_cli_serve.py` pins the arguments of `uvicorn.run`
and gets the new one. No new package marker goes into `tests/tools/waypoint/adapters/web/` (one there
clashed with the postup tests, commit 3d12d9b6). The PRD lists `tests/tools/waypoint/domain/__init__.py`.
It is not made: pytest runs with `--import-mode=importlib`, no test folder of waypoint has a marker, and
`tests/tools/waypoint/domain/test_decisions.py` works without it.

## Interfaces & contracts

### Domain (`domain/inbox.py`)

```python
@dataclass(frozen=True)
class ProjectRef:
    id: str
    repository: str | None
    branch: str | None
    name: str | None

    def to_dict(self) -> dict[str, Any]: ...        # {"id", "repository", "branch", "name"}, in this order

NO_PROJECT = ProjectRef(id="none", repository=None, branch=None, name=None)

@dataclass(frozen=True)
class InboxItem:
    id: str                       # "decision:<uuid>"
    kind: str                     # "decision"
    title: str
    created: int                  # milliseconds, as the store holds it
    project: str                  # a ProjectRef.id
    details: dict[str, Any]       # {"id": <uuid>, "revision": <int>}

    def to_dict(self) -> dict[str, Any]: ...
    # {"id", "kind", "title", "created", "step": None, "project", <kind>: details}, in this order

def project_id(path: Path) -> str: ...              # hashlib.sha256(os.fsencode(path)).hexdigest()[:16]

def group_inbox(items: Iterable[InboxItem], projects: Mapping[str, ProjectRef]) -> list[tuple[ProjectRef, list[InboxItem]]]: ...
```

- `group_inbox` sorts the items by `created`. The sort is stable, so items of the same millisecond keep
  the order of the store. A group is made at its first item, so groups follow their oldest decision. The
  group with the id `none` is last. `projects` maps `ProjectRef.id` to the record and holds each id that
  an item names.
- The key with the name of the kind holds what the action of that kind needs. PRD 00294 adds kinds with
  their own `details`, a `step`, and items without `created`.

### Project of a folder (`adapters/gitrepo.py`)

```python
def describe(root: Path) -> ProjectRef: ...
def _git(folder: Path, *arguments: str) -> bytes | None: ...
```

- `_git` holds the environment, the 5 seconds and the error rule of today's `_git_top_level`. It gives the
  output without its last line feed, or None when Git is missing, fails, is too slow, or the folder is gone.
- `describe` runs `git rev-parse --is-inside-work-tree --show-cdup --git-common-dir`. The output must start
  with `true\n\n`: the second line is empty only at the top level, so a folder below another checkout (for
  example the folder left from a removed nested worktree) is no checkout. (No `--show-prefix`: the name of a
  folder can start with a line feed.) The rest is the common folder, relative to `root` or absolute:
  `common = Path(os.path.realpath(root / os.fsdecode(rest)))`. (No `--path-format`: it needs Git 2.31.)
- `repository`, first match wins: (1) `common.parent.name` when `common.name == ".git"`; (2) `name` when
  `git rev-parse --git-dir`, resolved the same way, is `common`: the folder is itself the main checkout, and
  its Git folder is elsewhere (a submodule, `--separate-git-dir`); (3) `common.name.removesuffix(".git")`, a
  worktree of a bare repository. The call of rule 2 runs only when rule 1 does not match. (Tried on real
  repositories of the five layouts, a submodule with another name than its folder included.)
- `branch` is the output of `git symbolic-ref --quiet HEAD` without the prefix `refs/heads/`, or None (a
  detached HEAD). It also names the branch of a repository without a commit. (No `--short`: beside a tag
  of the same name it gives `heads/<branch>`.)
- When the first call gives None or does not start with `true\n\n`: `repository = name`, `branch = None`,
  and the second call does not run.
- `name` is `root.name or str(root)`; `id` is `project_id(root)`. `describe` does not resolve `root`: the
  store holds the real path that `project_root` gave.

### Commands (`commands/inbox/inbox.py`, `params/inbox.py`)

```python
@dataclass(frozen=True)
class InboxParams:
    """Parameters to list what needs the person."""

class CommandInbox:
    def __init__(self, params: InboxParams, store: DecisionStore, describe: Callable[[Path], ProjectRef]) -> None: ...
    def execute(self) -> CommandResult: ...

class CommandShowDecision:
    def __init__(self, params: ReadParams, store: DecisionStore, describe: Callable[[Path], ProjectRef]) -> None: ...
    def execute(self) -> CommandResult: ...
```

- Both follow the convention of `commands/decision/decision.py`: `metadata={"value": ...}` on success, and
  on a `DecisionError` `success=False, error=str(exc)`.
- `CommandInbox`: `{"count": <number of items>, "groups": [{"project": <ProjectRef>, "items": [<InboxItem>]}]}`.
  `describe` runs once for each different folder.
- `CommandShowDecision`: `store.read(id).to_dict()` with `project` replaced by the `ProjectRef` object
  (`NO_PROJECT.to_dict()` without a project). The PRD says "one more key `project`"; the request already
  has a key with that name, which holds the path, and the object takes its place. The other nine keys keep
  their value and order.

### CLI (`adapters/cli.py`)

`waypoint inbox [--json]`, help `List what needs the person`.

- `--json`: `console.console.out(json.dumps(value, separators=(",", ":")), highlight=False)`. One line of ASCII: Rich's
  `out` does not wrap, and applies no markup and no emoji code, and an ASCII line needs no encoding rule.
- Text: `Nothing needs you.` for no item. Else for each group a heading, then two spaces, the decision's
  id, two spaces and the title for each item, and an empty line between groups. Each line goes through
  `console.console.out(line, highlight=False)`.
- Heading: `<repository> (<branch>)`; `<repository>` without a branch; `No project` for the id `none`.
- A failure: `console.panic(escape(error), stderr=True, soft_wrap=True)`, exit code 1.

### Composition root (`dependencies.py`)

```python
def get_project_describer() -> Callable[[Path], ProjectRef]: ...    # gitrepo.describe
```

`uvicorn.run` gets one more argument, `timeout_graceful_shutdown=3`: uvicorn otherwise waits without a
limit for open connections when it stops. It limits uvicorn's wait, not an action: the worker thread of a
reply that waits for a lock of the store (5 seconds at most) still ends its `UPDATE`, and only the answer is
lost. The reply is stored whole or not at all, and sending it again is safe (see Risks).

### Stop with an open stream (`adapters/web/_protocol.py`)

```python
EVENTS_PATH = "/api/events"
class BoundedProtocol(H11Protocol):
    def shutdown(self) -> None: ...
```

`shutdown` calls the base method. Then, when the current cycle is not complete and
`self.scope["path"] == EVENTS_PATH`, it closes the transport. The stream gets `http.disconnect` and leaves
by its normal way. Without this, each stop with an open page takes the 3 seconds and logs the traceback
of a cancelled task (measured with uvicorn 0.56.0: 3.1 seconds against 0.1).

### Request body (`adapters/web/_security.py`)

```python
async def read_body(request: Request, limit: int, seconds: float) -> bytes | None: ...
```

The loop that `_read_sent_token` has today. None: more than `limit` bytes, not complete after `seconds`,
or the client is gone. The login calls it with `LOGIN_BODY_LIMIT` and `LOGIN_BODY_SECONDS`, which stay in
`_auth.py` with their values, and its answers do not change.

### App state (`adapters/web/_auth.py`, `app.py`)

```python
@dataclass
class AppState:
    settings: WaypointSettings
    token_file: TokenFile
    build_dir: Path = BUILD_DIR
    poll_seconds: float = 1.0
```

`create_app` sets `app.state.changes = ChangeEvents(<read>, state.poll_seconds)`, where `<read>` calls
`get_decision_store(state.settings).pending()`. `app.py` includes `decisions_router`, `actions_router` and
`events_router` in `api_router` at module level, beside `session_router`: `api_router` is one object for
all apps, so `create_app` must not add to it. Handlers take the store from `get_decision_store(state.settings)`: the
object holds a path only and opens one connection for each call, so it is safe across threads.

### Read routes (`adapters/web/_routes.py`)

| Route | Success | Failure |
|---|---|---|
| `GET /api/inbox` | 200, the value of `CommandInbox` | 500 `{"error": <sentence>}` |
| `GET /api/decisions/{request_id}` | 200, the value of `CommandShowDecision` | 404 `{"error": "Request not found."}` when the error is `NOT_FOUND`; else 500 `{"error": <sentence>}` |

- Both are `def` routes, so FastAPI runs the store and Git in a worker thread.
- A failure is an `HTTPException`, which the handler of PRD 00287 turns into the error shape.
- `class AsciiJsonResponse(JSONResponse)` renders with `json.dumps(content, separators=(",", ":")).encode()`.
  Starlette's own form raises on a lone surrogate, which another writer of the store can leave in a
  message. The read routes and the action route use it.

### Actions (`adapters/web/_actions.py`)

```python
ACTION_BODY_LIMIT = 64 * 1024
ACTION_BODY_SECONDS = 30
ActionHandler = Callable[[dict[str, Any], AppState], dict[str, Any]]

def decision_reply(arguments: dict[str, Any], state: AppState) -> dict[str, Any]: ...    # id, revision, text
def decision_dismiss(arguments: dict[str, Any], state: AppState) -> dict[str, Any]: ...  # id, revision

ACTION_HANDLERS: dict[str, ActionHandler] = {"decision_reply": decision_reply, "decision_dismiss": decision_dismiss}
```

`POST /api/actions/{name}`, in this order:

1. An unknown name: 404 `{"error": "Unknown action."}`. The body is not read.
2. `read_body` gives None: 413 `{"error": "The request body is too large or too slow."}`. The longest reply
   (8000 UTF-16 units, each as a JSON escape) is 48,000 bytes.
3. No JSON object (`ValueError`, `RecursionError`, or another type): 422 with the envelope of
   `CommandResult(success=False, error="The body must be a JSON object.")`.
4. The handler runs in a worker thread (`run_in_threadpool`). A missing key gives the envelope error
   `Missing key: <key>`. `id` or `text` that is no text gives `The key <key> must be a text.` Keys are
   checked in the order id, revision, text. `revision` goes to the command as it is: `require_revision`
   refuses each wrong value with `Invalid request revision.` Other keys are ignored.
5. 200 when the envelope's `success` is true, else 422. After a success, before the answer is sent:
   `app.state.changes.notify(["inbox"])`.

A handler builds params, runs `CommandReply` or `CommandDismiss`, and returns `result.to_dict()`.

### Change events (`adapters/web/_sse.py`)

```python
KEEP_ALIVE_SECONDS = 15

class ChangeEvents:
    def __init__(self, read_pending: Callable[[], list[DecisionRequest]], poll_seconds: float) -> None: ...
    def notify(self, topics: Iterable[str]) -> None: ...                 # event loop only
    def client(self) -> AbstractAsyncContextManager[Client]: ...

class Client:                                                             # one connected client
    topics: set[str]
    wake: asyncio.Event
```

`GET /api/events` answers 200 with `text/event-stream`:

- A change: `event: change\ndata: {"topics": ["inbox"]}\n\n` (`json.dumps`, topics sorted).
- `: keep-alive\n\n` each `KEEP_ALIVE_SECONDS`, also when events are sent between: the next time is a deadline of
  its own (`loop.time()`), which an event does not move.
- Topics that arrive before the client has taken the last event are joined in `Client.topics`. So a slow
  client costs one set and no queue.
- Before each write the stream checks `has_login(request)` and ends when it is false. So
  `waypoint token rotate` also ends open streams, at the latest with the next keep-alive line.
- The response is a subclass of `StreamingResponse` whose `__call__` holds `changes.client()` open around
  the whole answer. A generator's own `finally` does not run when the client leaves before the first part,
  and the poll would then never stop.

The poll:

- `client()` adds the client. Then, under an `asyncio.Lock`, when there is no task, it reads the pending
  list and starts one task with that list as its start value. The condition is the missing task, not the
  first client: the read of the first one can be cancelled while others wait for the lock.
- The `try` starts directly after the client is added, and its `finally` covers the join too. Leaving has
  no `await`: remove the client, and when none is left, cancel the task and set it to None.
- The response headers go out after the join, so a client that reads the inbox when its stream is open
  misses no change. With no client there is no task and no read.
- The task sleeps `poll_seconds`, reads in a worker thread (`asyncio.to_thread`), and compares
  `frozenset((request.id, request.revision) for request in pending)` with the last value. A difference calls
  `notify(["inbox"])`.
- A read that raises gives the value None. So a store that fails and a store that works again are both a
  difference: the client reads the inbox and gets the reason. This holds for each `Exception`, not only for
  `DecisionError`: another one would end the task without a word while the streams look healthy. It is
  logged with `logging.getLogger(__name__).exception` when the value before it was not None, so a lasting
  fault gives one record. (The log is that of the server, beside uvicorn's own.)
- A read that runs when its task is cancelled ends in its thread, at most 5 seconds later (the lock limit of
  the store), and its result is dropped. A new client can start its own read meanwhile. Both only read.
- A client that leaves during its join is removed when the first read ends, so at most 5 seconds later:
  Starlette listens for the disconnect only after the join.
- After an action the poll finds the same change once more and sends a second event. The client reads the
  list once more; nothing else happens.

## Data flow

1. `waypoint inbox` → settings → `CommandInbox` → `DecisionStore.pending` → `describe` for each folder →
   `group_inbox` → value → console.
2. `GET /api/inbox` → headers → host → login gate → the same command → the same value → JSON.
3. A reply: `POST /api/actions/decision_reply` → headers → host → origin → login gate → name → body →
   handler → `CommandReply` → one `UPDATE` with id, revision and state → envelope → `notify` → 200.
   `waypoint decision wait` of the agent reads the store each 0.5 seconds and returns.
4. An agent asks → the store has a new row → the poll sees it after at most one second → `change` →
   the client reads `GET /api/inbox`.

## Reuse inventory

- `src/tools/waypoint/adapters/store.py` `pending`, `read`, `reply`, `dismiss`: used as they are.
- `src/tools/waypoint/commands/decision/decision.py` `CommandReply`, `CommandDismiss`: behind the actions.
- `src/tools/waypoint/params/decision.py` `ReadParams`, `ReplyParams`, `DismissParams`.
- `src/tools/waypoint/adapters/gitrepo.py` `_git_top_level`: its Git call becomes `_git`.
- `src/tools/waypoint/adapters/web/_auth.py` `_read_sent_token`, `has_login`; `app.py` `api_router`,
  `_answer_http_error`.
- `src/lib/buvis/pybase/result.py` `CommandResult.to_dict`: the envelope.
- Pattern only (no import between tools): `src/tools/bim/commands/serve/_actions.py` `ACTION_HANDLERS` and
  its route; `src/tools/bim/commands/serve/_sse.py`. The latter keeps its clients in a module variable and
  drops a slow client without telling it, so the shape is not copied.
- `src/tools/engram/harvest.py:40` runs `git rev-parse --git-common-dir`: pattern only.
- Greps tried for a repository name, a project id and a coalescing broadcast: `git-common-dir`,
  `symbolic-ref`, `sha256(`, `text/event-stream`, `StreamingResponse`, `subscribers` in `src/`. Nothing
  else to use.

## Alternatives considered

1. **Chosen: one shared poll for each app, clients with a set of topics, and commands for both reads.**
2. **Smallest diff: each stream polls the store itself, and the route puts `project` into the answer of
   `CommandRead`.** Fewer lines (no lock, no shared task). Rejected: ten tabs would read the store ten
   times each second, where the PRD asks for one read; an action could not send its event at once; and the
   route would hold logic. The larger design buys these three.
3. **A file watcher (`watchfiles`) in place of the poll.** Rejected: SQLite writes journal files beside
   the store, the store can be a link into another folder, and the PRD asks for a read each second.
4. **Events in a module variable, as in bim and postup.** Rejected: two apps in one test process would
   share their clients.

## Risks & edge cases

- **Two answers at once** (phone and Herdr): the `UPDATE` holds id, revision and state in its condition.
  The second one gets 422 with the sentence of the store. A reply whose answer is lost on the way is
  safe to send again: it gets the same 422, and the page then reads that the request is answered.
- **A folder that is gone** keeps its group; `describe` starts no second call.
- **A Git call that hangs**: at most 5 seconds for each folder and call, in a worker thread. The folders
  are read one after the other. PRD 00294 brings the pool for many projects.
- **Git in folders that agents write**: `rev-parse` and `symbolic-ref` start no hook, filter or monitor
  program of the repository, and the server runs in the agent sandbox (PRD 00287).
- **Limits**: a body has a size and a time limit; the number of streams is limited by the 100 connections
  of PRD 00287; a client holds a set of topics; one poll for all.
- **The browser's own limit**: over HTTP/1.1 a browser opens about 6 connections to one host, and each
  open stream takes one. The documentation of `/api/events` says so, and PRD 00290 can close the stream
  of a page that is not visible.
- **What tells that it is broken**: the access log has each request; a store that fails gives 500 with the
  reason on both read routes, 422 with the reason on an action, and one `change` event.
- **Data**: no schema change and no new file. The two writes are those of PRD 00286, whose documentation
  has the backup and the restore. To undo this PRD, install the version before it; the store stays valid.
- **Contract**: the only client is the app in the same wheel, so the API has no version number. The person
  who runs the server owns it.
- **Likely next changes**: more kinds and a `step` (00294: `InboxItem.details` and the key of the kind take
  them); more actions, with their own topics (00295: `notify` takes topics; the action route then needs the
  topics of each action, which is one place); more sources in the poll with their own rhythm (00295: the
  value of the poll is one comparable object today, so each source becomes one more task or one more part
  of it).

## Test strategy outline

- `domain/test_inbox.py`: the PRD's names; equal times keep the store's order; `none` is last also when its
  decision is the oldest; the exact dictionary of an item with its key order.
- `adapters/test_gitrepo.py`: real repositories in a temporary folder: main checkout, linked worktree, no
  commit yet, detached HEAD, a tag with the name of the branch, bare main repository with a worktree, a
  submodule with another name than its folder, a separate Git folder, a folder without Git, a gone folder,
  `GIT_DIR` of another repository set, a Git that fails or is too slow, a name with a line feed.
- `commands/test_inbox.py`: a real store in a temporary folder, a fake `describe` that counts its calls; an
  empty store, no store file, a damaged store; `CommandShowDecision` for each state and without a project.
- `adapters/test_cli_inbox.py`: exit codes and streams, one JSON line at `COLUMNS=20`, a title with
  `[red]`, `:smile:` and non-ASCII letters in both modes, no FastAPI import.
- `adapters/web/test_routes.py`, `test_actions.py`: Starlette's `TestClient` and the PRD's names; each route
  of this PRD without a login; a message with a lone surrogate; a damaged store; each wrong body; a body
  above the limit and a stalled one; `reply_reaches_waiting_agent` runs `CommandWait` in a thread with its
  own time limit.
- `adapters/web/test_sse.py`: `TestClient` returns only when an answer is complete, so the app is called as
  an ASGI function with its own `receive` and `send`, and one test uses uvicorn on a free loopback port
  (pattern: `test_protocol.py`): the server stops at once with an open stream and logs no error. Also: the PRD's names; two
  clients cause one read each interval; the poll stops after the last client leaves, also when it leaves
  before the first part; a client whose join is cancelled is gone, and one that waited meanwhile gets its
  poll; a rotated token ends the stream; a store that fails, also with an unexpected exception, and works
  again; a new revision with the same ids; a client that leaves while its first read is blocked, and one that
  joins then; the keep-alive line with a patched `KEEP_ALIVE_SECONDS`, also while changes go on. Each wait has its own limit.

## Review log

- Dispatch 1 non-blockers, all taken into the design: a stop with an open stream took 3 seconds and logged a
  traceback; `--short` does not always give the branch name; an unexpected exception ended the poll without a
  word; the rules to join and to leave were not exact; the connection limit of a browser (documented).
- Dispatch 1 question, answered in "App state": the routers are included at module level.

dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 5, question 1

- Dispatch 2 non-blockers. Fixed in the design: the repository name of a submodule and of a separate Git folder;
  the keep-alive line comes each 15 seconds, also between events; the meaning of the 3 seconds at a stop.
  Accepted and written down with their limit: a read that outlives its cancelled task; a client that leaves
  during its join.
- Dispatch 2 question, answered in "Change events": the value of the poll is the set of all pairs.

dispatch 2 (codex): cardinal-sin 0, blocker 0, non-blocker 5, question 1
