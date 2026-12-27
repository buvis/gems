.. _tool-bim:

bim
===

BUVIS InfoMesh — full-featured Zettelkasten manager with query engine, templates,
Jira sync, and a web dashboard.

**Extra:** ``uv tool install buvis-gems[bim]``

Configuration
-------------

.. list-table::
   :header-rows: 1
   :widths: 25 25 50

   * - Setting
     - Default
     - Description
   * - ``path_zettelkasten``
     - ``~/bim/notes/``
     - Root directory for zettels
   * - ``path_archive``
     - ``~/Documents/reference/40-archives/``
     - Archive directory
   * - ``path_projects``
     - ``~/Documents/reference/10-projects/``
     - Root for project resources folders (``<id>-<slug>``)
   * - ``path_daily``
     - ``~/bim/notes/calendar/daily/``
     - Daily notes; a new note is logged under today's ``## Log``
   * - ``path_articles``
     - ``~/Documents/reference/40-archives/articles/``
     - Archive of article originals (``<YYYY>/<YYYYMM>00/<title>.md``)
   * - ``id_naive_timezone``
     - ``Europe/Prague``
     - IANA zone for offset-free note dates (see "Dates and ids")

Env vars: ``BUVIS_BIM_PATH_ZETTELKASTEN``, ``BUVIS_BIM_PATH_ARCHIVE``,
``BUVIS_BIM_PATH_PROJECTS``, ``BUVIS_BIM_PATH_DAILY``, ``BUVIS_BIM_PATH_ARTICLES``,
``BUVIS_BIM_ID_NAIVE_TIMEZONE``.
An empty value for a path setting is a configuration error; unset the variable
to use the config file or the default.

Dates and ids
~~~~~~~~~~~~~

A front-matter date without an offset (``2026-11-17 08:37:39``) is read in
``id_naive_timezone``. A date-only value (``2026-12-01``) means local midnight
in that zone. A note without an ``id`` gets the UTC digits of that instant as
its default id, so ``2026-11-17 08:37:39`` in Prague gives ``20261117073739``.
A note whose date is not a date gets no default id.

bim reads a value as a date only when it is zero-padded and has one of these
forms: ``YYYY-MM-DD``, ``YYYY-MM-DDT``, ``YYYY-MM-DD HH:MM:SS``, or a date and
time joined by ``T`` or a space with a ``Z`` or ``+HH:MM`` offset
(``2026-11-17T08:37:39+01:00``). Other text stays text, quoted or not. bim
never reads back-matter values (``seen::``) as dates and saves them as written.

When bim saves a note, it writes a datetime in this zone, with the zone's offset, on any machine. A
value written as a date only (2026-12-01) is saved as a date only; every other
date keeps an explicit offset, also at midnight. ``bim query`` output and
``bim serve`` responses show dates in this zone. An unknown zone name stops
bim at startup with an error that names it.

A stored instant can fall outside years 1-9999 once bim shows it in the
configured zone. For example, ``9999-12-31T23:59:59Z`` in ``Europe/Prague``
would be year 10000, and ``0001-01-01T00:00:00Z`` in ``America/Chicago`` would
be year 0. bim then reports an error that names the date and the zone:
``bim query`` fails, the web UI's query and note views get HTTP 422, and a save
(``bim edit``) leaves the note unchanged. ``bim show``, ``bim format``,
``bim archive``, ``bim import`` and ``bim sync`` also report the error and
leave the note unchanged. ``bim sync`` stops before it creates or updates a
Jira issue, and with several notes the other notes still go through.
``-Q``/``-q`` note selection
and the ``bim query`` refresh check report it too. The TUI edit and create
previews show the error in place of the preview, and the web UI's
``format``, ``archive`` and ``import`` actions get HTTP 422. To fix it,
correct the value or choose a zone (``id_naive_timezone``) that can show it.

Before you downgrade to a bim release without this setting, remove
``id_naive_timezone`` from ``buvis-bim.yaml`` (older releases reject unknown
keys), or set it through the env var.

Note safety
-----------

Both parsers reject malformed YAML front matter instead of treating it as
missing metadata. Guarded note reads report unreadable notes without changing
their bytes. Batch edit, archive, delete, show, format, sync and import skip
unreadable notes with a warning and continue with other notes. Warnings name
the file and the error. Format and sync retain their success-with-warning
behavior.

Edit, archive and delete also report save or remove ``OSError`` failures as
per-note warnings and continue the batch. If no note succeeds, these commands
fail. A batch that processes some notes can succeed with warnings.

Agent skill
-----------

bim ships the skill file that teaches an AI coding agent how to drive it, the
same way ``herdr --skill`` does. ``bim --help`` ends with a pointer to it.

.. code-block:: bash

    bim --skill                                   # print the skill to stdout
    bim --skill > ~/.agents/skills/bim/SKILL.md   # or save it where your agent looks

The output is the bundled ``SKILL.md`` byte for byte: no console markers, no
wrapping, so it can be redirected into a file or piped to another tool.

Commands
--------

A note that cannot load is skipped, never rewritten. This covers a file that is
not UTF-8, front matter that is not valid YAML, a front matter block that is
not a mapping (also two ``---`` lines with prose between them and no front
matter), and a date outside years 1-9999.

BIM reads a standalone ``---`` in the final section as the start of
backmatter. In a note that starts with a heading after the front matter,
a rule before a later heading with blank lines around it stays in the body.
This also applies to an empty final section. Once a field list such as
``- source:: link`` starts after a rule, headings count as YAML comments.
Keep all source links in one YAML list. Repeat a field on separate lines
to give it several values. BIM skips notes with a backmatter parse error,
multiple YAML documents, or prose in place of the list. A list of bare
URLs or times and a block of only comments also cause an error. Use
``- web:: https://example.com`` for a source link. As before, empty
YAML values such as ``null``, ``0``, ``false`` and ``[]`` give no fields.

BIM checks the formatted backmatter before saving. If the reader would
reject it, BIM stops before writing the note or removing the source.
This can happen when a quoted value needs its quotes to remain valid YAML.
The same check applies to a create preview and to ``bim show``, which
prints formatted Markdown. Use spaces and align all top-level list items.

