# Design: 00286 waypoint decisions

PRD: `docs/dev/project-management/prds/wip/00286-waypoint-decisions-v1.md`.
Reference: `~/.config/herdr-app/bin/decision-inbox.mjs` (112 lines, read 2026-12-27).

## Architecture fit

A new tool package `src/tools/waypoint/`, CLI only. It follows the seam of
`docs/dev/architecture/all-interface-architecture.md`: frozen params, one command class for each
action, ports from `dependencies.py`, a `CommandResult` as the only outcome, a thin Click adapter.

| Layer | Module | Knows |
|---|---|---|
| domain | `waypoint/domain/decisions.py` | text rules, number rules, the record, the error. No I/O, standard library only |
| adapters | `waypoint/adapters/store.py` | SQLite. The only code that opens the store |
| adapters | `waypoint/adapters/gitrepo.py` | `git` and the folder search |
| commands | `waypoint/commands/decision/decision.py` | one class for each command. No Click, no sqlite3 import |
| composition root | `waypoint/dependencies.py` | builds the store from the settings, gives the root finder |
| adapters | `waypoint/adapters/cli.py` | Click, the working folder, `HC_TERMINAL_ID`, JSON text, exit codes |

No change in `src/lib`. No import from another tool.

## Module placement

New files:

- `src/tools/waypoint/__init__.py`, `__main__.py`, `manifest.toml`, `settings.py`, `dependencies.py`
- `src/tools/waypoint/domain/__init__.py`, `domain/decisions.py`
- `src/tools/waypoint/adapters/__init__.py`, `adapters/cli.py`, `adapters/store.py`, `adapters/gitrepo.py`
- `src/tools/waypoint/params/__init__.py`, `params/decision.py`
- `src/tools/waypoint/commands/__init__.py`, `commands/decision/__init__.py`, `commands/decision/decision.py`
- `tests/tools/waypoint/conftest.py`, `test_settings.py`, `domain/test_decisions.py`,
  `adapters/test_store.py`, `adapters/test_store_reference.py`, `adapters/test_gitrepo.py`,
  `adapters/test_cli_decision.py`, `commands/test_decision.py`,
  `fixtures/reference/decision-inbox.mjs`
- `docs/source/tools/waypoint.rst`

The scaffold (`uv run python tools/lib/scaffold.py --name waypoint --description "Worktree plans and agent decisions" --multi-interface`)
makes the base. Delete what it makes and this tool does not need: `commands/example.py`,
`params/example.py`, the `example` command in `adapters/cli.py`, the `example` line of
`manifest.toml`, `tests/tools/waypoint/test_cli.py`, and `tests/tools/waypoint/__init__.py`
(a test package named `waypoint` would carry the name of the tool; `tests/tools/postup` has none).

Edits:

- `pyproject.toml`: the scaffold adds the script, the hatch package and the pytest marker. It does
  NOT add the `buvis.config_settings` entry point: add the line by hand, between `vuc` and `zseq`.
- `AGENTS.md`: the tool tree, and the fourth sanctioned plain-output exception (see the CLI contract).
- `README.md`: the tool table, the list of CLIs and its two counts (16 to 17).
- `docs/source/tools.rst`: the overview table, the toctree, the count (16 to 17).
- `CHANGELOG.md`: one entry under `[Unreleased]` / `Added`.

## Interfaces & contracts

### pyproject.toml

```toml
# [project.scripts]
waypoint = "waypoint.adapters.cli:cli"
# [project.entry-points."buvis.config_settings"]
waypoint = "waypoint.settings:WaypointSettings"
# [tool.hatch.build.targets.wheel] packages
"src/tools/waypoint",
# [tool.pytest.ini_options] markers
"waypoint: waypoint tests",
```

No extra: the tool uses the standard library and the core dependencies only.

### manifest.toml

`name = "waypoint"`, `display_name = "Waypoint"`, `module_name = "waypoint"`,
`description = "Worktree plans and agent decisions"`, `category = "productivity"`;
`[tool.interfaces]` `cli = true`, `rest = false`, `tui = false`, `web = false`;
`[tool.commands]` `decision = "Ask the person a question and get the reply"`;
`[tool.requirements]` `python = ">=3.11"`, `extras = []`.

### settings.py

