from __future__ import annotations

import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import closing, contextmanager

import pytest
from waypoint.adapters.store import DecisionStore
from waypoint.domain.decisions import CHANGED, NOT_FOUND, NOT_PENDING, DecisionError, Request

REFERENCE_TABLE = (
    "CREATE TABLE IF NOT EXISTS requests (id TEXT PRIMARY KEY, terminal TEXT, title TEXT NOT NULL, "
    "messages TEXT NOT NULL, created INTEGER NOT NULL, revision INTEGER NOT NULL DEFAULT 1, "
    "state TEXT NOT NULL DEFAULT 'pending', reply TEXT)"
)
REFERENCE_COLUMNS = ["id", "terminal", "title", "messages", "created", "revision", "state", "reply"]
ALL_COLUMNS = [*REFERENCE_COLUMNS, "project", "answered"]

BAD_REVISION = "Invalid request revision."
BAD_REPLY = "Reply must contain 1 to 8000 characters of plain text."
BAD_FOLLOW_UP = "Follow-up must contain 1 to 8000 characters of plain text."
BAD_QUESTION = "Question must contain 1 to 8000 characters of plain text."
BAD_TITLE = "Title must contain 1 to 120 characters of plain text."
LONG_TITLE_LINE = "Title must fit on one line."

BLUE = {
    "id": "6f1c2d3e-0a1b-4c2d-8e3f-a1b2c3d4e5f6",
    "terminal": "term-1",
    "title": "Colour",
    "messages": '["Blue or green?"]',
    "created": 2000,
    "revision": 1,
    "state": "pending",
    "reply": None,
}
SIZE = {
    "id": "0b9a8c7d-1e2f-4a3b-9c4d-f6e5d4c3b2a1",
    "terminal": None,
    "title": "Größe",
    "messages": '["Klein?","Oder groß? 日本 😀"]',
    "created": 1000,
    "revision": 3,
    "state": "pending",
    "reply": None,
}
DONE = {
    "id": "c3d4e5f6-2a3b-4c5d-a6e7-0123456789ab",
    "terminal": "term-3",
    "title": "Lunch",
    "messages": '["Soup?"]',
    "created": 500,
    "revision": 2,
    "state": "answered",
    "reply": "Yes, soup",
}
ROWS = [BLUE, SIZE, DONE]
UNKNOWN_ID = "11111111-2222-4333-8444-555555555555"

# Each command that changes the store, in a form that the store with ROWS accepts.
WRITES = {
    "ask": lambda store: store.ask("Shape", "Round?", terminal="term-9", project="project-9"),
    "append": lambda store: store.append(BLUE["id"], "Or red?"),
    "reply": lambda store: store.reply(BLUE["id"], 1, "Blue"),
    "dismiss": lambda store: store.dismiss(BLUE["id"], 1),
}
# Each command that takes the id of a request.
ID_COMMANDS = {
    "append": lambda store, request_id: store.append(request_id, "Or red?"),
    "read": lambda store, request_id: store.read(request_id),
    "reply": lambda store, request_id: store.reply(request_id, 1, "Blue"),
    "dismiss": lambda store, request_id: store.dismiss(request_id, 1),
}
ALL_COMMANDS = {**WRITES, "read": lambda store: store.read(BLUE["id"]), "pending": lambda store: store.pending()}
EVERY_CALL = {**ALL_COMMANDS, "require_exists": lambda store: store.require_exists()}

each_write = pytest.mark.parametrize("write", list(WRITES.values()), ids=list(WRITES))
each_id_command = pytest.mark.parametrize("command", list(ID_COMMANDS.values()), ids=list(ID_COMMANDS))
each_command = pytest.mark.parametrize("command", list(ALL_COMMANDS.values()), ids=list(ALL_COMMANDS))
posix_only = pytest.mark.skipif(os.name != "posix", reason="POSIX file modes and locks")


def run_sql(path, sql, values=()):
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(sql, values).fetchall()]


