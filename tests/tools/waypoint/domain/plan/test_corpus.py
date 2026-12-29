from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REFERENCE = Path(__file__).resolve().parents[2] / "fixtures" / "reference"
CORPUS = REFERENCE / "plan_corpus.json"
PURE_EXPORTS = (
    "parse current outline content details waits planPath lint repair tidy toggle point retitle add "
    "redetail remove shift moved follow setWait endWait unfit visible unhidden literal unpointed verdict nudge"
).split()


@pytest.fixture(scope="module")
def corpus():
    with CORPUS.open(encoding="utf-8") as source:
        return json.load(source)


class TestReference:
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
        assert len(names) == 75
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
