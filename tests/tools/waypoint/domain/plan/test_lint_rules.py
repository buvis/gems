from __future__ import annotations

import re

from waypoint.domain.plan import (
    add,
    current,
    end_wait,
    lint,
    outline,
    point,
    repair,
    retitle,
    set_wait,
    tidy,
    toggle,
    unpointed,
    waits,
)
from waypoint.domain.plan.checks import CHECK_MAX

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


def only(plan):
    found = lint(plan)
    assert len(found) == 1, f"{plan}: {' | '.join(found)}"
    return found[0]


class TestLint:
    def test_only_one_utf16_code_unit_can_look_like_a_bad_box_mark(self):
        assert lint("- [😀] text") == []
        assert lint("- [𝄞] text") == []
        for mark in ("!", "※"):
            assert re.match(r'^line 1: .*"\[ \]" or "\[x\]"', only(f"- [{mark}] text"))

    def test_reports_nothing_for_a_plan_in_the_right_format(self):
        """a plan in the right format has no problem to report"""
        plans = [
            PLAN,
            BOXES,
            PROMPTS,
            "",
            "free text\n\n## Head",
            "1. parent\n   >>> 1. sub a\n   2. sub b",
            "1. a\n   >>> print(1)\n>>> 2. b",
        ]
        for plan in plans:
            assert lint(plan) == [], plan

    def test_reports_each_break_with_its_line_and_what_to_write(self):
        """each break of the format is reported with its line and with what to write"""
        assert only("1. a DONE.\n2. >>> close 256") == (
            'line 2: write ">>> 2. text", not "2. >>> text" (">>>" goes before the marker)'
        )
        assert re.match(
            r'^line 2: write ">>> - \[ \] text", not "- \[ \] >>> text" .*keep the indent',
            only("- [ ] a\n  - [ ] >>> b"),
        )
        assert re.match(r"^lines 1, 3: .*one line", only(">>> 1. a\n2. b\n>>> 3. c"))
        assert re.match(r"^line 1: .*finished step", only(">>> 1. a DONE 2026-12-11.\n2. b"))
        assert re.match(r"^line 2: .*finished step", only("1. a DONE.\n   >>> - sub\n2. b"))
        assert re.match(r"^line 1: .*list line", only(">>> ## Now\n1. a"))
        assert re.match(r"^line 1: .*list marker", only("[ ] a"))
        for box in ("[]", "[-]", "[~]", "[\u2713]"):
            assert re.match(r'^line 1: .*"\[ \]" or "\[x\]"', only(f"- {box} a")), box
        assert lint("- [docs](https://example.com) read them\n- [x] a\n- [X] b\n- [ ] c") == []

    def test_reports_a_box_that_is_almost_right_and_not_a_link(self):
        """a box that is almost right is reported, and a link or a reference in brackets is not"""
        for line in ("- [x]Run 00257", "- [x ] a", "- [  ] a", "1. [ x] a", ">>> - [X]a"):
            assert re.match(r'^line 1: the box must be "\[ \]" or "\[x\]"[^|]*$', " | ".join(lint(line))), line
        for line in ("- [x](https://example.com) a", "- [1] Smith 2020", "- [o] a", "- [x]", "- [ ]", "1. [x] a"):
            assert lint(line) == [], line

    def test_judges_a_line_in_a_code_fence_as_code(self):
        """a line inside a code fence is code: it is no pointer and no step, a tick and a move of the \
pointer leave it, and it breaks no format rule"""
        plan = "1. A\n   ```python\n   >>> - 1\n   - [-] x\n   ```\n2. B"
        assert current(plan) == "1. A"
        assert point(plan, 5) == "1. A\n   ```python\n   >>> - 1\n   - [-] x\n   ```\n>>> 2. B"
        assert toggle(plan, 0, "2026-12-13") == (
            "1. A DONE 2026-12-13.\n   ```python\n   >>> - 1\n   - [-] x\n   ```\n>>> 2. B"
        )
        assert unpointed(outline(plan)[0].details) == "```python\n>>> - 1\n- [-] x\n```"
        assert lint("1. A\n   ~~~\n   2. >>> x\n   - [-] y\n   [ ] z\n   ~~~\n2. B") == []
        assert repair("1. A\n   ```\n   2. >>> x\n   ```\n2. >>> B") == "1. A\n   ```\n   2. >>> x\n   ```\n>>> 2. B"
        assert len(lint("1. A\n   - [-] y")) == 1

    def test_reports_a_pointer_that_a_line_keeps_behind_its_marker(self):
        """a line never keeps a >>> behind its marker when it takes the pointer, and such a line is \
reported"""
        assert point("1. a\n2. >>> b", 1) == "1. a\n>>> 2. b"
        assert toggle(">>> 1. a\n2. >>> b", 0, "2026-12-12") == "1. a DONE 2026-12-12.\n>>> 2. b"
        assert toggle("1. >>> x DONE.\n>>> 2. b", 0, "2026-12-12") == ">>> 1. x\n2. b"
        found = lint("1. a\n>>> 2. >>> b")
        assert [bool(re.match(r'^line 2: remove the ">>>" behind "2\. "', s)) for s in found] == [True]
        assert repair("1. a\n>>> 2. >>> b") == "1. a\n>>> 2. b"

    def test_leaves_a_pointer_behind_a_marker_to_its_author(self):
        """a tick and a move of the pointer leave a >>> behind a marker alone: only its author takes it \
away"""
        assert toggle("1. >>> close 256\n2. Implement 257", 0, "2026-12-12") == (
            "1. >>> close 256 DONE 2026-12-12.\n>>> 2. Implement 257"
        )
        assert point("1. >>> a\n2. b", 1) == "1. >>> a\n>>> 2. b"
        assert retitle("1. >>> a", 0, "a2") == "1. a2"

    def test_applies_the_pointer_and_box_rules_to_suffixed_steps(self):
        """suffixed steps follow the same pointer and box rules as numbered steps"""
        assert repair("7a. >>> Review") == ">>> 7a. Review"
        assert unpointed(">>> 7a. Review") == "7a. Review"
        assert len(lint("7a. [x]Review")) == 1