```python
class WaypointSettings(GlobalSettings):
    config_include_cwd: ClassVar[bool] = False
    model_config = SettingsConfigDict(
        env_prefix="BUVIS_WAYPOINT_", env_nested_delimiter="__", case_sensitive=False, frozen=True, extra="forbid"
    )

    state_dir: Path = Field(default_factory=default_state_dir, description="Folder for the tool's state files.")
    decision_store: Path | None = Field(
        default=None, description="SQLite file of the decisions; <state_dir>/decisions.sqlite when unset."
    )

    @field_validator("state_dir", "decision_store")  # expands "~", refuses a relative path
    @property
    def decision_store_path(self) -> Path: ...       # decision_store, else state_dir / "decisions.sqlite"


def default_state_dir() -> Path: ...  # $XDG_STATE_HOME/waypoint; ~/.local/state/waypoint when unset or empty
```

- The validator expands with `os.path.expanduser` (it never raises; `Path.expanduser` raises
  `RuntimeError` for an unknown `~user`, which pydantic does not catch). A path that is not absolute
  after that: `ValueError(f"{info.field_name} must be an absolute path, got {str(value)!r}")`. An empty
  value is the relative path `.` and is refused too.
- **`decision_store` stays `None` in the model when nobody sets it; the default is the property.** Do
  not fill it in a validator or a `default_factory`. `ConfigResolver._merge_overrides`
  (`src/lib/buvis/pybase/configuration/resolver.py`) builds an instance from the environment, dumps
  it, and builds the final model from `dump | yaml`. A filled default would come back as an explicit
  value, and `state_dir: /x` in YAML would leave the store in the old folder. `ConfigWriter` calls a
  `default_factory` with no arguments, so a factory that reads the other field breaks `--config-create`.
- Every reader of the store path uses `decision_store_path`.

### domain/decisions.py

```python
JS_TRIM = "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
TITLE_LIMIT = 120
TEXT_LIMIT = 8000
NOT_FOUND = "Request not found."
NOT_PENDING = "Request is no longer pending."
CHANGED = "The request changed. Review the latest version before trying again."


class DecisionError(Exception):
    """A rule or the store refused; the text is the sentence for the caller."""


@dataclass(frozen=True)
class Request:
    id: str
    terminal: str | None
    title: str
    messages: list[str]
    created: int
    revision: int
    state: str
    reply: str | None
    project: str | None
    answered: int | None

    def to_dict(self) -> dict[str, Any]: ...  # the ten keys, in this order


def well_formed(value: str) -> str: ...                            # each lone surrogate becomes U+FFFD
def require_text(value: str, label: str, limit: int) -> str: ...
def require_title(value: str) -> str: ...                          # require_text("Title", 120), then no "\n"
def require_revision(value: str | int) -> int: ...
def require_wait_seconds(value: str | int) -> int: ...
```

- `DecisionError` derives from `Exception`, NOT from `ValueError`: the store turns a `ValueError` into
  a `DecisionError`, and a rule error must pass through unchanged.
- `require_text`: `well_formed(value).strip(JS_TRIM)`; refuse when empty, when
  `len(text.encode("utf-16-le")) // 2 > limit`, or when `[\x00-\x08\x0b-\x1f\x7f]` is found:
  `f"{label} must contain 1 to {limit} characters of plain text."` Labels: `Title`, `Question`,
  `Follow-up`, `Reply`. `require_title` then refuses a line feed: `Title must fit on one line.`
- `well_formed`: `value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")`. Python
  gives an argument that is not UTF-8 as lone surrogates, and `sqlite3` raises on them; Node puts
  U+FFFD there.
- Numbers follow JavaScript's `Number(text)`, because the reference reads both arguments with it: a
  private `_whole_number(value: str | int) -> int | None` strips `JS_TRIM`, accepts a decimal literal
  (`1`, `1.0`, `1e1`, a sign) and the `0x`, `0o`, `0b` forms, and gives `None` for anything that is no
  whole number (`""`, `abc`, `1.5`, `Infinity`, `1_0`).
- `require_revision`: 1 to `2**53 - 1`, else `Invalid request revision.` The upper bound is the
  reference's `isSafeInteger`, and it keeps `sqlite3` from an `OverflowError`.
