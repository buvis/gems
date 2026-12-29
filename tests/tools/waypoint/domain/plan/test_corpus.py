from __future__ import annotations

import copy
import dataclasses
import hashlib
import importlib
import json
import re
import reprlib
from bisect import bisect_left
from collections import Counter
from functools import cache
from itertools import count
from pathlib import Path

import pytest

REFERENCE = Path(__file__).resolve().parents[2] / "fixtures" / "reference"
CORPUS = REFERENCE / "plan_corpus.json"
PURE_EXPORTS = (
    "parse current outline content details waits planPath lint repair tidy toggle point retitle add "
    "redetail remove shift moved follow setWait endWait unfit visible unhidden literal unpointed verdict nudge "
    "runnerLines parallel covers"
).split()


PYTHON_NAMES = {"planPath": "plan_path", "setWait": "set_wait", "endWait": "end_wait", "runnerLines": "runner_lines"}
SHORT = reprlib.Repr()
SHORT.maxlevel = SHORT.maxlist = SHORT.maxdict = 2
SHORT.maxstring = SHORT.maxother = 80


@cache
def load_corpus():
    with CORPUS.open(encoding="utf-8") as source:
        return json.load(source)


def number_cases(entries):
    seen = Counter()
    ids = []
    for entry in entries:
        ids.append(f"{entry['fn']}-{seen[entry['fn']]}")
        seen[entry["fn"]] += 1
    return ids


CASE_IDS = number_cases(load_corpus()["entries"])


def key_difference(expected, actual):
    for key in expected:
        if key not in actual:
            return f"[{SHORT.repr(key)}]: missing, expected {SHORT.repr(expected[key])}"
    for key in actual:
        if key not in expected:
            return f"[{SHORT.repr(key)}]: unexpected, got {SHORT.repr(actual[key])}"
    return None


def text_difference(expected, actual):
    shared = range(min(len(expected), len(actual)))
    at = bisect_left(shared, True, key=lambda i: expected[: i + 1] != actual[: i + 1])
    near = slice(max(0, at - 40), at + 40)
    return f": character {at}: expected {expected[near]!r}, got {actual[near]!r}"


def child_difference(children):
    for key, expected, actual in children:
        found = first_difference(expected, actual)
        if found is not None:
            return f"[{SHORT.repr(key)}]{found}"
    return None


def first_difference(expected, actual):
    """Say where two JSON values differ, or return None.

    The text is short for values of any size, and repr escapes the lone surrogates in it.
    """
    found = None
    if type(expected) is type(actual) and isinstance(expected, dict):
        found = key_difference(expected, actual)
        if found is None:
            found = child_difference((key, value, actual[key]) for key, value in expected.items())
    elif type(expected) is type(actual) and isinstance(expected, list):
        found = child_difference(zip(count(), expected, actual, strict=False))
        if found is None and len(expected) != len(actual):
            index = min(len(expected), len(actual))
            if index < len(expected):
                found = f"[{index}]: missing, expected {SHORT.repr(expected[index])}"
            else:
                found = f"[{index}]: unexpected, got {SHORT.repr(actual[index])}"
    elif type(expected) is not type(actual) or expected != actual:
        if isinstance(expected, str) and isinstance(actual, str):
            found = text_difference(expected, actual)
        else:
            found = f": expected {SHORT.repr(expected)}, got {SHORT.repr(actual)}"
    return found


def to_recorded(result):
    if isinstance(result, list):
        return [to_recorded(item) for item in result]
    if isinstance(result, dict):
        raise TypeError("the library returned a plain dict, not a record with to_json()")
    return result.to_json() if dataclasses.is_dataclass(result) else result


def find_public(fn, case):
    name = PYTHON_NAMES.get(fn, fn)
    try:
        plan = importlib.import_module("waypoint.domain.plan")
    except ImportError as error:
        pytest.fail(f"{case}: no function {name}, waypoint.domain.plan does not import: {error}", pytrace=False)
    if name not in getattr(plan, "__all__", ()) or not hasattr(plan, name):
        pytest.fail(f"{case}: waypoint.domain.plan has no public function {name}", pytrace=False)
    return getattr(plan, name)


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


