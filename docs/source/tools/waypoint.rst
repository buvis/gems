.. _tool-waypoint:

waypoint
========

Decision requests between agents and a person. An agent asks a question with
``waypoint decision ask`` and waits for the reply. The person reads the
pending requests, then replies to a request or dismisses it. All requests are
in one SQLite file, the store. ``waypoint inbox`` lists what needs the person.
``waypoint serve`` runs a web server that offers the decisions over HTTP. It also
has a web app, in which you answer the requests from the phone.

The ``decision`` commands, ``waypoint inbox`` and the web server need SQLite 3.35
or later.

Usage
-----

.. code-block:: bash

    waypoint decision ask TITLE QUESTION       # ask a new question
    waypoint decision append ID TEXT           # add a follow-up to a pending request
    waypoint decision read ID                  # print one request
    waypoint decision wait ID [SECONDS]        # wait for the reply
    waypoint decision pending                  # list the pending requests
    waypoint decision reply ID REVISION TEXT   # reply to a pending request
    waypoint decision dismiss ID REVISION      # close a pending request without a reply
    waypoint show [--folder PATH]              # show the current plan step
    waypoint check [--folder PATH]             # check the plan for faults
    waypoint view [--folder PATH] [--json]     # print the plan as JSON
    waypoint spec                              # print the plan format rules
    waypoint fix | done [N] | point N          # change the plan
    waypoint add TEXT [--before N]             # add a step
    waypoint wait N WHO --check CMD | --ask TEXT | --end   # make a step wait, or end its wait
    waypoint waits                             # run the checks of the steps that wait
    waypoint inbox [--json]                    # list what needs the person
    waypoint serve [OPTIONS]                   # run the web server
    waypoint token show                        # print the login token of the web server
    waypoint token rotate                      # replace the token and end each login

Each ``decision`` command that succeeds prints one line of compact JSON, as
UTF-8, on stdout. One that fails prints one sentence on stderr; a wrong number
of arguments or an error in the configuration prints more lines there. The
examples of these commands come from one run. The ids, the terminal and the
project are replaced.

Ask a question
~~~~~~~~~~~~~~

.. code-block:: bash

    waypoint decision ask "Pick a colour" "Red or blue?"

.. code-block:: json

    {"id":"3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13","state":"pending"}

Keep the ``id``: the other commands need it. The title is one line of 1 to 120
characters. A question, a follow-up or a reply has 1 to 8000 characters and can
have more than one line. waypoint removes white space at both ends. Some
characters, such as most emoji, count as two.

A text can start with a dash, as a Markdown list does. A text that is exactly
``--help``, ``--`` or ``--update`` needs ``--`` before the arguments:

.. code-block:: bash

    waypoint decision ask -- "--help" "What does this option print?"

Add a follow-up
~~~~~~~~~~~~~~~

.. code-block:: bash

    waypoint decision append 3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13 "Green is also possible."

.. code-block:: json

    {"id":"3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13","terminal":"term-1","title":"Pick a colour","messages":["Red or blue?","Green is also possible."],"created":1798454912104,"revision":2,"state":"pending","reply":null,"project":"/path/to/project","answered":null}

A follow-up adds one to ``revision``.

Read a request
~~~~~~~~~~~~~~

.. code-block:: bash

    waypoint decision read 3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13

.. code-block:: json

    {"id":"3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13","terminal":"term-1","title":"Pick a colour","messages":["Red or blue?","Green is also possible."],"created":1798454912104,"revision":2,"state":"pending","reply":null,"project":"/path/to/project","answered":null}

A request has these fields:

============  ==============================================================
Field         Meaning
============  ==============================================================
``id``        id of the request
``terminal``  value of ``HC_TERMINAL_ID`` when the question was asked, or
              ``null``