class TestRepair:
    def test_puts_a_pointer_from_behind_the_marker_before_it(self):
        """one repair puts a >>> from behind the marker before it, and the plan is sound after it"""
        wild = (
            "## Resume\n\n1. [x] Continue the batch.\n2. [x] Seal 12 tasks.\n3. >>> Verify the server.\n"
            "   Keep the script.\n4. Run the comparison."
        )
        fixed = repair(wild)
        assert fixed == wild.replace("3. >>> Verify", ">>> 3. Verify")
        assert lint(fixed) == []
        assert current(fixed) == "3. Verify the server."
        assert repair("- [ ] >>> a\n- [ ] b") == ">>> - [ ] a\n- [ ] b"
        assert repair("1. a\n   - [ ] >>>  a1\n2. b") == "1. a\n   >>> - [ ] a1\n2. b"
        assert repair(">>> 1. a\n2. >>> b") == ">>> 1. a\n2. b"
        assert repair("1. >>> a DONE.\n2. >>> b\n3. >>> c") == "1. a DONE.\n>>> 2. b\n3. c"
        assert repair("1. >>> a DONE.") == "1. a DONE."
        for sound in (PLAN, BOXES, PROMPTS, "", "1. a\n   >>> print(1)"):
            assert repair(sound) == sound

    def test_asks_for_what_the_repair_does(self):
        """the sentence for a >>> behind a marker asks for what the repair does, so an agent that obeys \
leaves a sound plan"""
        away = re.compile(r'^line [12]: remove the ">>>" behind ')
        plans = [
            "- [x] >>> a\n- [ ] b",
            "1. >>> a\n>>> 2. b",
            "1. >>> a DONE 2026-12-12.\n>>> 2. b",
            "- >>> [x] a\n- [ ] b",
            ">>> 1. a\n2. >>> >>> b",
        ]
        for plan in plans:
            assert [bool(away.match(s)) for s in lint(plan)] == [True], plan
            assert lint(repair(plan)) == [], plan
        two = lint("1. >>> a\n2. >>> b")
        assert re.match(r'^line 1: write ">>> 1\. text"', two[0])
        assert re.match(r'^line 2: remove the ">>>" behind "2\. "', two[1])
        assert len(two) == 2
        assert repair("1. >>> a\n2. >>> b") == ">>> 1. a\n2. b"
        assert repair("- >>> [x] a\n- [ ] b") == "- [x] a\n- [ ] b"
        assert repair("- >>> [ ] a\n- [ ] b") == ">>> - [ ] a\n- [ ] b"
        assert repair(">>> 1. a\n2. >>> >>> b") == ">>> 1. a\n2. b"


