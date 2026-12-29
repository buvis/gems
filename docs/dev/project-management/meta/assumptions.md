# Assumptions ledger: PRD 00282 (bim create error messages read square brackets as markup)

## 1: Print bim create plain-mode error messages literally

- Only the two error paths the PRD names and the tests exercise need escaping.
- The PRD's `_parse_create_options_or_fail` is `_split_create_pairs` in the current code.
- Other unescaped `console.panic` calls in `note_write_cli.py` (`_check_interactive_answers`, `_dispatch_create`, `_parse_edit_changes`) are outside this task.
# Assumptions ledger: PRD 00286 (waypoint decisions v1)

## 1: Scaffold the waypoint tool as CLI only

Tess:
- The description line in the help text can end with a period or without one.
- `--no-such-thing`, `--example` and `-Z` stay unknown options of the group after the `decision` commands arrive.
- `ToolManifest.requirements` is a plain dict with `python` and `extras`.

Ivan:
- The wording of the one-line docstrings in the package `__init__.py` files is Ivan's.
- The root `__init__.py` keeps the scaffold's `__version__` and `__all__`, with no docstring.

Orchestrator: the scaffold ran in a scratch folder, because in the tree it overwrites the committed `conftest.py`. The Sonnet runner for Pat has no login in this session; Pat runs as the native `autopilot:pat` agent on Sonnet. Pat's three LOWs are left for the PRD-level review: `test_example_command_is_rejected` overlaps two other tests, the unknown-option cases test Click, and the manifest load is repeated three times.

## 2: Write WaypointSettings with state_dir and decision_store

Tess:
- The refusal message shows the `Path` that pydantic parsed, so an empty value is reported as `'.'`.
- `~` alone is accepted for `decision_store` too: both fields have the same validator, and it does not check for a file.
- Two relative paths give two errors in the order of the fields.
- Loading the settings has no side effect for given paths either.
- The tests run on POSIX only (`pwd`); CI runs tests on Ubuntu and macOS only.

Ivan:
- `default_state_dir()` returns `$XDG_STATE_HOME/waypoint` as given; a `~` in `XDG_STATE_HOME` is expanded by the validator.

