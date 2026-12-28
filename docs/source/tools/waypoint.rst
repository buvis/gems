.. _tool-waypoint:

waypoint
========

Decision requests between agents and a person. An agent asks a question with
``waypoint decision ask`` and waits for the reply. The person reads the
pending requests, then replies to a request or dismisses it. All requests are
in one SQLite file, the store. ``waypoint serve`` runs a web server for the
person, which so far has only a login and a placeholder page.

The ``decision`` commands need SQLite 3.35 or later.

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

Run the web server
------------------

``waypoint serve`` runs a web server on ``http://127.0.0.1:8642``. So far the
server has only a login API and a placeholder page. The page says that the web
app is not built. The server does not show the decisions yet.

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

There is no login page yet, only the API:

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
2     a wrong number of arguments, an option that ``serve`` or
      ``token`` does not know, or a port that is not a number; the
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
