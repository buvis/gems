from __future__ import annotations

import re

from waypoint.domain.plan import (
    add,
    current,
    details,
    end_wait,
    follow,
    lint,
    outline,
    parse,
    point,
    redetail,
    remove,
    retitle,
    set_wait,
    shift,
    toggle,
    waits,
)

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

DATE = "2026-12-12"


class TestToggle:
    def test_marks_the_current_step_and_moves_the_pointer_to_the_next_open_step(self):
        """a tick on the current step marks it and moves >>> to the next open step of the same list"""
        lines = toggle(PLAN, 2, DATE).split("\n")
        assert lines[2] == "3. Drain the backlog: autoclaude DONE 2026-12-12."
        assert lines[3] == "   - Order: 00051 after 00048."
        assert lines[4] == ">>> 4. Repeat until the backlog stays empty"

    def test_ticks_a_box_and_opens_it_again_on_a_second_tick(self):
        """a tick on a box ticks the box, and a second tick opens the step again"""
        ticked = toggle(BOXES, 1, DATE)
        assert ticked == "- [x] run 00252\n- [x] run 00253\n>>> - [ ] run 00255"
        assert toggle(ticked, 1, DATE) == "- [x] run 00252\n>>> - [ ] run 00253\n- [ ] run 00255"
        assert toggle("1. a DONE 2026-12-01.", 0, DATE) == "1. a"

    def test_gives_the_pointer_back_to_a_step_that_is_opened_again(self):
        """a step that is opened again takes the pointer back from a later step"""
        for plan in ("1. a\n2. b\n3. c", ">>> 1. a\n2. b\n3. c", "- [ ] a\n- [ ] b"):
            back = toggle(toggle(plan, 0, DATE), 0, DATE)
            assert current(back) == current(plan), plan
            assert len(back.split(">>>")) == 2
        assert toggle("1. a DONE.\n2. b DONE.\n>>> 3. c", 1, DATE) == "1. a DONE.\n>>> 2. b\n3. c"

    def test_leaves_a_pointer_that_stands_before_an_opened_step_and_keeps_the_sub_steps(self):
        """a step that is opened again leaves a pointer that stands before it, and a finished parent keeps \
its sub-steps"""
        assert toggle(">>> 1. a\n2. b\n3. c DONE.", 2, DATE) == ">>> 1. a\n2. b\n3. c"
        inside = "1. a DONE.\n   - [x] a1\n>>> 2. b"
        assert toggle(inside, 1, DATE) == "1. a DONE.\n   - [ ] a1\n>>> 2. b"

    def test_moves_the_pointer_past_a_step_that_holds_it_in_a_sub_step(self):
        """a tick on a step that holds the pointer in a sub-step moves the pointer to the next step"""
        nested = "1. a\n   >>> - [ ] a1\n2. b"
        assert [r.here for r in outline(nested)] == [True, False]
        assert toggle(nested, 0, DATE) == "1. a DONE 2026-12-12.\n   - [ ] a1\n>>> 2. b"

    def test_leaves_one_pointer_after_a_plan_with_two(self):
        """a plan with two >>> lines gets one >>> on the next step, never two"""
        assert toggle(">>> 1. a\n>>> 2. b", 0, DATE) == "1. a DONE 2026-12-12.\n>>> 2. b"

    def test_leaves_the_current_step_after_a_tick_on_another_step(self):
        """a tick on another step leaves the current step where it is"""
        assert toggle(">>> 1. a\n2. b", 1, DATE) == ">>> 1. a\n2. b DONE 2026-12-12."

    def test_skips_steps_that_are_done_already(self):
        """a tick skips steps that are done already"""
        text = ">>> 1. a\n2. b DONE 2026-12-01.\n3. c"
        assert toggle(text, 0, DATE) == "1. a DONE 2026-12-12.\n2. b DONE 2026-12-01.\n>>> 3. c"

    def test_stays_inside_the_parent_step_on_a_tick_of_a_sub_step(self):
        """a tick on a sub-step stays inside its parent step"""
        text = "1. parent\n   >>> 1. sub a\n   2. sub b\n2. next parent"
        assert toggle(text, 1, DATE) == "1. parent\n   1. sub a DONE 2026-12-12.\n   >>> 2. sub b\n2. next parent"
        last = "1. parent\n   >>> 2. sub b\n2. next parent"
        after = toggle(last, 1, DATE)
        assert after == "1. parent\n   2. sub b DONE 2026-12-12.\n2. next parent"
        assert current(after) == "1. parent"

    def test_ticks_only_a_step(self):
        """only a step can be ticked or pointed at"""
        assert toggle("# head\ntext", 0, DATE) == "# head\ntext"
        assert point("# head\ntext", 1) == "# head\ntext"