def make_reference_store(path, rows):
    run_sql(path, REFERENCE_TABLE)
    for row in rows:
        run_sql(path, "INSERT INTO requests VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [row[name] for name in REFERENCE_COLUMNS])
    return path


def stored_rows(path):
    return run_sql(path, "SELECT * FROM requests ORDER BY rowid")


def reference_part(path):
    return [{name: row[name] for name in REFERENCE_COLUMNS} for row in stored_rows(path)]


def column_names(path):
    return [column["name"] for column in run_sql(path, "PRAGMA table_info(requests)")]


def record(row, **changes):
    values = {**row, "messages": json.loads(row["messages"]), "project": None, "answered": None}
    return Request(**{**values, **changes})


def refusal(call):
    with pytest.raises(DecisionError) as caught:
        call()
    return str(caught.value)


def set_clock(monkeypatch, milliseconds):
    # The rest below one millisecond must be cut off, not rounded up.
    monkeypatch.setattr(time, "time_ns", lambda: milliseconds * 1_000_000 + 999_999)


def file_mode(path):
    return stat.S_IMODE(path.stat().st_mode)


@contextmanager
def write_lock(path):
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        yield
        connection.execute("ROLLBACK")


def run_at_once(path, *calls):
    """Start the calls while another connection holds the write lock; give each record or refusal."""

    def run(call):
        try:
            return call(DecisionStore(path))
        except DecisionError as error:
            return str(error)

    with ThreadPoolExecutor(len(calls)) as pool:
        with write_lock(path):
            waiting = [pool.submit(run, call) for call in calls]
            wait(waiting, timeout=0.15)
        return [future.result() for future in waiting]


@contextmanager
def watched_connections(busy_timeout=None):
    """Collect each new connection, its first busy timeout and the statements that the store runs on it."""
    connect = sqlite3.connect
    seen = []

    def watch(*args, **kwargs):
        connection = connect(*args, **kwargs)
        timeout = connection.execute("PRAGMA busy_timeout").fetchone()[0]
        if busy_timeout is not None:
            connection.execute(f"PRAGMA busy_timeout = {busy_timeout}").fetchall()
        statements = []
        connection.set_trace_callback(statements.append)
        seen.append({"connection": connection, "timeout": timeout, "statements": statements})
        return connection

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sqlite3, "connect", watch)
        yield seen


def statements_with(seen, word):
    return [statement for watched in seen for statement in watched["statements"] if word in statement.lower()]


@pytest.fixture
def path(tmp_path):
    return tmp_path / "decisions.sqlite"


@pytest.fixture
def reference(path):
    """A store as the reference makes it, with two pending requests and an answered one."""
    return make_reference_store(path, ROWS)


@pytest.fixture(params=[[], ["project TEXT", "answered INTEGER"]], ids=["old table", "new table"])
def old_or_new_store(request, reference):
    for column in request.param:
        run_sql(reference, f"ALTER TABLE requests ADD COLUMN {column}")
    return reference


