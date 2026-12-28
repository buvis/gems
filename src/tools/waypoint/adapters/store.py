"""SQLite store of the decision requests."""

from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager, suppress
from typing import TYPE_CHECKING

from waypoint.domain.decisions import (
    CHANGED,
    NOT_FOUND,
    NOT_PENDING,
    TEXT_LIMIT,
    DecisionError,
    Request,
    require_revision,
    require_text,
    require_title,
    well_formed,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS requests (
    id TEXT PRIMARY KEY,
    terminal TEXT,
    title TEXT NOT NULL,
    messages TEXT NOT NULL,
    created INTEGER NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    state TEXT NOT NULL DEFAULT 'pending',
    reply TEXT,
    project TEXT,
    answered INTEGER
)
"""
_NEW_COLUMNS = {"project": "TEXT", "answered": "INTEGER"}


class DecisionStore:
    """The decision requests in one SQLite file, which other programs can open at the same time."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def require_exists(self) -> None:
        """Raise ``DecisionError`` when there is no store file."""
        if not os.path.exists(self._path):
            raise DecisionError(NOT_FOUND)

    def ask(self, title: str, question: str, *, terminal: str | None, project: str | None) -> str:
        """Store a new pending request, make the store when there is none, and return the new id."""
        with self._connect("rw", create=True) as connection:
            connection.execute(_CREATE_TABLE)
            title = require_title(title)
            question = require_text(question, "Question", TEXT_LIMIT)
            _add_new_columns(connection)
            request_id = str(uuid.uuid4())
            connection.execute(
                "INSERT INTO requests (id, terminal, title, messages, created, project) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    request_id,
                    None if terminal is None else well_formed(terminal),
                    title,
                    json.dumps([question], ensure_ascii=False, separators=(",", ":")),
                    _now(),
                    None if project is None else well_formed(project),
                ),
            )
            return request_id

    def append(self, request_id: str, text: str) -> Request:
        """Add a follow-up to a pending request and return the changed request."""
        self.require_exists()
        with self._connect("rw") as connection:
            text = require_text(text, "Follow-up", TEXT_LIMIT)
            _add_new_columns(connection)
            request_id = well_formed(request_id)
            rows = connection.execute(
                "UPDATE requests SET messages = json_insert(messages, '$[#]', ?), revision = revision + 1 "
                "WHERE id = ? AND state = 'pending' RETURNING *",
                (text, request_id),
            ).fetchall()
            if not rows:
                _find(connection, request_id)
                raise DecisionError(NOT_PENDING)
            return _to_request(rows[0])

    def read(self, request_id: str) -> Request:
        """Return one request in any state."""
        self.require_exists()
        with self._connect("ro") as connection:
            return _to_request(_find(connection, well_formed(request_id)))

    def pending(self) -> list[Request]:
        """Return the pending requests, oldest first."""
        if not os.path.exists(self._path):
            return []
        with self._connect("ro") as connection:
            rows = connection.execute("SELECT * FROM requests WHERE state = 'pending' ORDER BY created, rowid")
            return [_to_request(row) for row in rows]

    def reply(self, request_id: str, revision: str | int, text: str) -> Request:
        """Answer a pending request at the given revision and return it."""
        self.require_exists()
        with self._connect("rw") as connection:
            revision = require_revision(revision)
            text = require_text(text, "Reply", TEXT_LIMIT)
            return _resolve(connection, request_id, revision, "answered", text)

    def dismiss(self, request_id: str, revision: str | int) -> Request:
        """Dismiss a pending request at the given revision and return it."""
        self.require_exists()
        with self._connect("rw") as connection:
            return _resolve(connection, request_id, require_revision(revision), "dismissed", None)

    @contextmanager
    def _connect(self, mode: str, *, create: bool = False) -> Iterator[sqlite3.Connection]:
        """Open a connection for one call; each failure becomes a ``DecisionError`` with the path."""
        try:
            if create:
                self._create_file()
            uri = f"{self._path.as_uri()}?mode={mode}"
            with closing(sqlite3.connect(uri, uri=True, timeout=5.0, isolation_level=None)) as connection:
                connection.row_factory = sqlite3.Row
                yield connection
        except (sqlite3.Error, OSError, ValueError) as exc:
            raise DecisionError(f"Decision store {self._path}: {exc}") from exc

    def _create_file(self) -> None:
        # One by one: mkdir(parents=True) gives the parents the default mode, not 0o700.
        missing = [folder for folder in self._path.parents if not folder.exists()]
        for folder in reversed(missing):
            folder.mkdir(mode=0o700, exist_ok=True)
        # O_EXCL never opens an existing store: closing a second descriptor of it would drop
        # the POSIX locks that SQLite holds in this process. It does not follow a link either,
        # so a link to a file that does not exist yet needs the path of that file.
        with suppress(FileExistsError):
            os.close(os.open(os.path.realpath(self._path), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600))


def _now() -> int:
    return time.time_ns() // 1_000_000


def _missing_columns(connection: sqlite3.Connection) -> list[str]:
    present = {row["name"] for row in connection.execute("PRAGMA table_info(requests)")}
    return [name for name in _NEW_COLUMNS if name not in present]


def _add_new_columns(connection: sqlite3.Connection) -> None:
    if not _missing_columns(connection):
        return
    # The connection as a context manager commits, or rolls back on each exception.
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        # Look again under the write lock: another first writer can have added the columns.
        for name in _missing_columns(connection):
            connection.execute(f"ALTER TABLE requests ADD COLUMN {name} {_NEW_COLUMNS[name]}")


def _find(connection: sqlite3.Connection, request_id: str) -> sqlite3.Row:
    rows: list[sqlite3.Row] = connection.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchall()
    if not rows:
        raise DecisionError(NOT_FOUND)
    return rows[0]


def _resolve(connection: sqlite3.Connection, request_id: str, revision: int, state: str, reply: str | None) -> Request:
    _add_new_columns(connection)
    request_id = well_formed(request_id)
    rows = connection.execute(
        "UPDATE requests SET state = ?, reply = ?, answered = ? "
        "WHERE id = ? AND revision = ? AND state = 'pending' RETURNING *",
        (state, reply, _now(), request_id, revision),
    ).fetchall()
    if not rows:
        _find(connection, request_id)
        raise DecisionError(CHANGED)
    return _to_request(rows[0])


def _to_request(row: sqlite3.Row) -> Request:
    columns = row.keys()
    return Request(
        id=row["id"],
        terminal=row["terminal"],
        title=row["title"],
        messages=json.loads(row["messages"]),
        created=row["created"],
        revision=row["revision"],
        state=row["state"],
        reply=row["reply"],
        project=row["project"] if "project" in columns else None,
        answered=row["answered"] if "answered" in columns else None,
    )