class TestPoint:
    def test_leaves_text_that_starts_with_the_pointer_in_the_details_of_a_step(self):
        """a move of the pointer leaves text that starts with >>> in the details of a step"""
        assert point("1. a\n   >>> print(1)\n2. b", 2) == "1. a\n   >>> print(1)\n>>> 2. b"

    def test_moves_the_pointer_to_the_chosen_step_and_leaves_every_other_line(self):
        """the pointer moves to the chosen step and leaves every other line"""
        moved = point(PLAN, 4)
        assert ",".join(line for line in moved.split("\n") if ">>>" in line) == (
            ">>> 4. Repeat until the backlog stays empty"
        )
        assert point("- [ ] a\n  - [ ] b", 1) == "- [ ] a\n  >>> - [ ] b"


class TestRetitle:
    def test_keeps_the_indent_pointer_marker_and_box(self):
        """a new text for a step keeps its indent, pointer, marker and box"""
        assert retitle("  >>> - [ ] old\n- [x] b", 0, " new\ntext ") == "  >>> - [ ] new text\n- [x] b"
        assert retitle("## Old", 0, "New") == "## New"
        assert retitle("1. keep", 0, "  ") == "1. keep"

    def test_never_changes_the_state_of_a_step(self):
        """a new text for a step never changes its state: a box typed at its start stays text, and the \
blanks inside the text stay"""
        boxed = retitle("1. A\n2. B", 1, "[x] B")
        assert boxed == "1. A\n2. \\[x] B"
        assert [r.done for r in parse(boxed)] == [False, False]
        assert retitle("- [ ] a", 0, "[x] b") == "- [ ] [x] b"
        assert retitle("1. a", 0, "Run `printf 'a  b'`") == "1. Run `printf 'a  b'`"
        assert retitle("1. a", 0, "two\n  lines") == "1. two lines"


class TestAdd:
    def test_goes_after_the_last_step_of_the_outer_list_and_is_written_like_it(self):
        """a new step goes after the last step of the outer list and is written like it"""
        assert add(BOXES, "run 00154") == f"{BOXES}\n- [ ] run 00154"
        assert add("1. a\n   - detail\n\nNotes below.", "b") == "1. a\n   - detail\n2. b\n\nNotes below."
        assert add("", "first") == "- [ ] first\n"
        assert add("free text\n", "first") == "free text\n- [ ] first\n"

    def test_takes_the_number_of_its_place_and_moves_the_later_numbers_up(self):
        """an inserted step takes the number of its place, and the later numbers move up"""
        plan = "1. Build\n   See step 2\n>>> 2. Open the PR\n   Link step 1\n3. Merge\n"
        once = add(plan, "Run\n tests", 2)
        assert once == "1. Build\n   See step 2\n2. Run tests\n>>> 3. Open the PR\n   Link step 1\n4. Merge\n"
        assert current(once) == "3. Open the PR"
        assert add(plan, "   ", 2) == plan
        assert current(add("1. Open the PR", "Review", 0)) == "1. Review"

    def test_is_a_bullet_when_it_goes_into_a_list_of_bullets(self):
        """a step inserted into a list of bullets is a bullet, so the labels read in order"""
        plan = "- [x] a\n3a. [x] b\n- [x] c\n4b. [x] d\n>>> 4a. [ ] e\n- [ ] f\n"
        written = add(plan, "new", 5)
        assert written == "- [x] a\n- [x] b\n- [x] c\n- [x] d\n>>> - [ ] e\n- [ ] new\n- [ ] f\n"
        assert [r.label for r in parse(written) if r.step] == ["1.", "2.", "3.", "4.", "5.", "6.", "7."]