class TestAsk:
    @posix_only
    def test_ask_creates_private_store(self, tmp_path):
        existing = tmp_path / "existing"
        existing.mkdir()
        existing.chmod(0o755)
        store = existing / "one" / "two" / "decisions.sqlite"

        previous = os.umask(0)
        try:
            DecisionStore(store).ask("Colour", "Blue?", terminal=None, project=None)
        finally:
            umask_after = os.umask(previous)

        assert file_mode(existing / "one") == 0o700
        assert file_mode(existing / "one" / "two") == 0o700
        assert file_mode(store) == 0o600
        assert file_mode(existing) == 0o755
        assert umask_after == 0

    @posix_only
    @pytest.mark.parametrize(("folder_mode", "store_mode"), [(0o755, 0o644), (0o750, 0o640)])
    def test_ask_keeps_the_modes_of_an_existing_folder_and_store(self, tmp_path, folder_mode, store_mode):
        folder = tmp_path / "existing"
        folder.mkdir()
        store = make_reference_store(folder / "decisions.sqlite", ROWS)
        folder.chmod(folder_mode)
        store.chmod(store_mode)

        DecisionStore(store).ask("Shape", "Round?", terminal=None, project=None)

        assert (file_mode(folder), file_mode(store)) == (folder_mode, store_mode)
        assert len(stored_rows(store)) == len(ROWS) + 1

    def test_new_table_is_the_reference_table_and_two_columns(self, tmp_path, path):
        reference = make_reference_store(tmp_path / "reference.sqlite", [])

        DecisionStore(path).ask("Colour", "Blue?", terminal=None, project=None)

        columns = run_sql(path, "PRAGMA table_info(requests)")
        assert columns[:8] == run_sql(reference, "PRAGMA table_info(requests)")
        assert [(column["name"], column["type"]) for column in columns[8:]] == [
            ("project", "TEXT"),
            ("answered", "INTEGER"),
        ]
        assert [(column["notnull"], column["dflt_value"]) for column in columns[8:]] == [(0, None), (0, None)]

    def test_ask_stores_the_whole_request(self, path, monkeypatch):
        store = DecisionStore(path)
        set_clock(monkeypatch, 1_800_000_000_123)
        first = store.ask(" Farbe\n", ' Blau "oder"\ngrün? 日本 😀 ', terminal="term-1", project="project-1")
        set_clock(monkeypatch, 1_800_000_000_456)
        second = store.ask("Size", '["Big"]', terminal=None, project=None)

        assert first != second
        assert [(str(uuid.UUID(value)), uuid.UUID(value).version) for value in (first, second)] == [
            (first, 4),
            (second, 4),
        ]
        shared = {"revision": 1, "state": "pending", "reply": None, "answered": None}
        assert stored_rows(path) == [
            {
                "id": first,
                "terminal": "term-1",
                "title": "Farbe",
                "messages": r'["Blau \"oder\"\ngrün? 日本 😀"]',
                "created": 1_800_000_000_123,
                "project": "project-1",
                **shared,
            },
            {
                "id": second,
                "terminal": None,
                "title": "Size",
                "messages": r'["[\"Big\"]"]',
                "created": 1_800_000_000_456,
                "project": None,
                **shared,
            },
        ]
        assert store.read(first).messages == ['Blau "oder"\ngrün? 日本 😀']
        assert [request.id for request in store.pending()] == [first, second]

    def test_refused_first_ask_leaves_an_empty_store(self, path):
        store = DecisionStore(path)

        assert refusal(lambda: store.ask("", "Blue?", terminal=None, project=None)) == BAD_TITLE

        assert stored_rows(path) == []
        assert store.pending() == []
        assert refusal(lambda: store.append(UNKNOWN_ID, "Or red?")) == NOT_FOUND

    def test_ask_makes_the_table_in_an_empty_file(self, path):
        path.touch()
        store = DecisionStore(path)

        request_id = store.ask("Colour", "Blue?", terminal=None, project=None)

        assert store.read(request_id).messages == ["Blue?"]
        assert [request.id for request in store.pending()] == [request_id]

    def test_lone_surrogates_become_replacement_characters(self, path):
        store = DecisionStore(path)

        request_id = store.ask("T\ud800x", "Q\udfff \ud83d\ude00", terminal="t\udc00", project="p\ud800")

        assert store.read(request_id).messages == ["Q\ufffd 😀"]
        row = stored_rows(path)[0]
        assert (row["title"], row["terminal"], row["project"]) == ("T\ufffdx", "t\ufffd", "p\ufffd")