``title``     the title
``messages``  the question, then each follow-up
``created``   time of the question, in milliseconds since 1970-01-01 UTC
``revision``  version of the request, 1 for a new one
``state``     ``pending``, ``answered`` or ``dismissed``
``reply``     text of the reply, or ``null``
``project``   project folder in which the question was asked, or ``null``
``answered``  time of the reply or the dismissal, in milliseconds since
              1970-01-01 UTC, or ``null``
============  ==============================================================

Wait for the reply
~~~~~~~~~~~~~~~~~~

.. code-block:: bash

    waypoint decision wait 3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13 1

.. code-block:: json

    {"id":"3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13","terminal":"term-1","title":"Pick a colour","messages":["Red or blue?","Green is also possible."],"created":1798454912104,"revision":2,"state":"pending","reply":null,"project":"/path/to/project","answered":null}

``SECONDS`` is a whole number from 1 to 120. The default is 30. When the time
ends without a reply, the command prints the request, still ``pending``, and
exits 0. Read ``state`` to know if there is a reply, and run the command again
to wait longer.

List the pending requests
~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: bash

    waypoint decision pending

.. code-block:: json

    [{"id":"3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13","terminal":"term-1","title":"Pick a colour","messages":["Red or blue?","Green is also possible."],"created":1798454912104,"revision":2,"state":"pending","reply":null,"project":"/path/to/project","answered":null},{"id":"8b1d4f70-2c6e-4a35-9e8b-7f0c5a3d1e62","terminal":"term-1","title":"Pick a size","messages":["Small or large?"],"created":1798454913007,"revision":1,"state":"pending","reply":null,"project":"/path/to/project","answered":null}]

With no pending request, the command prints ``[]``.

Reply to a request
~~~~~~~~~~~~~~~~~~

.. code-block:: bash

    waypoint decision reply 3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13 2 "Blue"

.. code-block:: json

    {"id":"3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13","terminal":"term-1","title":"Pick a colour","messages":["Red or blue?","Green is also possible."],"created":1798454912104,"revision":2,"state":"answered","reply":"Blue","project":"/path/to/project","answered":1798454924089}

``REVISION`` is the ``revision`` of the request that you read. When a follow-up
came after that, the command refuses the reply:

.. code-block:: text

    The request changed. Review the latest version before trying again.

Dismiss a request
~~~~~~~~~~~~~~~~~

.. code-block:: bash

    waypoint decision dismiss 8b1d4f70-2c6e-4a35-9e8b-7f0c5a3d1e62 1

.. code-block:: json

    {"id":"8b1d4f70-2c6e-4a35-9e8b-7f0c5a3d1e62","terminal":"term-1","title":"Pick a size","messages":["Small or large?"],"created":1798454913007,"revision":1,"state":"dismissed","reply":null,"project":"/path/to/project","answered":1798454926141}

``REVISION`` has the same meaning as in ``reply``.

Read a worktree plan
~~~~~~~~~~~~~~~~~~~~

Run ``waypoint show`` in the checkout to see what to do next. To read another
checkout, use ``--folder`` with ``show``, ``check`` or ``view``. These commands
never change the plan or run wait checks (see "Change a worktree plan"). ``waypoint spec`` prints the bundled
plan rules even outside a checkout.

Waypoint looks in ``docs/dev/project-management/plans/`` under the project root.
It replaces each slash in the branch name with a dash. For example, branch
``feature/search`` uses ``next-feature-search.md``. A project outside Git or a
checkout with a detached HEAD uses ``next.md``.

``waypoint show`` prints the first step marked ``>>>``, even a nested step.
Without a marker it prints the first open step. If none is open, it prints
``no open step``. Next comes ``file: <absolute path>``, then one ``fault:`` line
per fault. Faults do not change its exit code of 0.

Use ``waypoint check`` in scripts. It prints each fault on its own line on
stdout and exits with code 1. A clean plan gives no output and exit code 0.
Outside a project or with no plan, both ``show`` and ``check`` write an error
to stderr and exit with code 1.

