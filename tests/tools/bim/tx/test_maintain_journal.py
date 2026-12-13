"""Tests for the maintain journal note and the ``last_maintain`` state writer.

The vault and the state home come from ``conftest.py``; no test reads the private vault
or the developer's ``$XDG_STATE_HOME``.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared.format import NoteKind, as_datetime, classify, h1_titles, parse_note
from bim.commands.tx.shared.journal import MaintainJournal
from bim.commands.tx.shared.paths import read_last_maintain, tx_state_dir
from bim.commands.tx.shared.state import StateError, write_last_maintain
from bim.commands.tx.shared.validator import validate_note
from buvis.pybase.filesystem import atomic_write_text

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxVault

UTC = dt.timezone.utc
PLUS_TWO = dt.timezone(dt.timedelta(hours=2))
CREATED = dt.datetime(2027, 5, 1, 10, 30, 15, tzinfo=UTC)
LISTS = ("lint", "transitions", "mocs", "pruned", "skipped")
HEADINGS = ["Lint", "Transitions", "Mocs", "Pruned", "Skipped"]
FOLDER_REL = "notes/tiromex"
FULL = {
    "lint": [f"{FOLDER_REL}/a.md: h1-exactly-one", f"{FOLDER_REL}/b.md: claims-unique"],
    "transitions": [f"{FOLDER_REL}/a.md: fleeting -> literature", f"{FOLDER_REL}/c.md: tentative -> held"],
    "mocs": ["§ Epistemology", "§ Epistemology of science"],
    "pruned": [f"{FOLDER_REL}/a.md", f"{FOLDER_REL}/a.md.bak"],
    "skipped": [f"{FOLDER_REL}/d.md: unreadable", f"{FOLDER_REL}/e.md: unreadable"],
}
NOW_A = dt.datetime(2027, 5, 1, 10, 30, 15, tzinfo=UTC)
NOW_B = dt.datetime(2028, 1, 9, 7, 4, 0, 123456, tzinfo=dt.timezone(dt.timedelta(hours=5, minutes=30)))
NOW_NAIVE = dt.datetime(2029, 12, 31, 23, 59, 59)


def _journal(created: dt.datetime = CREATED, note_id: str | None = None, **lists: list[str]) -> MaintainJournal:
    note_id = note_id or created.astimezone(UTC).strftime("%Y%m%d%H%M%S")
    values = {name: list(lists.get(name, [])) for name in LISTS}
    return MaintainJournal(note_id=note_id, created=created, path=f"{FOLDER_REL}/runs/{note_id}.md", **values)


def _front_matter(text: str) -> dict[str, str]:
    """Return the raw ``key: value`` lines of the leading front matter block."""
    lines = text.split("\n")
    assert lines[0] == "---"
    end = lines.index("---", 1)
    pairs = [line.split(": ", 1) for line in lines[1:end]]
    assert all(len(pair) == 2 for pair in pairs), lines[1:end]
    return dict(pairs)


def _sections(body: str) -> list[tuple[str, list[str]]]:
    """Split a journal body into (H2 heading, stripped non-blank lines under it) pairs, in order."""
    sections: list[tuple[str, list[str]]] = []
    for line in body.splitlines():
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif sections and line.strip():
            sections[-1][1].append(line.strip())
    return sections


def _state() -> Path:
    return tx_state_dir() / "state.json"


def _seed_state(raw: bytes) -> Path:
    state = _state()
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_bytes(raw)
    return state


def _stored() -> object:
    return json.loads(_state().read_text(encoding="utf-8"))


class TestMaintainJournalText:
    @pytest.mark.parametrize(
        ("created", "note_id", "title"),
        [
            (CREATED, "20270501103015", "Maintain run 2027-05-01 10:30"),
            (dt.datetime(2028, 1, 9, 7, 4, 0, tzinfo=PLUS_TWO), "20280109050400", "Maintain run 2028-01-09 07:04"),
            (CREATED, "20990101000000", "Maintain run 2027-05-01 10:30"),
        ],
        ids=["utc", "plus-two-zero-padded", "id-not-derived-from-created"],
    )
    def test_maintain_journal_front_matter_is_exact_and_titles_the_run_minute(
        self, created: dt.datetime, note_id: str, title: str
    ) -> None:
        journal = _journal(created, note_id)
        text = journal.text()

        assert _front_matter(text) == {
            "type": "tx-run",
            "publish": "false",
            "processed": "false",
            "id": note_id,
            "title": title,
            "date": created.isoformat(),
            "tags": "[]",
        }
        note = parse_note(text, journal.path)
        assert note.data.metadata["title"] == title
        assert str(note.data.metadata["id"]) == note_id
        assert as_datetime(note.data.metadata["date"]) == created
        assert h1_titles(note.body) == [title]
        assert "Ingest run" not in text
        assert text.endswith("\n")
        assert not text.endswith("\n\n")

    @pytest.mark.parametrize("filled", [False, True], ids=["empty", "full"])
    def test_maintain_journal_parses_as_a_valid_run_note(self, filled: bool) -> None:
        journal = _journal(CREATED, **(FULL if filled else {}))
        text = journal.text()

        note = parse_note(text, journal.path)

        assert note.kind is NoteKind.RUN
        assert classify(note.data) is NoteKind.RUN
        assert validate_note(note) == []
        assert note.data.metadata["tags"] == []
        assert note.data.metadata["publish"] is False
        assert note.data.metadata["processed"] is False
        assert text.endswith("\n")
        assert not text.endswith("\n\n")

    @pytest.mark.parametrize(
        "filled",
        [
            {},
            {"lint": [f"{FOLDER_REL}/a.md: h1-exactly-one"], "pruned": FULL["pruned"]},
            FULL,
            {"lint": [f"{FOLDER_REL}/{n}.md: h1-exactly-one" for n in "abcde"], "mocs": FULL["mocs"]},
            {"transitions": ["z.md", "a.md", "a.md"], "skipped": ["z.md", "a.md", "a.md", "m.md"]},
        ],
        ids=["empty", "some", "full", "five-items", "unsorted-with-repeats"],
    )
    def test_maintain_journal_body_marks_the_run_and_files_each_list_in_its_section(
        self, filled: dict[str, list[str]]
    ) -> None:
        journal = _journal(CREATED, **filled)

        body = parse_note(journal.text(), journal.path).body

        lines = [line.strip() for line in body.splitlines() if line.strip()]
        h1 = lines.index("# Maintain run 2027-05-01 10:30")
        first_section = next(index for index, line in enumerate(lines) if line.startswith("## "))
        assert lines[h1 + 1 : first_section] == ["run: maintain"]
        assert [line for line in body.splitlines() if line.lstrip().startswith("run:")] == ["run: maintain"]
        sections = _sections(body)
        assert [heading for heading, _ in sections] == HEADINGS
        for name, (_, section_lines) in zip(LISTS, sections, strict=True):
            items = filled.get(name, [])
            assert section_lines == ([f"- {item}" for item in items] or ["_none_"]), name


class TestWriteLastMaintain:
    @pytest.mark.parametrize(
        ("now", "later"),
        [(NOW_A, NOW_B), (NOW_B, NOW_NAIVE), (NOW_NAIVE, NOW_A)],
        ids=["utc-then-plus-five-thirty", "plus-five-thirty-then-naive", "naive-then-utc"],
    )
    def test_write_last_maintain_stores_each_now_for_read_last_maintain(
        self, now: dt.datetime, later: dt.datetime
    ) -> None:
        assert read_last_maintain() is None

        write_last_maintain(now)
        assert read_last_maintain() == now.isoformat()
        assert _stored() == {"last_maintain": now.isoformat()}

        write_last_maintain(later)
        assert read_last_maintain() == later.isoformat()
        assert _stored() == {"last_maintain": later.isoformat()}

    def test_write_last_maintain_keeps_every_other_key_of_the_state_object(self) -> None:
        others = {
            "last_maintain_at": "keep me",
            "last_maintained": "2020-01-01T00:00:00+00:00",
            "maintain": {"last_maintain": "nested stays"},
            "count": 3,
        }
        _seed_state(json.dumps({**others, "last_maintain": "2020-01-01T00:00:00+00:00"}).encode("utf-8"))

        write_last_maintain(NOW_B)

        assert _stored() == {**others, "last_maintain": NOW_B.isoformat()}
        assert read_last_maintain() == NOW_B.isoformat()

    @pytest.mark.parametrize("raw", [b"[1, 2]", b'"2020-01-01T00:00:00"', b"null", b"42"], ids=str)
    def test_write_last_maintain_replaces_a_non_object_state_with_a_fresh_object(self, raw: bytes) -> None:
        _seed_state(raw)

        write_last_maintain(NOW_A)

        assert _stored() == {"last_maintain": NOW_A.isoformat()}
        assert read_last_maintain() == NOW_A.isoformat()

    def test_write_last_maintain_creates_the_missing_state_dir_under_xdg_state_home(
        self, tx_vault: TxVault, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fresh = tmp_path / "fresh" / "deep"
        monkeypatch.setenv("XDG_STATE_HOME", str(fresh))
        assert not fresh.exists()

        write_last_maintain(NOW_B)

        state = fresh / "bim" / "tx" / "state.json"
        assert json.loads(state.read_text(encoding="utf-8")) == {"last_maintain": NOW_B.isoformat()}
        assert not (tx_vault.state_home / "bim" / "tx" / "state.json").exists()
        assert read_last_maintain() == NOW_B.isoformat()

    @pytest.mark.parametrize(
        "raw",
        [b"{broken", b'{"last_maintain": "2020-01-01T00:00:00"', b"\xff\xfe{}", b'{"k": "\xe9"}', b"", b"   \n"],
        ids=["invalid-json", "truncated-object", "utf16-bom", "latin1", "empty", "whitespace"],
    )
    def test_write_last_maintain_refuses_an_unreadable_state_file_and_keeps_its_bytes(self, raw: bytes) -> None:
        state = _seed_state(raw)

        with pytest.raises(StateError):
            write_last_maintain(NOW_A)

        assert state.read_bytes() == raw
        assert read_last_maintain() is None

    def test_write_last_maintain_refuses_a_state_path_it_cannot_read(self) -> None:
        state = _state()
        state.mkdir(parents=True)

        with pytest.raises(StateError):
            write_last_maintain(NOW_A)

        assert state.is_dir()
        assert list(state.iterdir()) == []

    @pytest.mark.skipif(os.geteuid() == 0, reason="root writes into any directory")
    def test_write_last_maintain_surfaces_a_failed_write_into_a_read_only_state_dir(self) -> None:
        raw = json.dumps({"last_maintain": NOW_A.isoformat(), "count": 3}).encode("utf-8")
        state = _seed_state(raw)
        state.parent.chmod(0o555)
        try:
            with pytest.raises((StateError, OSError)):
                write_last_maintain(NOW_B)
        finally:
            state.parent.chmod(0o755)

        assert state.read_bytes() == raw
        assert read_last_maintain() == NOW_A.isoformat()

    def test_write_last_maintain_surfaces_a_state_home_below_a_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        blocker = tmp_path / "plain-file"
        blocker.write_bytes(b"not a directory\n")
        monkeypatch.setenv("XDG_STATE_HOME", str(blocker / "state"))

        with pytest.raises((StateError, OSError)):
            write_last_maintain(NOW_A)

        assert blocker.read_bytes() == b"not a directory\n"
        assert read_last_maintain() is None

    def test_write_last_maintain_writes_the_state_file_atomically(self, monkeypatch: pytest.MonkeyPatch) -> None:
        targets: list[list[Path]] = []

        def spy(*args: Any, **kwargs: Any) -> Any:
            targets.append([Path(arg) for arg in [*args, *kwargs.values()] if isinstance(arg, str | Path)])
            return atomic_write_text(*args, **kwargs)

        monkeypatch.setattr("bim.commands.tx.shared.state.atomic_write_text", spy)

        write_last_maintain(NOW_B)

        assert len(targets) == 1
        assert _state() in targets[0]
        assert read_last_maintain() == NOW_B.isoformat()