- `require_wait_seconds`: 1 to 120, else `Wait must be 1 to 120 seconds.`

### adapters/store.py

```python
class DecisionStore:
    def __init__(self, path: Path) -> None: ...
    def require_exists(self) -> None: ...                    # DecisionError(NOT_FOUND) when there is no file
    def ask(self, title: str, question: str, *, terminal: str | None, project: str | None) -> str: ...   # the new id
    def append(self, request_id: str, text: str) -> Request: ...
    def read(self, request_id: str) -> Request: ...
    def pending(self) -> list[Request]: ...                  # [] when there is no file
    def reply(self, request_id: str, revision: str | int, text: str) -> Request: ...
    def dismiss(self, request_id: str, revision: str | int) -> Request: ...
```

Table, made by `ask` with `CREATE TABLE IF NOT EXISTS`: the eight columns of the reference in its
order and with its constraints, then `project TEXT`, `answered INTEGER`.

- **Order in each command**, as in the reference:
  1. Is there a file (`os.path.exists`)? Without one: `pending` gives `[]`, `ask` goes on, each other
     command raises `NOT_FOUND`.
  2. `ask` only: make the folder and the file. Then all: connect. Then `ask` only: `CREATE TABLE IF NOT EXISTS`.
  3. The rules: the revision, then the texts (`ask`: the title, then the question).
  4. Writing commands only: add the missing new columns.
  5. The statement.

  So a refused first `ask` leaves an empty store and no row, as the reference does. A command that a
  rule refuses (step 3) does not change the table of a reference store. A command that its statement
  refuses (step 5: an old revision, an answered request, an unknown id) can have added the two
  columns; it changes no row.
- **Connections**: one for each call, closed at its end.
  `sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True, timeout=5.0, isolation_level=None)`;
  `mode` is `ro` for `read` and `pending`, `rw` for the others. `timeout=5.0` is SQLite's busy timeout
  of 5000 ms. `isolation_level=None` is autocommit: each statement is its own transaction.
- **Files** (`ask` only, before it connects): each missing folder on the way is made with
  `mkdir(mode=0o700, exist_ok=True)` (`parents=True` would give the parents the default mode), then the file with
  `os.open(path, O_CREAT | O_EXCL | O_RDWR, 0o600)` and `os.close`; `FileExistsError` means it is
  there. `O_EXCL` matters: to close a second descriptor of an open store drops the POSIX locks that
  SQLite holds in the same process. The umask of the process is not touched. Modes of a folder or a
  file that exists stay as they are.
- **New columns**: each writing command, after its rules pass, compares `PRAGMA table_info(requests)`
  with the two new names. When one is missing: `BEGIN IMMEDIATE`, compare again, one `ALTER TABLE
  requests ADD COLUMN ...` for each missing one, `COMMIT`. The second look under the write lock
  keeps two first writers from adding a column twice.
- **Statements**:
  - `ask`: `INSERT INTO requests (id, terminal, title, messages, created, project) VALUES (?, ?, ?, ?, ?, ?)`;
    `messages` is `json.dumps([question], ensure_ascii=False, separators=(",", ":"))`; `created` is
    `time.time_ns() // 1_000_000`; the id is `str(uuid.uuid4())`.
  - `append`: `UPDATE requests SET messages = json_insert(messages, '$[#]', ?), revision = revision + 1 WHERE id = ? AND state = 'pending' RETURNING *`
  - `reply`, `dismiss`: `UPDATE requests SET state = ?, reply = ?, answered = ? WHERE id = ? AND revision = ? AND state = 'pending' RETURNING *`
  - `pending`: `SELECT * FROM requests WHERE state = 'pending' ORDER BY created, rowid`
  - `read`: `SELECT * FROM requests WHERE id = ?`; no row: `NOT_FOUND`.
  - Read each `RETURNING` result to its end with `fetchall()`; the id is the primary key, so it has no row or one.
- **Values bound by the two resolving commands** (`now` is `time.time_ns() // 1_000_000`):

  | Command | `state` | `reply` | `answered` | `WHERE` |
  |---|---|---|---|---|
  | `reply` | `"answered"` | the text that `require_text(text, "Reply", 8000)` gives | `now` | id, checked revision |
  | `dismiss` | `"dismissed"` | `None` | `now` | id, checked revision |

  `append` binds the text that `require_text(text, "Follow-up", 8000)` gives; it does not set `answered`.