``waypoint view`` prints indented JSON. Use ``waypoint view --json`` for one
compact line. The ``steps`` list contains the outline and step details.
``current`` is the index in ``steps``, starting at 0, or ``null`` if no step
is current. For a nested step it points to the enclosing outline row.
``sum`` is the SHA-256 hash of the file. ``faults`` lists the problems,
``fixable`` says whether automatic repair would change the file, and ``waits``
lists the waits.

If the plan is missing, ``view`` succeeds with ``exists`` and ``fixable`` false,
``sum`` and ``current`` null, and empty lists. ``file`` gives the absolute path
or ``null`` outside a project. An empty file counts as an existing plan.

Change a worktree plan
~~~~~~~~~~~~~~~~~~~~~~

Agents change the plan with ``waypoint`` and never write a mark by hand. Each
command works in the current checkout, or in the one that ``--folder`` names. It
never creates a plan and never makes a commit.

.. code-block:: console

    waypoint done [N]                  # tick step N, default the current step
    waypoint point N                   # make step N the current one
    waypoint add "text" [--before N]   # add an open step; later labels move up
    waypoint fix                       # put each >>> before its marker and the labels in order
    waypoint wait N "who" --check "command"   # step N waits until the command exits 0
    waypoint wait N "who" --ask "instructions"  # a person makes the check
    waypoint wait N --end              # end the wait
    waypoint waits                     # run the checks and print what each says

``N`` is a label (``2``) or a line (``L52``). A label that names several steps
lists their lines and changes nothing. After a change the command prints the
current step, the labels that moved and the faults of the plan. An error goes to
stderr with exit code 1.

An edit command takes ``--sum``, the ``sum`` that ``waypoint view --json``
printed. When the file has changed since, the command writes nothing and prints
``the plan changed``. Without ``--sum`` the command uses the file it read. The
file is replaced atomically, keeps its mode and must be UTF-8. A saved parallel
group of the Herdr plan runner owns the plan: each edit then refuses.

``waypoint view --json`` also has ``freshness``: ``behind`` (commits since the
plan last changed), ``dirty`` (changes that no commit holds), ``head`` and
``stale``. It is ``null`` outside Git.

``waypoint waits`` runs a check only in the agent sandbox. In a shell outside
the sandbox it runs the check through the launcher of the
``sandbox_launcher`` setting (``~/bin/run-agent``), and without that launcher it
runs nothing. A check that a person makes (``--ask``) never runs. Each check
gets 30 seconds, no terminal and a short list of environment variables. The
check line is one line of at most 300 printable ASCII characters.

Show the inbox
~~~~~~~~~~~~~~

.. code-block:: bash

    waypoint inbox

.. code-block:: text

    project (master)
      3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13  Pick a colour
      8b1d4f70-2c6e-4a35-9e8b-7f0c5a3d1e62  Pick a size

The command lists the pending requests of all projects in the store, grouped by
project. The example shows the two requests before the reply and the dismissal.

Each line has the id and the title of a request. The heading is the repository
with its branch. It has no branch when the project is not in Git or no branch is
checked out. Two worktrees of one repository are two projects. Requests without
a project are in the last group, ``No project``.

In a group, the oldest request is first. The project with the oldest request is
the first group. With no pending request, the command prints
``Nothing needs you.``

``--json`` prints the same list as one line of JSON:

.. code-block:: bash

    waypoint inbox --json

.. code-block:: json

    {"count":2,"groups":[{"project":{"id":"5fc0f6e748c5bc1b","repository":"project","branch":"master","name":"project"},"items":[{"id":"decision:3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13","kind":"decision","title":"Pick a colour","created":1798454912104,"step":null,"project":"5fc0f6e748c5bc1b","decision":{"id":"3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13","revision":2}},{"id":"decision:8b1d4f70-2c6e-4a35-9e8b-7f0c5a3d1e62","kind":"decision","title":"Pick a size","created":1798454913007,"step":null,"project":"5fc0f6e748c5bc1b","decision":{"id":"8b1d4f70-2c6e-4a35-9e8b-7f0c5a3d1e62","revision":1}}]}]}