class TestTidy:
    def test_formats_large_markers_as_javascript_numbers(self):
        assert tidy("9007199254740993. x") == "9007199254740992. x"
        assert tidy("9" * 4301 + ". x") == "Infinity. x"
        assert tidy("9007199254740993. x\n1. y") == "9007199254740992. x\n9007199254740992. y"

    def test_adding_a_step_uses_javascript_rounding_for_the_next_label(self):
        assert add("9007199254740993. x", "y") == "9007199254740992. x\n9007199254740992. y"
        assert add("9" * 4301 + ". a", "b") == "Infinity. a\nInfinity. b"

    def test_puts_labels_in_order_per_list(self):
        """labels are put in order per list: sub-steps and the list below a heading count on their own"""
        plan = "1. a\n   5. x\n   5a. y\n2. b\n\n## Later\n\n8. c\n8a. d"
        assert tidy(plan) == "1. a\n   5. x\n   6. y\n2. b\n\n## Later\n\n8. c\n9. d"


class TestWaitFaults:
    def test_reports_a_wait_without_a_check_and_a_check_without_a_wait(self):
        """a wait without a check, a check without a wait and a wait that is not at the end of the line are \
each reported with what to write"""
        assert re.match(
            r'^line 2: a step that waits needs the line "Wait check: <command>" in its details',
            only("1. a\n2. Decide (waiting for the user)"),
        )
        assert re.match(
            r'^line 2: "Wait check:" belongs to a step whose line ends with "\(waiting for <who or what>\)"',
            only("1. Decide\n   Wait check: `test -f x`"),
        )
        assert re.match(
            r'^line 1: write "\(waiting for <who or what>\)" at the end of the line of the step',
            only("1. Decide (waiting for the user).\n   Why: x"),
        )
        for line in (
            "1. Decide (waiting for )",
            "1. Go (waiting for the user :))",
            "1. Go (waiting for PR 61 (the fix)",
            "1. Ask (waiting for A) to confirm (see 12)",
        ):
            assert re.match(
                r'^line 1: end the line with "\(waiting for <who or what>\)": '
                r'a name, and one "\)" for each "\(" in it$',
                only(line),
            ), line
        both = lint("1. Go (waiting for the user :))\n   Wait check: false")
        assert [f[:7] for f in both] == ["line 1:", "line 2:"]
        assert re.match(
            r'^lines 2, 3: a step has one "Wait check:" line',
            only("1. Decide (waiting for a)\n   Wait check: `x`\n   Wait check: `y`"),
        )
        assert re.match(r'^line 2: "Wait check:" needs a command', only("1. Decide (waiting for a)\n   Wait check:"))
        assert re.match(
            r'^line 2: "Wait check:" belongs in the details of a step that waits',
            only("Notes\nWait check: `x`"),
        )
        sub = lint("1. Decide (waiting for a)\n   - Wait check: `x`")
        assert [f[:7] for f in sub] == ["line 1:", "line 2:"]
        assert lint("- Skip each step that says `(waiting for ...)` until that thing has happened.") == []
        assert len(waits("- Skip each step that says `(waiting for ...)`")) == 0
        finished = "1. Decide (waiting for a) DONE 2026-12-25.\n- [x] Go (waiting for b)\n- [x] Run\n  Wait check: `x`"
        assert lint(finished) == []

    def test_holds_instructions_in_a_check_that_a_person_makes(self):
        """a check that a person makes holds instructions: any letters and any length, written as text, and \
never judged as a command"""

        def one(written):
            wait = waits(f"1. a (waiting for the user)\n   Wait check: {written}")[0]
            return [wait.hand, wait.ask, wait.unfit]

        long = f"Zavolej Ji\u0159\u00edmu; {'x' * CHECK_MAX}"
        assert one("ask: Attach a file; the token must not show.") == [
            True,
            "Attach a file; the token must not show.",
            None,
        ]
        assert [one(w) for w in ("`ask: Look.`", "Ask:Look.", f"ask: {long}")] == [
            [True, "Look.", None],
            [True, "Look.", None],
            [True, long, None],
        ]
        assert [one(w) for w in ("false", "ask me", "test -f ask:")] == [
            [True, None, None],
            [False, None, None],
            [False, None, None],
        ]
        assert lint(f"1. a (waiting for the user)\n   Wait check: ask: {long}") == []
        assert re.match(
            r'^line 2: "Wait check: ask:" needs instructions',
            ",".join(lint("1. a (waiting for the user)\n   Wait check: ask:")),
        )
        made = set_wait("1. a\n   Why: y", 0, "the user", "ask: Run `x`,\n  then look.")
        assert made == "1. a (waiting for the user)\n   Wait check: ask: Run `x`, then look.\n   Why: y"
        assert end_wait(made, 0) == "1. a\n   Why: y"