class TestRemove:
    def test_takes_the_lines_below_the_step(self):
        """a removed step takes the lines below it"""
        assert remove("1. a\n   - detail\n2. b", 0) == "2. b"
        assert remove("1. a\n\n2. b", 1) == "1. a\n\n2. b"


class TestShift:
    def test_takes_the_lines_below_the_step_and_keeps_written_numbers_in_order(self):
        """a moved step takes the lines below it, and written numbers stay in order"""
        text = "1. a\n   - detail\n>>> 2. b\n3. c"
        assert shift(text, 2, -1) == ">>> 1. b\n2. a\n   - detail\n3. c"
        assert shift(text, 0, 1) == ">>> 1. b\n2. a\n   - detail\n3. c"
        assert shift(text, 0, -1) == text
        assert shift(text, 3, 1) == text
        assert shift("- a\n  - a1\n  - a2\n- b", 2, 1) == "- a\n  - a1\n  - a2\n- b"
        assert shift("- a\n  - a1\n  - a2\n- b", 2, -1) == "- a\n  - a2\n  - a1\n- b"


class TestRedetail:
    def test_puts_new_details_below_their_step_and_makes_no_step_of_them(self):
        """new details go below their step, and no line of them becomes a step of the plan"""
        body = "Do this:\n1. first\n2. second\n\n>>> import this\n# not a heading of the plan"
        written = redetail(PROMPTS, 9, body)
        assert details(written, 9) == body
        assert [r.label for r in outline(written)] == ["1.", "2.", "3."]
        assert current(written) == "2. Start PRD 257"
        assert written.endswith(
            "3. Ship\n   Do this:\n   1. first\n   2. second\n\n   >>> import this\n   # not a heading of the plan"
        )
        assert redetail("- [ ] a\n- [ ] b", 0, "x") == "- [ ] a\n  x\n- [ ] b"

    def test_keeps_the_indent_of_the_step_and_removes_the_lines_of_empty_details(self):
        """changed details keep the indent that the step used, and empty details remove the lines"""
        assert redetail("1. a\n      deep\n2. b", 0, "one\n  two\n\n\n") == "1. a\n      one\n        two\n2. b"
        assert redetail(PROMPTS, 2, "  \n") == re.sub(r"\n   Run[\s\S]*warrant", "", PROMPTS, count=1)
        assert redetail(PROMPTS, 3, "x") == PROMPTS

    def test_keeps_the_blanks_at_the_end_of_a_line(self):
        """new details keep the blanks at the end of a line: two of them are a line break in Markdown"""
        assert redetail("- [ ] A\n  first  \n  second\n- [ ] B", 0, "first  \nthird") == (
            "- [ ] A\n  first  \n  third\n- [ ] B"
        )


class TestFollow:
    def test_follows_a_line_only_when_its_step_is_as_it_was(self):
        """a line is followed into a newer text only when its step is as it was, and never to an equal step \
that cannot be told apart"""
        assert follow("- a\n- b", 1, "- new\n- a\n- b") == 2
        assert follow("1. a\n2. b", 1, "1. a DONE 2026-12-13.\n>>> 2. b") == 1
        assert follow("- Run\n  old\n- Run\n  old", 2, "- Run\n  old") == -1
        assert follow("- Run\n  old\n- Run\n  old", 2, "- x\n- Run\n  old\n- Run\n  old") == 3
        assert follow("- A\n  detail", 0, "- A\n    detail") == -1
        assert follow("- A\n  detail", 0, "- A\n  detail\n  more") == -1
        assert follow("- A", 0, "```\n- A\n```") == -1
        assert follow("# H\n\n- a", 0, "- a\n\n# H") == 2
        assert follow("- a", 0, "") == -1