``count`` is the number of items in all groups. With no pending request, the
line is ``{"count":0,"groups":[]}``. Characters outside ASCII are JSON escapes.

The ``project`` of a group has these fields:

==============  ============================================================
Field           Meaning
==============  ============================================================
``id``          id of the project, or ``none`` for requests without a project
``repository``  name of the repository, or of the folder when the project is
                not in Git; ``null`` without a project
``branch``      the branch, or ``null``
``name``        name of the project folder, or ``null`` without a project
==============  ============================================================

An item has these fields:

============  ==============================================================
Field         Meaning
============  ==============================================================
``id``        the kind and the id of the request
``kind``      ``decision``
``title``     title of the request
``created``   time of the question, in milliseconds since 1970-01-01 UTC
``step``      always ``null``
``project``   ``id`` of the project of the group
``decision``  ``id`` and ``revision`` of the request, which a reply or a
              dismissal needs
============  ==============================================================

When waypoint cannot read the store, the command prints the reason on stderr and
exits 1.

Run the web server
------------------

``waypoint serve`` runs a web server on ``http://127.0.0.1:8642``. A client with
a login can read, answer and dismiss the decisions over HTTP.

The server also has a web app. It shows the inbox, and you reply to a request or
dismiss it there. See `Answer from the phone`_.

The server needs the ``waypoint-web`` extra:

.. code-block:: bash

    uv tool install buvis-gems[waypoint-web]

Start the server
~~~~~~~~~~~~~~~~

Go to a project folder and start the server with the sandbox launcher:

.. code-block:: bash

    cd /path/to/project
    ~/bin/run-agent waypoint serve

The launcher refuses the home folder. The folder in which you start it becomes
writable for the server.

``--host`` and ``--port`` replace the settings ``serve_host`` and
``serve_port`` for one run:

.. code-block:: bash

    ~/bin/run-agent waypoint serve --port 9000

When a sandbox launcher can run on this machine, the server starts only in the
agent sandbox. Outside the sandbox, the command refuses to start:

.. code-block:: text

    waypoint serve runs in the agent sandbox only. Start it with: /path/to/run-agent waypoint serve

waypoint looks for the launcher in the setting ``sandbox_launcher``, then in
``~/bin/run-agent``. When neither can run, ``waypoint serve`` starts without a
sandbox.

Show or replace the token
~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: bash

    waypoint token show      # print the token, and make one when there is none
    waypoint token rotate    # replace the token and print the new one

Each command prints only the token on stdout. The token is in the file
``serve-token`` in ``state_dir``, which only you can read.

The server does not make a token. Until you run one of these commands, each
login fails. You can run them while the server runs: it uses the new token
without a restart.

``rotate`` ends each login on each device at once. Rotate the token when another
person may know the token or a cookie.

Log in on a device
~~~~~~~~~~~~~~~~~~

Open the address of the server in a browser. On the machine of the server, that
is ``http://127.0.0.1:8642``. Without a login, the app opens its login page. Put
the token in the field ``Token`` and select ``Log in``. The app then opens the
page that you wanted. For a wrong token, it shows ``That token is not right.``

Other clients use the API:

====================  ========================================================
Request               Result
====================  ========================================================
``POST /api/login``   logs the device in: status 204 and a cookie
``GET /api/session``  ``{"ok":true}`` when the device is logged in
``POST /api/logout``  logs the device out: status 204, and the cookie is
                      removed
====================  ========================================================

The body of the login is JSON with the token:

.. code-block:: json

    {"token": "<token>"}

A wrong token, or a request without a login, gets status 401 and
``{"error":"login"}``.

A login lasts up to 400 days on a device. A logout ends the login on that device
only. It does not make a copy of the cookie invalid. Only ``rotate`` does that.

Read the decisions over HTTP
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The server uses the same settings as the other commands, and so the same store.
Each request in this section and in the next two needs the login cookie.

