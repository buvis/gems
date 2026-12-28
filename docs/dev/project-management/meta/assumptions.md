# Assumptions of the build of 00288-waypoint-serve-decisions-v1

## 1: Write the pure grouping of the inbox (domain/inbox.py)

- `projects` holds each id that an item names, `none` included. An unknown id is outside the contract (it raises `KeyError`) and is not tested.
- `group_inbox` gives back the record object that `projects` holds, and takes items of each kind.
- A `created` of 0 is a normal time.
- `project_id` hashes the path as it is given, without making it absolute.

## 2: Describe the project of a folder (adapters/gitrepo.py)

- `describe` gets the root that `project_root` gave. A folder below the top of a submodule or of a checkout with a separate Git folder is outside the contract (its repository would be its own name).
- When `git rev-parse --git-dir` fails or is too slow, the repository is the name of the common folder without `.git`.
- When `git symbolic-ref` fails or is too slow, the branch is None and the repository stays.
- A HEAD that points outside `refs/heads/` gives the full name of the reference as the branch.

## 3: List the inbox (commands/inbox, waypoint inbox)

- `describe` runs once for each stored folder text, and never for a request without a project.
- Requests of an equal time keep the order that `DecisionStore.pending()` gives.
- A title with a line break or with invalid UTF-8 never comes to the command: the store refuses both.
- Known and left: a Git branch or folder name with bytes that are not UTF-8 would stop the text output with a raw encoding error. `--json` is safe. Nobody has seen such a name here.
- Per-task review remark left as is (LOW): one roundabout membership check in test_cli_inbox.py.

## 4: Read routes and actions (adapters/web/_routes.py, _actions.py)

- The keys of an action are checked one at a time, for presence and then for type, so a wrong `id` is reported before a missing `revision`.
- A client that goes away while it sends an action body gets the 413 answer, because `read_body` gives None for it.
- The store trims each reply and turns a lone surrogate in it into U+FFFD, as the Herdr decision inbox does. The web layer changes nothing in a text.
- An action accepts POST only. GET gives 404 and changes nothing, so the origin rule covers each change.
- The test author was stopped at its last step (the removal of its own scratch files waited without an answer). Its tests were complete and were read before the commit.
- The review prompt was over the size limit, so the reviewer read test_actions.py from the disk instead of the diff.
- Per-task review remark left as is (LOW): test_actions.py imports three helpers from test_auth.py.

## 5: Change events (adapters/web/_sse.py, _protocol.py)

- Decision on the contract: a read that fails is also logged when it is the first read of a poll, so a store that is broken at the first join gives one record while the fault lasts. The design only covers a fault after a good read.
- After a keep-alive line the next one is due KEEP_ALIVE_SECONDS after that line is written, so a client that was blocked for some intervals gets one line and no burst.
- When a change and the keep-alive line are due together, the line goes first and the change follows at once.
- "The server stops at once" is tested as less than 1.5 seconds with open streams.
- The timing tests allow half a second for a slow machine on top of the intervals.
- The manifest test in test_cli_serve.py was red since task 3 added the inbox command. Its list of commands was corrected in a commit of its own.
- The reviewer read test_sse.py and test_change_events.py from the disk instead of the diff, because of the prompt limit.
- Per-task review remarks left as they are (LOW): the constants POLL, EARLY and SLACK, the wait for three more reads and the check that a poll has stopped are each written in both test modules.

## 6: Documentation (docs/source/tools/waypoint.rst)

- The page documents the built code. An action also accepts the revision as a numeric text, as the command line does; the page names only the number.
- The `project` of a decision is a record in GET /api/decisions/{id} and the folder path in the answer of an action. The page says both.
- The limit of about 6 connections of a browser comes from the design and was not measured.
- SQLite 3.35 for the inbox and the server follows from the shared store code and was not tested with an older version.
- The older changelog line about the server said that it offers only the login so far. It was corrected, because later lines of the same release contradict it.
- The cleanup pass did not finish: its only edit waited 15 minutes without an answer, so the agent was stopped and the page was not changed. The edit would have removed one sentence in "Run the web server" that repeats the top of the page.