class TestReference:
    def test_packaged_spec_matches_the_recorded_source_after_one_comment(self, corpus):
        spec = Path(__file__).resolve().parents[5] / "src" / "tools" / "waypoint" / "spec" / "worktree-plan.md"
        comment, body = spec.read_bytes().split(b"\n", 1)
        assert re.fullmatch(rb"<!--.*-->", comment)
        # PRD 00293 renamed the command: undo the two long forms, then the bare word, to get the recorded source.
        source = body.replace(b"`waypoint check`, commit", b"`node ~/.config/herdr-app/bin/plan.mjs check`, commit")
        source = source.replace(
            b"\n`waypoint <command>` changes", b"\n`node ~/.config/herdr-app/bin/plan.mjs <command>` changes"
        )
        source = source.replace(b"waypoint", b"plan.mjs")
        assert hashlib.sha256(source).hexdigest() == corpus["header"]["sha256"]["docs/worktree-plan.md"]

    def test_records_the_node_version_source_digests_and_pure_exports(self, corpus):
        header = corpus["header"]
        assert re.fullmatch(r"v\d+\.\d+\.\d+", header["node"])
        assert tuple(map(int, header["node"][1:].split("."))) >= (22, 15, 0)
        assert set(header["sha256"]) == {
            "mods/tab-notes/plan.js",
            "mods/tab-notes/plan.test.mjs",
            "docs/worktree-plan.md",
        }
        digests = set(header["sha256"].values())
        assert len(digests) == 3
        assert "0" * 64 not in digests
        assert all(re.fullmatch(r"[a-f0-9]{64}", digest) for digest in digests)
        exports = header["exports"]
        assert exports == sorted({entry["fn"] for entry in corpus["entries"]})
        assert exports == sorted(PURE_EXPORTS)
        assert set(exports) == {entry["fn"] for entry in corpus["entries"] if entry["result"] is not None}

    def test_keeps_unique_sorted_rule_names_including_branch_and_format_checks(self):
        names = json.loads((REFERENCE / "rules.json").read_text(encoding="utf-8"))
        assert len(names) == 166
        assert all(isinstance(name, str) and name.strip() for name in names)
        assert names == sorted(set(names))
        assert "a plan file is named after its branch, so two branches never edit the same file" in names
        assert "the format reference for agents agrees with the parser" in names

    def test_records_distinct_calls_in_javascript_string_order(self, corpus):
        # A pure call has one result, so fn and args determine the full entry's sort order.
        previous = ("", b"")
        assert corpus["entries"]
        for entry in corpus["entries"]:
            assert list(entry) == ["fn", "args", "result"]
            assert isinstance(entry["args"], list) and entry["args"]
            args = json.dumps(entry["args"], ensure_ascii=False, separators=(",", ":"))
            current = (entry["fn"], args.encode("utf-16-be", errors="surrogatepass"))
            assert previous < current
            previous = current

    def test_records_the_branch_specific_and_detached_plan_paths(self, corpus):
        paths = set()
        for entry in corpus["entries"]:
            if entry["fn"] == "planPath":
                root, branch = entry["args"]
                suffix = "-" + branch.replace("/", "-") if branch else ""
                assert entry["result"] == f"{root}/docs/dev/project-management/plans/next{suffix}.md"
                paths.add((root, branch))
        assert {("/r", "feature/bim-ids"), ("/r", None)} <= paths

    def test_exercises_the_same_marker_and_whitespace_traps_on_all_plan_readers(self, corpus):
        inputs = {fn: set() for fn in ("parse", "lint", "current", "outline", "waits")}
        for entry in corpus["entries"]:
            match entry["args"]:
                case [str(text)] if entry["fn"] in inputs:
                    inputs[entry["fn"]].add(text)

        lines = {
            line
            for text in set.intersection(*inputs.values())
            for line in text.split("\n")
            if line.replace("\ufeff", "").strip()
        }
        assert any(re.match(r"^\s*(?:>>>\s*)?\d*[^\D0-9]\d*[.)]\s+\S", line) for line in lines)
        for indent in ["\xa0", "\ufeff", *(" " * column + "\t" for column in range(6))]:
            assert any(line.startswith(indent) for line in lines), repr(indent)
        for end in "\x1c\x1d\x1e\x1f\r":
            assert any(line.endswith(end) for line in lines), repr(end)

    def test_records_refusal_and_truncation_only_above_300_letters(self, corpus):
        lengths = {"unfit": set(), "visible": set()}
        for entry in corpus["entries"]:
            fn = entry["fn"]
            match entry["args"]:
                case [str(command)] if fn in lengths and re.fullmatch(r"[a-zA-Z]{300,301}", command):
                    lengths[fn].add(len(command))
                    if fn == "unfit":
                        assert entry["result"] == (None if len(command) == 300 else "is longer than 300 characters")
                    else:
                        assert entry["result"] == (command if len(command) == 300 else command[:300] + " ...")
        for fn, sizes in lengths.items():
            assert sizes == {300, 301}, fn

    def test_records_the_last_complete_pair_at_the_verdict_cut(self, corpus):
        found = False
        for entry in corpus["entries"]:
            match entry["args"]:
                case [{"code": 1, "stderr": str(error)}] if entry["fn"] == "verdict":
                    if re.match(r"[\x00-\x7f]{158}[\U00010000-\U0010ffff]", error):
                        cut = error.encode("utf-16-le")[:320].decode("utf-16-le")
                        assert entry["result"] == {"over": False, "text": f"still waiting (exit 1: {cut})"}
                        assert entry["result"]["over"] is False
                        found = True
        assert found

    def test_records_only_interoperable_unicode(self, corpus):
        # A lone surrogate in either direction makes jq reject the whole corpus.
        for entry in corpus["entries"]:
            if entry["fn"] in {"verdict", "visible"}:
                json.dumps(entry, ensure_ascii=False).encode("utf-8")
        assert not any(
            entry["fn"] == "verdict" and entry["args"] == [{"code": 1, "stderr": "x" * 159 + "😀"}]
            for entry in corpus["entries"]
        )