===========================  =================================================
Request                      Result
===========================  =================================================
``GET /api/inbox``           the JSON of ``waypoint inbox --json``
``GET /api/decisions/{id}``  one request, also when it is closed
===========================  =================================================

``GET /api/decisions/3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13`` gives:

.. code-block:: json

    {"id":"3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13","terminal":"term-1","title":"Pick a colour","messages":["Red or blue?","Green is also possible."],"created":1798454912104,"revision":2,"state":"pending","reply":null,"project":{"id":"5fc0f6e748c5bc1b","repository":"project","branch":"master","name":"project"},"answered":null}

The fields are those of ``waypoint decision read``, except ``project``. Here it
has the fields of a project in the inbox, not the folder.

A request that succeeds gets status 200. The others get one of these:

======  ==================================  ==================================
Status  Body                                Reason
======  ==================================  ==================================
401     ``{"error":"login"}``               no login
404     ``{"error":"Request not found."}``  unknown id
500     ``{"error":"<reason>"}``            waypoint cannot read the store
======  ==================================  ==================================

Reply or dismiss over HTTP
~~~~~~~~~~~~~~~~~~~~~~~~~~

======================================  ======================================
Request                                 Keys of the body
======================================  ======================================
``POST /api/actions/decision_reply``    ``id``, ``revision`` and ``text``
``POST /api/actions/decision_dismiss``  ``id`` and ``revision``
======================================  ======================================

The body is a JSON object. ``id`` and ``text`` are texts. ``revision`` is the
``revision`` of the request that you read. The body of a reply:

.. code-block:: json

    {"id": "3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13", "revision": 2, "text": "Blue"}

The answer has status 200. The closed request is in ``value``, with the fields of
``waypoint decision read``:

.. code-block:: json

    {"success":true,"output":null,"error":null,"info":[],"warnings":[],"metadata":{"value":{"id":"3f2a8c1e-5b7d-4e90-a1c6-2d4f6b8e0a13","terminal":"term-1","title":"Pick a colour","messages":["Red or blue?","Green is also possible."],"created":1798454912104,"revision":2,"state":"answered","reply":"Blue","project":"/path/to/project","answered":1798454924089}}}

An action that fails gets status 422, with the reason in ``error``. For example,
when a follow-up came after you read the request:

.. code-block:: json

    {"success":false,"output":null,"error":"The request changed. Review the latest version before trying again.","info":[],"warnings":[],"metadata":{}}

A body that is not a JSON object, a missing key, a refused text, an unknown id
and an error of the store also get status 422.

The other failures have only the key ``error``:

======  ==========================================================  ====================
Status  Body                                                        Reason
======  ==========================================================  ====================
401     ``{"error":"login"}``                                       no login
403     ``{"error":"origin"}``                                      a page of another
                                                                    origin sent the
                                                                    request
404     ``{"error":"Unknown action."}``                             no action has this
                                                                    name
413     ``{"error":"The request body is too large or too slow."}``  more than 64 KiB, or
                                                                    more than 30 seconds
======  ==========================================================  ====================

Follow the changes
~~~~~~~~~~~~~~~~~~

``GET /api/events`` is a stream of server-sent events. It has status 200 and the
type ``text/event-stream``, and it stays open. Without a login, the answer is
status 401 and ``{"error":"login"}``.

When the pending requests change, the server sends the event ``change``:

.. code-block:: text

    event: change
    data: {"topics": ["inbox"]}

The event comes for a new request, a follow-up, a reply and a dismissal, also
from another program that uses the store. It comes about one second after the
change, or at once after an action over HTTP. It also comes when the server can
no longer read the store, and when it can read it again.

The event tells only that something changed, not what. Read ``GET /api/inbox``
again after each event. Read it also after each new connection, because the
server does not repeat the events that you missed. One change can give two
events.

Every 15 seconds the server sends the line ``: keep-alive``, which a client
ignores. After ``waypoint token rotate``, the server ends each open stream within
15 seconds.

A browser opens about 6 connections to one host over HTTP/1.1, for all tabs
together. Each open stream takes one of them.

