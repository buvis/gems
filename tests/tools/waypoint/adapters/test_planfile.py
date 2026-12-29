from __future__ import annotations

import hashlib
import io

import pytest
from waypoint.adapters.planfile import read_plan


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
