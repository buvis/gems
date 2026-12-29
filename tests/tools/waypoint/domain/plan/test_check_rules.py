from __future__ import annotations

from waypoint.domain.plan import lint, literal, nudge, outline, unfit, unhidden, unpointed, verdict, visible, waits
from waypoint.domain.plan.checks import CHECK_MAX, WAIT_MS, Verdict


class TestVerdict:
    def test_ends_the_wait_only_on_exit_code_zero(self):
        assert verdict({"code": 0, "stdout": "", "stderr": ""}).to_json() == {"over": True, "text": "the wait is over"}
        assert verdict({"code": 1, "stdout": "ok"}).over is False
        assert verdict({"code": 0, "stderr": "warning"}).over is True
        for code in (-9, False, "0"):
            assert verdict({"code": code}).over is False
        assert verdict({"code": 0}, True).over is False
        assert verdict({"code": 0, "message": "killed"}, True).to_json() == {
            "over": False,
            "text": "still waiting (no result: killed)",
        }

    def test_reports_over_as_a_boolean_on_success_and_failure(self):
        success = verdict({"code": 0})
        assert success.over is True
        assert success.to_json()["over"] is True
        result = verdict({"code": 1, "stderr": ""})
        assert isinstance(result, Verdict)
        assert result.over is False
        assert result.to_json()["over"] is False
        assert result.to_json() == {"over": False, "text": "still waiting (exit 1)"}

    def test_shows_a_lone_surrogate_in_the_answer_as_it_is(self):
        text = verdict({"code": 1, "stderr": "a\ud800b"}).text
        assert text == "still waiting (exit 1: a\ud800b)"

    def test_shows_a_hidden_character_of_the_answer_as_its_code(self):
        assert verdict({"code": 1, "stderr": "\x1b[2Ano\u200b file"}).text == (
            "still waiting (exit 1: <U+001B>[2Ano<U+200B> file)"
        )
        assert verdict({"code": 1, "stderr": "\U000e0041"}).text == "still waiting (exit 1: <U+E0041>)"

    def test_cuts_the_answer_at_160_utf16_units_and_keeps_a_complete_pair(self):
        pair = "\U0001f600"
        kept = verdict({"code": 1, "stderr": "x" * 158 + pair}).text
        assert kept == f"still waiting (exit 1: {'x' * 158}{pair})"

    def test_drops_the_character_after_a_complete_pair_on_a_cut(self):
        pair = "\U0001f600"
        text = verdict({"code": 1, "stderr": "x" * 158 + pair + "y"}).text
        assert text == f"still waiting (exit 1: {'x' * 158}{pair})"

    def test_keeps_the_high_half_of_a_pair_that_the_cut_splits(self):
        text = verdict({"code": 1, "stderr": "x" * 159 + "\U0001f600"}).text
        assert text == f"still waiting (exit 1: {'x' * 159}\ud83d)"

    def test_cuts_a_long_answer(self):
        assert verdict({"code": 2, "stderr": "x" * 400}).text == f"still waiting (exit 2: {'x' * 160})"

    def test_joins_the_lines_of_the_answer(self):
        text = verdict({"code": 127, "stdout": "", "stderr": "sh: gh:\n command not found\n"}).text
        assert text == "still waiting (exit 127: sh: gh: command not found)"

    def test_leaves_the_step_waiting_when_there_is_no_result(self):
        waiting = {"over": False, "text": "still waiting (no result)"}
        assert verdict({}).over is False
        for result in (None, {"code": None, "stdout": "", "stderr": ""}):
            assert verdict(result).to_json() == waiting
        assert verdict("boom").text == "still waiting (no result: boom)"
        assert verdict({"message": "timed out"}, True).text == "still waiting (no result: timed out)"

    def test_shows_only_the_exit_code_when_stderr_is_missing_or_null(self):
        for result in ({"code": 2}, {"code": 127, "stderr": None}):
            expected = {"over": False, "text": f"still waiting (exit {result['code']})"}
            assert verdict(result).to_json() == expected
            assert verdict({**result, "message": "killed"}).to_json() == expected

    def test_shows_false_zero_and_literal_stderr_as_javascript_strings(self):
        for stderr, text in ((False, "false"), (0, "0"), ("undefined", "undefined"), ("null", "null")):
            assert verdict({"code": 2, "stderr": stderr, "message": "killed"}).to_json() == {
                "over": False,
                "text": f"still waiting (exit 2: {text})",
            }