class TestReferenceStore:
    @each_write
    def test_adds_new_columns_to_reference_store(self, reference, write):
        before = run_sql(reference, "PRAGMA table_info(requests)")

        write(DecisionStore(reference))

        after = run_sql(reference, "PRAGMA table_info(requests)")
        assert after[:8] == before
        assert [(column["name"], column["type"]) for column in after[8:]] == [
            ("project", "TEXT"),
            ("answered", "INTEGER"),
        ]
        assert reference_part(reference)[1:3] == [SIZE, DONE]
        assert [(row["project"], row["answered"]) for row in stored_rows(reference)[1:3]] == [(None, None)] * 2

    @each_write
    @pytest.mark.parametrize(("present", "missing"), [("project TEXT", "answered"), ("answered INTEGER", "project")])
    def test_adds_only_the_column_that_is_missing(self, reference, write, present, missing):
        run_sql(reference, f"ALTER TABLE requests ADD COLUMN {present}")

        write(DecisionStore(reference))

        assert column_names(reference) == [*REFERENCE_COLUMNS, present.split()[0], missing]

    def test_finds_the_new_columns_by_name_in_the_other_order(self, reference, monkeypatch):
        run_sql(reference, "ALTER TABLE requests ADD COLUMN answered INTEGER")
        store = DecisionStore(reference)
        set_clock(monkeypatch, now := 1_800_000_000_123)

        shape = store.ask("Shape", "Round?", terminal=None, project="project-9")

        assert column_names(reference)[8:] == ["answered", "project"]
        row = stored_rows(reference)[-1]
        assert (row["id"], row["project"], row["answered"]) == (shape, "project-9", None)
        asked = store.read(shape)
        assert (asked.project, asked.answered) == ("project-9", None)
        assert store.pending() == [record(SIZE), record(BLUE), asked]
        assert store.append(shape, "Or square?").project == "project-9"
        assert store.reply(BLUE["id"], 1, "Blue") == record(BLUE, state="answered", reply="Blue", answered=now)
        dismissed = store.dismiss(shape, 2)
        assert (dismissed.project, dismissed.answered) == ("project-9", now)
        assert store.read(shape) == dismissed

    def test_reads_store_without_new_columns(self, reference):
        store = DecisionStore(reference)
        before = reference.read_bytes()

        assert [store.read(row["id"]) for row in ROWS] == [record(row) for row in ROWS]
        assert store.pending() == [record(SIZE), record(BLUE)]

        assert reference.read_bytes() == before
        assert column_names(reference) == REFERENCE_COLUMNS

    def test_reads_the_new_columns_when_they_are_there(self, reference):
        run_sql(reference, "ALTER TABLE requests ADD COLUMN project TEXT")
        run_sql(reference, "ALTER TABLE requests ADD COLUMN answered INTEGER")
        run_sql(reference, "UPDATE requests SET project = 'p-' || title, answered = created + 7")
        store = DecisionStore(reference)

        assert store.read(DONE["id"]) == record(DONE, project="p-Lunch", answered=507)
        assert store.pending() == [
            record(SIZE, project="p-Größe", answered=1007),
            record(BLUE, project="p-Colour", answered=2007),
        ]

    def test_two_first_writers_add_each_column_once(self, reference):
        with ThreadPoolExecutor(2) as pool:
            with write_lock(reference):
                # Both writers see the old table, then wait for the lock.
                blue = pool.submit(DecisionStore(reference).append, BLUE["id"], "Or red?")
                size = pool.submit(DecisionStore(reference).reply, SIZE["id"], 3, "Klein")
                time.sleep(0.15)
            assert blue.result().messages == ["Blue or green?", "Or red?"]
            assert size.result().reply == "Klein"

        assert column_names(reference)[:8] == REFERENCE_COLUMNS
        assert sorted(column_names(reference)[8:]) == ["answered", "project"]
        assert [(row["revision"], row["state"]) for row in reference_part(reference)[:2]] == [
            (2, "pending"),
            (3, "answered"),
        ]

    def test_keeps_two_follow_ups_at_the_same_time(self, old_or_new_store):
        follow_ups = [lambda s: s.append(BLUE["id"], "Or red?"), lambda s: s.append(BLUE["id"], "Or pink?")]
        run_at_once(old_or_new_store, *follow_ups)

        stored = DecisionStore(old_or_new_store).read(BLUE["id"])
        assert stored.messages[0] == "Blue or green?"
        assert sorted(stored.messages[1:]) == ["Or pink?", "Or red?"]
        assert stored.revision == 3

    @pytest.mark.parametrize(
        "calls",
        [
            [lambda s: s.reply(BLUE["id"], 1, "Blue"), lambda s: s.reply(BLUE["id"], 1, "Green")],
            [lambda s: s.dismiss(BLUE["id"], 1), lambda s: s.dismiss(BLUE["id"], 1)],
        ],
        ids=["reply", "dismiss"],
    )
    def test_resolves_a_request_once_for_two_at_the_same_time(self, old_or_new_store, calls):
        outcomes = run_at_once(old_or_new_store, *calls)

        # One call gives the record that is stored, the other is refused.
        stored = DecisionStore(old_or_new_store).read(BLUE["id"])
        assert outcomes in ([stored, CHANGED], [CHANGED, stored])

    def test_restores_store_from_backup(self, tmp_path, reference):
        backup = tmp_path / "backup.sqlite"
        shutil.copyfile(reference, backup)
        DecisionStore(reference).reply(BLUE["id"], 1, "Blue")
        (tmp_path / "decisions.sqlite-journal").write_bytes(b"left over")

        moved = tmp_path / "moved"
        moved.mkdir()
        for file in list(tmp_path.glob("decisions.sqlite*")):
            file.rename(moved / file.name)
        shutil.copyfile(backup, reference)

        store = DecisionStore(reference)
        assert run_sql(reference, "PRAGMA integrity_check") == [{"integrity_check": "ok"}]
        assert store.pending() == [record(SIZE), record(BLUE)]
        assert [store.read(row["id"]) for row in ROWS] == [record(row) for row in ROWS]
        assert store.reply(BLUE["id"], 1, "Green").reply == "Green"
        assert store.read(BLUE["id"]).reply == "Green"


