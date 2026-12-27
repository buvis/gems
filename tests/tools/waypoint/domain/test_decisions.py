from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest
from waypoint.domain.decisions import (
    CHANGED,
    JS_TRIM,
    NOT_FOUND,
    NOT_PENDING,
    TEXT_LIMIT,
    TITLE_LIMIT,
    DecisionError,
    Request,
    require_revision,
    require_text,
    require_title,
    require_wait_seconds,
    well_formed,
)

ASTRAL = "\U0001f600"
MAX_REVISION = 9007199254740991
REVISION_REFUSAL = "Invalid request revision."
SECONDS_REFUSAL = "Wait must be 1 to 120 seconds."

# The WhiteSpace and LineTerminator sets of JavaScript.
JS_WHITESPACE = [
    "\t",
    "\n",
    "\v",
    "\f",
    "\r",
    " ",
    "\u00a0",
    "\u1680",
    *[chr(code) for code in range(0x2000, 0x200B)],
    "\u2028",
    "\u2029",
    "\u202f",
    "\u205f",
    "\u3000",
    "\ufeff",
]
CONTROL_CHARACTERS = [chr(code) for code in [*range(0x00, 0x09), *range(0x0B, 0x20), 0x7F]]
SEPARATORS_THAT_PYTHON_STRIPS = ["\x1c", "\x1d", "\x1e", "\x1f"]

LABELS_AND_LIMITS = [("Title", 120), ("Question", 8000), ("Follow-up", 8000), ("Reply", 8000)]

# Each value is in the range of both number rules.
WHOLE_NUMBERS = [
    (1, 1),
    (120, 120),
    ("1", 1),
    ("120", 120),
    (" 5 ", 5),
    ("\ufeff7\u2029", 7),
    ("5.0", 5),
    ("5.", 5),
    (".5e1", 5),
    ("1e1", 10),
    ("1E+2", 100),
    ("10e-1", 1),
    ("+1", 1),
    ("007", 7),
    ("0x10", 16),
    ("0X4b", 75),
    ("0x4B", 75),
    ("0o17", 15),
    ("0O7", 7),
    ("0b101", 5),
    ("0B11", 3),
    # The nearest JavaScript number is exactly 1.
    ("1.0000000000000000001", 1),
    *[(f"{character}5{character}", 5) for character in JS_WHITESPACE],
]
REFUSED_NUMBERS = [
    "",
    " ",
    "abc",
    "1.5",
    "1_0",
    "0x1_0",
    "1 0",
    "1,0",
    "1n",
    "5abc",
    "e1",
    "1e",
    ".",
    "--1",
    "-0x1",
    "+0x1",
    "0x",
    "0xg",
    "0o8",
    "0b2",
    "0x+1",
    "0x 5",
    "0x0x5",
    "0o+7",
    "0b0b1",
    "Infinity",
    "inf",
    "NaN",
    "1e400",
    "\u0663",
    "0x\u0663",
    "5\x1c",
    "5\x85",
    "-1",
    "0",
    "0.0",
    "0x0",
    0,
    -1,
    True,
    1.0,
    None,
    [],
    b"5",
]
LONG_NUMBERS = [
    pytest.param("1" * 4301, id="decimal"),
    pytest.param("-" + "1" * 4301, id="negative decimal"),
    pytest.param("1" * 4301 + ".5", id="decimal with a fraction"),
    pytest.param("0x" + "f" * 4301, id="hexadecimal"),
    pytest.param("0o" + "7" * 4301, id="octal"),
    pytest.param("0b" + "1" * 4301, id="binary"),
]


def code_point(character):
    return f"U+{ord(character):04X}"


def text_refusal(label, limit):
    return f"{label} must contain 1 to {limit} characters of plain text."


def forms_of(number):
    return [number, str(number), f"{number}.0", hex(number), oct(number), bin(number)]


def refusal_of(rule, *arguments):
    with pytest.raises(DecisionError) as caught:
        rule(*arguments)
    return str(caught.value)