class TestPlanPath:
    def test_plan_path_preserves_the_checkout_root(self):
        from waypoint.domain.plan import plan_path

        for root in ("/r", "/work/second checkout"):
            assert plan_path(root, "feature/a") == f"{root}/docs/dev/project-management/plans/next-feature-a.md"
            assert plan_path(root, None) == f"{root}/docs/dev/project-management/plans/next.md"


class TestReplay:
    @pytest.mark.parametrize("position", range(len(CASE_IDS)), ids=CASE_IDS)
    def test_gives_the_recorded_result(self, position):
        entry, case = load_corpus()["entries"][position], CASE_IDS[position]
        fn = entry["fn"]
        call = find_public(fn, case)
        # The reference called lines.map(repair), so some repair entries also hold an index and the array.
        recorded = entry["args"][:1] if fn == "repair" else entry["args"]
        args = copy.deepcopy(recorded)
        result = to_recorded(call(*args))
        for what, expected, actual in (("result", entry["result"], result), ("arguments", recorded, args)):
            found = first_difference(expected, actual)
            if found is not None:
                pytest.fail(f"{case}: {call.__name__} {what}{found}", pytrace=False)

    def test_has_one_uniquely_named_case_for_each_entry_of_the_31_functions(self, corpus):
        assert len(CASE_IDS) == len(corpus["entries"])
        assert len(set(CASE_IDS)) == len(CASE_IDS)
        assert {case.rsplit("-", 1)[0] for case in CASE_IDS} == set(PURE_EXPORTS)
        assert len(PURE_EXPORTS) == 31

    def test_numbers_the_cases_of_each_function_from_zero(self):
        entries = [{"fn": fn} for fn in ("parse", "parse", "waits", "parse")]
        assert number_cases(entries) == ["parse-0", "parse-1", "waits-0", "parse-2"]
        assert number_cases([]) == []