Reach the server from another device
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The server speaks plain HTTP and by default listens only on ``127.0.0.1``. With
another address in ``serve_host``, the token and the cookie cross the network
without encryption. Keep the default, and use an HTTPS proxy on the same machine.
The proxy must do these things:

1. Connect to the server from ``127.0.0.1``. The server ignores
   ``X-Forwarded-Proto`` from any other address.
2. Keep the ``Host`` header of the request, with its port. Add the host name to
   ``allowed_hosts``. The server refuses other names, except ``127.0.0.1``,
   ``localhost`` and ``[::1]``.
3. Send ``X-Forwarded-Proto: https``. Without it, the server refuses the login
   from a browser with status 403 and ``{"error":"origin"}``.

Give waypoint its own HTTPS host name. A browser sends the cookie to each server
on the same host name, also on another port.

Use the app on a phone
~~~~~~~~~~~~~~~~~~~~~~

A phone cannot open ``127.0.0.1`` of your machine. First do the steps in `Reach
the server from another device`_. In this example, the HTTPS address is
``https://box.example``.

1. On the machine of the server, print the token with ``waypoint token show``.
2. On the phone, open ``https://box.example`` in the browser.
3. Put the token in the field ``Token`` and tap ``Log in``.

To put the app on the home screen of an iPhone:

1. Open ``https://box.example`` in Safari.
2. Tap Share, then Add to Home Screen, then Add.
3. Open Waypoint from the home screen.
4. Log in once more. On an iPhone, an app on the home screen does not use the
   login of Safari.

From the home screen, the app opens without the bars of the browser.

Answer from the phone
~~~~~~~~~~~~~~~~~~~~~

The app opens with the inbox. It shows the pending requests under the heading of
their project, each with its age. The title has the number of pending requests,
for example ``Inbox (2)``. When no request waits, the inbox shows
``Nothing needs you.``

The list stays still while you read:

- ``Done`` marks a request that is closed. It stays in its place.
- A bar with ``2 new`` tells that two new requests wait. Tap the bar to show
  them.

When you leave the app on the inbox and come back after 10 minutes or more, the
inbox shows the latest list from the top.

To answer a request:

1. Tap the request in the inbox. Its page shows all messages of the agent.
2. Write your reply.
3. Tap ``Reply``.

To close the request without a reply, tap ``Dismiss``. The app then asks
``Dismiss this question? The agent gets no answer.`` Confirm it.

After a reply or a dismissal, the app opens the next request of the same project.
When the project has no more requests, the app goes back to the inbox.

The agent can add to its question while you write. The page does not change under
your text. When you then send the reply, the app does not close the request. It
shows the new message and this text:

.. code-block:: text

    The agent added to its question. Read it, then send again.

For a dismissal, the text ends with ``then dismiss again.`` Your text stays in
the field.

A request can also be closed in another place. Its page then shows ``Answered.``
with the reply, or ``Dismissed.`` While you write, the page does not show this
until you send. Your text is then below ``Your text was not sent:``. Copy that
text if you need it. The app does not keep it after you leave the page.

When the connection to the server is lost, a note at the bottom of the screen
shows ``No connection. Trying again.`` After the connection is back, the app
reads the inbox again. When a reply or a dismissal fails, the page shows the
reason and your text stays in the field.

The app keeps the draft of each reply on the device, in the storage of the
browser. You can leave the page and continue later. The app removes the draft
when you send the reply, or when it sees that the request is closed. It does not
keep the token on the device, only the login cookie.

When the browser refuses the storage, the draft is lost when you leave the page.
While you write, this text then shows below the field:

.. code-block:: text

    This device does not keep your text. Send it before you leave.

When the app is not built
~~~~~~~~~~~~~~~~~~~~~~~~~

The build of the package also builds the app with ``npm``. It skips this step
when there is no ``npm``, or when ``BUVIS_SKIP_FRONTEND=1`` is set. When an
installation has no app, each address outside ``/api`` shows this text:

