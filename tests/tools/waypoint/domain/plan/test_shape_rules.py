from __future__ import annotations

import time

from waypoint.domain.plan import (
    content,
    current,
    details,
    end_wait,
    lint,
    outline,
    parse,
    plan_path,
    remove,
    repair,
    shift,
    toggle,
    waits,
)

PM = "docs/dev/project-management"

PLAN = """1. Walk the findings. DONE 2026-12-11.
   1. First report: 15 accepted.
>>> 3. Drain the backlog: autoclaude
   - Order: 00051 after 00048.
4. Repeat until the backlog stays empty

Parallel: nothing now."""

BOXES = """- [x] run 00252
- [ ] run 00253
- [ ] run 00255"""

PROMPTS = """1. Review PRD 256 DONE 2026-12-11.
   Read the review record first.
>>> 2. Start PRD 257
   Run /autopilot:run-autopilot 00257.

   Constraints:
   - no loop
     - not even a short one
   - commit through warrant
3. Ship"""

WAITING = """1. Build DONE 2026-12-24.
>>> 2. Start the server (waiting for the user)
   Wait check: `curl -sf http://127.0.0.1:8002/health`
   Why: the run needs it.
3. Rerun the eval (waiting for the server of step 2)
   Why: no pair is replayed.
   Wait check: test -f run/server-start.txt
4. Decide the name (Waiting for  the user )
   Wait check: false
5. Write the report
6. Ask again (waiting for the user) DONE 2026-12-24."""


def wait_json(line, label, who, check, at, title, *, hand=False):
    return {
        "line": line,
        "label": label,
        "who": who,
        "check": check,
        "at": at,
        "hand": hand,
        "ask": None,
        "unfit": None,
        "title": title,
    }


class TestPlanPath:
    def test_names_the_file_after_the_branch(self):
        """a plan file is named after its branch, so two branches never edit the same file"""
        assert plan_path("/r", "feature/bim-ids") == f"/r/{PM}/plans/next-feature-bim-ids.md"
        assert plan_path("/r", "master") == f"/r/{PM}/plans/next-master.md"
        assert plan_path("/r", None) == f"/r/{PM}/plans/next.md"


class TestCurrentStep:
    def test_is_the_pointer_line_with_the_lines_indented_below_it(self):
        """the current step is the >>> line, and the lines indented below it belong to it"""
        rows = parse(PLAN)
        assert [r.current for r in rows] == [False, False, True, True, False, False, False]
        assert [r.here for r in rows] == [False, False, True, False, False, False, False]
        assert current(PLAN) == "3. Drain the backlog: autoclaude"

    def test_is_the_first_open_step_without_a_pointer(self):
        """without >>> the first open step is the current one, so a plain checklist shows where we are"""
        assert [r.here for r in parse(BOXES)] == [False, True, False]
        assert current(BOXES) == "2. run 00253"
        assert current("- [x] a\n- [x] b") is None
        assert current("free text") is None

    def test_keeps_a_pointer_behind_a_marker_as_text(self):
        """a >>> behind the marker of a step is not the pointer: it stays in the text, where the person \
sees it"""
        rows = parse("1. first DONE 2026-12-11.\n2. close 256\n3. >>> Implement 257")
        assert [(r.here, r.text) for r in rows] == [
            (False, "first DONE 2026-12-11."),
            (True, "close 256"),
            (False, ">>> Implement 257"),
        ]
        assert current("1. a\n2. >>> close 256") == "1. a"
        assert parse("- [ ] a\n- [ ] >>> b")[1].text == ">>> b"
        heading = parse("# >>> title")[0]
        assert (heading.text, heading.here) == (">>> title", False)


