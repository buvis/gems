# Assumptions, PRD 00287

## 1: Write the sandbox rule in adapters/sandbox.py

- The account has no entry means that pwd.getpwuid raises KeyError.
- route does not ask about the launcher's folder when the home write does not give EPERM.
- access_errno opens the C library on each call, not at import.
- Linux gives the same EACCES, ENOENT and ELOOP answers; only macOS was measured. The EPERM tests with a real file run on macOS only.
- The tests run as a user who is not root.

## 2: Add the four serve settings to WaypointSettings

- The refusal text of allowed_hosts quotes the entry with repr, so a control character shows escaped.
- A serve_host of only spaces is not refused; the contract names only the empty host.
- An empty BUVIS_WAYPOINT_SERVE_HOST and an allowed_hosts variable that is not a JSON list are not specified and not tested.
- Bracketed text of hex digits, colons and dots is accepted even when it is no real IPv6 address.

## 3: Add the extra waypoint-web

- placeholder.html ships in the wheel as long as it is not in a folder named build or dist (judged from the hatch and gitignore rules; no wheel was built).
- The local uv writes the resolution-markers lists of uv.lock in another order. The old order was put back by hand; uv lock --check accepts it.

## 4: Write the token file and the token command classes

- Two rotations at the same moment each write a token; the last write stays. There is no lock.
- A folder at the token path gives a failed result and is never deleted; an empty folder is not tested.
- When the old file is not private, rotate removes it before the write, so a failed write then leaves no token file.
- read calls lstat and then opens the path; a swap between the two calls is not seen in that read.
- A parent folder that exists already keeps its mode.

## 5: Write the web app with login, session and login gate

- A token file that is there but cannot be read gives 500 in the error shape, never a login.
- A WebSocket below /api without a login is closed before it is accepted; the contract named only HTTP answers.
- require_login takes a Request, so a WebSocket route added to api_router itself would fail even with a login; no planned route needs one.
- A client that goes away during the login body gets the 401 path and no cookie.
- A login object with extra keys is accepted, and the login needs no JSON Content-Type.
- Logout removes the cookie of the calling client only; a rotation ends each login.
- Per-task review remark left as is (LOW): two gate tests repeat their route setup.

## 6: Write the host rule, the origin rule and the response headers