class TestTextLength:
    def test_limits_are_those_of_the_contract(self):
        assert (TITLE_LIMIT, TEXT_LIMIT) == (120, 8000)

    @pytest.mark.parametrize(("label", "limit"), LABELS_AND_LIMITS)
    def test_counts_length_in_utf16_units(self, label, limit):
        at_limit = ASTRAL + "a" * (limit - 2)
        astral_only = ASTRAL * (limit // 2)

        assert require_text(at_limit, label, limit) == at_limit
        assert require_text(astral_only, label, limit) == astral_only
        # This text has only `limit` code points, but one UTF-16 unit too many.
        assert refusal_of(require_text, ASTRAL + "a" * (limit - 1), label, limit) == text_refusal(label, limit)
        assert refusal_of(require_text, astral_only + "a", label, limit) == text_refusal(label, limit)

    @pytest.mark.parametrize("character", ["a", "\u00e9", "\u4e2d"], ids=code_point)
    @pytest.mark.parametrize(("label", "limit"), LABELS_AND_LIMITS)
    def test_counts_one_unit_for_a_character_of_the_basic_plane(self, label, limit, character):
        assert require_text(character * limit, label, limit) == character * limit
        assert refusal_of(require_text, character * (limit + 1), label, limit) == text_refusal(label, limit)

    @pytest.mark.parametrize("limit", [3, 5])
    def test_uses_the_given_limit(self, limit):
        assert require_text("a" * limit, "Reply", limit) == "a" * limit
        assert refusal_of(require_text, "a" * (limit + 1), "Reply", limit) == text_refusal("Reply", limit)

    def test_measures_the_length_after_the_trim(self):
        assert require_text(" \n" + "a" * 120 + "\u3000\t", "Title", 120) == "a" * 120

    @pytest.mark.parametrize("value", ["", " ", "\n\t", "".join(JS_WHITESPACE)], ids=["none", "space", "lines", "all"])
    @pytest.mark.parametrize(("label", "limit"), LABELS_AND_LIMITS)
    def test_refuses_text_that_is_empty_after_the_trim(self, label, limit, value):
        assert refusal_of(require_text, value, label, limit) == text_refusal(label, limit)


class TestTrim:
    def test_trim_set_is_the_javascript_whitespace(self):
        assert len(JS_TRIM) == 25
        assert sorted(JS_TRIM) == sorted(JS_WHITESPACE)

    @pytest.mark.parametrize("character", JS_WHITESPACE, ids=code_point)
    def test_trims_each_javascript_whitespace_at_both_ends_only(self, character):
        assert require_text(f"{character * 2}one two{character}", "Question", 8000) == "one two"
        assert require_text(f"{character}one", "Question", 8000) == "one"
        assert require_text(f"one{character}", "Question", 8000) == "one"

    @pytest.mark.parametrize("character", [c for c in JS_WHITESPACE if c not in "\v\f\r"], ids=code_point)
    def test_keeps_whitespace_inside_the_text(self, character):
        text = f"one{character}{character}two"

        assert require_text(text, "Question", 8000) == text

    @pytest.mark.parametrize("separator", SEPARATORS_THAT_PYTHON_STRIPS, ids=code_point)
    def test_keeps_file_separator_that_js_trim_keeps(self, separator):
        # The separator is still there after the trim, so the text is refused and not silently repaired.
        for value in (f"one{separator}", f"{separator}one", f" {separator}one{separator} ", separator):
            assert refusal_of(require_text, value, "Reply", 8000) == text_refusal("Reply", 8000)

    @pytest.mark.parametrize("character", ["\x85", "\u180e", "\u200b", "\u2060"], ids=code_point)
    def test_keeps_characters_that_only_look_like_javascript_whitespace(self, character):
        text = f"{character}one{character}"

        assert require_text(f" {text} ", "Reply", 8000) == text

    def test_keeps_invisible_characters_inside_the_text(self):
        text = "\U0001f468\u200d\U0001f469 \u2764\ufe0f"

        assert require_text(text, "Reply", 8000) == text


class TestControlCharacters:
    @pytest.mark.parametrize("character", CONTROL_CHARACTERS, ids=code_point)
    def test_refuses_control_characters(self, character):
        for label, limit in LABELS_AND_LIMITS:
            assert refusal_of(require_text, f"one{character}two", label, limit) == text_refusal(label, limit)

    @pytest.mark.parametrize(("label", "limit"), LABELS_AND_LIMITS)
    def test_refuses_a_windows_line_end_inside_the_text(self, label, limit):
        assert refusal_of(require_text, "one\r\ntwo", label, limit) == text_refusal(label, limit)

    def test_refuses_a_control_character_after_the_first_line(self):
        assert refusal_of(require_text, "one\ntwo\nthr\x1bee", "Question", 8000) == text_refusal("Question", 8000)

    @pytest.mark.parametrize("character", ["\t", "\n", " ", "~", "\x80", "\x85", "\x9f"], ids=code_point)
    def test_accepts_neighbours_of_the_control_characters(self, character):
        text = f"one{character}two"

        assert require_text(text, "Question", 8000) == text


class TestTitle:
    @pytest.mark.parametrize("value", ["one\ntwo", "one\n\ntwo", "  one\ntwo\nthree  "])
    def test_refuses_title_with_line_feed(self, value):
        assert refusal_of(require_title, value) == "Title must fit on one line."

    @pytest.mark.parametrize(
        ("value", "expected"),
        [("\n one two\n", "one two"), ("three\tfour", "three\tfour"), ("five\u2028six", "five\u2028six")],
        ids=["line feed at the ends", "tab inside", "line separator inside"],
    )
    def test_accepts_title_without_a_line_feed_inside(self, value, expected):
        assert require_title(value) == expected

    def test_limits_the_title_to_120_utf16_units(self):
        at_limit = ASTRAL + "a" * 118

        assert require_title(at_limit) == at_limit
        assert refusal_of(require_title, at_limit + "a") == text_refusal("Title", 120)

    @pytest.mark.parametrize(
        "value", ["", " \n ", "one\r\ntwo", "a\n" * 61 + "a"], ids=["none", "blank", "crlf", "long"]
    )
    def test_text_rule_comes_before_the_line_rule(self, value):
        assert refusal_of(require_title, value) == text_refusal("Title", 120)


class TestLoneSurrogates:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("\ud83d", "\ufffd"),
            ("one\ud83dtwo", "one\ufffdtwo"),
            ("one\ude00two", "one\ufffdtwo"),
            ("one\udcff", "one\ufffd"),
            ("\ude00\ud83d", "\ufffd\ufffd"),
            ("\ud83d\ud83d\ude00", f"\ufffd{ASTRAL}"),
        ],
        ids=["alone", "high", "low", "at the end", "wrong order", "before a pair"],
    )
    def test_replaces_each_lone_surrogate(self, value, expected):
        assert well_formed(value) == expected
        assert require_text(value, "Reply", 8000) == expected
        assert require_title(value) == expected

    @pytest.mark.parametrize("value", ["", " one\x00\n", "\u00e9\u4e2d\uffff", f"one{ASTRAL}two{ASTRAL}"], ids=ascii)
    def test_leaves_well_formed_text_unchanged(self, value):
        assert well_formed(value) == value

    def test_counts_each_lone_surrogate_as_one_unit(self):
        assert require_text("\ud83d" * 120, "Title", 120) == "\ufffd" * 120
        assert refusal_of(require_text, "\ud83d" * 121, "Title", 120) == text_refusal("Title", 120)