class TestAppend:
    def test_append_adds_a_message_at_the_end(self, reference):
        store = DecisionStore(reference)

        first = store.append(SIZE["id"], ' Oder "mittel" für 日本 😀?\n')
        second = store.append(SIZE["id"], '["x"]')

        messages = ["Klein?", "Oder groß? 日本 😀", 'Oder "mittel" für 日本 😀?']
        assert first == record(SIZE, messages=messages, revision=4)
        assert second == record(SIZE, messages=[*messages, '["x"]'], revision=5)
        assert store.read(SIZE["id"]) == second
        rows = reference_part(reference)
        assert rows[1]["messages"] == (r'["Klein?","Oder groß? 日本 😀","Oder \"mittel\" für 日本 😀?","[\"x\"]"]')
        assert [rows[0], rows[2]] == [BLUE, DONE]

    @pytest.mark.parametrize(
        "resolve",
        [lambda store: store.reply(BLUE["id"], 1, "Blue"), lambda store: store.dismiss(BLUE["id"], 1)],
        ids=["reply", "dismiss"],
    )
    def test_refuses_append_after_answer(self, reference, resolve):
        store = DecisionStore(reference)
        resolve(store)
        before = stored_rows(reference)

        assert refusal(lambda: store.append(BLUE["id"], "Or red?")) == NOT_PENDING

        assert stored_rows(reference) == before
        assert store.append(SIZE["id"], "Or red?").revision == 4


class TestResolve:
    @pytest.mark.parametrize(
        ("row", "revision", "text", "reply", "now"),
        [
            (BLUE, 1, " Blue\n", "Blue", 1_800_000_000_123),
            (SIZE, " 3 ", 'Groß "日本"\n😀', 'Groß "日本"\n😀', 1_900_000_000_456),
        ],
        ids=["blue", "size"],
    )
    def test_reply_gives_and_stores_the_whole_record(self, reference, monkeypatch, row, revision, text, reply, now):
        store = DecisionStore(reference)
        set_clock(monkeypatch, now)

        answered = store.reply(row["id"], revision, text)

        assert answered == record(row, state="answered", reply=reply, answered=now)
        assert store.read(row["id"]) == answered
        others = [other for other in ROWS if other is not row]
        assert [stored for stored in reference_part(reference) if stored["id"] != row["id"]] == others
        assert row["id"] not in [request.id for request in store.pending()]

    @pytest.mark.parametrize(
        ("row", "revision", "now"), [(BLUE, "1", 1_800_000_000_123), (SIZE, 3, 1_900_000_000_456)], ids=["blue", "size"]
    )
    def test_dismiss_gives_and_stores_the_whole_record(self, reference, monkeypatch, row, revision, now):
        store = DecisionStore(reference)
        set_clock(monkeypatch, now)

        dismissed = store.dismiss(row["id"], revision)

        assert dismissed == record(row, state="dismissed", reply=None, answered=now)
        assert store.read(row["id"]) == dismissed
        others = [other for other in ROWS if other is not row]
        assert [stored for stored in reference_part(reference) if stored["id"] != row["id"]] == others
        assert row["id"] not in [request.id for request in store.pending()]

    @pytest.mark.parametrize("revision", [1, 2, 4, 13, 2**53 - 1])
    def test_refuses_reply_for_old_revision(self, reference, revision):
        store = DecisionStore(reference)

        assert refusal(lambda: store.reply(SIZE["id"], revision, "Klein")) == CHANGED
        assert refusal(lambda: store.dismiss(SIZE["id"], revision)) == CHANGED

        assert reference_part(reference) == ROWS
        assert store.read(SIZE["id"]) == record(SIZE)
        assert store.reply(SIZE["id"], 3, "Klein").state == "answered"

    def test_refuses_the_revision_from_before_a_follow_up(self, reference):
        store = DecisionStore(reference)
        store.append(BLUE["id"], "Or red?")

        assert refusal(lambda: store.reply(BLUE["id"], 1, "Blue")) == CHANGED
        assert store.reply(BLUE["id"], 2, "Red").reply == "Red"

    def test_refuses_to_resolve_an_answered_request_again(self, reference):
        store = DecisionStore(reference)

        assert refusal(lambda: store.reply(DONE["id"], 2, "No")) == CHANGED
        assert refusal(lambda: store.dismiss(DONE["id"], 2)) == CHANGED

        assert store.read(DONE["id"]) == record(DONE)

    def test_refuses_to_resolve_a_dismissed_request_again(self, reference):
        store = DecisionStore(reference)
        store.dismiss(BLUE["id"], 1)
        before = stored_rows(reference)

        assert refusal(lambda: store.reply(BLUE["id"], 1, "Blue")) == CHANGED
        assert refusal(lambda: store.dismiss(BLUE["id"], 1)) == CHANGED

        assert stored_rows(reference) == before

    def test_reads_the_answer_that_another_store_wrote(self, reference):
        store = DecisionStore(reference)
        assert store.read(BLUE["id"]).state == "pending"
        assert store.pending() == [record(SIZE), record(BLUE)]

        DecisionStore(reference).reply(BLUE["id"], 1, "Blue")

        assert store.read(BLUE["id"]).state == "answered"
        assert store.pending() == [record(SIZE)]