The batch commands (``edit``, ``archive``, ``delete``, ``show``, ``format``, ``import``, ``sync``) warn
``<file>: <error>`` and go on with the other notes, and the file stays
unchanged. Per-file commands show the YAML error. Bulk reads such as ``query``
list only the skipped paths. A warm filtered query reads the metadata cache and
can leave out a note that fails to parse, while ``bim`` reads with no filter and
the first run after a cache rebuild list it. To remove such a note, fix or
delete it outside bim.

bim create
~~~~~~~~~~

Create a new zettel from a template.

.. code-block:: bash

    # interactive (prompts for template type, title, tags)
    bim create

    # specify type and title directly
    bim create -t project --title "Redesign homepage" --tags "web,design"

    # list available templates
    bim create -l

    # pre-fill template answers
    bim create -t meeting-minutes --title "Weekly sync" -a "location=teams"

    # scripting: body from a file, machine-readable result
    bim create -t note --title "Why caches lie" --body-file notes.md --json

    # convert an inbox file (title from the file name), preview only
    bim create -t note --source ~/bim/inbox/draft.md --dry-run

Options:

- ``-t, --type TEXT`` — template type (note, project, etc.)
- ``--title TEXT`` — zettel title; with ``--source`` it defaults to the file stem
- ``--tags TEXT`` — comma-separated tags. Each tag is trimmed, a leading ``#``
  is dropped and it is lowercased; duplicates are removed. A tag must match
  ``[\w-]+(/[\w-]+)*`` and must not be purely numeric, otherwise the command
  fails and nothing is written.
- ``-a, --answer TEXT`` — template answer as ``key=value`` (repeatable)
- ``--backmatter TEXT`` — backmatter link as ``key=value``, written as ``- key:: value`` (repeatable); a repeated key writes one line per value
- ``--body-file PATH`` — Markdown appended to the template's body section;
  ``-`` reads stdin