class TestRevision:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            *WHOLE_NUMBERS,
            (121, 121),
            ("1e3", 1000),
            (MAX_REVISION, MAX_REVISION),
            ("9007199254740991", MAX_REVISION),
            ("9007199254740991.4", MAX_REVISION),
            ("0x1fffffffffffff", MAX_REVISION),
        ],
        ids=ascii,
    )
    def test_reads_a_whole_number_as_javascript_does(self, value, expected):
        revision = require_revision(value)

        assert revision == expected
        assert type(revision) is int

    def test_reads_every_form_of_a_number_in_the_range(self):
        for number in [*range(1, 121), *[10**exponent + 7 for exponent in range(3, 16)]]:
            for value in forms_of(number):
                assert require_revision(value) == number

    @pytest.mark.parametrize(
        "value",
        [*REFUSED_NUMBERS, MAX_REVISION + 1, "9007199254740992", "0x20000000000000", "1e16"],
        ids=ascii,
    )
    def test_refuses_all_other_values(self, value):
        assert refusal_of(require_revision, value) == REVISION_REFUSAL

    @pytest.mark.parametrize("value", LONG_NUMBERS)
    def test_refuses_a_very_long_number_with_the_sentence(self, value):
        assert refusal_of(require_revision, value) == REVISION_REFUSAL