- **From a row to a `Request`**: `messages` is `json.loads(row["messages"])`; `project` and `answered`
  are the column, or `None` when the row has no such column; each other field is its column unchanged.
  `read`, `pending` and each `RETURNING *` use this one function.
- **No row from an UPDATE**: look the id up. Unknown: `NOT_FOUND`. Known: `NOT_PENDING` for `append`,
  `CHANGED` for `reply` and `dismiss`.
- **Ids** go through `well_formed` before they are bound; `terminal` and `project` too.
- **Failures**: `sqlite3.Error`, `OSError` and `ValueError` (a damaged `messages` value) become
  `DecisionError(f"Decision store {path}: {exc}")`.

### adapters/gitrepo.py

```python
PROJECT_TREE = "docs/dev/project-management"


@dataclass(frozen=True)
class Root:
    path: Path                               # real path
    kind: Literal["git", "tree", "folder"]


def project_root(folder: Path) -> Root: ...
```

- Real path of `folder` first. Then the first that fits: the Git top level (`git`); the nearest
  folder at or above, up to the root of the file system, with a `docs/dev/project-management` folder
  (`tree`); the folder itself (`folder`).
- Git: `subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=folder, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, stdin=DEVNULL, capture_output=True, timeout=5, check=False)`.
  Output as bytes: remove one line end at the end, `os.fsdecode`, then the real path. `OSError`,
  `subprocess.SubprocessError`, a non-zero exit or an empty output: not in a Git work tree.
- The folder test is `os.path.isdir`: `Path.is_dir` raises on a folder without search permission
  before Python 3.14.

### params/decision.py

Frozen dataclasses:

```python
AskParams(title: str, question: str, folder: Path | None, terminal: str | None)
AppendParams(request_id: str, text: str)
ReadParams(request_id: str)
WaitParams(request_id: str, seconds: str | int = 30)
PendingParams()
ReplyParams(request_id: str, revision: str | int, text: str)
DismissParams(request_id: str, revision: str | int)
```

`seconds` and `revision` take text or a number: the CLI gives text, the API of PRD 00288 gives
numbers, and the one rule for both is in the domain.

### commands/decision/decision.py

```python
class CommandAsk:      # __init__(params: AskParams, store: DecisionStore, find_root: Callable[[Path], Root])
class CommandAppend:   # __init__(params: AppendParams, store: DecisionStore)
class CommandRead:     # __init__(params: ReadParams, store: DecisionStore)
class CommandWait:     # __init__(params: WaitParams, store: DecisionStore)
class CommandPending:  # __init__(params: PendingParams, store: DecisionStore)
class CommandReply:    # __init__(params: ReplyParams, store: DecisionStore)
class CommandDismiss:  # __init__(params: DismissParams, store: DecisionStore)
```

- Each `execute() -> CommandResult`. Success: `metadata={"value": <the JSON value>}`: `{"id", "state": "pending"}` for ask, a
  list of `to_dict()` for pending, one `to_dict()` for the others. `DecisionError`:
  `CommandResult(success=False, error=str(exc))`.
- `CommandAsk`: `project` is `str(find_root(folder).path)`, or `None` when `folder` is `None`.
- `CommandWait`: `store.require_exists()`, then `require_wait_seconds`, then a loop: read; return when the
  state is not `pending` or the deadline (`time.monotonic()`) has passed; `time.sleep(0.5)`.

### dependencies.py

```python
def get_decision_store(settings: WaypointSettings) -> DecisionStore: ...   # DecisionStore(settings.decision_store_path)
def get_project_root() -> Callable[[Path], Root]: ...                      # gitrepo.project_root
```

Imports inside the functions, as in `src/tools/bim/dependencies.py`.

### adapters/cli.py

`waypoint` (group, `buvis_options(settings_class=WaypointSettings)`) with the group `decision` and its
commands `ask TITLE QUESTION`, `append ID TEXT`, `read ID`, `wait ID [SECONDS]`, `pending`,
`reply ID REVISION TEXT`, `dismiss ID REVISION`.

- **Success**: `json.dumps(value, ensure_ascii=False, separators=(",", ":"))` and a line end on stdout, exit 0.
  Written as UTF-8 bytes through `click.echo`, so the encoding of the terminal cannot break it.