class TestPending:
    def test_pending_is_oldest_first(self, path):
        rows = [
            {**BLUE, "id": "newest", "created": 3000},
            {**BLUE, "id": "tie-z", "created": 1000},
            {**BLUE, "id": "tie-a", "created": 1000},
            {**BLUE, "id": "answered", "created": 500, "state": "answered", "reply": "Yes"},
            {**BLUE, "id": "dismissed", "created": 400, "state": "dismissed"},
            {**BLUE, "id": "middle", "created": 2000},
        ]
        make_reference_store(path, rows)

        assert [request.id for request in DecisionStore(path).pending()] == ["tie-z", "tie-a", "middle", "newest"]

    def test_pending_is_empty_when_all_requests_are_resolved(self, path):
        make_reference_store(path, [DONE])

        assert DecisionStore(path).pending() == []


class TestRules:
    @pytest.mark.parametrize(
        ("call", "sentence"),
        [
            pytest.param(lambda s: s.append(BLUE["id"], " \n "), BAD_FOLLOW_UP, id="append empty"),
            pytest.param(lambda s: s.append(BLUE["id"], "x" * 8001), BAD_FOLLOW_UP, id="append long"),
            pytest.param(lambda s: s.append(UNKNOWN_ID, ""), BAD_FOLLOW_UP, id="append empty to unknown id"),
            pytest.param(lambda s: s.reply(BLUE["id"], 1, ""), BAD_REPLY, id="reply empty"),
            pytest.param(lambda s: s.reply(BLUE["id"], 1, "x" * 8001), BAD_REPLY, id="reply long"),
            pytest.param(lambda s: s.reply(BLUE["id"], 1, "\ud800\x07"), BAD_REPLY, id="reply control character"),
            pytest.param(lambda s: s.reply(BLUE["id"], 0, ""), BAD_REVISION, id="reply revision before text"),
            pytest.param(lambda s: s.reply(BLUE["id"], 2**53, "Blue"), BAD_REVISION, id="reply 2**53"),
            pytest.param(lambda s: s.reply(BLUE["id"], "1.5", "Blue"), BAD_REVISION, id="reply fraction"),
            pytest.param(lambda s: s.reply(UNKNOWN_ID, "one", "Blue"), BAD_REVISION, id="reply unknown id"),
            pytest.param(lambda s: s.dismiss(BLUE["id"], str(2**53)), BAD_REVISION, id="dismiss 2**53"),
            pytest.param(lambda s: s.dismiss(BLUE["id"], -1), BAD_REVISION, id="dismiss negative"),
            pytest.param(lambda s: s.ask("", "", terminal=None, project=None), BAD_TITLE, id="title before question"),
            pytest.param(lambda s: s.ask("x" * 121, "Q", terminal=None, project=None), BAD_TITLE, id="title long"),
            pytest.param(lambda s: s.ask("a\nb", "Q", terminal=None, project=None), LONG_TITLE_LINE, id="title lines"),
        ],
    )
    def test_rule_refuses_before_any_change(self, reference, call, sentence):
        before = reference.read_bytes()

        assert refusal(lambda: call(DecisionStore(reference))) == sentence

        assert reference.read_bytes() == before
        assert column_names(reference) == REFERENCE_COLUMNS

    @pytest.mark.parametrize("question", ["", " \n ", "x" * 8001, "a\x07"], ids=["empty", "blank", "long", "control"])
    def test_ask_refuses_a_bad_question_before_any_change(self, reference, question):
        before = reference.read_bytes()

        sentence = refusal(lambda: DecisionStore(reference).ask("Shape", question, terminal=None, project=None))

        assert sentence == BAD_QUESTION
        assert reference.read_bytes() == before

    def test_accepts_texts_at_the_limit(self, reference):
        store = DecisionStore(reference)

        request_id = store.ask("t" * 120, "q" * 8000, terminal=None, project=None)

        assert store.read(request_id).title == "t" * 120
        assert store.append(request_id, "f" * 8000).messages == ["q" * 8000, "f" * 8000]
        assert store.reply(request_id, 2, "r" * 8000).reply == "r" * 8000