@dataclasses.dataclass
class Record:
    line: int

    def to_json(self):
        return {"at": self.line}


class TestComparison:
    @pytest.mark.parametrize(
        ("expected", "actual", "message"),
        [
            pytest.param(True, 1, ": expected True, got 1", id="true and 1"),
            pytest.param(0, False, ": expected 0, got False", id="0 and false"),
            pytest.param(1, 1.0, ": expected 1, got 1.0", id="1 and 1.0"),
            pytest.param(3, 4, ": expected 3, got 4", id="two numbers"),
            pytest.param(None, "", ": expected None, got ''", id="null and empty text"),
            pytest.param([1], (1,), ": expected [1], got (1,)", id="list and tuple"),
            pytest.param({"at": 1, "ask": None}, {"at": 1}, "['ask']: missing, expected None", id="null and no key"),
            pytest.param({"at": 1}, {"at": 1, "ask": None}, "['ask']: unexpected, got None", id="extra key"),
            pytest.param([{"at": 1}, {"at": 2}], [{"at": 1}], "[1]: missing, expected {'at': 2}", id="one row fewer"),
            pytest.param(["a"], ["a", "b"], "[1]: unexpected, got 'b'", id="one row more"),
            pytest.param([], [""], "[0]: unexpected, got ''", id="no row and one row"),
            pytest.param(
                [{"here": True}, {"here": True}],
                [{"here": True}, {"here": 1}],
                "[1]['here']: expected True, got 1",
                id="nested in the last row",
            ),
            pytest.param("plan", "plan\n", ": character 4: expected 'plan', got 'plan\\n'", id="longer text"),
            pytest.param("😀", "\ud83d\ude00", r": character 0: expected '😀', got '\ud83d\ude00'", id="split pair"),
        ],
    )
    def test_says_where_two_values_differ(self, expected, actual, message):
        assert first_difference(expected, actual) == message

    @pytest.mark.parametrize(
        ("expected", "actual"),
        [
            pytest.param({"a": 1, "b": [None, "x"]}, {"b": [None, "x"], "a": 1}, id="another key order"),
            pytest.param([], [], id="empty lists"),
            pytest.param("a\ud800", "a\ud800", id="lone surrogates"),
            pytest.param(None, None, id="null"),
        ],
    )
    def test_accepts_equal_values(self, expected, actual):
        assert first_difference(expected, actual) is None

    def test_shows_only_the_place_of_a_change_at_the_end_of_a_long_text(self):
        same = "x" * 1_000_000
        message = first_difference([same + "a"], [same + "\ud800"])
        context = "x" * 40
        assert message == rf"[0]: character 1000000: expected '{context}a', got '{context}\ud800'"

    def test_keeps_the_message_short_when_huge_values_have_different_types(self):
        rows = [{"text": "x" * 1_000_000, "at": 1}] * 100_000
        for expected, actual in ((rows, None), (None, rows), ({"rows": rows}, {}), ({}, {"rows": rows})):
            message = first_difference(expected, actual)
            assert message is not None
            assert len(message) < 500

    def test_converts_a_record_alone_or_in_a_list_but_refuses_a_plain_dict(self):
        assert to_recorded(Record(3)) == {"at": 3}
        assert to_recorded([Record(3), Record(5)]) == [{"at": 3}, {"at": 5}]
        assert to_recorded(["a", "b"]) == ["a", "b"]
        assert to_recorded([]) == []
        assert to_recorded(None) is None
        for result in ({"at": 3}, [Record(3), {"at": 5}]):
            with pytest.raises(TypeError, match="plain dict"):
                to_recorded(result)