class TestRows:
    def test_dims_the_lines_below_a_finished_step_and_keeps_the_written_number(self):
        """a finished step dims the lines below it too, and a step keeps the number that was written"""
        rows = parse(PLAN)
        assert [r.done for r in rows] == [True, True, False, False, False, False, False]
        assert [r.label for r in rows if not r.blank] == ["1.", "1.", "3.", "1.", "4.", None]
        assert rows[2].text == "Drain the backlog: autoclaude"

    def test_counts_bullets_again_below_a_heading_and_inside_a_step(self):
        """bullets are counted, and the count starts again below a heading and inside a step"""
        rows = parse("- a\n- b\n  - b1\n  - b2\n## Later\n- c")
        assert [r.label for r in rows] == ["1.", "2.", "1.", "2.", None, "1."]

    def test_reads_a_checked_box_as_done_and_a_heading_as_a_heading(self):
        """a checked box and a heading are read as done and as a heading"""
        head, box, opened = parse("## Done\n- [x] **00050 closed.**\n- [ ] open")
        assert head.head is True
        assert head.text == "Done"
        assert head.done is False
        assert (box.done, box.text) == (True, "**00050 closed.**")
        assert (opened.done, opened.text) == (False, "open")

    def test_keeps_the_count_through_a_heading_inside_the_details_of_a_step(self):
        """a heading inside the details of a step does not start the count of the bullets again"""
        labels = [r.label for r in outline("- a\n  # Context\n  text\n- b\n- c")]
        assert labels == ["1.", "2.", "3."]

    def test_finishes_a_step_only_by_done_with_a_date_or_at_the_end(self):
        """the word DONE inside a sentence finishes nothing; DONE with a date or at the end of the line \
does"""

        def done(line):
            return parse(line)[0].done

        assert done("2. Mark the PRD DONE in the tracker") is False
        assert [done(line) for line in ("1. a DONE 2026-12-01 (two findings)", "1. a DONE.", "1. a DONE")] == [True] * 3
        assert toggle("1. a DONE 2026-12-01 (two findings)", 0, "2026-12-12") == "1. a"

    def test_reads_a_child_that_a_tab_indents_as_part_of_its_parent(self):
        """a child that is indented with a tab belongs to its parent: copy, move and delete take it along"""
        plan = "  - Parent\n\t- Child\n  - Next"
        assert [r.text for r in outline(plan)] == ["Parent", "Next"]
        assert [content(plan, 0), details(plan, 0), remove(plan, 0)] == ["Parent\n\n- Child", "- Child", "  - Next"]
        assert shift(plan, 2, -1) == "  - Next\n  - Parent\n\t- Child"

    def test_ends_a_code_fence_at_a_line_of_its_marks_alone(self):
        """a code fence ends at a line of its marks alone, and a fence in the details of a step ends with \
the details"""
        fenced = "1. A\n   ````\n   ````example\n   - code\n   ````\n2. B"
        assert [r.text for r in outline(fenced)] == ["A", "B"]
        assert [r.step for r in parse(fenced)] == [True, False, False, False, False, True]
        assert [r.text for r in outline("1. A\n   ```\n   code\n2. B")] == ["A", "B"]
        assert current("1. A DONE 2026-12-13.\n   ```\n   code\n2. B") == "2. B"


class TestOutline:
    def test_shows_each_step_once_and_not_its_details(self):
        """the overview shows each step once, and its details are not rows"""
        rows = outline(PROMPTS)
        assert [(r.line, r.label, r.text) for r in rows] == [
            (0, "1.", "Review PRD 256 DONE 2026-12-11."),
            (2, "2.", "Start PRD 257"),
            (9, "3.", "Ship"),
        ]
        assert [(r.done, r.here) for r in rows] == [(True, False), (False, True), (False, False)]
        assert rows[0].details == "Read the review record first."
        mixed = outline("# Now\nfree text\n\n- a\n  more")
        assert ["" if r.blank else r.text for r in mixed] == ["Now", "free text", "", "a"]


class TestDetails:
    def test_are_the_lines_below_a_step_without_their_indent(self):
        """the details of a step are the lines below it, without their indent"""
        expected = (
            "Run /autopilot:run-autopilot 00257.\n\nConstraints:\n- no loop\n  - not even a short one\n"
            "- commit through warrant"
        )
        assert details(PROMPTS, 2) == expected
        assert details(PROMPTS, 9) == ""

    def test_lose_the_indent_of_their_step_in_columns(self):
        """details lose the indent of their step in columns: a tab after it keeps its width"""
        assert details("- A\n  plain\n  \tdeep\n- B", 0) == "plain\n  deep"