.. code-block:: text

    The web app is not built. The server runs, but this installation has no pages to show.

The API works also without the app.

Work on the web app
~~~~~~~~~~~~~~~~~~~

The source is in ``src/tools/waypoint/adapters/web/frontend``. Use Node.js 26, as
the CI does. Run these commands in that folder:

.. code-block:: bash

    npm ci                            # install the dependencies
    npm run dev                       # serve the pages while you change them
    npm run build                     # build the app into build/
    npm test                          # run the unit tests
    npx playwright install webkit     # install the browser of the page tests, once
    npm run test:e2e                  # test the built pages in the sizes of two phones

``npm run dev`` sends each request for ``/api`` to ``http://127.0.0.1:8642``. Run
``waypoint serve`` on that port at the same time. ``npm run test:e2e`` tests the
last build, so run ``npm run build`` before it.

A script draws the icons of the home screen. Run it in the root of the
repository:

.. code-block:: bash

    python tools/lib/gen_waypoint_icons.py            # write the icons
    python tools/lib/gen_waypoint_icons.py --check    # write nothing, exit 1 when an icon differs

Exit codes
----------

====  ================================================================
Code  Meaning
====  ================================================================
0     success, also when ``wait`` ends without a reply
1     the command failed: a refused text or number, an unknown id, a
      request that is closed or changed, an error of the store or of
      the token file, a server that did not start, or a configuration
      error
2     a wrong number of arguments, an option that ``inbox``, ``serve``
      or ``token`` does not know, or a port that is not a number; the
      usage is on stderr
====  ================================================================

Configuration
-------------

Set these in ``~/.config/buvis/buvis-waypoint.yaml`` or in the environment.

====================  ===================================  ======================================
Setting               Environment variable                 Default
====================  ===================================  ======================================
``state_dir``         ``BUVIS_WAYPOINT_STATE_DIR``         ``$XDG_STATE_HOME/waypoint``, or
                                                           ``~/.local/state/waypoint`` when
                                                           ``XDG_STATE_HOME`` is not set
``decision_store``    ``BUVIS_WAYPOINT_DECISION_STORE``    ``<state_dir>/decisions.sqlite``
``serve_host``        ``BUVIS_WAYPOINT_SERVE_HOST``        ``127.0.0.1``
``serve_port``        ``BUVIS_WAYPOINT_SERVE_PORT``        ``8642``
``allowed_hosts``     ``BUVIS_WAYPOINT_ALLOWED_HOSTS``     an empty list
``sandbox_launcher``  ``BUVIS_WAYPOINT_SANDBOX_LAUNCHER``  ``~/bin/run-agent``
====================  ===================================  ======================================

``state_dir`` is the folder for the state files of the tool.
``decision_store`` is the SQLite file of the decisions. Each path must be
absolute or start with ``~``.

``serve_host`` and ``serve_port`` are the address and the port of the web
server. ``allowed_hosts`` lists the host names that reach the server, besides
the loopback names. Each entry is a name without a port, a scheme or a wildcard.
``sandbox_launcher`` is the program that starts a command in the agent sandbox.
Restart the server after you change a setting.

.. code-block:: yaml

    # ~/.config/buvis/buvis-waypoint.yaml
    serve_port: 9000
    allowed_hosts:
      - box.example

In the environment, ``allowed_hosts`` is a JSON list:

.. code-block:: bash

    export BUVIS_WAYPOINT_ALLOWED_HOSTS='["box.example"]'

Share the store with Herdr
--------------------------

By default, waypoint and the Herdr decision inbox do NOT share a store. A
question that you ask with waypoint does not show in Herdr, and a question from
Herdr does not show in waypoint.

To share the store, set ``decision_store`` in
``~/.config/buvis/buvis-waypoint.yaml`` to the store of Herdr. When
``XDG_STATE_HOME`` is not set, that is:

.. code-block:: yaml

    # ~/.config/buvis/buvis-waypoint.yaml
    decision_store: ~/.local/state/herdr-app/decisions.sqlite