class TestWaitSeconds:
    @pytest.mark.parametrize(("value", "expected"), [*WHOLE_NUMBERS, ("1.2e2", 120), ("0x78", 120)], ids=ascii)
    def test_reads_a_whole_number_as_javascript_does(self, value, expected):
        seconds = require_wait_seconds(value)

        assert seconds == expected
        assert type(seconds) is int

    def test_reads_every_form_of_a_number_in_the_range(self):
        for number in range(1, 121):
            for value in forms_of(number):
                assert require_wait_seconds(value) == number

    @pytest.mark.parametrize("value", [*REFUSED_NUMBERS, 121, "121", "120.5", "0x79", "1e3"], ids=ascii)
    def test_refuses_all_other_values(self, value):
        assert refusal_of(require_wait_seconds, value) == SECONDS_REFUSAL

    @pytest.mark.parametrize("value", LONG_NUMBERS)
    def test_refuses_a_very_long_number_with_the_sentence(self, value):
        assert refusal_of(require_wait_seconds, value) == SECONDS_REFUSAL


class TestDecisionError:
    def test_is_no_value_error(self):
        assert issubclass(DecisionError, Exception)
        assert not issubclass(DecisionError, ValueError)

    @pytest.mark.parametrize(
        ("sentence", "expected"),
        [
            (NOT_FOUND, "Request not found."),
            (NOT_PENDING, "Request is no longer pending."),
            (CHANGED, "The request changed. Review the latest version before trying again."),
        ],
        ids=["not found", "not pending", "changed"],
    )
    def test_carries_the_sentence_for_the_caller(self, sentence, expected):
        assert str(DecisionError(sentence)) == expected


class TestRequest:
    FULL = (
        ("id", "request-a"),
        ("terminal", "terminal-a"),
        ("title", "First title"),
        ("messages", ["First question", "First follow-up"]),
        ("created", 1700000000001),
        ("revision", 2),
        ("state", "state-a"),
        ("reply", "First reply"),
        ("project", "project-a"),
        ("answered", 1700000000002),
    )
    SPARSE = (
        ("id", "request-b"),
        ("terminal", None),
        ("title", "Second title"),
        ("messages", ["Second question"]),
        ("created", 1800000000001),
        ("revision", 1),
        ("state", "state-b"),
        ("reply", None),
        ("project", None),
        ("answered", None),
    )
    # Many messages, and empty values that are not None.
    EMPTY_VALUES = (
        ("id", "request-c"),
        ("terminal", ""),
        ("title", "Third title"),
        ("messages", ["Third question", "Follow-up 1", "Follow-up 2", "Follow-up 3"]),
        ("created", 0),
        ("revision", 4),
        ("state", "state-c"),
        ("reply", ""),
        ("project", ""),
        ("answered", 0),
    )

    @pytest.mark.parametrize("fields", [FULL, SPARSE, EMPTY_VALUES], ids=["full", "sparse", "empty values"])
    def test_to_dict_gives_the_ten_keys_in_the_order_of_the_fields(self, fields):
        assert list(Request(**dict(fields)).to_dict().items()) == list(fields)
        assert list(Request(*[value for _, value in fields]).to_dict().items()) == list(fields)

    @pytest.mark.parametrize("field", [name for name, _ in FULL])
    def test_refuses_a_change_after_creation(self, field):
        request = Request(**dict(self.FULL))

        with pytest.raises(FrozenInstanceError):
            setattr(request, field, "changed")

        assert getattr(request, field) == dict(self.FULL)[field]