class TestVisible:
    def test_shows_a_lone_surrogate_as_its_code(self):
        assert visible("a\ud834") == "a<U+D834>"
        assert visible("a\udd73b") == "a<U+DD73>b"

    def test_shows_a_pair_of_surrogates_and_a_character_above_ffff_as_one_code(self):
        assert visible("a\U0001d173c") == "a<U+1D173>c"
        assert visible("a\ud834\udd73c") == "a<U+1D173>c"
        assert visible("a\xa0b\U0001d173c\ud834") == "a<U+00A0>b<U+1D173>c<U+D834>"

    def test_shows_a_character_that_is_not_printable_ascii_as_its_code(self):
        assert visible("curl https://g\u0456thub.com/x") == "curl https://g<U+0456>thub.com/x"
        assert visible("a\xa0b") == "a<U+00A0>b"

    def test_cuts_a_check_above_300_units_only(self):
        assert visible("a" * 300) == "a" * 300
        assert visible("a" * 301) == "a" * 300 + " ..."

    def test_counts_a_character_above_ffff_as_two_units_for_the_cut(self):
        assert visible("a" * 299 + "\U0001d173") == "a" * 299 + "<U+D834> ..."


class TestUnfit:
    def test_refuses_a_check_above_300_units_and_a_character_that_is_not_printable_ascii(self):
        assert CHECK_MAX == 300
        assert unfit("a" * 300) is None
        assert unfit("a" * 301) == "is longer than 300 characters"
        assert unfit("a\u0456b") == "holds a character that is not printable ASCII"
        assert unfit("a" * 299 + "\U0001d173") == "is longer than 300 characters"


class TestUnhidden:
    def test_keeps_letters_and_codes_control_and_hidden_characters(self):
        assert unhidden("Tom\xe1\u0161\x1b[2J\u200b") == "Tom\xe1\u0161<U+001B>[2J<U+200B>"
        for code in [*range(0x20), *range(0x7F, 0xA0)]:
            assert unhidden(f"a{chr(code)}b") == f"a<U+{code:04X}>b"

    def test_codes_a_tag_character_whole_and_as_a_pair(self):
        assert unhidden("a\U000e0041b") == "a<U+E0041>b"
        assert unhidden("a\udb40\udc41b") == "a<U+E0041>b"


class TestLiteral:
    def test_escapes_three_or_more_leading_marks_only(self):
        assert literal(">>> Verify the server") == "\\>\\>\\> Verify the server"
        assert literal("Verify > the server") == "Verify > the server"
        assert literal("> a quote") == "> a quote"
        assert literal(">> two") == ">> two"


class TestUnpointed:
    def test_takes_the_pointer_off_a_sub_step_and_escapes_the_other_marks(self):
        details = ">>> - [ ] a1\n- >>> a2\n1. [ ] >>> a3\n- > quote\ntext > more"
        assert unpointed(details) == "- [ ] a1\n- \\>\\>\\> a2\n1. [ ] \\>\\>\\> a3\n- > quote\ntext > more"
        assert unpointed("Try it:\n>>> print(1)\n  >>>> deep\n>> two") == (
            "Try it:\n\\>\\>\\> print(1)\n  \\>\\>\\>\\> deep\n>> two"
        )

    def test_shows_a_code_block_as_written(self):
        fenced = "```python\n>>> - 1\n- [-] x\n```"
        assert unpointed(fenced) == fenced
        assert unpointed("~~~\n>>> a\n~~~\n>>> b") == "~~~\n>>> a\n~~~\n\\>\\>\\> b"
        assert unpointed("```\n~~~\n>>> a\n```\n>>> b") == "```\n~~~\n>>> a\n```\n\\>\\>\\> b"


class TestNudge:
    plan = {"file": "/r/plans/next-master.md"}
    found = ['line 1: remove the ">>>"', "line 2:\ta\r\nb"]

    def test_gives_one_line_that_names_the_file_and_the_rule(self):
        for words in (nudge(self.plan), nudge(self.plan, self.found, False), nudge(self.plan, self.found, True)):
            assert "\n" not in words
            assert self.plan["file"] in words
            assert "AGENTS.md" in words
        assert not any(char in nudge(self.plan, ["a\tb\r\nc"], False) for char in "\t\r\n")

    def test_calls_a_plan_old_only_when_it_is_stale(self):
        assert "older than HEAD" in nudge(self.plan)
        assert "older than HEAD" not in nudge(self.plan, self.found, False)
        assert "older than HEAD" in nudge(self.plan, self.found, True)

    def test_does_not_ask_to_commit_a_plan_outside_git(self):
        assert "commit" in nudge(self.plan, self.found, False)
        assert "commit" not in nudge({**self.plan, "git": False}, self.found, False)

    def test_asks_to_verify_the_waits_of_a_stale_plan_only(self):
        assert 'plan.mjs waits"' in nudge(self.plan)
        assert "plan.mjs waits" not in nudge(self.plan, self.found, False)
        assert "plan.mjs waits" not in nudge(self.plan, [], False, True)

    def test_asks_for_a_commit_only_when_the_plan_has_no_other_fault(self):
        words = nudge(self.plan, [], False, True)
        assert "no commit holds" in words
        assert "older than HEAD" not in words
        assert "no commit holds" not in nudge(self.plan, self.found, False, True)
        assert "older than HEAD" in nudge(self.plan, [], True, True)