- With several Origin or Sec-Fetch-Site headers, one bad value is enough for a 403; an empty value counts as present.
- The security headers replace the same headers of a route; outside /api a route keeps its own Cache-Control.
- The 400 answer of the host rule is Starlette's own text and names no host.
- The origin rule covers the four named methods only. A WebSocket from another origin meets the host rule and the login gate, not the origin rule; no WebSocket route is planned.
- An explicit default port in the Host header (http://host:80) does not equal the browser's Origin and gives 403.
- Per-task review remark left as is (LOW): test_security.py imports four helpers from test_auth.py.

## 7: Serve the app files with a confined fallback

- The placeholder answers 200 with text/html. A folder of the build gets the root index.html, also when it has its own.
- HTML answers carry Cache-Control: no-cache, which the design does not name, so that a browser asks again after a new build.
- A path with a newline (%0A) gets the 404 JSON answer and not index.html, by reading of Starlette's path pattern; not run, no file is exposed.
- A file that disappears between the check and the send gives the generic 500 answer; not tested.
- Per-task review remarks left as they are (LOW): the newline path, test_static.py imports helpers from two test modules, and three assertions on non-API paths sit in the unknown API path test.

## 8: Bound the connections with BoundedProtocol

- Closed in review cycle 1 (task 11): the header deadline covered the first request of a connection only. It now also starts with the first data after each complete answer.
- A connection that the header deadline closes gets no answer (no 408), and no log line is written for a refused or stalled connection.
- The deadline timer is not cancelled when a connection closes early; it runs out once and holds the closed connection object for at most 10 seconds.
- The tests accept a deadline up to about 3.5 times too long, to be safe on a slow machine. They ran on macOS with asyncio only; uvloop is not installed.
- Per-task review remarks left as they are (LOW): a repeated logger tuple and the wording of the reset docstring in test_protocol.py.

## 9: Write CommandServe and wire waypoint serve and waypoint token

- DESIGN CHANGE for the review: uvicorn.run also gets workers=1, because uvicorn reads WEB_CONCURRENCY when the argument is missing and exits when it is above 1. The design document and the task text say so now.
- A normal end of waypoint serve prints 'waypoint serve stopped' and exits 0. Any SystemExit of the server counts as a failed start, also with code 0. KeyboardInterrupt is not caught in the command.
- The hint for the missing waypoint-web extra goes to stdout, because console.require_import has no stderr option.
- The manifest keeps web = false; the pages come with a later PRD. The CHANGELOG says that the server so far offers only the login and a placeholder page.
- When host and port are both wrong, which of the two errors comes first is not tested.
- Three tests of test_cli_decision.py that allowed only the decision command were removed and one was changed, because this task adds commands.
- Known and left: Rich replaces an emoji code such as :100: in a host or path in a failure text; the contract names that console call.
- The adversary of this task stopped answering before its report. Its files were complete, were read before they were run, and all eight faults passed the first tests; seven fail now.
- The review prompt was over the size limit, so the reviewer read test_cli_serve.py from the disk instead of the diff.
- No real server was started: uvicorn.run is replaced in the tests of the command.
- Per-task review remarks left as they are (LOW): a repeated importorskip line, and manifest tests in two files.

## 10: Document the server, the login and the settings

- docs/source/tools.rst changed too (outside the task's file list): the extra waypoint-web is in the list of extras and in the waypoint row.
- The author of the page stopped answering before its report. The complete text was read and checked against the code, and the documentation builds without a warning.
- Known and left: the list of extras in docs/source/tools.rst already lacked doc, dot, engram, postup and postup-web.

## 11: Five review findings in the adapters (review cycle 1)

- The deadline for a later request starts with the first data after a complete answer, once for each answered request. An idle connection stays with the keep-alive timeout of uvicorn (5 seconds).
- Body data that arrives before an early answer is complete starts no deadline. If the body then stalls, the keep-alive timeout of uvicorn closes the connection.
- The server runs with `ws="none"`, so no websocket upgrade reaches the deadline.
- `TokenFile.read` opens the file on each call. The version cache saves only the read and the check of the content.
- KNOWN LIMIT: on Windows the token file is opened in text mode, so a Ctrl-Z byte ends the read. waypoint never writes that byte. Low finding of the task review, not fixed.

## 12: The decision store must not be the token file (review cycle 1)

- The settings refuse it, so each command stops with a configuration error before it opens a file.
- The comparison follows links and ignores the letter case on each system. On Linux it also refuses another file whose path differs from the token file only in the letter case. That is on purpose: the error is clear and no data is lost.
- The unset default `<state_dir>/decisions.sqlite` is not checked: it has another name.
- The name `serve-token` is in settings.py and in dependencies.py. The test runs the real token commands, so it fails when the two differ.

## Final verification

- Full suite at 3d12d9b6: 13964 passed, 0 failed, 22 skipped (macOS, Python 3.15). ruff on src and tests, and mypy on src: clean. The first run stopped at collection: tests/tools/waypoint/adapters/web and the postup folder of the same name both had an __init__.py, so pytest gave both the module name web.conftest. The empty file of waypoint was removed.
- The 22 skips: 14 snapshot tests (Linux with Python 3.12 only), 5 waypoint tests that need node (mise refuses the config file of this worktree), 2 wheel builds (opt-in), 1 known Textual limit.
- Not run: Linux, Python 3.11 to 3.14, a real server.
- For PRDs 00288 to 00290: put no __init__.py in a new test folder whose name another tool uses too.
- After the rework of review cycle 1, full suite at f63a25cd: 14015 passed, 0 failed, 22 skipped (macOS). ruff on src and tests, and mypy on src: clean.