- **Failure**: the sentence alone and a line end on stderr, exit 1, nothing on stdout.
- Both skip the console adapter. Rich would wrap the JSON, and the Herdr dialog shows the stderr text
  of the reference to the person as it is, so a marker in front of it would be a second difference.
  This is the fourth sanctioned exception in `AGENTS.md`, "Console methods".
- **A text may start with `-`** (a Markdown list), as with the reference: the seven commands have
  `context_settings={"ignore_unknown_options": True}`. Without it Click exits 2 with "No such option".
- A wrong number of arguments: Click's usage text, exit 2.
- `folder` is `Path.cwd()`, or `None` when the working folder is gone (`OSError`): the question is
  kept, without a project. `terminal` is `HC_TERMINAL_ID`, `None` when unset or empty.
- Command, params and dependency imports are inside the handlers.

### Differences from the reference (all are in the documentation)

1. A wrong number of arguments exits 2, not 1 (PRD).
2. `append`, `reply` and `dismiss` with an unknown id say `Request not found.` The reference says
   `Request is no longer pending.` or `The request changed. ...`. The PRD gives the sentence for an
   unknown id without exception, and PRD 00288 builds on it ("An unknown id is a failure of the
   command: 422 with `Request not found.`").
3. An error of SQLite or of the file system names the store file in front of the message.

## Data flow

1. `ask`: argv, `Path.cwd()` and `HC_TERMINAL_ID` -> `AskParams` -> `CommandAsk` -> `project_root` ->
   `DecisionStore.ask` -> one row (`pending`, revision 1) -> `{"id", "state"}` on stdout.
2. `wait`: every 500 ms a new read-only connection reads the row, until the state changes or the time is over.
3. `reply` (or the Herdr script on the same file): one `UPDATE` with id, revision and `pending` in its
   `WHERE` clause. The next read of `wait` sees `answered`.
4. The reference on a store with the new columns: its `INSERT` names its columns and its `SELECT *`
   passes the new ones through, so it works unchanged. Its replies leave `answered` null.

## Reuse inventory

- `buvis.pybase.configuration` `GlobalSettings`, `buvis_options`, `get_settings`: settings and CLI, as each tool.
- `buvis.pybase.result.CommandResult`: the outcome of each command.
- `tools/lib/scaffold.py`: the base of the tool. `tools/lib/check_tool_wiring.py`: the check of the wiring.
- `src/tools/engram/settings.py` (`data_dir` validator, `db_path` property): the pattern for a path setting and a derived path.
- `src/tools/bim/dependencies.py`: the shape of the composition root.
- `src/tools/bim/note_write_cli.py` (`_fail_json`, `_render_create_result`): the precedent for a JSON line past the console.
- `src/tools/postup/adapters/gitrepo.py` `_run`: the shape of a Git call with fixed arguments. Not
  imported: no import between tools.
- `$XDG_STATE_HOME` with the `~/.local/state` fallback is written again in each tool (sysup, klyreon,
  bim doc); the library has no helper. Four lines here; no new library helper for one more user.
- SQLite: nothing to reuse. `src/tools/engram/store.py` and `src/tools/bim/commands/doc/shared/state_db.py`
  are bound to their own schemas, and the second sets WAL, which would change a store that the reference opens.
- Greps tried: `sqlite3|busy_timeout|PRAGMA`, `show-toplevel|GIT_OPTIONAL_LOCKS|XDG_STATE_HOME|expanduser`,
  `click.echo|sys.stdout|sys.stderr`, `config_include_cwd`, `default_factory` over `src/`.

## Alternatives considered

1. **Chosen: domain, store, commands, CLI as separate modules.** The PRD names these modules, and
   PRD 00288 runs the same command classes from HTTP.
2. **Smallest: one `cli.py` with the SQL in the Click handlers** (about 150 lines, close to the
   reference). Rejected: PRD 00288 would write each action a second time, which the architecture
   document calls the defect to stop at. The extra size buys the second interface.
3. **Call the reference with `node` from Python.** No parity risk. Rejected: a second runtime for each
   call, the logic stays in the Herdr home, and the two new columns have no owner.
4. **One long transaction for each writing command (`BEGIN IMMEDIATE` ... `COMMIT`)**. Rejected: each
   change is one conditional statement and is atomic alone; the explicit transaction is needed only
   for the two new columns.

## Risks & edge cases

- **A difference in a rare rule** (trim set, length unit, number text, lone surrogates): each has a
  unit test, and the two-way test runs both programs on one store.
- **Lost or damaged store, and the way back.** The store is one file that two programs share. The
  documentation page has a section "Back up and restore": `sqlite3 <store> ".backup '<copy>'"` makes a
  consistent copy while the store is in use. To restore: stop every program that uses the store (the
  Herdr app, each agent that asks or waits); move `decisions.sqlite` and every file beside it whose name
  starts with `decisions.sqlite-` (a journal of a crash) together to another folder, because an old
  journal beside a restored file damages it; copy the backup to the store's path; check it with
  `sqlite3 <store> "PRAGMA integrity_check"`; start the programs. A copy from before the new columns is a valid store: the next writing command adds
  them again. `restores_store_from_backup` in `test_store.py` runs this path with
  `sqlite3.Connection.backup`. To go back to the reference alone, stop using waypoint: the two columns
  are nullable and the reference ignores them. `ALTER TABLE` runs in one transaction, so a crash leaves
  the old table or the new one.
- **Two first writers add the columns at the same time**: the second look under `BEGIN IMMEDIATE`.
- **A reader during a write**: the busy timeout of 5000 ms on each connection, as in the reference.
- **A file without the table** (a process killed between the file and the table): the reader reports
  SQLite's `no such table: requests` with the path, as the reference does; the next `ask` repairs it.
- **Tests that reach the person's real store**: an autouse fixture in `tests/tools/waypoint/conftest.py`
  sets `HOME` and `XDG_STATE_HOME` to a temporary folder and removes `BUVIS_CONFIG_DIR`,
  `HC_TERMINAL_ID` and each `BUVIS_WAYPOINT_*` variable.
- **Node behind a mise shim** needs the real `HOME`: a session fixture finds the real binary
  (`node -p process.execPath`) before the function fixture changes `HOME`.
- **Node 22.5 to 22.12 has `node:sqlite` only behind `--experimental-sqlite`**: the session fixture
  probes `require('node:sqlite')` without the flag, then with it, and uses what works.
- **Public repository**: the fixture script holds no private text. Test texts are the ones of the
  reference's own tests or invented.
- **Likely next changes**: PRD 00287 puts `serve-token` in `state_dir` (fits); PRD 00288 calls the
  command classes with JSON numbers (fits: `str | int`) and adds `describe` to `gitrepo.py`; PRD 00292
  uses `Root.kind` to choose the plan file (fits). Nothing here boxes them in. `Request.to_dict()`
  gives `project` as a path; PRD 00288 replaces it in its own answer.

## Test strategy outline

pytest classes, one file for each module. A name below in quotes is required by the PRD: the test is
`test_<name>`. The others are this design's additions.

- `test_settings.py`: "refuses_relative_store_path" (the message names `decision_store`); the same for
  `state_dir`; defaults with and without `XDG_STATE_HOME`; `~` expanded; an empty value refused; the
  store follows a `state_dir` that comes from YAML (through `ConfigResolver`, the trap above); the
  environment beats YAML.
- `domain/test_decisions.py`: "counts_length_in_utf16_units", "keeps_file_separator_that_js_trim_keeps",
  "refuses_control_characters", "refuses_title_with_line_feed"; each character of `JS_TRIM` trimmed and
  `\x1c` and `\x85` kept; the limit at 120/121 and 8000/8001 units with an astral character; lone
  surrogates; a table of number texts for the revision and the seconds.
- `adapters/test_store.py`: "ask_creates_private_store" (modes with `stat`, POSIX only),
  "adds_new_columns_to_reference_store", "reads_store_without_new_columns",
  "refuses_reply_for_old_revision", "refuses_append_after_answer", "pending_is_oldest_first"; a refused
  first `ask` leaves an empty store without a row, and `append` then says `Request not found.`; a
  `reply` with an invalid revision or an empty text on a reference store adds no column, and one with
  an old revision changes no row (it may add the columns); the whole record that `reply` and `dismiss`
  give, and the same record from `read`; `restores_store_from_backup`: eight-column store with rows,
  backup, `reply` on the original, a file `decisions.sqlite-journal` beside it, all `decisions.sqlite*`
  moved away, the backup copied to the path, `PRAGMA integrity_check` gives `ok`, `pending` and `read`
  give the first records, a new `reply` works; `pending` leaves the bytes of a reference store unchanged; `answered` set by
  reply and by dismiss; an unknown id for each command; no file for each command; a stale reply leaves
  the row unchanged; a revision of `2**53` refused; a damaged file gives a `DecisionError` with the
  path; `PRAGMA busy_timeout` is 5000. The reference store is made in the test with the reference's
  own `CREATE TABLE`, so these tests need no Node.
- `adapters/test_gitrepo.py`: "gives_worktree_root", "gives_folder_with_project_tree_above_outside_git",
  "two_folders_below_one_tree_give_one_root", "gives_folder_itself_without_git_and_tree",
  "missing_git_is_the_case_outside_git". A real `git init` in `tmp_path`, and a linked worktree for the first.
- `commands/test_decision.py`: "wait_returns_when_answered", "wait_returns_pending_at_deadline",
  "ask_records_project_and_terminal". A real store in `tmp_path`; `time.sleep` and `time.monotonic` of
  the module replaced, so that no test waits.
- `adapters/test_cli_decision.py`: "prints_one_json_line", "rule_error_exits_1_on_stderr",
  "pending_without_store_prints_empty_list"; a text that starts with `-`; a wrong number of arguments
  exits 2; non-ASCII text is in the output as it is; the sentence on stderr has no marker and stdout is
  empty; `--help` and `--version` exit 0.
- `adapters/test_store_reference.py`: "waypoint_answers_request_of_reference",
  "reference_answers_request_of_waypoint", "reference_reads_store_after_waypoint_added_columns",
  "agent_retrieves_its_reply_by_id", "follow_up_prevents_resolving_a_stale_view". Its rules:
  - **Premise**: `~/.config/herdr-app/bin/decision-inbox.mjs` exists when the task starts. When it is
    missing, skip the whole task, report it, and write no stand-in for the script.
  - `tests/tools/waypoint/fixtures/reference/decision-inbox.mjs` is a byte copy of that file below one
    comment line that names its source.
  - Both programs run as subprocesses on one file. The reference has its path fixed in its code, so
    the test sets `XDG_STATE_HOME=<tmp>` and
    `BUVIS_WAYPOINT_DECISION_STORE=<tmp>/herdr-app/decisions.sqlite`.
  - The last two tests run the steps of the two tests of
    `~/.config/herdr-app/tests/decision-inbox.test.mjs` on waypoint, in their order. The docstring of
    each is the name of the reference's test: "an agent retrieves its reply by ID after the user acts"
    and "a follow-up keeps the thread and prevents resolving a stale view". In the first, `wait` runs
    in its own process while `reply` is sent.
  - Without a usable Node (22.5 or later): skip. With the environment variable `WAYPOINT_REFERENCE=1`:
    fail, so that the task cannot pass by a skip. Acceptance:
    `WAYPOINT_REFERENCE=1 uv run pytest tests/tools/waypoint/adapters/test_store_reference.py`.

Gate: `uv run pytest -m waypoint`, `uv run mypy src/tools/waypoint`, `uv run ruff check` and
`uv run ruff format --check` on both folders, `uv run python tools/lib/check_tool_wiring.py`, `uv run pytest tests/dev`.

## Review log

Dispatch 1 found no cardinal sin and one blocker: the required test names and the rules of the
reference test were only in the PRD. Fixed: both are written out in `## Test strategy outline`.
Non-blockers and the question, each with what the tasks must do:

- non-blocker 1.1: the path validator also gets `None` (defaults are validated), and
  `os.path.expanduser(None)` raises a `TypeError` that pydantic does not catch. Task: mode `after`, return `None` unchanged.
- non-blocker 1.2: `_whole_number` needs a pinned algorithm (`float("1_0")`, `int(inf)` and Unicode
  digits differ from JavaScript). Task: ASCII-only patterns, `[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?`
  through `float()` with `is_integer()`, and the `0x`, `0o`, `0b` forms without a sign; these texts are in the test table.
- non-blocker 1.3: a text that is exactly `--help`, `--` or `--update` is still an option. Task: document
  `waypoint decision ask -- TITLE QUESTION` as difference 4, with one CLI test for the `--` form.
- non-blocker 1.4: the order in `ask` was not stated. Task: connect, `CREATE TABLE IF NOT EXISTS`, compare the columns, insert.
- non-blocker 1.5: `README.md` has the count of CLIs four times (lines 14, 23, 70, 90) and it is stale
  (18 scripts, 16 written; `klyreon` and `postup` are not in its lists). Task: count the entries of `[project.scripts]` and write that number.
- non-blocker 1.6: the way back for the changed table. The two columns are nullable and the reference
  ignores them, so to go back is to stop using waypoint; `ALTER TABLE requests DROP COLUMN` removes them if wanted.
- question 1.7: with the defaults, waypoint and Herdr do not share a store (PRD, D5). Task: the
  documentation says that sharing needs `decision_store: ~/.local/state/herdr-app/decisions.sqlite` in `buvis-waypoint.yaml`.

dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 6, question 1

Dispatch 2 found one cardinal sin and two blockers. Its shell did not start, so it judged from the text.
Fixed:

- cardinal-sin: no backup and tested restore. `## Risks & edge cases` now has the procedure for the
  documentation and the test `restores_store_from_backup`.
- blocker: the design checked the texts of `ask` before it made the store; the reference makes it
  first (`decision-inbox.mjs` `run`, `openInbox` before `requireText`). The order is now the reference's.
- blocker: the bound values of `reply` and `dismiss`, the query of `read` and the row decoder were not
  written out. They are now in `### adapters/store.py`.

Non-blockers and the question, each with what the tasks must do:

- non-blocker 2.1: Click takes `--` and `--help` also between the arguments. Task: with 1.3, one
  documented form for each command that takes a text (`-- ` before the arguments), and one test of it.
- non-blocker 2.2: `RETURNING` needs SQLite 3.35. Task: one line in the documentation. No check in the
  code: an older SQLite gives a `DecisionError` with SQLite's own message.
- non-blocker 2.3: the pattern of 1.2 has two repetitions that overlap. Task: use
  `[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?` with `fullmatch`.
- non-blocker 2.4: the reason given for `fetchall()` was wrong for one row. Corrected in the text.
- non-blocker 2.5: the umask of the caller can remove more bits from 0700 and 0600. No task: it can
  only make the modes narrower, and an umask that takes the owner's own bits is not in use.
- non-blocker 2.6: an inherited `GIT_DIR` or `GIT_WORK_TREE` (a Git hook, a bare dotfiles repository)
  gives the root of another project. Task: remove both from the environment of the Git call, with one test.
- non-blocker 2.7: the path of 1.7 depends on `XDG_STATE_HOME`. Task: the documentation gives the path
  for both cases (`$XDG_STATE_HOME/herdr-app/decisions.sqlite`, else `~/.local/state/herdr-app/decisions.sqlite`).
- question 2.8: which layer lets the environment win over YAML? `ConfigResolver._merge_overrides`
  leaves out each YAML key that `_env_set_fields` names (read 2026-12-27). Task: none beyond the test
  "the environment beats YAML" in `test_settings.py`.

dispatch 2 (codex): cardinal-sin 1, blocker 2, non-blocker 7, question 1

Dispatch 3 confirmed the three fixes of dispatch 2 and found two blockers in their new text. Fixed after
the last dispatch, so no reviewer has read these two changes:

- blocker: the restore steps copied the backup over a store that an agent could still write, and left a
  journal beside it. The steps now stop every program, move the store and its journals away together,
  and check the copy.
- blocker: "a refused command does not change the table" contradicted the order (columns before the
  statement). The guarantee is now only for a refusal by a rule, and the test says the same.

- non-blocker 3.1: the row decoder reads columns by name. Task: `connection.row_factory = sqlite3.Row`
  on each connection, and `row.keys()` for the two optional columns.
- non-blocker 3.2: `wait` checks the seconds before it opens the store, the reference after. No task:
  the results differ only when the store's path cannot be opened and the seconds are wrong too.

dispatch 3 (codex): cardinal-sin 0, blocker 2, non-blocker 2, question 0