class TestContent:
    def test_is_the_text_without_marks_then_the_details(self):
        """a step is copied as its text without the marks, then its details"""
        assert content(PROMPTS, 0) == "Review PRD 256\n\nRead the review record first."
        assert content(PROMPTS, 9) == "Ship"
        assert content("- [x] a\n  b", 0) == "a\n\nb"


class TestWaits:
    def test_reads_a_wait_from_the_end_of_the_line_and_its_check_from_the_details(self):
        """a step waits when its line ends with (waiting for ...), and the Wait check line of its details \
holds its command"""
        found = [w.to_json() for w in waits(WAITING)]
        assert found == [
            wait_json(1, "2.", "the user", "curl -sf http://127.0.0.1:8002/health", 2, "Start the server"),
            wait_json(4, "3.", "the server of step 2", "test -f run/server-start.txt", 6, "Rerun the eval"),
            wait_json(7, "4.", "the user", "false", 8, "Decide the name", hand=True),
        ]
        assert waits("- [x] a (waiting for b)\n  Wait check: `x`") == []
        assert lint(WAITING) == []
        rows = [r for r in outline(WAITING) if r.step]
        assert [r.wait.who if r.wait else None for r in rows] == [
            None,
            "the user",
            "the server of step 2",
            "the user",
            None,
            None,
        ]
        assert current(WAITING) == "2. Start the server (waiting for the user)"
        tail = waits(
            "1. Wait (waiting for A) then go\n2. Go (waiting for B (the second one))\n   Wait check: `test -f b`"
        )
        assert [w.to_json() for w in tail] == [wait_json(1, "2.", "B (the second one)", "test -f b", 2, "Go")]
        nested = (
            "1. Outer (waiting for X)\n   - [ ] inner (waiting for Y)\n     Wait check: `test -f y`\n"
            "   ```\n   Wait check: no\n   ```\n   Wait check: `test -f x`"
        )
        assert [(w.who, w.check) for w in waits(nested)] == [("X", "test -f x"), ("Y", "test -f y")]
        assert lint(nested) == []
        below = lint("1. Outer (waiting for X)\n   - [ ] inner\n     Wait check: `x`")
        assert [f[:7] for f in below] == ["line 1:", "line 3:"]
        assert lint("# Wait check: x") == []

    def test_takes_the_parenthesis_that_closes_the_line(self):
        """the wait of a line is the parenthesis that closes it: words before it stay, and End wait deletes \
none of them"""

        def one(line):
            return [(w.who, w.title) for w in waits(f"{line}\n   Wait check: false")]

        assert one("1. Go (waiting for B (the second one))") == [("B (the second one)", "Go")]
        assert one("1. Ship (v2) (waiting for the user)") == [("the user", "Ship (v2)")]
        assert one("1. Ask (waiting for the user) to confirm (see PRD 12)") == []
        assert one("- Skip each step that says `(waiting for ...)` (rule 8)") == []
        assert one("1. Go (WAITING FOR\tthe  user )") == [("the user", "Go")]
        for line in ("1. Go (waiting for )", "1. Go (waiting forever)", "1. Go waiting for x)", "1. Go (waiting for x"):
            assert one(line) == [], line
        tail = "3. Ask (waiting for the user) to confirm (see PRD 12)\n   Wait check: false"
        assert end_wait(tail, 0) == "3. Ask (waiting for the user) to confirm (see PRD 12)"
        twice = "1. Decide (waiting for the user). (waiting for the user)\n   Wait check: false"
        assert one("1. Decide (waiting for the user). (waiting for the user)") == [
            ("the user", "Decide (waiting for the user).")
        ]
        assert len(lint(twice)) == 1
        assert lint(twice)[0].startswith('line 1: the line says "(waiting for" before its end too: keep one')
        for line in (
            "- Skip each step that says ``(waiting for ...)`` until then.",
            "- Say `(waiting for x)` and ```(waiting for `y`)``` here",
        ):
            assert lint(line) == [], line
        for line in ("- Say `(waiting for x) here", "- Say ``(waiting for x)` here"):
            assert len(lint(line)) == 1, line

    def test_reads_the_command_of_a_check_out_of_its_code_span(self):
        """the command of a wait check is read out of its code span, and a command with backticks stays \
whole"""

        def check(written):
            return waits(f"1. a (waiting for b)\n   Wait check: {written}")[0].check

        written = ["`test -f a_b`", "test -f a_b", "``echo `date` ``", "`a` && `b`", "  `x`  ", "/usr/bin/false"]
        written += ["``a`b``", "`a``b`", "``x`", "`x"]
        assert [check(w) for w in written] == [
            "test -f a_b",
            "test -f a_b",
            "echo `date`",
            "`a` && `b`",
            "x",
            "/usr/bin/false",
            "a`b",
            "a``b",
            "``x`",
            "`x",
        ]
        assert waits("1. a (waiting for b)\n   Wait check: /usr/bin/false")[0].hand is True
        assert waits("1. a (waiting for b)\n   Wait check: `false || true`")[0].hand is False
        for empty in ("``", "` `", "````"):
            assert check(empty) is None, empty
        assert check("```") == "```"
        for unpaired in ("`````", "```x`", "`x```"):
            assert check(unpaired) == unpaired, unpaired


