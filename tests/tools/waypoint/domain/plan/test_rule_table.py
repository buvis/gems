from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
import waypoint.domain.plan as library

from tests.tools.waypoint.domain.plan.test_corpus import PURE_EXPORTS, PYTHON_NAMES, load_corpus

ROOT = Path(__file__).resolve().parents[5]
REFERENCE = ROOT / "tests" / "tools" / "waypoint" / "fixtures" / "reference"
LEFT_OUT = "left out: "
LATER = "later: 00293"


def load_rules():
    return json.loads((REFERENCE / "rules.json").read_text(encoding="utf-8"))


def load_table():
    return json.loads((REFERENCE / "rule_table.json").read_text(encoding="utf-8"))


def missing_rows(rules, table):
    return sorted(set(rules) - set(table))


def unexpected_rows(rules, table):
    return sorted(set(table) - set(rules))


def docstring_of(node_id, root=ROOT):
    """Return the docstring of the test that a node id names, or None when there is no such test."""
    parts = node_id.split("::")
    if len(parts) != 3 or not parts[0].endswith(".py"):
        return None
    path = root / parts[0]
    if not path.is_file():
        return None
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.ClassDef) and node.name == parts[1]:
            for method in node.body:
                if isinstance(method, ast.FunctionDef) and method.name == parts[2]:
                    return ast.get_docstring(method, clean=False)
    return None


def left_out_rows(table):
    return sorted(name for name, value in table.items() if value.startswith(LEFT_OUT))


def wrong_ported_rows(table, root=ROOT):
    ported = {name: value for name, value in table.items() if not value.startswith(LEFT_OUT) and value != LATER}
    return sorted(name for name, value in ported.items() if docstring_of(value, root) != name)


def export_gaps(expected, found):
    return sorted(set(expected) - set(found)), sorted(set(found) - set(expected))


class TestRuleTable:
    def test_each_reference_rule_has_a_row(self):
        rules, table = load_rules(), load_table()
        assert rules
        assert missing_rows(rules, table) == []

    def test_has_no_row_for_a_rule_that_the_reference_lacks(self):
        assert unexpected_rows(load_rules(), load_table()) == []

    def test_names_a_python_test_or_a_reason_in_each_row(self):
        table = load_table()
        for name, value in table.items():
            assert isinstance(value, str), name
            if value.startswith(LEFT_OUT):
                reason = value.removeprefix(LEFT_OUT)
                assert reason.strip() and "\n" not in reason, name
            else:
                assert value.startswith("tests/tools/waypoint/"), name

    def test_no_row_is_later(self):
        """Each rule that PRD 00293 owned has a pytest or a reason: no row keeps the value later."""
        assert [name for name, value in load_table().items() if value.startswith("later")] == []

    def test_each_ported_row_names_a_real_test(self):
        table = load_table()
        ported = {name: value for name, value in table.items() if not value.startswith(LEFT_OUT)}
        assert len(ported) >= 85
        assert wrong_ported_rows(table) == []
        assert len(set(ported.values())) == len(ported)

    def test_leaves_out_only_rules_that_are_about_the_herdr_panel_or_that_waypoint_never_does(self):
        left_out = left_out_rows(load_table())
        assert 50 <= len(left_out) < len(load_table())
        for name in left_out:
            assert name not in {
                "plan.mjs refuses an insertion that would already be finished",
                "a plan is stale when commits came after its last change, and not while it has an open edit",
            }

    def test_reports_a_missing_and_an_unexpected_row(self):
        rules = ["a", "b"]
        assert missing_rows(rules, {"a": LEFT_OUT}) == ["b"]
        assert unexpected_rows(rules, {"a": LEFT_OUT, "b": LEFT_OUT, "c": LEFT_OUT}) == ["c"]
        assert missing_rows(rules, {"a": LEFT_OUT, "b": LEFT_OUT}) == []
        assert unexpected_rows(rules, {"a": LEFT_OUT, "b": LEFT_OUT}) == []

    def test_reports_a_row_whose_test_or_docstring_is_wrong(self, tmp_path):
        tests = tmp_path / "t"
        tests.mkdir()
        (tests / "test_x.py").write_text(
            'class TestX:\n    def test_y(self):\n        """rule one"""\n\n    def test_z(self):\n        pass\n',
            encoding="utf-8",
        )
        good = "t/test_x.py::TestX::test_y"
        assert docstring_of(good, tmp_path) == "rule one"
        table = {
            "rule one": good,
            "rule two": good,
            "rule three": "t/test_x.py::TestX::test_z",
            "rule four": "t/test_x.py::TestX::test_gone",
            "rule five": "t/test_x.py::TestGone::test_y",
            "rule six": "t/test_gone.py::TestX::test_y",
            "rule seven": "t/test_x.py::test_y",
            "rule eight": LEFT_OUT + "a reason",
        }
        assert wrong_ported_rows(table, tmp_path) == [
            "rule five",
            "rule four",
            "rule seven",
            "rule six",
            "rule three",
            "rule two",
        ]


class TestCorpusExports:
    def test_corpus_covers_each_pure_export(self):
        corpus = load_corpus()
        used = {entry["fn"] for entry in corpus["entries"]}
        assert export_gaps(PURE_EXPORTS, used) == ([], [])
        assert export_gaps(PURE_EXPORTS, corpus["header"]["exports"]) == ([], [])
        assert len(PURE_EXPORTS) == len(set(PURE_EXPORTS)) == 31

    def test_has_a_public_function_for_each_pure_export_and_no_other_function(self):
        names = sorted(PYTHON_NAMES.get(fn, fn) for fn in PURE_EXPORTS)
        classes = {"Move", "Verdict"}
        constants = {"CHECK_MAX", "WAIT_MS"}
        assert export_gaps(names, set(library.__all__) - classes - constants) == ([], [])
        for name in names:
            assert callable(getattr(library, name)), name

    def test_exports_the_wait_check_limits(self):
        assert {"CHECK_MAX", "WAIT_MS"} <= set(library.__all__)
        assert type(library.CHECK_MAX) is type(library.WAIT_MS) is int
        assert library.CHECK_MAX == 300
        assert library.WAIT_MS == 30000

    @pytest.mark.parametrize(
        ("found", "missing", "unexpected"),
        [
            pytest.param(PURE_EXPORTS[1:], [PURE_EXPORTS[0]], [], id="one export missing"),
            pytest.param([*PURE_EXPORTS, "probe"], [], ["probe"], id="one export unexpected"),
            pytest.param([*PURE_EXPORTS[2:], "locate"], PURE_EXPORTS[:2], ["locate"], id="both"),
            pytest.param(PURE_EXPORTS, [], [], id="equal"),
        ],
    )
    def test_reports_a_missing_and_an_unexpected_export(self, found, missing, unexpected):
        assert export_gaps(PURE_EXPORTS, found) == (sorted(missing), sorted(unexpected))