When ``XDG_STATE_HOME`` is set, the store of Herdr is
``$XDG_STATE_HOME/herdr-app/decisions.sqlite``. Write it out as an absolute
path, with the value of the variable in place of its name. For example, when
the value is ``/data/state``:

.. code-block:: yaml

    # ~/.config/buvis/buvis-waypoint.yaml
    decision_store: /data/state/herdr-app/decisions.sqlite

Back up and restore
-------------------

In these steps, ``<store>`` is the path of the store and ``<copy>`` is the path
of the backup.

1. Back up the store. You can do this while the store is in use.

   .. code-block:: bash

       sqlite3 <store> ".backup '<copy>'"
       chmod 600 <copy>

   The backup has the text of the decisions. ``chmod`` makes it readable only
   for you, as the store is. A store restored from it with ``cp`` is then also
   readable only for you.

2. To restore, first stop every program that uses the store: the Herdr app and
   each agent that asks or waits.
3. Move ``decisions.sqlite`` and every file beside it whose name starts with
   ``decisions.sqlite-`` together to another folder. An old journal beside a
   restored file damages it.
4. Copy the backup to the path of the store.

   .. code-block:: bash

       cp <copy> <store>

5. Check the restored store. The command prints ``ok``.

   .. code-block:: bash

       sqlite3 <store> "PRAGMA integrity_check"

6. Start the programs.

A backup from before the store had the ``project`` and ``answered`` columns is
valid.

Differences from the reference
------------------------------

The reference is the decision script of Herdr. The two programs differ in these
points:

1. For a wrong number of arguments, waypoint exits 2. The reference exits 1.
2. For an unknown id, ``append``, ``reply`` and ``dismiss`` say
   ``Request not found.`` The reference says ``Request is no longer pending.``
   or ``The request changed. Review the latest version before trying again.``
3. For an error of SQLite or of the file system, waypoint names the store file
   in front of the message. The reference gives the message without the file.
4. For a text that is exactly ``--help``, ``--`` or ``--update``, waypoint needs
   the ``--`` form: ``waypoint decision ask -- TITLE QUESTION``. The reference
   does not need it.

Reference tools for the plan readers
------------------------------------

The plan readers of ``waypoint.domain.plan`` copy ``mods/tab-notes/plan.js`` of
Herdr byte for byte. Three developer tools in ``tools/lib`` keep the copy
exact. They need Node 22.15 or later and a Herdr home, for example
``~/.config/herdr-app``. None of them is part of the test suite.

``gen_waypoint_plan_fixtures.py``
   Runs the test suite of Herdr's plan.js through the driver and records its
   rule names and every call it makes in ``tests/tools/waypoint/fixtures/reference``.
   Use a trusted checkout: the suite creates scratch Git repos and runs shell
   probes. With ``--check`` it writes nothing and exits 1 when the committed
   files differ from a fresh recording.

   .. code-block:: bash

       uv run python tools/lib/gen_waypoint_plan_fixtures.py --herdr-home ~/.config/herdr-app --check

``waypoint_reference_driver.mjs``
   Loads Herdr's plan.js with a stand-in for the ``herdr`` module. The mode
   ``--record`` makes the recording, with extra trap inputs. The mode
   ``--compare`` reads a plan text on stdin and prints the JSON of ``parse``,
   ``lint``, ``current``, ``outline`` and ``waits``. The compare tool uses it.

``compare_waypoint_reference.py``
   Checks real plan files on the machine of the person. For each file it runs
   the five functions in the driver and in the library. It prints one line per
   file and function, ``equal`` or ``different``, and no plan text. It exits 1
   on any difference. It writes no file.

   .. code-block:: bash

       uv run python tools/lib/compare_waypoint_reference.py --herdr-home ~/.config/herdr-app docs/dev/project-management/plans/*.md

   ``check_compare_waypoint_reference.py`` pins the output and the exit code of
   this tool on a made-up plan.