class TestConstants:
    def test_gives_a_wait_check_30_seconds(self):
        assert WAIT_MS == 30000


class TestReferenceRules:
    def test_shows_a_pointer_that_is_text_as_written(self):
        """a >>> that is text is shown as written, never as the quotes of Markdown"""
        assert literal(">>> Verify the server") == "\\>\\>\\> Verify the server"
        assert literal("Verify > the server") == "Verify > the server"
        assert literal("> a quote") == "> a quote"
        details = ">>> - [ ] a1\n- >>> a2\n1. [ ] >>> a3\n- > quote\ntext > more"
        assert unpointed(details) == "- [ ] a1\n- \\>\\>\\> a2\n1. [ ] \\>\\>\\> a3\n- > quote\ntext > more"
        assert unpointed("Try it:\n>>> print(1)\n  >>>> deep\n>> two") == (
            "Try it:\n\\>\\>\\> print(1)\n  \\>\\>\\>\\> deep\n>> two"
        )
        fenced = "```\n>>> print(1)\n- >>> x\n>>> - [ ] a\n```"
        assert unpointed(fenced) == fenced
        assert unpointed("~~~\n>>> a\n~~~\n>>> b") == "~~~\n>>> a\n~~~\n\\>\\>\\> b"
        assert unpointed(">>>\n- item") == "\\>\\>\\>\n- item"

    def test_shows_details_without_the_pointer_of_a_sub_step(self):
        """details are shown without the pointer of a sub-step, because Markdown draws >>> as quotes"""
        assert unpointed(">>> - [ ] a1\n  >>> 1. a2\ntext > more") == "- [ ] a1\n  1. a2\ntext > more"

    def test_reads_a_pointer_in_the_preview_inside_one_line_only(self):
        """the preview of details reads a pointer inside one line only: a >>> near a marker on another line \
is shown as written"""
        lone_dash = outline("1. A\n   -\n\n   >>> print(1)\n2. B")[0].details
        lone_prompt = outline("1. A\n   >>>\n   - item\n2. B")[0].details
        assert [lone_dash, lone_prompt] == ["-\n\n>>> print(1)", ">>>\n- item"]
        assert [unpointed(lone_dash), unpointed(lone_prompt)] == [
            "-\n\n\\>\\>\\> print(1)",
            "\\>\\>\\>\n- item",
        ]
        assert unpointed("- item\n\n>>> print(1)\n>>> - sub") == "- item\n\n\\>\\>\\> print(1)\n- sub"
        assert unpointed("```\n~~~\n>>> a\n```\n>>> b") == "```\n~~~\n>>> a\n```\n\\>\\>\\> b"

    def test_gives_the_words_for_an_agent_in_one_line(self):
        """the words for an agent are one line, so a terminal cannot send them in parts"""
        plan = {"file": "/r/plans/next-master.md"}
        found = lint("1. >>> a\n>>> 2. b DONE.")
        for words in (nudge(plan), nudge(plan, found, False), nudge(plan, found, True)):
            assert "\n" not in words
            assert plan["file"] in words
            assert "AGENTS.md" in words
        assert "older than HEAD" in nudge(plan)
        assert "older than HEAD" not in nudge(plan, found, False)
        for problem in found:
            assert problem in nudge(plan, found, True)
        assert "older than HEAD" in nudge(plan, found, True)
        assert not any(char in "".join(lint("2.\t>>> x\r")) for char in "\t\r\n")
        assert not any(char in nudge(plan, ["a\tb\r\nc"], False) for char in "\t\r\n")
        assert "commit" in nudge(plan, found, False)
        assert "commit" not in nudge({**plan, "git": False}, found, False)
        for words in (nudge(plan), nudge(plan, found, True)):
            assert '"node ~/.config/herdr-app/bin/plan.mjs waits"' in words, words
        for words in (nudge(plan, found, False), nudge(plan, [], False, True)):
            assert "plan.mjs waits" not in words, words

    def test_asks_for_a_commit_only_for_a_plan_with_edits_that_no_commit_holds(self):
        """a plan with edits that no commit holds asks for a commit only"""
        plan = {"file": "/r/plans/next-master.md"}
        found = lint("1. >>> a\n>>> 2. b DONE.")
        words = nudge(plan, [], False, True)
        assert "no commit holds" in words
        assert "older than HEAD" not in words
        assert "\n" not in words
        assert "no commit holds" not in nudge(plan, found, False, True)
        assert "older than HEAD" in nudge(plan, [], True, True)

    def test_ends_a_wait_only_when_its_check_exits_zero_and_gives_the_reason_otherwise(self):
        """a wait is over only when its check exits 0: each other result leaves the step waiting, with the \
reason"""
        assert verdict({"code": 0, "stdout": "", "stderr": ""}).to_json() == {"over": True, "text": "the wait is over"}
        assert verdict({"code": 1, "stdout": "", "stderr": ""}).to_json() == {
            "over": False,
            "text": "still waiting (exit 1)",
        }
        assert verdict({"code": 127, "stdout": "", "stderr": "sh: gh:\n command not found\n"}).to_json() == {
            "over": False,
            "text": "still waiting (exit 127: sh: gh: command not found)",
        }
        assert verdict(Exception("timed out")).text == "still waiting (no result: timed out)"
        assert verdict({"code": None, "stdout": "", "stderr": ""}).text == "still waiting (no result)"
        assert verdict(None).text == "still waiting (no result)"
        assert verdict("boom").text == "still waiting (no result: boom)"
        assert verdict({"code": 2, "stderr": "x" * 400}).text == f"still waiting (exit 2: {'x' * 160})"
        assert verdict({"code": 0, "message": "killed"}, True).to_json() == {
            "over": False,
            "text": "still waiting (no result: killed)",
        }
        timeout = Exception("spawnSync /bin/sh ETIMEDOUT")
        assert verdict(timeout, True).to_json() == {
            "over": False,
            "text": "still waiting (no result: spawnSync /bin/sh ETIMEDOUT)",
        }
        assert WAIT_MS == 30000
        assert verdict({"code": 1, "stderr": "\x1b[2Ano\u200b file"}).text == (
            "still waiting (exit 1: <U+001B>[2Ano<U+200B> file)"
        )
        assert verdict(Exception("gone\x1bc"), True).text == "still waiting (no result: gone<U+001B>c)"

    def test_refuses_a_check_that_a_person_cannot_read_before_the_click(self):
        """a check that a person cannot read before the click never runs: it is too long, or it holds a \
character that is not printable ASCII"""
        odd = "holds a character that is not printable ASCII"
        assert CHECK_MAX == 300
        assert unfit("test -f " + "a" * (CHECK_MAX - 8)) is None
        assert unfit("test -f " + "a" * (CHECK_MAX - 7)) == "is longer than 300 characters"
        assert unfit("".join(chr(32 + i) for i in range(95))) is None
        for code in (9, 13, 0x7F, 0xAD, 0x200B, 0x202E, 0x2066, 0xFEFF, 0xE0041):
            assert unfit(f"test -f a{chr(code)}b") == odd, hex(code)
        assert unfit(f"test -f ok{chr(0xA0)}#{chr(0xA0)}note; touch ran.txt") == odd
        for code in (0xA0, 0x34F, 0x1680, 0x2000, 0x2003, 0x200A, 0x202F, 0x205F, 0x3000):
            assert unfit(f"test -f a{chr(code)}b") == odd, hex(code)
        look = f"curl https://g{chr(0x456)}thub.com/x"
        assert [unfit(look), visible(look)] == [odd, "curl https://g<U+0456>thub.com/x"]
        assert unfit(f"test -f caf{chr(0xE9)}.txt") == odd
        assert visible(f"a{chr(0xA0)}b{chr(0x1D173)}c{chr(0xD834)}") == "a<U+00A0>b<U+1D173>c<U+D834>"
        assert unhidden(f"Tom{chr(0xE1)}{chr(0x161)}{chr(0x1B)}[2J{chr(0x200B)}") == (
            f"Tom{chr(0xE1)}{chr(0x161)}<U+001B>[2J<U+200B>"
        )
        for code in range(0xA0):
            if code < 0x20 or code >= 0x7F:
                assert unhidden(f"a{chr(code)}b") == f"a<U+{code:04X}>b", hex(code)
        plan = (
            f"1. a (waiting for b)\n   Wait check: `test -f a{chr(0x202E)}b`\n"
            f"2. c (waiting for d)\n   Wait check: `{'x' * 301}`"
        )
        assert [w.unfit for w in waits(plan)] == [odd, "is longer than 300 characters"]
        faults = lint(plan)
        assert len(faults) == 2
        assert faults[0].startswith(
            "line 2: the wait check holds a character that is not printable ASCII: "
            "write one short command in printable ASCII characters"
        )
        assert faults[1].startswith("line 4: the wait check is longer than 300 characters: write one short command")