class TestUnknownId:
    @each_id_command
    @pytest.mark.parametrize(
        "request_id",
        [UNKNOWN_ID, BLUE["id"][:-1], BLUE["id"].upper(), f"{BLUE['id']} ", "%", "", "\ud800"],
        ids=["other", "prefix", "upper case", "space", "wildcard", "empty", "surrogate"],
    )
    def test_refuses_an_unknown_id(self, reference, command, request_id):
        assert refusal(lambda: command(DecisionStore(reference), request_id)) == NOT_FOUND

        assert reference_part(reference) == ROWS

    @each_id_command
    def test_finds_an_id_after_its_surrogate_is_replaced(self, path, command):
        make_reference_store(path, [{**BLUE, "id": "a\ufffd"}])

        assert command(DecisionStore(path), "a\ud800").id == "a\ufffd"


class TestNoFile:
    @pytest.mark.parametrize(
        "call",
        [
            pytest.param(lambda s: s.require_exists(), id="require_exists"),
            pytest.param(lambda s: s.read(BLUE["id"]), id="read"),
            pytest.param(lambda s: s.append(BLUE["id"], ""), id="append"),
            pytest.param(lambda s: s.reply(BLUE["id"], 0, ""), id="reply"),
            pytest.param(lambda s: s.dismiss(BLUE["id"], 0), id="dismiss"),
        ],
    )
    @pytest.mark.parametrize("name", ["decisions.sqlite", "missing/decisions.sqlite"])
    def test_refuses_before_the_rules_and_makes_nothing(self, tmp_path, call, name):
        before = sorted(tmp_path.rglob("*"))

        assert refusal(lambda: call(DecisionStore(tmp_path / name))) == NOT_FOUND

        assert sorted(tmp_path.rglob("*")) == before

    @pytest.mark.parametrize("name", ["decisions.sqlite", "missing/decisions.sqlite"])
    def test_pending_is_empty_and_makes_nothing(self, tmp_path, name):
        before = sorted(tmp_path.rglob("*"))

        assert DecisionStore(tmp_path / name).pending() == []

        assert sorted(tmp_path.rglob("*")) == before

    def test_require_exists_accepts_a_store_and_leaves_it(self, reference):
        before = reference.read_bytes()

        DecisionStore(reference).require_exists()

        assert reference.read_bytes() == before


class TestPaths:
    @pytest.mark.parametrize("name", ["a b", "a#b", "a?mode=memory", "a%20b", "größe"])
    def test_works_with_special_characters_in_the_path(self, tmp_path, name):
        folder = tmp_path / "stores" / name
        path = folder / f"{name}.sqlite"
        store = DecisionStore(path)

        request_id = store.ask("Colour", "Blue?", terminal=None, project=None)
        store.append(request_id, "Or red?")
        store.reply(request_id, 2, "Red")

        assert store.read(request_id).reply == "Red"
        assert store.pending() == []
        assert [row["id"] for row in stored_rows(path)] == [request_id]
        assert list((tmp_path / "stores").iterdir()) == [folder]
        assert list(folder.iterdir()) == [path]