- ``--section NAME=FILE`` — replace the text of the template section headed NAME (without ``#``) with the file (repeatable); an unknown NAME fails and lists the sections
- ``--source PATH`` — a Markdown file inside ``<vault>/inbox/`` to convert: a
  leading frontmatter block is dropped and the file is moved to
  ``<vault>/.trash/`` after the note is written. Mutually exclusive with
  ``--body-file``.
- ``--summary-file PATH`` — ``article`` only: Markdown with the core facts for
  the note; the body (``--body-file`` or ``--source``) is archived as the
  original
- ``--dry-run`` — render the note without writing anything: no file, no
  hooks, no move
- ``--json`` — print one JSON object and nothing else
- ``--no-daily-log`` — do not add the note to today's daily note
- ``--no-link-contacts`` — keep the body and section texts verbatim; do not
  wikilink known contacts
- ``-l, --list`` — list available templates

Any scripting flag (``--body-file``, ``--section``, ``--source``, ``--summary-file``,
``--dry-run``, ``--json``, ``--no-daily-log``, ``--no-link-contacts``) runs
the command directly, even without ``--title``. A bare ``bim create`` still
opens the TUI.

Templates
^^^^^^^^^

The bundled templates reproduce the vault's Templater notes. ``-a key=value``
answers a template question; a missing required answer fails with
``Missing required answer: <key>``.

.. list-table::
   :header-rows: 1
   :widths: 22 30 48

   * - Template
     - Answers
     - Placement and shape
   * - ``note``
     - none
     - ``<id>.md``, ``type: note``. The plain kinds ``definition``, ``how-to``,
       ``list``, ``procedure``, ``quote``, ``recipe``, ``snippet``,
       ``cheatsheet``, ``course`` and ``wiki-article`` share this shape with
       their own ``type``.
   * - ``project``
     - ``deliverable`` (``fix``, ``enhancement``, ``support``; required),
       ``ticket`` (optional)
     - ``<id>.md``; sections Description, Log (with a first GTD task), Plan and
       Solution (the body lands here); backmatter ``parent`` (the note itself),
       ``ticket`` when given, ``us``, ``psd``. ``resources`` links
       ``<path_projects>/<id>-<slug>``, which is created when ``path_projects``
       exists and reported as a warning otherwise. ``--json`` reports its path
       as ``resources``.
   * - ``contact``
     - ``company``, ``job-title``, ``email`` (optional)
     - ``contact/<slug>.md``; every word of the title is capitalised, the tag
       ``person`` is added, ``contact-type: person``; a photo line
       ``![Title photo|180](<slug>.jpeg)`` and the sections First contact,
       Timeline, Relationships.
   * - ``book``
     - none
     - ``book/<slug>.md``; the tag ``book`` is added; ``summary``,
       ``last-read``, ``author``; a cover line and the sections Thesis,
       Antithesis, Synthesis; backmatter ``shop``.
   * - ``meeting-minutes``
     - ``location`` (``webex``, ``teams``, ``phone``, ``face to face``;
       required), ``organizer`` (optional)
     - ``<id>.md``; title ``YYYY-MM-DD | <Subject> meeting minutes`` (today's date in
       ``id_naive_timezone``; a
       trailing "meeting minutes" in ``--title`` is not doubled); ``start``,
       ``end``, ``attendees``, ``summary``; sections Agenda, Log (the body lands
       here) and Post-processing with the GTD lists.
   * - ``illustrated-note``
     - none
     - ``<id>.md``; Excalidraw frontmatter, ``![Title](<id>.svg)`` and the
       empty drawing block.
   * - ``youtube``
     - ``video`` (URL or 11-character id; required)
     - ``<id>.md``; ``type: note`` with ``origin: youtube`` and ``source``; the
       embedded player, a summary callout and Notes (the body lands here).
   * - ``problem-resolution-report``
     - none
     - ``<id>.md``; the PRR skeleton from "Define the problem" to "Document and
       report" (the body lands under Gather information); backmatter
       ``parent``.
   * - ``article``
     - ``web`` (optional source URL); ``--summary-file`` plus the original via
       ``--body-file`` or ``--source``
     - ``<id>.md``, ``type: note``; the original is archived and the note links
       it (see "Daily log, contact links and articles" below).

``person`` and ``book`` are reserved for the contact and book templates so
Auto Note Mover never relocates another note by accident: ``--tags person`` on
a ``note`` fails. A YAML file in ``~/.config/buvis/templates/`` with the same
``name`` overrides a bundled template. YAML templates may set ``folder``,
``file_stem: slug``, ``default_tags``, ``body_section`` and a ``reference``
mapping, and may use ``{slug}`` wherever ``{title}`` works.

A config template with the same ``name`` and ``extends`` set to that name
keeps the bundled template and adds to it. This
``~/.local/.config/buvis/templates/project.yaml`` adds two empty backmatter
fields after ``psd``:

.. code-block:: yaml

    name: project
    extends: project
    reference:
      review: ""
      release: ""

Deviations from the Templater output, all deliberate: the ``resources`` link
is a plain ``file://`` URL (Obsidian opens both forms); the PRR heading is
``# <title>`` because bim keeps the H1 equal to the title; a title that gives
an empty slug (no Latin letters or digits) fails instead of writing ``.md``.

Daily log, contact links and articles
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Every created note is logged where QuickAdd would log it: the line
``- [ ] _DD.MM.YYYY HH:MM:SS_ - [[notes/<id>|Title]]`` goes after the last
entry under ``## Log`` in ``<path_daily>/<YYYY-MM-DD>.md``. bim never creates
the daily note and never touches one without a ``## Log`` section; the JSON
``daily_log`` object reports ``added`` or a ``skipped: ...`` status with the
entry. ``--no-daily-log`` turns it off.
The daily-note date and the log time are the note's ``date`` in
``id_naive_timezone``, on any machine.

Known people are linked on first mention: the first occurrence, in the
section texts (in the order given) and then in the body, of each contact's
``title``, each multi-word ``aliases`` entry or the ``Last, First`` form
(case- and diacritic-insensitive) becomes
``[[notes/contact/<slug>|text as written]]``. Code, existing links and URLs
are never touched; single-word names and names shared by two contacts are
never linked; a contact note's own body is left alone. The links land in
``linked_contacts``. ``--no-link-contacts`` keeps the body and the section
texts verbatim, which is what an exact copy needs.

``bim create -t article`` keeps the original outside the vault and writes a
``note`` holding only the core facts:

.. code-block:: bash

    bim create -t article --title "Why caches lie" --tags cache \
      -a web=https://example.com/post --body-file original.md --summary-file facts.md --json

The original (``--body-file`` or ``--source``, frontmatter dropped) is written
to ``<path_articles>/<YYYY>/<YYYYMM>00/<title>.md`` as ``# <title>``, the
text and ``Source: <web>``. The note's body is the summary and its backmatter
is ``article:: [<title>](file://...)`` plus ``web:: [<title>](<url>)``. The
archive is written first with an exclusive open and removed again when the
note cannot be written, so a half-done article leaves no orphan. ``archive``
in the JSON holds the archive path, and its ``content`` on a dry run.
The ``<YYYY>`` and ``<YYYYMM>00`` folders follow the current date in
``id_naive_timezone``, on any machine.

Scripting contract (v1)
^^^^^^^^^^^^^^^^^^^^^^^

With ``--json`` a successful create prints one object::

    {"id": "20261108134925", "type": "note", "title": "Why caches lie",
     "tags": ["cache"], "path": "/Users/me/bim/notes/20261108134925.md",
     "relative_path": "notes/20261108134925.md",
     "wikilink": "[[notes/20261108134925|Why caches lie]]"}

``relative_path`` and ``wikilink`` are relative to the vault root, the parent
of ``path_zettelkasten``. Extra keys appear when relevant: ``dry_run`` and
``content`` (the rendered note) on a dry run, ``trashed_source`` after an
inbox file was moved, ``daily_log`` (status and entry of the daily-note log
line), ``linked_contacts`` (the wikilinks added to the section texts and the
body), ``archive`` (the article's archive path), ``resources`` (the
project's resources folder path, after a real create), ``warnings`` (a list)
when a template hook could not do all of its work (for example the
``path_projects`` root is missing), and ``errors`` (a list) when the note was
written but a follow-up step such as that move or the daily log failed. On
failure the output is ``{"error": "<message>"}`` and the exit code is 1. An
error starting with ``note saved at`` means the file exists: do not retry the
create. The keys and their types are stable: later versions only add keys, so
consumers must ignore unknown ones.

``id`` equals the UTC digits of the note's ``date``, so it does not depend on
the machine's time zone. A second create in the same UTC second gets seconds
``60``, then ``61``, up to ``99``. A create never waits; when all of them are
taken it fails with ``Zettel already exists``.

Exit codes
^^^^^^^^^^

Every note command (``create``, ``import``, ``edit``, ``archive``,
``delete``, ``format``, ``sync``, ``show``, and ``query`` without a spec)
exits 1 when it fails. Earlier releases exited 0 and only printed the ``✘``
line. Interactive ``bim import`` exits 1 for a missing path or a note with no
ID. It still exits 0 when you cancel, and when the note cannot be read or
formatted.

bim query
~~~~~~~~~

Query zettels with a YAML filter/sort/output spec.

.. code-block:: bash

    # inline query: first 5 zettels
    bim query -q '{output: {limit: 5}}'

    # filter by type, pick columns
    bim query -q '{
      columns: [{field: title}, {field: tags}],
      filter: {field: type, op: eq, value: project},
      output: {format: table}
    }'

    # load saved query from file
    bim query -Q my-query

    # list saved queries
    bim query -l

    # pick result with fzf, open in nvim
    bim query -q '{filter: {field: type, op: eq, value: note}}' -e

    # interactive TUI
    bim query -q '{output: {limit: 20}}' --tui

Options:

- ``-Q, --query-file TEXT`` — query name or path to YAML spec
- ``-q, --query TEXT`` — inline YAML query string
- ``-e, --edit`` — pick result with fzf and open in nvim
- ``--tui`` — render output in interactive TUI
- ``-l, --list`` — list available queries

Saved query names (for example, ``bim query -Q my-query``) resolve to
``<name>.yaml`` in this search order; the first matching file wins:

1. ``$BUVIS_CONFIG_DIR/queries/`` (if set)
2. ``~/.local/.config/buvis/queries/`` (machine-local queries)
3. ``~/.config/buvis/queries/`` (shared queries)
4. The bundled queries shipped with bim

``bim query -l`` lists queries from all these locations, using the same
precedence for duplicate names. Query files are not merged. A value containing
``/`` or ending in ``.yaml`` or ``.yml`` is treated as a file path directly,
without searching these locations. Named queries do not search the current
directory; ``--config`` and ``--config-dir`` do not change their search path.

Output formats: ``table``, ``csv``, ``markdown``, ``json``, ``jsonl``, ``html``, ``pdf``, ``kanban``.

See `bim-query-examples.md <https://github.com/buvis/gems/blob/master/docs/source/bim-query-examples.md>`_
for a comprehensive reference with filter operators, calculated columns, lookups, and more.

bim import
~~~~~~~~~~

Import a markdown file into the zettelkasten.

.. code-block:: bash

    bim import ~/Downloads/meeting-notes.md
    bim import ~/Downloads/draft.md --tags "imported,review" --force --remove-original

Options:

- ``--tags TEXT`` — comma-separated tags
- ``--force`` — overwrite if target exists, unless the target is another file
  listed in the same command
- ``--remove-original`` — delete source file after import

Forced batch imports check all inputs before overwriting destinations. An
unreadable input and any source note whose destination would overwrite it
remain unchanged, regardless of input order, including with
``--remove-original``.

A source that already sits at its own destination, directly or through a
symlink, hard link or case alias, is left unchanged even with ``--force``.
Another input with the same id does not overwrite it and is not removed.
The same applies to a destination that an earlier input of the batch wrote.

``--force`` never writes over another file listed in the same command, also
after ``--remove-original`` removed that file. If the identity of a listed
file cannot be checked, the write is skipped. ``--force`` still permits other
destination overwrites.

When importing interactively (no flags), if the note has no tags and
``ollama_model`` is configured globally (see :ref:`configuration`), bim
suggests tags via ollama. Each suggested tag is presented for confirmation.
If ollama is unreachable, tag suggestion is skipped with a warning.

bim edit
~~~~~~~~

Modify zettel metadata in-place.

.. code-block:: bash

    bim edit ~/bim/notes/my-note.md --title "Better title"
    bim edit ~/bim/notes/my-note.md --tags "updated,important"
    bim edit ~/bim/notes/my-note.md --processed
    bim edit ~/bim/notes/my-note.md -s "priority=high" -s "reviewer=alice"

Options:

- ``--title TEXT`` — new title
- ``--tags TEXT`` — comma-separated tags
- ``--type TEXT`` — note type
- ``--processed / --no-processed`` — processed flag
- ``--publish / --no-publish`` — publish flag
- ``-s, --set TEXT`` — arbitrary ``key=value`` metadata (repeatable)
- ``--backmatter TEXT`` — set a backmatter field as ``key=value`` and replace its values; repeat a key for several values
- ``--backmatter-add TEXT`` — add a value to a backmatter field as ``key=value``; a value the field already holds is skipped
- ``--backmatter-del TEXT`` — remove a backmatter field by key (repeatable)

One call makes one kind of change: ``--backmatter``, ``--backmatter-add``, ``--backmatter-del`` or the frontmatter options.

bim format
~~~~~~~~~~

Print a note with normalised metadata and spacing. Without ``-o`` the file
does not change. With two or more notes (several paths, or a query that
matches more than one), ``bim format`` rewrites every note in place and
ignores ``-o``.

.. code-block:: bash

    bim format ~/bim/notes/my-note.md
    bim format ~/bim/notes/my-note.md -d    # show diff
    bim format ~/bim/notes/my-note.md -h    # highlight output
    bim format ~/bim/notes/my-note.md -o formatted.md
    bim format ~/bim/notes/my-note.md -o ~/bim/notes/my-note.md   # rewrite in place

Options:

- ``-h, --highlight`` — highlight formatted content
- ``-d, --diff`` — show side-by-side diff if content changed
- ``-o, --output FILE`` — write the formatted note to FILE; give the note's own path to rewrite it in place

bim show
~~~~~~~~

Pretty-print a zettel.

.. code-block:: bash

    bim show ~/bim/notes/my-note.md

bim archive
~~~~~~~~~~~

Mark zettel(s) as processed and move to archive directory.

Archive and undo skip a note if its destination already exists. If source
removal fails, the command removes the copy it made. If rollback also fails,
the warning gives the affected path. The batch continues after a warning.

.. code-block:: bash

    bim archive ~/bim/notes/done-note.md
    bim archive ~/bim/notes/a.md ~/bim/notes/b.md
    bim archive --undo ~/Documents/reference/40-archives/done-note.md

Options:

- ``--undo`` — unarchive (move back to zettelkasten)

Archive safety
^^^^^^^^^^^^^^

A note already in the archive is refused with ``{path} is already in the
archive``. With ``--undo``, a note already in the zettelkasten is refused with
``{path} is already in the zettelkasten``. The resolved source and destination
are checked before the note is loaded. A refused note stays unchanged; other
notes in the batch can still move. The web UI uses the same protection.

An occupied destination is never overwritten, including one created during
publication. To publish a file without overwriting, bim uses a hard link, and
where the filesystem has none, an exclusive rename. A filesystem that offers
neither gives a warning, and the source remains in place.

To remove the source, bim first renames it to a ``.bim-claim-*.tmp`` file in
the same folder and checks that it is still the file it read. If removal fails,
bim puts the source back and attempts to remove its published destination.
Rollback preserves a destination that was replaced or changed. If rollback
also fails, bim reports both errors.

An edit that reaches the source while it is being removed, for example through
an open file handle, is restored to the source path (not on Windows). A file
saved at the source path during removal is kept. In both cases the warning
names the files that hold the two versions.

A ``.bim-claim-*.tmp`` file that remains after a warning or a crash holds a
version of the note. Compare it with the note and the archived copy, then
rename or delete it by hand. A crash can also leave an empty folder at the
source path. Archive and undo do not provide an atomic move.

bim delete
~~~~~~~~~~

Permanently delete zettel(s).

.. code-block:: bash

    bim delete ~/bim/notes/obsolete.md
    bim delete --force ~/bim/notes/a.md ~/bim/notes/b.md

Options:

- ``--force`` — skip confirmation prompt

bim sync
~~~~~~~~

Synchronize a note with an external system (currently Jira).

.. code-block:: bash

    bim sync ~/bim/notes/project-note.md jira

Arguments: ``PATH_TO_NOTE``, ``TARGET_SYSTEM``.

bim serve
~~~~~~~~~

Start the web dashboard (SvelteKit frontend).

.. code-block:: bash

    bim serve
    bim serve -p 3000 -H 0.0.0.0
    bim serve --no-browser

Options:

- ``-p, --port INTEGER`` — port (default: 8000)
- ``-H, --host TEXT`` — host (default: 127.0.0.1)
- ``--no-browser`` — don't auto-open browser on a loopback bind

Security
^^^^^^^^

The dashboard exposes your vault over HTTP, so it is locked down three ways:

**Path confinement.** Every filesystem path the API receives is resolved and
must land under the configured zettelkasten directory or the archive
directory. Anything else is rejected with ``403``, including traversal and
symlinks that point out of the vault.

**Auth token.** Each run mints a random token. On a loopback bind, read-only
routes remain available without authentication; mutations and query execution
require ``X-Buvis-Token``. The local page receives the token automatically.

**BREAKING — remote authentication.** On any non-loopback bind, every HTTP
request requires authentication, including the page, assets, all API reads,
health, events, mutations, and unknown routes. Missing or invalid credentials
return ``401``. API clients use ``X-Buvis-Token``. Browsers use HTTP Basic
authentication with username ``bim`` and the same token as the password.
The browser reuses these credentials for dashboard requests and native event
streams; no token is added to URLs or embedded in the remote page.
Cross-origin browser mutations are rejected with ``403``.

**BREAKING — Host validation.** Every bind accepts only ``localhost``,
``127.0.0.1``, or ``[::1]`` as the HTTP Host, with an optional port. Other Hosts
return ``400``, even with valid credentials. Binding to ``0.0.0.0`` or ``::``
never disables this check. Remote clients must use the tunnel procedure below;
direct LAN IP addresses and custom DNS names are no longer accepted as Hosts.

Remote connection through SSH
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

HTTP Basic authentication does not encrypt the token. Use an SSH tunnel for
remote access; do not send credentials over a direct plaintext LAN connection.
The SSH account must be the account running ``bim serve``. The generated token
grants access to all dashboard operations for that process; it is not a
separate user account or a read-only credential.

If port 8000 is occupied on the client, change the first port in ``-L`` and
use that port in the browser. Keep the tunnel bound to ``127.0.0.1``.
For an IPv6-only server bind, forward to ``[::1]`` instead of ``127.0.0.1``
on the server side of the tunnel.
For a specific server bind address, use that address as the tunnel destination;
keep the browser URL on ``127.0.0.1``. Non-loopback binds do not auto-open a
browser on the server.

The server prints only the token file's path, never the token. On POSIX the
temporary directory has mode ``0700`` and its atomically written token file
has mode ``0600``. The file is removed on normal shutdown and interruption;
a forced kill can leave an obsolete file, but restarting generates a new token.
Read the token only in a private terminal without session recording. Do not
place it in a URL, command-line argument, log, or shared configuration.
HTTP access logging is disabled; startup and error logging remain enabled.

The app does not store the token in local storage or cookies. Browsers can
cache HTTP authentication credentials until the browser session ends; restarting
the server invalidates them. Do not save this temporary password in the browser. Python callers of ``create_app`` receive
the token in ``app.state.buvis_token`` and must provide their own private handoff;
the temporary-file lifecycle belongs to ``bim serve``.

1. On the server, run ``bim serve -H 0.0.0.0 -p 8000 --no-browser``.
2. Record the ``Private token file:`` path from startup output.
3. In a second private SSH terminal, read the recorded token file with ``cat``.
4. On your client, run ``ssh -N -L 127.0.0.1:8000:127.0.0.1:8000 user@server``.
5. Open ``http://127.0.0.1:8000/`` in your browser.
6. Enter ``bim`` as the username and the token as the password.
7. Close the browser session when you finish.
8. Stop the server to revoke the token.


bim doc
-------

Document ingestion + triage workflow. Files PDFs into a canonical filesystem
layout and indexes each one with a Zettelkasten note, OCR'd and structured.

**Extra:** ``uv tool install buvis-gems[doc]``

System dependencies (install separately):

- **Tesseract** (with Czech language pack): ``brew install tesseract tesseract-lang``
- **OCRmyPDF**: ``brew install ocrmypdf``
- **Ollama**: ``brew install ollama``, then ``ollama pull qwen3:30b-a3b`` (and ``ollama pull qwen3:14b`` for the fallback)

Configuration lives under ``[doc]`` in the bim config (see ``DocSettings``
for the full schema): ``paths.business_root``, ``paths.vault_root``,
``paths.state_dir``, ``paths.issuers_file``, ``claim_max_age_minutes``, plus
``ocr``, ``classifier``, and ``zettel`` blocks.

``claim_max_age_minutes`` (default ``60``) sets how long a claim on a document
stays live: an older one is treated as abandoned and a fresh ingest attempt
takes it over.

bim doc ingest
~~~~~~~~~~~~~~

Run the ingest pipeline against a single staged PDF. The eight steps -
dedup, OCR, classify, extract, name, write zettel, file, record - run with
mocked-friendly boundaries so dry-run-like behaviour is easy to test.

.. code-block:: bash

    bim doc ingest ~/Downloads/invoice.pdf
    bim doc ingest ~/Downloads/invoice.pdf --source email
    bim doc ingest ~/cez-as/inbox/x.pdf --source issuer-inbox --issuer cez-as

Arguments: ``PDF_PATH`` (must exist).

Options:

- ``--source`` — where the document entered the system. One of ``email``,
  ``scan``, ``download``, ``issuer-inbox``, ``backfill-canonical``,
  ``backfill-noncanonical``. Default: ``download``.
- ``--issuer`` — pre-pin an issuer slug. Honoured when ``--source issuer-inbox``.
- ``--strict`` — exit 1 on pipeline failure (for scripting). Without it, a
  pipeline failure exits 0. A failure before the pipeline starts exits 1 with
  or without this flag: a missing file, a missing ``doc`` config section, an
  unreachable model server, or a bad ``issuers.yml``. Triaged and duplicate
  outcomes are not failures and remain exit 0 regardless of this flag.

Outcomes (printed to console and recorded in ``state.db``):

- **filed** — PDF moved to ``<business_root>/<issuer-slug>/<canonical>.pdf``
  and zettel written to ``<vault_root>/notes/documents/<issuer-slug>/<canonical>.md``
  (per-issuer subfolder; the vault layout mirrors the business root).
- **triaged** — confidence too low or required field missing. The PDF lands
  in ``<business_root>/_triage/`` with a ``.proposed.yml`` sidecar awaiting
  human review. Review the queue with ``bim doc triage`` and approve+file a
  proposal with ``bim doc triage --approve`` (see below) — no hand-editing of
  the YAML is needed.
- **duplicate** — sha256 already mapped to a document that is either filed or
  still parked in ``_triage/`` awaiting review. A ``.duplicate.yml`` sidecar
  is written next to the staged input, naming which of the two applies.

Zettel v1 shape
~~~~~~~~~~~~~~~

Both ``bim doc ingest`` and ``bim doc promote`` produce zettels in the v1
shape: kebab-case keys throughout, single ``issuer`` field (the human
display name), ISO-8601 ``ingested-at`` datetime with offset, the
source-file link embedded in the ``file-path`` frontmatter key as a
double-quoted Markdown link, optional LLM-generated summary paragraph,
and per-issuer vault subfolder.

.. code-block:: markdown

    ---
    id: 20210311083422
    title: ČEZ a.s. invoice 7102105594
    type: document
    doc-type: invoice
    issuer: ČEZ a.s.
    doc-number: 7102105594
    doc-date: 2021-03-11
    doc-amount: 4218.0
    doc-currency: CZK
    doc-language: cs
    ingested-at: 2026-05-04 14:30:15+02:00
    ingest-source: email
    file-path: "[Open file](file:///Users/bob/Library/Mobile%20Documents/com~apple~CloudDocs/Business/cez-as/20210311083422-cez-as-7102105594.invoice.pdf)"
    file-sha256: 3f4a8c2b91e7d5a6b1c2d3e4f5061728394a5b6c7d8e9f0a1b2c3d4e5f607182
    ocr-engine: tesseract
    ocr-mean-confidence: 0.91
    extraction-method: rule:cez-invoice-2024-template:v1
    tags:
      - document/invoice
      - issuer/cez-as
      - year/2021
    ---

    # ČEZ a.s. invoice 7102105594

    Vyúčtování za elektřinu za období 1.1.2021 – 28.2.2021. Splatnost 25.3.2021. Variabilní symbol 7102105594.

    ## OCR text

    > [!quote]- Full text
    > <full OCR text>

Reserved frontmatter keys:

- ``id`` — bare 14-digit integer (Zettelkasten timestamp); never quoted.
- ``title`` — single-line human-readable label, equals the body H1.
- ``type`` — always ``document`` for ingested zettels.
- ``doc-number`` — emitted as a bare integer when the string round-trips
  (``str(int(s)) == s``); otherwise quoted to preserve leading zeros.
- ``ingested-at`` — tz-aware ISO 8601 with offset, parses with
  ``datetime.fromisoformat``.
- ``file-path`` — a double-quoted Markdown link with text ``Open file``
  wrapping a URL-encoded ``file://`` URL:
  ``"[Open file](file://<URL-encoded-absolute-path>)"``. The URL encoder
  preserves slashes and tildes (``urllib.parse.quote(path, safe="/~")``);
  spaces become ``%20``. Obsidian renders the value as a clickable link in
  the Properties pane. The body carries no ``[Open PDF]`` or ``[Open file]``
  line — the link is metadata, not prose.

bim doc promote
~~~~~~~~~~~~~~~

Promote an approved triage proposal into a filed document. Re-derives OCR
from the staged PDF and ignores user-edited OCR text in the proposal.

.. code-block:: bash

    bim doc promote ~/Business/_triage/x.invoice.pdf.proposed.yml

Arguments: ``YML_PATH`` — path to a ``<basename>.pdf.proposed.yml`` file
whose sibling ``<basename>.pdf`` exists.

Options:

- ``--strict`` — exit 1 on promote failure (for scripting). Without it, a
  promote failure exits 0. A failure before the promote starts exits 1 with or
  without this flag: a missing file, a missing ``doc`` config section, or a
  failed dependency check.

The proposal must have ``approved: true`` and a slug present in the issuer
registry (or ``register_issuer: true`` to add a new issuer entry under flock).
Prefer ``bim doc triage --approve`` (below), which sets ``approved: true`` and
promotes in one step; ``bim doc promote`` remains for an already-approved
proposal or a scripted pipeline.

Name collisions
^^^^^^^^^^^^^^^

The canonical name normally encodes the document's own date with a zeroed
time (``YYYYMMDD000000``). When that name is already taken — another
document from the same issuer with the same date and title/number — promote
does **not** overwrite the filed document. It advances the seconds field by
one and retries, so the filed name's seconds can differ from the document
date (``…000001``, ``…000002``, and so on). The zettel's ``id`` carries the
same advanced timestamp as its filename.

If 60 consecutive names are taken, promote fails and writes nothing: the
PDF is not moved, no zettel is created, and the proposal is left in place.

Retry behaviour
~~~~~~~~~~~~~~~

The classifier and extractor stages retry transient HTTP failures up to
``classifier.max_retries`` (default 2) times against ``classifier.primary_model``,
then fall back once to ``classifier.fallback_model``. Semantic failures
(missing required fields, uncoercible values, unparseable model output) and
``requests.exceptions.Timeout`` short-circuit to triage immediately without
retry or fallback - retrying with the same input won't help on a model-output
problem.

Issuer registry
~~~~~~~~~~~~~~~

The registry lives at ``~/.dotfiles/bim/issuers.yml`` (configurable via
``paths.issuers_file``). Top-level keys: ``version``, ``doc_types``,
``reserved_slugs``, ``issuers``. Each issuer maps a canonical kebab-case
slug to ``display_name`` and a list of ``aliases`` the classifier uses to
canonicalise vendor names from OCR text.

The file is treated as plaintext by all bim processes; encryption (e.g. via
git-secret) happens at the dotfiles management layer.

Originals retention
~~~~~~~~~~~~~~~~~~~

Re-OCR keeps the pre-modification copy under
``<state_dir>/originals/<timestamp>-<sha256>.pdf`` for
``originals_retention_days`` (default 30). A garbage-collection command
(``bim doc gc-originals``) is out of scope for v1; clean these manually
if needed.

Rule engine
~~~~~~~~~~~

The pipeline runs a deterministic, declarative rule engine **before** the
LLM classifier and extractor. For documents whose templates are stable
(recurring vendor invoices, statements with fixed layouts), rules eliminate
LLM calls entirely, making extraction reproducible and auditable.

When no rule matches, behavior is unchanged from LLM-only ingestion.

**Why rules exist:**

* **Determinism.** A rule for CEZ invoices either matches or doesn't.
  No probabilistic drift across model versions or sampling.
* **Auditability.** A zettel's ``extraction-method: rule:cez-invoice-2024-template:v1``
  records exactly which rule produced its metadata.
* **Cost.** No round-trip to Ollama for documents a regex can pin.

**Rule schema (under each issuer in ``issuers.yml``):**

.. code-block:: yaml

    issuers:
      cez-as:
        display_name: ČEZ a.s.
        aliases: [ČEZ, cez.cz]

        rules:
          - id: cez-invoice-2024-template
            version: 1
            priority: 100
            partial: false
            match:
              ocr_contains: ["IČ: 45274649", "Faktura"]
              ocr_matches: ["Faktura č\\.\\s*(\\d{10})"]
            extract:
              doc_type: invoice
              doc_number:
                from: ocr_match
                pattern: "Faktura č\\.\\s*(\\d{10})"
                group: 1
              doc_date:
                from: ocr_match
                pattern: "Datum vystavení:\\s*(\\d{2}\\.\\d{2}\\.\\d{4})"
                group: 1
                format: "%d.%m.%Y"
                transform: parse_date
              doc_amount:
                from: ocr_match
                pattern: "Celkem k úhradě:\\s*([\\d\\s]+),\\d{2}\\s*Kč"
                group: 1
                transform: strip_whitespace_to_int
              doc_currency: CZK
              doc_language: cs

          - id: cez-fingerprint
            partial: true
            match:
              ocr_contains: ["IČ: 45274649"]
            extract:
              issuer_slug: cez-as
              issuer_display: ČEZ a.s.
              doc_language: cs

A rule with ``partial: true`` pins some fields and lets the LLM fill the
rest (typical use: fingerprint by IČO, let the LLM resolve the doc_type and
specific fields).

**Match clauses (v1 set):**

.. list-table::
   :header-rows: 1

   * - Clause
     - Behavior
   * - ``ocr_contains``
     - Substring(s) appear in OCR text. Case-folded + ASCII-folded.
   * - ``ocr_matches``
     - Regex(es) match OCR text via ``re.search``.
   * - ``email_from_domain``
     - Sender domain matches ``.email.yml`` sidecar's ``from``.
   * - ``email_subject_contains``
     - Substring(s) appear in email subject.
   * - ``email_subject_matches``
     - Regex match against email subject.
   * - ``original_filename_matches``
     - Regex match against the source file's original name.

All clauses within a rule are ANDed. Source-irrelevant clauses
(e.g. ``email_*`` on a scan) are silently false.

**Transforms (v1 set):**

``strip_whitespace_to_int``, ``strip_whitespace_to_decimal``, ``parse_date``
(uses ``format``), ``lowercase``, ``uppercase``, ``strip``, ``slugify``.

**Precedence:**

1. Full rules (``partial: false``) beat partial rules.
2. Among same partial-ness, higher ``priority`` wins.
3. Ties broken by definition order in ``issuers.yml``.

**Conflict** (two rules of same partial-ness and same priority pinning the
same field to different values, on any pinned field) sends the document to
triage with a ``rule_conflict: <id1> vs <id2>`` reason.

**bim doc rules subcommands:**

``bim doc rules list``
    Print all rules with id, issuer, version, partial, priority, enabled.

``bim doc rules validate``
    Static validation of ``issuers.yml`` rule blocks. Catches duplicate
    rule ids, uncompilable regexes, unknown transforms, reserved-field
    assignments. Run this after editing rules.

``bim doc rules test <rule-id> --pdf <path>``
    Run one rule against one PDF. Prints clause-by-clause pass/fail and
    extracted fields. Read-only — no zettel, no file move.

``bim doc rules backtest [--rule ID] [--issuer SLUG]``
    Walk ``business_root`` and report per-rule match counts grouped by
    issuer folder. Read-only. Slow on large archives (OCRs on demand).
    Run this **before deploying any new rule** — false positives that
    file documents under the wrong issuer with confident metadata are the
    most dangerous failure mode.

**Authoring workflow:** write rule → ``rules validate`` → ``rules test``
on a sample → ``rules backtest`` to verify no cross-folder hits → deploy.

bim doc triage
~~~~~~~~~~~~~~

Review the triage queue and approve proposals without hand-editing YAML.

``bim doc triage`` (no argument) lists every pending ``*.proposed.yml`` under
``<business_root>/_triage/``, one line per proposal with its path, issuer,
doc type, date and triage reasons — the fields a reviewer needs to decide.

.. code-block:: bash

    bim doc triage                          # list pending proposals
    bim doc triage --approve <id-or-path>   # approve + file one proposal

``--approve`` takes either a full ``*.proposed.yml`` path or a bare id /
basename resolved under ``<business_root>/_triage/`` (the ``.proposed.yml``
suffix is appended when absent). It sets ``approved: true`` on the proposal
and then promotes it through the same collision-safe path as ``bim doc
promote`` — so approving is now one command instead of "open the YAML, set
``approved: true``, save, then run ``bim doc promote``". A proposal that
still fails promote validation (unknown issuer, missing title/number) reports
the error and leaves the file in place.

All-interface parity
^^^^^^^^^^^^^^^^^^^^^

Both verbs are registered in the ``bim serve`` action registry
(``triage_list`` and ``triage_approve``) and are invocable through the
generic ``POST /api/actions/{name}`` route, so the WebUI drives the same
command classes as the CLI. ``triage_approve`` resolves its proposal path
under the request-confinement allow-list, which now includes
``<business_root>/_triage/`` in addition to the vault and archive roots; a
path outside every allowed root is refused with HTTP 403.

bim doc migrate-layout
~~~~~~~~~~~~~~~~~~~~~~~

Migrate legacy flat-layout zettels reported by ``bim doc audit`` into their
per-issuer subfolder. For each entry in the audit's ``legacy_layout_zettels``
list, the command moves ``<vault>/<doc-subdir>/<basename>.md`` to
``<vault>/<doc-subdir>/<issuer-slug>/<basename>.md``, where the issuer slug is
read from the zettel's own ``file-path`` link (the directory holding the
paired PDF). The zettel content — including the ``file-path`` link — is
preserved byte-for-byte, so the PDF link stays valid.

.. code-block:: bash

    bim doc migrate-layout            # dry run: prints the plan, changes nothing
    bim doc migrate-layout --apply    # performs the moves

Options:

- ``--apply`` — perform the moves. Without it the command is a **dry run**
  (the default): it prints each planned ``source -> target`` and touches
  nothing on disk.

Behaviour:

- **Dry-run by default.** Nothing is moved unless ``--apply`` is passed.
- **Atomic per file.** Each zettel is written to its per-issuer target via
  the atomic-write helper (tempfile + fsync + replace), then the legacy file
  is removed — never a truncate-in-place.
- **Skip and report, never partial.** A legacy zettel whose frontmatter is
  unparseable, whose ``file-path`` is missing so the issuer slug cannot be
  derived, or whose per-issuer target already exists, is skipped and reported
  as a warning; the run continues with the rest. No file is ever left half
  migrated.

After a successful ``--apply``, re-running ``bim doc audit`` shows the
migrated zettels are no longer in ``legacy_layout_zettels``.

bim doc audit
~~~~~~~~~~~~~

Read-only walk of the Business folder; reports drift between filed PDFs and
their corresponding zettels. Never moves, deletes, or rewrites any file.

.. code-block:: bash

    bim doc audit

No flags, no positional arguments. Output is a human-readable summary on
stdout plus a structured JSON report at
``<state_dir>/audit/<iso-timestamp>.json``.

**What audit checks for each PDF:**

.. list-table::
   :header-rows: 1

   * - Check
     - Pass condition
   * - Filename canonical
     - Matches ``<14digits>-<slug>-<title>.<doctype>.<ext>``
   * - Issuer registered
     - Folder name is a key in ``issuers.yml.issuers``
   * - Doc type valid
     - Suffix is in ``issuers.yml.doc_types``
   * - Zettel exists
     - ``<vault>/<doc-subdir>/<issuer-slug>/<basename>.md`` exists
   * - OCR present
     - PDF has a text layer (audit uses pdfminer; mean confidence is not
       computed in v1, so the "low OCR confidence" check fires only when a
       confidence reader is plugged in)
   * - sha256 in state.db
     - Document is tracked in the doc subsystem's processed table

**What audit checks for the rule engine:**

.. list-table::
   :header-rows: 1

   * - Check
     - Pass condition
   * - Rule file syntax
     - ``issuers.yml`` parses and validates against the schema
   * - Rule id uniqueness
     - No two rules share an id (across all issuers)
   * - Regex compiles
     - All ``pattern:`` values compile
   * - No conflicts
     - No two enabled rules with same priority whose match clauses can both
       apply to the same document. Static-overlap heuristic: rules whose
       ``email_from_domain`` lists are disjoint cannot overlap; all other
       clause types (substrings, regex, filename regex) are conservatively
       treated as potentially overlapping because regex/substring
       disjointness is undecidable in general. When both rules pin the same
       ``extract`` field to statically-different constant values, that
       disagreement is included in the finding detail to help authors
       locate the source of the conflict.
   * - Rule freshness
     - Each enabled rule has matched at least one document in the last 90
       days (warning only — never fails the audit)

**Reports surfaced in stdout but treated as informational:**

* Per-issuer ``inbox/`` directories with unprocessed PDFs.
* ``_triage/`` directory awaiting review.

**JSON report contract.** Top-level fields:

* ``walked_pdf_count`` — every PDF the walker yielded.
* ``clean_pdf_count`` — PDFs with no findings and no legacy zettel.
* ``non_clean_pdf_count`` — PDFs with one or more findings, a legacy zettel,
  or both. The pair ``clean_pdf_count`` / ``non_clean_pdf_count`` is a true
  partition: ``clean + non_clean == walked``. Consumers cannot derive
  ``non_clean`` from ``len(pdf_findings) + len(legacy_layout_zettels)`` —
  one PDF can contribute multiple findings and a legacy entry, so that
  arithmetic double-counts.
* ``ocr_confidence_assessable_count`` — PDFs for which the OCR-quality reader
  actually returned a numeric mean confidence (``has_text`` and
  ``confidence is not None``). Zero means the reader cannot assess
  confidence at all for this run (the production pdfminer-based reader is
  one such reader); the stdout reporter uses this signal to replace the
  misleading ``0 low OCR confidence`` row with an explicit ``low OCR
  confidence: not assessed`` notice.
* ``pdf_findings`` — one entry **per finding** (not per PDF). A PDF with
  N findings produces N entries that share the same ``pdf_path``. Each
  entry carries ``code`` (one of the ``PdfFindingCode`` literals,
  including the ``ocr_check_failed`` / ``hash_check_failed`` adapter
  failures), ``issuer_slug``, ``doc_type``, and an optional ``detail``.
* ``legacy_layout_zettels`` — absolute paths of zettels found at the v0
  flat path ``<vault>/<doc-subdir>/<basename>.md`` rather than the v1
  per-issuer path ``<vault>/<doc-subdir>/<issuer-slug>/<basename>.md``.
  This array is the input for ``bim doc migrate-layout`` (below).
* ``rule_findings`` — registry-loadability errors, priority conflicts,
  and stale-rule warnings.
* ``issuer_inboxes`` — per-issuer ``inbox/`` directories with unprocessed
  PDFs.
* ``triage_pending`` — count of ``.proposed.yml`` files in ``_triage/``.
* ``n_issuers_walked`` — distinct folder slugs the walker entered (top-level
  PDFs contribute the empty slug).
* ``total_rules_in_registry`` / ``total_issuers_in_registry`` — registry totals.
* ``generated_at`` — ISO-8601 timestamp.

A PDF whose zettel is at the legacy flat path is reported in
``legacy_layout_zettels`` rather than as ``missing_zettel`` and counts
toward ``non_clean_pdf_count``.