class TestWaitEdits:
    def test_writes_the_words_and_the_check_and_replaces_a_wait_that_is_there(self):
        """setWait writes the words at the end of the line and the check as the first line of the details, \
and replaces a wait that is there"""
        assert set_wait(
            "1. a\n>>> 2. Start the server\n   Why: the run needs it.\n3. c", 1, "the user", "curl -sf http://x/health"
        ) == (
            "1. a\n>>> 2. Start the server (waiting for the user)\n   Wait check: `curl -sf http://x/health`\n"
            "   Why: the run needs it.\n3. c"
        )
        assert set_wait("- [ ] a\n  - [ ] b\n- [ ] c", 1, "waiting for PR 61", "gh pr checks 61") == (
            "- [ ] a\n  - [ ] b (waiting for PR 61)\n    Wait check: `gh pr checks 61`\n- [ ] c"
        )
        first = "1. a (waiting for the user)\n     Why: x\n     Wait check: false\n2. b"
        written = set_wait(first, 0, "the CI run", "echo `date` | grep -q 2026")
        assert written == (
            "1. a (waiting for the CI run)\n     Wait check: ``echo `date` | grep -q 2026``\n     Why: x\n2. b"
        )
        assert lint(written) == []
        assert waits(set_wait("1. a", 0, "b", "`date`"))[0].check == "`date`"
        old = "1. a (waiting for b)\n   Wait check: `x`\n   Why: y\n   Wait check: `z`\n2. c"
        assert set_wait(old, 0, "d", "true") == "1. a (waiting for d)\n   Wait check: `true`\n   Why: y\n2. c"
        assert set_wait("1. a", 0, "the\n  user", "test -f a &&\n  test -f b") == (
            "1. a (waiting for the user)\n   Wait check: `test -f a && test -f b`"
        )
        assert waits(set_wait("1. a", 0, "the user", "false"))[0].hand is True
        for who in ("the user)", "a) (b", "(the user"):
            assert set_wait("1. a", 0, who, "true") == "1. a", who
        assert set_wait("1. a", 0, "B (the second one)", "true") == (
            "1. a (waiting for B (the second one))\n   Wait check: `true`"
        )
        nothing = [
            ("1. a DONE.", 0, "b", "true"),
            ("1. a", 0, " ", "true"),
            ("1. a", 0, "b", ""),
            ("note", 0, "b", "true"),
            ("- [x] a\n  - [ ] b", 1, "c", "true"),
        ]
        for text, i, who, command in nothing:
            assert set_wait(text, i, who, command) == text

    def test_takes_the_words_off_the_line_and_the_check_out_of_the_details(self):
        """endWait takes the words off the line and the check out of the details, and leaves the other \
details"""
        waiting_line = " (waiting for the user)\n   Wait check: `curl -sf http://127.0.0.1:8002/health`"
        assert end_wait(WAITING, 1) == WAITING.replace(waiting_line, "")
        assert end_wait("- [ ] a (waiting for b)\n  Wait check: `x`\n- [ ] c", 0) == "- [ ] a\n- [ ] c"
        assert end_wait("1. a\n   Wait check: `x`\n   Why: y", 0) == "1. a\n   Why: y"
        assert end_wait("1. a\n   Why: y", 0) == "1. a\n   Why: y"
        assert end_wait("note", 0) == "note"
        assert [w.label for w in waits(end_wait(WAITING, 4))] == ["2.", "4."]
        both = "1. a (waiting for b)\n   Wait check: `x`\n   Why: y\n   Wait check: `z`\n2. c"
        assert end_wait(both, 0) == "1. a\n   Why: y\n2. c"