Orchestrator: a relative `XDG_STATE_HOME` is refused, because the validator also covers the default (the XDG specification says to ignore it; the design's contract decides here). The eight wrong modules of the adversary were replayed against the final tests: each one fails. Pat's one LOW (the test with a field name made at run time repeats another) is rejected: it is the only test that catches wrong module 8. The commit has its own CHANGELOG line, because a user can set the two paths.

## 3: Write the decision rules in domain/decisions.py

Tess:
- A refused value raises an error whose text is exactly the sentence, with no added detail.
- The number rules give an `int` also for texts such as `5.0`; `10e-1`, `5.`, `.5e1` and `007` are whole numbers.
- A number text of more than 4300 digits is tested only with a value out of range, not with one padded with zeros.
- U+2028 inside a title is accepted, because the contract refuses only a line feed.
- `Request` validates nothing: empty texts and `0` stay as they are in `to_dict`.

Ivan: none.

Orchestrator: the rules were compared with the reference's own JavaScript rules, run by Node, on 20640 generated texts and 65045 number texts: no difference. The eight wrong modules of the adversary each fail the final tests. The clean-up pass made no progress for 20 minutes and was stopped (`self_deslop: timeout`); it left no change, so the module had no clean-up pass. Pat: no findings.

## Commits on the branch that are not part of 00286

- `92072f6e` (docs(prds): bring the manual wait check into waypoint prds 00293 to 00296) comes from another session. It changes only the four backlog PRDs 00293 to 00296 (checked with `git diff --stat`). It is inside `work_start_sha..HEAD`, so leave it out of the review of 00286.

## 4: Write DecisionStore in adapters/store.py

Tess (tests in ee90a0e1):
- The question limit is 8000; the two new columns are added in the order `project`, `answered`.
- The store calls `sqlite3.connect(...)` and `time.time_ns()` through their modules, because the tests wrap them.
- An `ask` whose parent folder is a file gives the `Decision store <path>: ...` sentence.

Orchestrator: the adversary passed all 134 tests with a store that has eight defects. The strengthening round (its brief is `docs/dev/tmp/dispatch-tess-4-retry-1.txt`) hung once without an edit; the second try closed all eight gaps and pinned the sentence for a refused question (9afab382).

User decision (asked after the second hang): send the strengthening round of task 4 once more, and allow up to two repeats of a hung agent for each of the tasks 5 to 9.

Tess (strengthening round):
- `append`, `reply` and `dismiss` on a file without the table are not pinned; `ask`, `read` and `pending` are.
- The race tests give both calls 0.15 s to reach the lock: a very slow machine can miss a race, but cannot fail a correct store.

Ivan:
- When an UPDATE gives no row, the lookup only checks that the row exists. A stale reply to a row with damaged messages says that the request changed; it is no store error.

Orchestrator: the store and the Herdr script took turns on one scratch store without a difference. A failed ALTER TABLE rolls back and leaves no lock (probed by hand; no test covers it). Each of the 12 wrong modules fails the final tests. Pat: 3 LOW, all left for the PRD-level review (`docs/dev/tmp/review-task-4.md`). A `reply` or `dismiss` on a row with damaged messages resolves the row and then reports the error, as the reference does.

## 5: Write project_root in adapters/gitrepo.py

Tess:
- A bare repository, and the `.git` folder of a repository, count as "not in a Git work tree", because Git exits non-zero there.
- With nested repositories the inner one is the root, as Git itself answers.
- A relative folder is resolved against the working folder.
- The "folder itself" tests need that no folder above pytest's `tmp_path` is a Git work tree or has a project tree.

Ivan:
- The real path comes from `os.path.realpath`: `Path.resolve` can raise on a loop of links before Python 3.13. No test covers a loop.
- An output of only one line end counts as empty.

Orchestrator: the agent of the strengthening round hung after its edits (dispatch e36ae0be, closed as timeout). Its work was complete on disk; it was read, checked and accepted without a repeat. `GIT_*` variables other than `GIT_DIR` and `GIT_WORK_TREE` still reach Git, as the Contract says. The 5 s timeout and `stdin=DEVNULL` have no test (read in the code). Each of the 14 wrong modules fails the final tests. Pat: 4 LOW about the tests, left for the PRD-level review (`docs/dev/tmp/review-task-5.md`); two of them question checks that Devon's exploit 1 made necessary. `92130d55` corrects the CHANGELOG line of task 4: waypoint and Herdr share a store only with `decision_store` set.

## 6: Write the seven decision command classes, their params and the composition root

Tess:
- A success has `error=None` and `metadata` with the one key `value`; `output`, `info` and `warnings` are not pinned.
- The contract does not say if the deadline "has passed" at the exact deadline; the fake clock never lands on it.
- The import rule is tested on direct imports in the source files; indirect imports are not tested, because the store uses `sqlite3`.
- Without a test: no `console` call and no `sys.exit` in a command class, imports inside the providers, the `__all__` lists.

Ivan:
- The deadline of `CommandWait` starts before the first read, and "has passed" means `time.monotonic() >= deadline`.
- A `DecisionError` raised by `find_root` would also become a refused result; the present rule raises none.

Orchestrator: a command catches `DecisionError` only, as the Contract says; another exception leaves `execute`, and one test pins that through `CommandAsk`. Each of the eight defects of Devon fails the final tests. The clean-up pass removed six docstrings (f269edb2). Pat: 2 LOW about the tests, left for the PRD-level review (`docs/dev/tmp/review-task-6.md`).

## 7: Wire waypoint decision in adapters/cli.py

Tess:
- `wait` checks the seconds also when the request is already answered.
- Usage lines use the metavars of the contract, for example `ID [SECONDS]`.
- `wait` reads the request again after a sleep before it ends, so an answer during the first sleep ends it after one sleep.

Ivan:
- The help sentences of the seven commands are his wording; the help of the group is the sentence of the manifest.
- The help does not name the `--` form (`waypoint decision ask -- TITLE QUESTION`); the documentation of task 9 does.

Orchestrator: the implementor hung twice before the first edit (no progress on two probes, nothing on disk). The third try had a brief for `cli.py` only and finished in 52 seconds; the orchestrator made the edits of `AGENTS.md` and `CHANGELOG.md`. The cause is unknown. Devon found one test case that no correct program can pass (a title of two lines), and it is corrected. Each of nine wrong adapters fails the final tests. Pat: 1 LOW about the tests, left for the PRD-level review (`docs/dev/tmp/review-task-7.md`).

## 8: Prove two-way compatibility with the reference script

Ivan:
- All five tests need a usable Node, also the two that run waypoint alone.
- A Node that loads `node:sqlite`, with or without the flag, counts as 22.5 or later; the version number is not parsed.
- For a store without the new columns, waypoint prints the record of the reference plus `project: null` and `answered: null`.
- `answered` stays null when the reference sends the reply, because the reference does not know that column.
- `wait` gets 30 seconds, not the 5 of the reference's test, so that a slow computer does not fail the test.
- The test sends the reply when the import trace of `wait` names `waypoint.adapters.store`. A new name for that module needs a change in `_start_wait`.

Orchestrator: 5 passed, 0 skipped with `WAYPOINT_REFERENCE=1` on Node 26.15.1; the fixture equals the script byte for byte. Not run: a real Node 22.5 to 22.12 (the `--experimental-sqlite` branch). In CI the tests skip when the Node of the runner is too old.

## 9: Document waypoint

Ivan: no report. The first implementor hung before the first edit. The second one (brief for the page only) hung after he wrote the page.

Orchestrator:
- Read the page of the second implementor in full and compared it with real runs on a scratch store: keys and texts of the examples, limits, exit codes, the `--` form, the sentences for an unknown id, back up and restore. The page was accepted, not written again.
- Two corrections of the page. `chmod 600 <copy>` in the backup step: `sqlite3 .backup` makes a copy that all users can read, and a store restored from it keeps that mode, but waypoint makes its store with mode 600. One sentence: a wrong number of arguments or a configuration error prints more than one line on stderr.
- Made the edits of `docs/source/tools.rst`, `README.md` and `AGENTS.md`. The four lists of tools agree with the 19 entries of `[project.scripts]`. The five changelog lines are still correct.
- No per-task review: documentation only.

# Assumptions ledger: PRD 00290 (Waypoint web inbox)

## 1: Add the inbox and decision calls and a request limit to the API client

- A closing call that gets status 200 with a page or an empty object fails with the present text for an unreadable answer.
- A failed envelope with status 200 and the sentence of a changed request is a plain ApiError.
- No request sets a cache option.
- ChangedError keeps the inherited name "ApiError", so callers use instanceof.

## 2: Write the still-list rule and the inbox store

- "The first one before it" is the first open item from the top of the group, not the nearest one.
- A group whose last item is marked as done leaves the live list; the tap on the bar without a list does nothing.
- A read that fails while an action comes rejects its callers and is not repeated; only an old answer is read again.
- A call between two runs shares the run that waits.
- The count of the server is the number of its items.

## 3: Render agent text as safe Markdown

- A refused address is shown as markdown-it resolves it: letters that are not ASCII are readable, encoded ASCII (`%3C`, `%20`) stays encoded.
- A refused link does not show its title. A web link keeps its title as an attribute.
- A refused reference link is shown in the inline form `[x](address)`.
- Strikethrough is a normal part of the Markdown (`<s>`).
- The description of an image keeps the text of a code span, without its backticks.

## 4: Keep drafts, show ages and measure the keyboard

- A refused write keeps the draft that was there before.
- `saveDraft` with an empty text gives false when the device refuses to remove the old draft.
- After a sleep of the phone, the ages are right at the next step of the clock (30 seconds or less).
- A browser without `visualViewport` gives a keyboard height of 0.

## 5: Follow the server's events and show the connection note

- The first stream of the first caller opens without a question to `/api/session`: the layout has just asked it.
- `reconnect()` sets `lost` before it returns and uses up no wait. A visible document starts a try without `lost`, so the note does not flash; `lost` comes only when the try fails.
- The end of the last caller sets the wait back to 1 second and forgets a 401.
- After a 401 the timer starts no more tries, but `reconnect()` or a visible document still can. The value of `lost` in that state is not fixed.
- A 200 answer to the question that is not JSON counts as a failure, as do all other answers except a 401.
- The note uses `--text` as background and `--bg` for its text. Its place at the end of a long page is measured in task 8.

## 6: Write the inbox page

- With an empty list on the screen, a new decision also waits behind the bar ("1 new"); "Nothing needs you." follows the live count and goes away.
- The reason of a failed later read is sticky above the bar, with no "Try again": the next change or return reads again.
- With no list on the screen, the reason and "Try again" show also while the connection is lost.
- A return after 10 minutes also clears an old reason, so "Loading..." shows until the read ends.
- A tap on the bar does not change the scroll position.
- `.main` has a transparent border of 1 px, so that it has the same size as `.plain`: each such button is 2 px taller than before.
- On a phone with a notch, the padding of a project heading also shows as space above a heading that is not at the top. Task 8 measures it.
- The test of the static first page in `error.svelte.test.ts` is gone; its checks are in `empty_inbox_says_nothing_needs_you`.

## 7: Write the decision page with reply, dismiss and the flow

- An empty reply goes to the server, which refuses it with a reason. The client has no rule of its own (design C1).
- The reply goes out without a change, with its outer spaces and all lines. The server trims it.
- A field with only spaces also "has a text": it holds back the reads.
- When the read after a refused send fails, its reason shows even while the connection is lost. Other later reads hide it then.
- The reason of a failed send stays until the next action or the end of the visit. A good read does not remove it.
- The list is also read when the read of the decision is left out, but not for the read that starts when the field becomes empty.
- After a refused send the page scrolls to the "New" line, which marks the first new message of the visit.
- The form stays off until the next page is open.
- A decision that was closed elsewhere shows its state and opens nothing by itself.
- A draft of a decision that is already closed shows below "Your text was not sent:".
- `tsc --noEmit` does not resolve `#lib/...` (Vite does), so it reports each test that imports it. The project has no type check in its gate; `svelte-check` is not installed.

## 8: Measure the inbox and the decision page in WebKit

- "No control lies in the lowest 53 px" does not count the rows of the inbox: they are links that scroll below the home bar.
- The measurement found three faults, fixed in this task: the connection note stood 16 px (with a home bar 53 px) above the bottom edge of the screen; the form had its free space twice at the end of a page; each project heading had the height of the notch as empty space above it.
- The fix of the heading: its padding is 1rem again, it sticks below the notch, and a fixed strip in the page colour (`.app::before`) covers the area of the notch on all pages. This changes C8 and C9 of the design, which put the inset into the padding of the heading.
- The fix of the form: a negative margin as large as its free space below. This adds to C11.
- Six tests more than C12: the note at the edge (short and long page), the form above the home bar and above the note, the heading below the notch.
- A lost connection is an `error` event with `readyState` 2 in the replaced `EventSource`.

## 9: Document the inbox, the decision page and what the app keeps

- The manual says "request", as the rest of the page does; the quoted texts of the app say "question".
- C13 says "no token" is kept on the device. The manual adds that the login cookie stays there. The cookie holds a random value and a keyed hash of it, not the token.
- The orchestrator changed four sentences after the agent: the names of the buttons, the text of the connection note and the login cookie.

## 10: Rework of review 1: an unreadable answer keeps the draft

- A decision is readable when it has the asked id and a known state; an inbox when it has a number `count` and a list `groups`. The other fields are not checked, because the server is part of the same package.

## 11: Rework of review 1: the warning about a refused storage

- An empty field shows no warning, also when the device refuses to remove the old draft: there is no text to lose.
- The warning goes away with the next write that the device takes, and at the next decision.

# Assumptions ledger: PRD 00291 (Waypoint plan format)

## 1: Record synthetic Herdr calls and rule names

- The non-ASCII digit is in a numbered marker. Each control character ends a line with text.
- The driver reads one plan from stdin with `--compare HERDR_HOME`. It returns one object with the five read results.
- The position-159 example has 158 preceding letters. A second example splits the surrogate pair. The JSON reader rejects that result and one lone-surrogate input to `visible`. Test both directly in task 5.

## 9: Match the current Herdr plan rules

- The source note uses one HTML comment. The packaged spec already used this form.

## 12: Report fixture hook failures

- Treat a TAP line that starts with `not ok ` after indentation as a failure. Node can report a failed hook and still exit 0.