class TestFailures:
    @each_command
    def test_damaged_file_is_an_error_with_the_path(self, path, command):
        damaged = b"this is no database\n" * 200
        path.write_bytes(damaged)

        sentence = refusal(lambda: command(DecisionStore(path)))

        assert sentence == f"Decision store {path}: file is not a database"
        assert path.read_bytes() == damaged

    @pytest.mark.parametrize("name", ["read", "pending", "append"])
    def test_damaged_messages_are_an_error_with_the_path(self, path, name):
        make_reference_store(path, [{**BLUE, "messages": '["Blue'}])

        sentence = refusal(lambda: ALL_COMMANDS[name](DecisionStore(path)))

        assert sentence.startswith(f"Decision store {path}: ")
        assert reference_part(path) == [{**BLUE, "messages": '["Blue'}]

    @pytest.mark.parametrize("name", ["read", "pending"])
    def test_file_without_the_table_is_an_error_with_the_path(self, path, name):
        path.touch()

        sentence = refusal(lambda: ALL_COMMANDS[name](DecisionStore(path)))

        assert sentence.startswith(f"Decision store {path}: no such table")
        assert path.read_bytes() == b""

    def test_file_in_place_of_the_folder_is_an_error_with_the_path(self, tmp_path):
        (tmp_path / "file").write_text("kept")
        path = tmp_path / "file" / "decisions.sqlite"

        sentence = refusal(lambda: DecisionStore(path).ask("Colour", "Blue?", terminal=None, project=None))

        assert sentence.startswith(f"Decision store {path}: ")
        assert (tmp_path / "file").read_text() == "kept"


class TestConnections:
    @each_command
    def test_each_call_closes_its_one_connection_with_a_busy_timeout(self, reference, command):
        with watched_connections() as seen:
            command(DecisionStore(reference))

        assert [watched["timeout"] for watched in seen] == [5000]
        assert statements_with(seen, "busy_timeout") == []
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            seen[0]["connection"].execute("SELECT 1")

    @each_write
    def test_a_lock_past_the_busy_timeout_is_an_error_with_the_path(self, reference, write):
        with write_lock(reference), watched_connections(busy_timeout=50):
            sentence = refusal(lambda: write(DecisionStore(reference)))

        assert sentence == f"Decision store {reference}: database is locked"
        assert reference_part(reference) == ROWS

    @each_write
    def test_a_write_waits_for_the_lock_of_another_connection(self, reference, write):
        with ThreadPoolExecutor(1) as pool:
            with write_lock(reference):
                waiting = pool.submit(write, DecisionStore(reference))
                time.sleep(0.15)
                assert not waiting.done()
            waiting.result()

        assert column_names(reference) == ALL_COLUMNS
        assert reference_part(reference) != ROWS

    @posix_only
    @pytest.mark.parametrize("command", list(EVERY_CALL.values()), ids=list(EVERY_CALL))
    def test_a_command_keeps_the_lock_of_another_connection_in_the_same_process(self, reference, command):
        other_process = (
            "import sqlite3, sys\n"
            "connection = sqlite3.connect(sys.argv[1], timeout=0, isolation_level=None)\n"
            "try:\n"
            "    connection.execute('BEGIN IMMEDIATE')\n"
            "    print('free')\n"
            "except sqlite3.OperationalError as error:\n"
            "    print(error)\n"
        )
        with ThreadPoolExecutor(1) as pool:
            with write_lock(reference):
                waiting = pool.submit(command, DecisionStore(reference))
                # A write still waits here; each other command is done.
                wait([waiting], timeout=0.15)
                probe = [sys.executable, "-I", "-c", other_process, str(reference)]
                result = subprocess.run(probe, capture_output=True, text=True, check=True)
            waiting.result()

        assert result.stdout.strip() == "database is locked"

    @each_write
    @pytest.mark.parametrize("mode", ["delete", "wal"])
    def test_a_write_keeps_the_journal_mode_of_the_store(self, reference, write, mode):
        assert run_sql(reference, f"PRAGMA journal_mode = {mode}") == [{"journal_mode": mode}]

        with watched_connections() as seen:
            write(DecisionStore(reference))

        assert statements_with(seen, "journal_mode") == []
        assert run_sql(reference, "PRAGMA journal_mode") == [{"journal_mode": mode}]