class TestLongLines:
    def test_reads_a_very_long_line_in_a_time_that_grows_with_its_length(self):
        """a very long line is read in a time that grows with its length"""
        long = 200000

        def quick(text, read):
            began = time.perf_counter()
            read(text)
            took = time.perf_counter() - began
            assert took < 3, f"{took:.1f} s for a text that starts with {text[:30]!r}"

        lines = [
            f"- a{' ' * long}b",
            f"- a (waiting for{' ' * long}b)",
            f"- a {'(' * long}",
            f"- a {')' * long}",
            f"- a (waiting for b)\n  Wait check: {'`' * long}x",
            f"- a (waiting for b)\n  Wait check: {'`' * long}",
            f"- say {'`x' * (long // 2)} (waiting for",
            f"{'`' * long}\r",
            f"- {'>>>' * long}",
            "\n".join(["1. >>> x"] * (long // 2)),
            "- " + ">>>\r" * long,
            "1. a\n" + "\n" * (long // 2) + " " * (long // 2) + "x",
            "1. a\n" + "   x\n" * (long // 2),
        ]

        def read(text):
            lint(text)
            waits(text)
            outline(text)
            repair(text)

        for text in lines:
            quick(text, read)
        quick("\n".join(["1. >>> x"] * (long * 2)), lint)
        for text in (
            f"- a{' ' * long}b",
            f"- [x] a{' ' * long}b",
            f"- a{' ' * long}DONE{' ' * long}b",
        ):
            quick(text, lambda value: (content(value, 0), toggle(value, 0, "2026-12-25")))
        assert toggle("- [x] a   DONE 2026-12-01 (two findings)", 0, "2026-12-25") == "- [ ] a"
        assert toggle("- [x] a DONE!  ", 0, "2026-12-25") == "- [ ] a"
        assert toggle("- [x] mark it DONE in the tracker  ", 0, "2026-12-25") == "- [ ] mark it DONE in the tracker  "
        assert content("1. a DONE 2026-12-01 and DONE 2026-12-02", 0) == "a"
        crlf = parse("1. a\n```\r\n- [ ] b\r\n```\r\n2. c")
        assert [r.code for r in crlf] == [False, True, True, True, False]
        runs = ["- >>>>>> a", "- >>> [x] >>> a", "2. >>>   >>>\t>>> text", "- >>>> a", ">>> 2. >>> text"]
        assert [repair(text) for text in runs] == [">>> - a", "- [x] a", ">>> 2. text", ">>> - > a", ">>> 2. text"]
        returns = ["- >>>\r>>> a", "- >>>\r[ ] >>>\ra", ">>> 2. >>>\ra"]
        assert [repair(text) for text in returns] == [">>> - \ra", ">>> - \r[ ] \ra", ">>> 2. \ra"]
