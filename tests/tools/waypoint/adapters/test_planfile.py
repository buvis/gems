from __future__ import annotations

import hashlib
import io
import os
import stat

import pytest
from waypoint.adapters.planfile import PlanChanged, read_plan, write_plan


class TestReadPlan:
    @pytest.mark.parametrize(
        "text", ["", "one\ntwo", "žluťoučký\r\nsecond\r\n", " \tstep\t ", pytest.param("x" * 4097, id="4097-bytes")]
    )
    def test_sum_is_sha256_of_the_bytes(self, tmp_path, text):
        path = tmp_path / "next-feature.md"
        data = text.encode("utf-8")
        path.write_bytes(data)

        assert read_plan(path) == (text, hashlib.sha256(data).hexdigest())

    def test_missing_plan_gives_no_text_and_no_sum(self, tmp_path):
        (tmp_path / "next.md.old").write_bytes(b"old")
        path = tmp_path / "next.md"

        assert read_plan(path) == (None, None)
        assert not path.exists()

    def test_directory_error_reaches_the_caller(self, tmp_path):
        path = tmp_path / "next.md"
        path.mkdir()

        with pytest.raises(IsADirectoryError):
            read_plan(path)

    def test_refuses_file_that_is_not_utf8(self, tmp_path):
        path = tmp_path / "next-broken.md"
        path.write_bytes(b"one\ntwo\xff")

        with pytest.raises(ValueError) as error:
            read_plan(path)

        assert path.name in str(error.value)

    def test_text_and_sum_come_from_one_read(self, tmp_path, monkeypatch):
        path = tmp_path / "next.md"
        path.write_bytes(b"first")
        replacement = tmp_path / "replacement"
        replacement.write_bytes(b"second")
        open_file = io.open

        def open_and_replace(file, *args, **kwargs):
            stream = open_file(file, *args, **kwargs)
            if str(file) == str(path) and replacement.exists():
                replacement.replace(path)
            return stream

        with monkeypatch.context() as patch:
            patch.setattr(io, "open", open_and_replace)
            patch.setattr("builtins.open", open_and_replace)
            assert read_plan(path) == ("first", hashlib.sha256(b"first").hexdigest())

        assert read_plan(path) == ("second", hashlib.sha256(b"second").hexdigest())


def listing(folder):
    """Name the entries of a folder, without the home and state folders that each test gets."""
    return sorted(entry.name for entry in folder.iterdir() if entry.name not in {"home", "state"})


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class TestWritePlan:
    def test_old_sum_changes_nothing(self, tmp_path):
        """Save never replaces a plan that changed on disk: the text returns in the editor, and only a second Save \
writes it"""
        path = tmp_path / "next.md"
        path.write_text("agent text\n", encoding="utf-8")

        with pytest.raises(PlanChanged, match="the plan changed"):
            write_plan(path, "client text\n", digest("older text\n"))

        assert path.read_text(encoding="utf-8") == "agent text\n"
        assert listing(tmp_path) == ["next.md"]

    def test_writes_over_the_text_that_was_read_and_returns_the_new_sum(self, tmp_path):
        path = tmp_path / "next.md"
        path.write_bytes(b"one\r\n")

        new_sum = write_plan(path, "žluť\r\ntwo", digest("one\r\n"))

        assert path.read_bytes() == "žluť\r\ntwo".encode()
        assert new_sum == hashlib.sha256(path.read_bytes()).hexdigest()

    def test_ticks_that_follow_each_other_at_once_all_land_each_on_the_text_of_the_tick_before(self, tmp_path):
        """ticks that follow each other at once all land, each on the text of the tick before, and each is committed"""
        path = tmp_path / "next.md"
        path.write_text("1. [ ] One\n", encoding="utf-8")
        first = write_plan(path, "1. [x] One\n2. [ ] Two\n", digest("1. [ ] One\n"))
        second = write_plan(path, "1. [x] One\n2. [x] Two\n", first)

        assert second == digest("1. [x] One\n2. [x] Two\n")
        with pytest.raises(PlanChanged):
            write_plan(path, "1. [ ] One\n", first)

    def test_new_file_when_caller_saw_none(self, tmp_path):
        path = tmp_path / "docs" / "plans" / "next.md"

        write_plan(path, "1. One\n", None)

        assert path.read_text(encoding="utf-8") == "1. One\n"
        assert stat.S_IMODE(path.stat().st_mode) == 0o644

    def test_existing_file_when_caller_saw_none_is_refused(self, tmp_path):
        path = tmp_path / "next.md"
        path.write_text("agent text\n", encoding="utf-8")

        with pytest.raises(PlanChanged):
            write_plan(path, "client text\n", None)

        assert path.read_text(encoding="utf-8") == "agent text\n"

    def test_a_file_that_the_caller_saw_and_that_is_gone_is_refused(self, tmp_path):
        path = tmp_path / "next.md"

        with pytest.raises(PlanChanged):
            write_plan(path, "text\n", digest("text\n"))

        assert not path.exists()

    def test_keeps_file_mode(self, tmp_path):
        path = tmp_path / "next.md"
        path.write_text("one\n", encoding="utf-8")
        path.chmod(0o600)

        write_plan(path, "two\n", digest("one\n"))

        assert stat.S_IMODE(path.stat().st_mode) == 0o600

    def test_no_temporary_file_stays_after_failure(self, tmp_path, monkeypatch):
        path = tmp_path / "next.md"
        path.write_text("one\n", encoding="utf-8")

        def refuse(*_):
            raise OSError("disk full")

        monkeypatch.setattr(os, "replace", refuse)
        with pytest.raises(OSError, match="disk full"):
            write_plan(path, "two\n", digest("one\n"))

        assert listing(tmp_path) == ["next.md"]
        assert path.read_text(encoding="utf-8") == "one\n"

    def test_refuses_a_file_that_is_not_utf8(self, tmp_path):
        path = tmp_path / "next.md"
        path.write_bytes(b"\xff\xfe bad")

        with pytest.raises(ValueError, match="not valid UTF-8"):
            write_plan(path, "text\n", hashlib.sha256(b"\xff\xfe bad").hexdigest())

        assert path.read_bytes() == b"\xff\xfe bad"

    def test_refuses_text_that_has_no_utf8_form(self, tmp_path):
        path = tmp_path / "next.md"

        with pytest.raises(ValueError, match="not valid UTF-8"):
            write_plan(path, "lone \ud800 surrogate", None)

        assert not path.exists()
        assert listing(tmp_path) == []

    def test_a_file_that_appears_during_a_new_write_is_not_replaced(self, tmp_path, monkeypatch):
        path = tmp_path / "next.md"
        real_link = os.link

        def late_writer(source, target):
            path.write_text("agent text\n", encoding="utf-8")
            real_link(source, target)

        monkeypatch.setattr(os, "link", late_writer)
        with pytest.raises(PlanChanged):
            write_plan(path, "client text\n", None)

        assert path.read_text(encoding="utf-8") == "agent text\n"
        assert listing(tmp_path) == ["next.md"]
