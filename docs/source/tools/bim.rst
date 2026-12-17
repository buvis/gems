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
     - Legacy, read only by ``migrate-articles``: the old archive of article
       originals (``<YYYY>/<YYYYMM>00/<title>.md``). bim no longer writes it.
   * - ``mirrors``
     - ``{}``
     - Named mirror roots: root name to a directory on this host, or ``null``
       to declare the name without a path
   * - ``mirror_articles_root``
     - ``git``
     - Name of the mirror root that holds article originals; it must be a git
       work tree
   * - ``id_naive_timezone``
     - ``Europe/Prague``
     - IANA zone for offset-free note dates (see "Dates and ids")

Env vars: ``BUVIS_BIM_PATH_ZETTELKASTEN``, ``BUVIS_BIM_PATH_ARCHIVE``,
``BUVIS_BIM_PATH_PROJECTS``, ``BUVIS_BIM_PATH_DAILY``, ``BUVIS_BIM_PATH_ARTICLES``,
``BUVIS_BIM_MIRRORS__<NAME>``, ``BUVIS_BIM_MIRROR_ARTICLES_ROOT``,
``BUVIS_BIM_ID_NAIVE_TIMEZONE``.
An empty value for a path setting is a configuration error; unset the variable
to use the config file or the default.

Mirror roots
~~~~~~~~~~~~

A mirror root is a named directory that holds copies of source files, for
example a git checkout of article originals. Notes cite a file in it as
``mirror:<root>/<relative path>``, so the citation stays the same on every
host. Declare the names in the shared ``buvis-bim.yaml`` and set this host's
paths in the machine file ``~/.local/.config/buvis/buvis-bim.yaml``. The two
files merge per key:

.. code-block:: yaml

    # ~/.config/buvis/buvis-bim.yaml (shared)
    mirror_articles_root: git
    mirrors:
      git: null

    # ~/.local/.config/buvis/buvis-bim.yaml (this host)
    mirrors:
      git: ~/git/src/gitlab.com/buvis/mirror
      scans: ~/Scans

- A root name starts with a letter or digit, holds only letters, digits,
  ``-`` and ``_``, and does not end with ``-``. A path is absolute or starts
  with ``~``. Anything else fails when the config loads.
- An env var ``BUVIS_BIM_MIRRORS__<NAME>=/path`` sets that one root. The
  other roots from the config files are kept.
- A root counts only when its directory exists now. A root that is ``null``,
  absent from the map, or not a directory is *not on this host*. Every bim
  command still runs on such a host; only the commands that need the root
  (article create, ``migrate-articles``) fail, with
  ``set mirrors.<name> in ~/.local/.config/buvis/buvis-bim.yaml``.
- ``mirror_articles_root`` is not checked against ``mirrors`` when the config
  loads. It is checked when an article is created or migrated: the root must
  be on this host and must be a git work tree.
- A citation resolves inside its root only. A path with ``..``, an absolute
  path, or a symlink that leads out of the root is refused.
- The folders ``clippings``, ``pocket``, ``readwise`` and
  ``readwise-unofficial`` at the top of a root belong to their exporters. bim
  reads them but never writes there, also not through a symlink or a case
  variant such as ``Readwise/``.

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
- ``--body-file PATH`` — Markdown appended to the template's body section;
  ``-`` reads stdin
- ``--source PATH`` — a Markdown file inside ``<vault>/inbox/`` to convert: a
  leading frontmatter block is dropped and the file is moved to
  ``<vault>/.trash/`` after the note is written. Mutually exclusive with
  ``--body-file``.
- ``--summary-file PATH`` — ``article`` only: Markdown with the core facts for
  the note; the body (``--body-file`` or ``--source``) is stored as the
  original in the git mirror root ``mirror_articles_root``
- ``--dry-run`` — render the note without writing anything: no file, no
  hooks, no move
- ``--json`` — print one JSON object and nothing else
- ``--no-daily-log`` — do not add the note to today's daily note
- ``--no-link-contacts`` — keep the body verbatim; do not wikilink known
  contacts
- ``-l, --list`` — list available templates

Any scripting flag (``--body-file``, ``--source``, ``--summary-file``,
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
       exists and reported as a warning otherwise.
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
     - ``<id>.md``, ``type: note``; the original is committed to the git
       mirror and the note cites it (see "Daily log, contact links and
       articles" below).

``person`` and ``book`` are reserved for the contact and book templates so
Auto Note Mover never relocates another note by accident: ``--tags person`` on
a ``note`` fails. A YAML file in ``~/.config/buvis/templates/`` with the same
``name`` overrides a bundled template. YAML templates may set ``folder``,
``file_stem: slug``, ``default_tags``, ``body_section`` and a ``reference``
mapping, and may use ``{slug}`` wherever ``{title}`` works.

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

Known people are linked on first mention: the body's first occurrence of
each contact's ``title``, each multi-word ``aliases`` entry or the
``Last, First`` form (case- and diacritic-insensitive) becomes
``[[notes/contact/<slug>|text as written]]``. Code, existing links and URLs
are never touched; single-word names and names shared by two contacts are
never linked; a contact note's own body is left alone. The links land in
``linked_contacts``. ``--no-link-contacts`` keeps the body verbatim, which is
what an exact copy needs.

``bim create -t article`` keeps the original outside the vault, in the git
mirror root named by ``mirror_articles_root`` (see "Mirror roots" above), and
writes a ``note`` holding only the core facts:

.. code-block:: bash

    bim create -t article --title "Why caches lie" --tags cache \
      -a web=https://example.com/post --body-file original.md --summary-file facts.md --json

The original (``--body-file`` or ``--source``, frontmatter dropped) is written
to ``articles/<YYYY>/<YYYYMM>00/<title>.md`` under the mirror root as
``# <title>``, the text and ``Source: <web>``. The note's body is the summary
and its backmatter is ``article:: mirror:<root>/articles/<YYYY>/<YYYYMM>00/<title>.md``
plus ``web:: [<title>](<url>)``. ``path_articles`` is not used.

The mirror root must be on this host and must be a git work tree, otherwise the
command fails before it writes anything, also on a dry run. The original is
written first with an exclusive open, so an existing file is never
overwritten. bim then writes the note and commits only the original, as
``bim <bim@localhost>``, with the message
``bim: add article original articles/...``. Other staged or changed files in
the mirror stay out of the commit, and bim never pushes. When the note cannot
be written, the original is removed. When the commit fails, bim unstages and
removes the original and the note, so a half-done article leaves no orphan.

``archive`` in the JSON holds ``path`` (the original on this host),
``citation`` (the ``mirror:`` value) and ``commit`` (the commit hash). On a
dry run it holds ``path``, ``citation`` and ``content`` (the original as it
would be written) and nothing is committed.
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
line), ``linked_contacts`` (the wikilinks added to the body), ``archive`` (the
article original: ``path``, ``citation`` and ``commit``), ``warnings`` (a
list) when a template hook could not do all of its work (for example the ``path_projects`` root is missing), and
``errors`` (a list) when the note was written but a follow-up step such as
that move or the daily log failed. On failure the output is
``{"error": "<message>"}`` and the exit code is 1. An error starting with
``note saved at`` means the file exists: do not retry the create. The keys and their types
are stable: later versions only add keys, so consumers must ignore unknown
ones.

``id`` equals the UTC digits of the note's ``date``, so it does not depend on
the machine's time zone. A second create in the same UTC second gets seconds
``60``, then ``61``, up to ``99``. A create never waits; when all of them are
taken it fails with ``Zettel already exists``.

Exit codes
^^^^^^^^^^

Every note command (``create``, ``import``, ``edit``, ``archive``,
``delete``, ``format``, ``sync``, ``show``, and ``query`` without a spec)
exits 1 when it fails. Earlier releases exited 0 and only printed the ``✘``
line.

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
- ``--force`` — overwrite if target exists
- ``--remove-original`` — delete source file after import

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

bim format
~~~~~~~~~~

Format a note's metadata and content.

.. code-block:: bash

    bim format ~/bim/notes/my-note.md
    bim format ~/bim/notes/my-note.md -d    # show diff
    bim format ~/bim/notes/my-note.md -h    # highlight output
    bim format ~/bim/notes/my-note.md -o formatted.md

Options:

- ``-h, --highlight`` — highlight formatted content
- ``-d, --diff`` — show side-by-side diff if content changed
- ``-o, --output FILE`` — write to file instead of in-place

bim show
~~~~~~~~

Pretty-print a zettel.

.. code-block:: bash

    bim show ~/bim/notes/my-note.md

bim archive
~~~~~~~~~~~

Mark zettel(s) as processed and move to archive directory.

.. code-block:: bash

    bim archive ~/bim/notes/done-note.md
    bim archive ~/bim/notes/a.md ~/bim/notes/b.md
    bim archive --undo ~/Documents/reference/40-archives/done-note.md

Options:

- ``--undo`` — unarchive (move back to zettelkasten)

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

bim migrate-articles
~~~~~~~~~~~~~~~~~~~~

Move the article originals of the old archive (``path_articles``) into the git
mirror root ``mirror_articles_root`` and repoint the vault's ``article::``
links to ``mirror:`` citations. Run it once per vault, after the mirror root is
set on this host.

.. code-block:: bash

    bim migrate-articles --dry-run                # plan and report; write nothing
    bim migrate-articles                          # migrate from path_articles
    bim migrate-articles --from ~/old/articles    # migrate from another folder

Options:

- ``--from PATH`` - the legacy article archive (default: ``path_articles``).
  When ``path_articles`` is empty and ``--from`` is absent, the command fails
  with ``path_articles is not configured; pass --from``.
- ``--dry-run`` - plan and report; write nothing and commit nothing

The command refuses to start, and writes nothing, when the legacy archive does
not exist, when the mirror root is not on this host or is not a git work tree,
when the vault is not in a git work tree, when the mirror and the vault share
one git repository, when the legacy archive is inside the mirror root, or when
the mirror root or the vault is inside the legacy archive.

A run has three phases:

1. **Copy.** Each regular file ``<path_articles>/<rel>`` is copied to
   ``articles/<rel>`` in the mirror root, never over an existing file. A
   destination that already holds the same bytes counts as already in the
   mirror. The copies go into one mirror commit as ``bim <bim@localhost>``.
2. **Repoint.** In each note under ``path_zettelkasten`` that git tracks and
   that has no uncommitted changes, every ``- article::`` backmatter line whose
   ``file://`` link (Markdown or bare) points at a copied original becomes
   ``- article:: mirror:<root>/articles/<rel>``. No other byte changes. The
   notes go into one vault commit. A line that already holds a ``mirror:``
   value is left alone.
3. **Remove.** An original is deleted only when its copy is committed, every
   vault link to it was repointed, and nothing else may still need it.

Both commits hold only the paths this run wrote; other staged files stay out.
Nothing is pushed. A phase that fails rolls back only what this run created or
changed: when the mirror commit fails, the copies are removed and every
original stays; when the vault commit fails, the notes are restored, the
mirror commit stays and every original is kept. Run the command again to
finish; it picks up the copies that are already in the mirror.

Originals that stay in the legacy archive, with the reason in the report:

- every original, when the legacy archive is inside a git work tree (remove
  them with ``git rm``), or when ``path_archive`` is empty or is not a
  directory (bim cannot rule out an archived note that links to them; the run
  prints ``archive is not readable; every original is kept``)
- every original, when a note or directory in the vault or archive cannot be
  read. The run reports the unreadable path, copies available originals, and
  repoints readable vault notes.
- an original that a note under ``path_archive`` links to: archived notes are
  read, never edited
- an original that a skipped note links to (a note that is not tracked, has
  uncommitted changes, is a symlink, or is not UTF-8)
- an original whose relative path ends an unmatched ``article::`` link, for
  example a link written on another host
- an original or destination that changed since the plan, or that could not
  be removed

Skipped files are not moved at all: symlinks, files in folders whose name
starts with ``.``, ``.DS_Store``, ``._*``, ``.bim-*.tmp``, files that are
not regular or cannot be read, and originals whose destination is unreadable,
holds other bytes, has uncommitted changes or is ignored by git. A link that is not a ``file://``
link, or that points at no original in the legacy archive, is reported as
unmatched and left as it is.

The first output line counts the work, for example ``moved 3 original(s), 1
already in the mirror, repointed 4 link(s) in 4 note(s), removed 3
original(s), 0 skipped, 1 unmatched``. Info lines follow: ``copied <source>
-> mirror:...``, ``repointed <note>:<line> -> mirror:...``, ``removed
<source>`` and ``kept <source>: <reason>``. Warnings list ``skipped <path>:
<reason>`` and ``unmatched article link <note>:<line>: <value> (<reason>)``.
A dry run prints the same lines with ``would copy``, ``would repoint`` and
``would remove``. The command exits 1 when it fails.

``bim serve`` exposes the same command as the action ``migrate_articles``.
It reads ``path_articles``, ``path_archive``, ``mirrors`` and
``mirror_articles_root`` from the settings and takes no path from the request.
It runs as a dry run unless the request sets ``dry_run`` to ``false``.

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
- ``--strict`` — exit 1 on pipeline failure (for scripting). Default exit
  code is 0 even on ``success=False``, matching the rest of the bim CLI.
  Triaged and duplicate outcomes are not failures and remain exit 0
  regardless of this flag.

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

- ``--strict`` — exit 1 on promote failure (for scripting). Default exit
  code is 0 on failure to match the rest of the bim CLI.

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

The classifier and extractor stages retry transient backend failures (the
``exit`` reason: connection errors, HTTP errors, a non-zero CLI exit) up to
``classifier.max_retries`` (default 2) times against the primary target, then
fall back once to the fallback target. In legacy mode the targets are
``classifier.primary_model`` and ``classifier.fallback_model``; with named
backends they are the ``doc.classifier.backend`` and ``doc.classifier.fallback``
entries (the fallback defaults to the primary entry). Semantic failures
(missing required fields, uncoercible values, unparseable model output) and
backend timeouts short-circuit to triage immediately without retry or
fallback - retrying with the same input won't help on a model-output problem.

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

Shared LLM backends
~~~~~~~~~~~~~~~~~~~

The top-level ``llm:`` map in the bim config names the LLM backends that bim
can use. Each entry has a ``kind``. ``bim doc`` picks entries by name with
``doc.classifier.backend`` (primary) and ``doc.classifier.fallback``. When
``fallback`` is not set, the fallback is the primary entry. ``tx.backend``
also names an entry; ``bim tx ingest`` uses it (see `bim tx ingest`_).

.. code-block:: yaml

    llm:
      local:                       # Ollama
        kind: ollama
        endpoint: http://localhost:11434
        model: qwen3:30b-a3b
      gpu:                         # llama.cpp server (model is optional)
        kind: llamacpp
        endpoint: http://gpu-box:8002
      hosted:                      # OpenAI-compatible server
        kind: openai
        endpoint: http://llm.example.lan:9000
        model: gpt-4o-mini
      claude:                      # Claude Code CLI
        kind: claude
        model: sonnet              # optional
      mytool:                      # any CLI: prompt on stdin, JSON on stdout
        kind: command
        argv: [my-llm, --json]
        unattended: false

    doc:
      classifier:
        backend: local
        fallback: gpu

    tx:
      backend: claude

Rules:

- The old doc config still works unchanged: ``doc.classifier.backend:
  ollama`` or ``llamacpp`` with ``endpoint``, ``primary_model`` and
  ``fallback_model``. If an ``llm:`` entry has the same name as one of these
  words, the entry wins.
- In named mode, ``endpoint``, ``primary_model`` and ``fallback_model`` under
  ``doc.classifier`` are ignored. A ``backend`` or ``fallback`` name that is
  not an ``llm:`` entry (and, for ``backend``, not ``ollama`` or
  ``llamacpp``) stops the config load with an error. So does a ``backend``
  or ``fallback`` entry of kind ``ollama`` or ``openai`` without ``model``.
- Endpoints must be the final URL. bim does not follow HTTP redirects.
- A backend fails with one of four reasons: ``timeout``, ``exit``, ``parse``
  or ``schema``. A timeout shows in a triage reason as
  ``[timeout] <backend>: ...`` and goes to triage without retry.
- The ``claude`` backend runs the Claude Code CLI with its tools, MCP
  servers, plugins, hooks and skills turned off. See
  `Claude backend probe`_ for the exact flags.
- A ``command`` backend cannot prove that its tools are off. Scheduled
  (unattended) runs refuse it unless the entry sets ``unattended: true``.
  Set it only when you accept that risk. The command runs in an empty
  temporary directory, a relative ``argv[0]`` is resolved against the
  directory bim was started in, and every other path in ``argv`` must be
  absolute.
- In named mode, ``extraction_method`` records ``llm:<backend name>``, for
  example ``llm:local``. In the old mode it stays ``llm:<primary_model>``.
- Retries go to the primary entry, then to the fallback entry once (see
  `Retry behaviour`_).
- Each ``bim doc`` command checks every distinct configured backend before
  it runs: Ollama ``/api/tags`` (and that the model is pulled, when a model is
  set), llama.cpp and OpenAI-compatible ``/v1/models``, and for ``claude`` and
  ``command`` that the executable is on ``PATH``.

Claude backend probe
~~~~~~~~~~~~~~~~~~~~

The ``claude`` LLM backend runs ``claude -p --output-format json
--json-schema <schema> --tools "" --strict-mcp-config --safe-mode
--disable-slash-commands --no-session-persistence`` with the prompt on stdin.
Last checked on 2026-11-29 against Claude Code 2.1.332:

* An authenticated probe ran with these flags in a temporary directory. The
  schema required a boolean ``ok`` field, and the stdin prompt was
  ``Reply with {"ok": true}``. The CLI exited with code 0 and returned
  ``{"ok": true}`` in ``structured_output``.
* The backend prefers ``structured_output`` and also accepts ``result``.
  Re-run the probe after a CLI update.

bim tx
------

Tiromex: concept notes kept in one folder of the zettelkasten. Each note holds
one idea, with structured claims, doubts and relations. The ``bim tx``
commands create, check, export and summarize these notes, ``bim tx
ingest`` writes new ones from mirror files through an LLM, and ``bim tx
maintain`` moves their lifecycle, syncs the index notes and reports (or
prunes) stale notes. The note format is
defined in ``docs/reference/bim/tiromex/zettel-format-specification.md``.

The tiromex folder is ``<path_zettelkasten>/<tiromex_folder>/``, by default
``~/bim/notes/tiromex/``. ``tiromex_folder`` must be one plain folder name. A
folder that is a symlink, or that resolves anywhere else, is refused and the
command exits 1. tx reads every ``*.md`` file under the folder. ``bim tx
ingest`` and ``bim tx status`` also scan the mirror roots.

Settings live in the bim config: ``tiromex_folder`` at the top level and the
``tx`` block below it.

.. code-block:: yaml

    tiromex_folder: tiromex
    tx:
      max_zettel_body_lines: 60
      maintenance_window_days: 7

.. list-table::
   :header-rows: 1
   :widths: 30 20 50

   * - Setting
     - Default
     - Description
   * - ``tiromex_folder``
     - ``tiromex``
     - Folder under ``path_zettelkasten`` that holds the tiromex notes
   * - ``tx.backend``
     - ``claude``
     - The ``llm:`` entry that ``bim tx ingest`` uses
   * - ``tx.max_sources_per_run``
     - ``5``
     - Most sources one ``bim tx ingest`` run takes; the rest wait for the
       next run
   * - ``tx.source_timeout_seconds``
     - ``900``
     - Seconds the backend gets for each source in ``bim tx ingest``
   * - ``tx.mirror_settle_minutes``
     - ``10``
     - ``bim tx ingest`` and ``bim tx status`` leave a mirror file alone
       until it is unchanged for this many minutes (``0`` turns this off)
   * - ``tx.max_zettel_body_lines``
     - ``60``
     - Most non-blank body lines (H1 included) a concept or index note may
       hold; read by ``bim tx validate``
   * - ``tx.maintenance_window_days``
     - ``7``
     - Days since the last maintenance run before tx calls maintenance stale
   * - ``tx.pruning_enabled``
     - ``false``
     - When ``false``, prune candidates are only reported, never deleted
   * - ``tx.prune_window_days``
     - ``365``
     - Age (``updated``, else ``date``) after which an unlinked fleeting
       concept note is a prune candidate
   * - ``tx.git_identity_name``
     - ``bim-tx``
     - Git name that ``bim tx ingest`` and ``bim tx maintain`` commit as
   * - ``tx.git_identity_email``
     - ``bim-tx@localhost``
     - Git email that ``bim tx ingest`` and ``bim tx maintain`` commit as

Env vars: ``BUVIS_BIM_TIROMEX_FOLDER``, and one ``BUVIS_BIM_TX__<KEY>`` per
``tx`` key, with a double underscore between ``TX`` and the key, for example
``BUVIS_BIM_TX__MAX_SOURCES_PER_RUN=3`` or
``BUVIS_BIM_TX__PRUNING_ENABLED=true``. An unknown key under ``tx`` is an
error.

Maintenance warning: ``bim tx new``, ``validate``, ``export-claims`` and
``ingest`` print one warning on stderr when maintenance has never run, when
the maintenance state is unreadable, or when the last run is older than
``tx.maintenance_window_days``. ``status`` shows the same fact in its own
output. The state is the ``last_maintain`` value in
``$XDG_STATE_HOME/bim/tx/state.json`` (else
``~/.local/state/bim/tx/state.json``). Only ``bim tx maintain`` writes it (see
`bim tx maintain`_).

Machine output (``validate --json``, ``export-claims`` without ``--out``) goes
to stdout with no console markers and no wrapping. Warnings and errors of
those commands go to stderr, so stdout holds the payload and nothing else.
Every ``bim tx`` command exits 1 when it fails.

bim tx new
~~~~~~~~~~

Create one note in the tiromex folder and print its absolute path.

.. code-block:: bash

    bim tx new --title "Circuit breakers trade tail latency for recovery"
    bim tx new --title "Circuit breakers trade tail latency for recovery" --concept-type thesis
    bim tx new --title "Retry cheatsheet" --type cheatsheet

Options:

- ``--title TEXT`` - note title, also the H1 (required)
- ``--type [note|definition|procedure|cheatsheet|snippet|course|ai-prompt]`` -
  the note's ``type`` (default: ``note``)
- ``--concept-type [thesis|argument|aporia|question|example|observation]`` -
  make it a concept note: adds ``concept-type``, ``assent: tentative`` and
  ``lifecycle: fleeting``. A ``thesis``, ``argument`` or ``observation`` note
  also gets one claim, ``c1``, whose statement is the title.

``id`` and ``date`` come from the local clock. When the id is taken, the
command waits one second and tries again, up to five times. The note is
checked against the format rules before it is written; an invalid note is
refused and no file is written. The new note holds only its H1, so add a body
line and a ``parent`` link before ``bim tx validate`` passes it.

bim tx validate
~~~~~~~~~~~~~~~

Check every note in the tiromex folder against the format rules.

.. code-block:: bash

    bim tx validate
    bim tx validate --json

Options:

- ``--json`` - print a JSON report on stdout

Without ``--json`` the command prints ``tiromex is clean: <folder>``, or
``<n> validation error(s):`` followed by one ``<path>: [<rule>] <message>``
line per error. With ``--json`` it prints, also when errors exist::

    {"clean": false, "error_count": 1,
     "errors": [{"line": null, "message": "...", "path": "notes/tiromex/...md",
                 "rule": "orphan-concept"}],
     "notices": []}

The keys are sorted and the JSON is indented. The rule ids and the note kinds
they apply to are listed in the format specification.

Source notices: every ``source::`` citation of a concept note is resolved
through the mirror roots of this host (see "Mirror roots"). A citation that
escapes its root is an error (``source-escape``). A root that is not on this
host gives an info line ``source <value> is not on this host``
(``source-not-on-host``), and a file missing from a present root gives a
warning ``source <value> is missing from mirror root '<root>'``
(``source-missing``). Notices never fail the run. With ``--json`` they are
listed under ``notices``, with the same row shape as ``errors``, and the
``notices`` key is always present.

bim tx export-claims
~~~~~~~~~~~~~~~~~~~~

Print the claim index as JSON, or write it to a file.

.. code-block:: bash

    bim tx export-claims
    bim tx export-claims --out ~/tmp/claims.json

Options:

- ``--out PATH`` - write the JSON to this file instead of stdout. Missing
  parent folders are created and the file is written atomically. The command
  prints ``wrote <n> claim(s) to <path>``. A path that resolves anywhere under
  the vault root (the parent of ``path_zettelkasten``) is refused.

The payload holds ``schema_version`` (``1``), ``generated`` (ISO 8601 with
the local offset) and ``claims``: one row per well-formed claim of every
concept note, in note-path order, then claim order. Each row holds
``zettel`` (the vault-relative path), ``assent`` (default ``unknown``),
``lifecycle`` (default ``fleeting``), ``claim_id`` and ``statement``, all as
strings. Rejected notes are included. Each note that cannot be parsed is
skipped with one warning on stderr.

bim tx ingest
~~~~~~~~~~~~~

Turn mirror files into concept notes through an LLM backend, with one git
commit for each source file.

.. code-block:: bash

    bim tx ingest
    bim tx ingest --dry-run
    bim tx ingest ~/git/notes/articles/2026/retries.md
    bim tx ingest --backend local --max-sources 2 --timeout 300

Options:

- ``PATH`` - ingest this one file only. It must be a file under a mirror root
  of this host (see "Mirror roots"), else the command exits 1. bim reads the
  file in place and never copies it. ``PATH`` skips the settle window and the
  source cap. The 1 MiB size limit still applies: ``PATH`` refuses a file over
  1 MiB. When bim cannot read the file or search its directory, the command
  stops with ``source unreadable: <PATH>: <os error>``. ``<PATH>`` is the path
  as you gave it. When the file is unchanged since its last ingest, the
  command warns ``unchanged, nothing to ingest: <citation>`` and does nothing.
- ``--backend NAME`` - the ``llm:`` entry to use (default: ``tx.backend``)
- ``--max-sources N`` - most sources to ingest in this run (default:
  ``tx.max_sources_per_run``)
- ``--timeout SECONDS`` - seconds the backend gets for each source (default:
  ``tx.source_timeout_seconds``)
- ``--dry-run`` - list what a run would do and write nothing. A dry run calls
  no backend and does not take the lock.

``--max-sources`` must be from 1 to 100, and ``--timeout`` must be at least
1. The vault root must be
a git work tree, else the command exits 1.

Selection: ingest scans every ``*.md`` file in the mirror roots of this host,
sorted by root name, then path. It skips names that start with ``.`` and
files over 1 MiB (with a warning). A root with no path on this host gives the
warning ``mirror root not on this host: <name>``. Each file lands in one group:

- settling: the file changed in the last ``tx.mirror_settle_minutes`` minutes.
  Ingest leaves it alone until it settles.
- pending: the file is new, its content changed since its last ingest, or a
  concept note cites it but bim has no record of it.
- deferred: pending files past the ``--max-sources`` cap. A later run takes
  them.
- move: a new path holds the same content as a file that is gone from its
  recorded path. Ingest repoints the ``source::`` citations of the notes that
  cite the old path, with no LLM call, in its own commit
  ``tx ingest: move <old> -> <new>``. Ingest refuses the move when a note
  that cites the old path has several ``source::`` lines, or when it cannot
  read a note.
- ambiguous: the content matches a gone file, but not one to one. Ingest
  skips the file and lists it. Run ``bim tx ingest PATH`` to ingest it as a
  new source.

A file that is unchanged since its last ingest is in no group.

What a run does:

1. It takes the vault lock. When another run holds it, the command warns
   ``another bim tx run holds the lock: <path>``, prints ``nothing done``,
   writes nothing and exits 0.
2. It runs the moves.
3. It sends each pending source, in order, to the backend, with the notes that
   already cite that source and the claims of the other concept notes. A
   changed source edits only its own notes (the notes that cite it). It can
   also add new notes, links, conflict doubts and index note members.
4. It commits each source on its own, as ``tx ingest: <citation>``, under the
   tx git identity (``tx.git_identity_name``, ``tx.git_identity_email``). The
   commit holds only the notes the source wrote and the run journal.

When another writer changed a note (uncommitted changes, or a change during
the backend call), ingest does not touch it. The journal gets the line
``skipped changed file: <path> (<why>)``, and the rest of the source still
lands. When the skipped note is one of the source's own notes, the source
stays pending and the next run tries it again.

Ingest also checks the git index after the plan check. When another writer
staged new content for one of the notes, ingest refuses the transaction. The
staged content stays in the index, and bim restores its own writes.

Limit: git has no compare-and-stage command. A stage by another writer that
lands after that check, and before ``git commit`` takes the index lock, is
replaced by the commit. A work-tree write to one of the notes in that window
is committed with it. The replaced content stays in the git object store until
git prunes it. The check compares content only. A stage that changes nothing
but the file mode is not seen, at any time, and is replaced too.

A source fails when bim cannot read it, when it changes during the run, or
when the backend fails or returns a reply that bim cannot use. The run goes on
with the next source. At the end the command exits 1 with
``<n> source(s) failed``.

Recovery stops: ingest stops with an error when it cannot tell what a
transaction left in git. It keeps the transaction manifest under
``$XDG_STATE_HOME/bim/tx/staging/<digest>/``. Four stops need your action:

- ``commit <sha> holds only part of the transaction; it lacks: <path>, <path>``

  The run exits 1 and restores no note. To clear the stop:

  1. Look at the named commit and the notes that it lacks.
  2. Commit or restore those notes by hand. The manifest file holds the bytes
     that each note had before the run (``paths[].original``, base64).
  3. Delete the named manifest file last, when the vault is in the state that
     you want.

  After the deletion, bim has no ingest record for that source. The next run
  takes the source again and can change its notes again.

- ``HEAD named commit <sha> when the transaction began and names no commit now``

  The branch that HEAD names lost its ref after the transaction began (a
  deleted branch, ``git checkout --orphan``, or a directory at the ref path),
  and the transaction commit can be on that lost branch. Do not check out
  ``<sha>`` itself: ingest then finds no transaction commit after it and,
  when no ref and no reflog holds the commit, rolls back files and deletes
  the manifest. Find the transaction commit first. The
  manifest file that the error names holds the transaction id (``tx_id``):
  ``git log --all --reflog --format=%H -E --grep='^Tx-Id: <tx_id>$' --``

  When this prints a commit, check out a branch that holds it
  (``git branch --contains <commit>`` lists them; when none does, make one
  with ``git branch <name> <commit>``). Then run ``bim tx ingest`` again. It
  keeps the landed commit and stores its record.

  When it prints nothing, no ref and no reflog holds the transaction commit:
  the transaction did not land, or git expired or pruned the commit. Copy the
  manifest file to a place outside the staging directory first. Then check
  out a branch that holds ``<sha>`` and run ``bim tx ingest`` again. That run
  undoes the transaction and deletes the manifest. Do not delete the manifest
  yourself.

- ``cannot tell an unborn HEAD from a broken branch ref: git symbolic-ref failed: <git error>``

  The text after ``git symbolic-ref failed:`` is the error of git. When it is
  ``No such ref: HEAD``, the branch ref is damaged. Repair it, then run
  ``bim tx ingest`` again. Do not delete the manifest.

  1. Find the branch name. ``git rev-parse --git-path HEAD`` prints the HEAD
     file. It holds ``ref: refs/heads/<branch>``.
  2. Find the last tip of the branch in its own reflog.
     ``git rev-parse --git-path logs/refs/heads/<branch>`` prints that file.
     Take the new-id column of its last line, whatever kind of entry it is.
  3. When that file is missing, search for the transaction commit:
     ``git log --all --reflog --format=%H -E --grep='^Tx-Id: <tx_id>$' --``,
     with ``tx_id`` from the manifest file. The search also reads the
     reflogs of the other worktrees. When it prints a commit, use that
     commit as the tip.
  4. When the search prints nothing, use ``logs/HEAD``
     (``git rev-parse --git-path logs/HEAD``). It mixes every branch that
     this worktree checked out. Find the last
     ``checkout: moving from X to <branch>`` line, or start at the first
     line when there is none (a branch made by ``git init``, a clone or
     ``git checkout --orphan``). Take the new-id column of the last line
     before the next ``checkout: moving from <branch> to ...`` line, or of
     the last line of the file. This tip is old when another worktree moved
     the branch later; ingest still stops when a ref or a reflog holds the
     transaction commit.
  5. Write the tip: ``git update-ref refs/heads/<branch> <commit>``.

  A repository with reftable ref storage (``git rev-parse --show-ref-format``
  prints ``reftable``) has no ``logs/`` files. In steps 2 and 4, read the
  same entries with ``git reflog show <branch>`` and ``git reflog show HEAD``.

  For a different git error, correct that error and run again. Do not delete
  the manifest.

  ``HEAD names an object that is not a commit`` is the same damage. Repair it
  in the same way.

- ``commit <sha> holds the transaction but is not in <range>; check out a branch that contains it``

  Check out a branch that contains the named commit (``git branch --contains <sha>``)
  and run ``bim tx ingest`` again; it finishes the transaction there. When no
  branch contains it (only a reflog holds it), make one with
  ``git branch <name> <sha>`` and check it out. When you do not want the
  transaction, delete the named manifest file. The delete restores no note
  and drops the only copy of the pre-run bytes (``paths[].original`` in the
  manifest); the next run takes the source again. Do not delete the manifest
  before that.

Recovery judges that a commit holds the whole transaction by the names of the
files it changed. When another writer commits one of the notes with exactly
bim's bytes during a run, recovery stops as partial although nothing is lost;
clear it as described for that stop.

Journal: each run that commits, moves, skips or fails something writes one
``tx-run`` note under ``<tiromex>/runs/``. It lists the sources committed,
failed, moved, deferred and ambiguous, the notes created and edited, the
conflicts and the skipped files.

Output: one line per item, ``committed: <citation>``,
``failed: <citation>: <reason>``, ``moved: <old> -> <new>``,
``deferred: <citation>``,
``settling: <citation>`` or ``ambiguous: <citation>``, or
``nothing to ingest``. A dry run prints ``would ingest: <citation>``,
``move: <old> -> <new>``, ``settling:``, ``deferred:`` and ``ambiguous:``
lines, or ``nothing to ingest``.

Backend: ``--backend``, else ``tx.backend`` (default ``claude``), names an
entry of the ``llm:`` map (see `Shared LLM backends`_). ``claude`` works
without an entry. Ingest runs as an unattended run, so a ``command`` backend
needs ``unattended: true``. An unknown name, or a ``command`` backend without
that flag, stops the command with exit 1.

Voice: when ``voice.md`` is a symlink or bim cannot read it, ingest uses the
default voice and prints a warning.

State: ingest records the content hash of each source it committed in
``$XDG_STATE_HOME/bim/tx/sources-<digest>.json`` (else
``~/.local/state/bim/tx/sources-<digest>.json``). ``<digest>`` names the vault,
so each vault has its own file. The lock file ``<digest>.lock`` sits beside
it. When the state file cannot be read, ingest stops with exit 1.

To rebuild a lost or broken state file, delete it and run ``bim tx ingest``.
Each source that a concept note cites counts as changed, so ingest runs it
again and edits its own notes. No duplicate notes appear; the cost is one
backend call per cited source.

bim tx status
~~~~~~~~~~~~~

Print the tiromex dashboard.

.. code-block:: bash

    bim tx status

No options. The output lines, in order:

1. ``tiromex: <folder>``
2. ``notes: <total> (concept: <a>, index: <b>, runs: <c>, plain: <d>)``
3. ``lifecycle: <value=count, ...>`` or ``lifecycle: (none)``
4. ``assent: <value=count, ...>`` or ``assent: (none)``
5. ``mean links/note: <x>``: relation links per concept note
6. ``aporia notes: <n>  open disagreement doubts: <m>``
7. ``prune candidates: <k> before backlink check (deletion report-only)``,
   or ``(deletion enabled)`` when ``tx.pruning_enabled`` is ``true``. The
   count does not look for links from outside the tiromex graph, so
   ``bim tx maintain`` can report fewer candidates.
8. ``git: tracked`` or ``git: NOT a git work tree`` (the vault root)
9. the maintenance line: ``maintenance: never run (stale)``,
   ``maintenance: last_maintain unparseable (stale)``,
   ``maintenance: last run <d>d ago (stale, window <w>d)`` or
   ``maintenance: last run <d>d ago (fresh)``

After the ``git:`` line, status also prints one ``sources:`` line. It uses
the same selection as ``bim tx ingest``:

- ``sources: <p> pending, <s> settling, <m> moves, <a> ambiguous``, where
  ``<p>`` counts deferred files too. ``(not on host: <names>)`` follows when
  mirror roots are not on this host.
- ``sources: no mirror roots configured`` when ``mirrors`` is empty.
- ``sources: state unreadable``, with a warning, when the ingest state file
  cannot be read.

Status writes nothing.

Each note that cannot be parsed is skipped with one warning on stderr.

bim tx maintain
~~~~~~~~~~~~~~~

Run the maintenance sweep on the tiromex folder.

.. code-block:: bash

    bim tx maintain --dry-run
    bim tx maintain

Options:

- ``--dry-run`` - list what a run would change and write nothing: no note,
  no commit, no journal and no ``last_maintain``.

The vault root must be a git work tree, else the command exits 1. Maintain
takes the vault lock, also for a dry run. When another ``bim tx`` run holds
it, the command warns ``another bim tx run holds the lock: <path>``, prints
``nothing done``, writes nothing and exits 0. A run that is not a dry run
first finishes the transactions that an earlier run left behind. A dry run
only warns ``<n> interrupted apply(ies) pending``.

What a run does, in order:

1. Lint: it checks the folder against the format rules. Each finding is a
   warning on stderr. Findings do not fail the run.
2. Lifecycle and assent transitions. A ``fleeting`` concept note that cites
   its own source and has a relation (in or out) becomes ``literature``. A
   ``literature`` note with 2 or more distinct corroborating sources (its own
   included) becomes ``evergreen``. A ``tentative`` note with 2 or more
   distinct corroborating sources other than its own, and no open
   disagreement, becomes ``accepted``. The rules repeat, up to four rounds,
   until no rule applies. Maintain changes only the one ``lifecycle:`` or
   ``assent:`` front matter line. When that line is missing or not a plain
   value, or another writer changed the note, it skips the note.
3. MOC index sync: the members block of each index note (between
   ``<!-- tx:members -->`` and ``<!-- /tx:members -->``) is rewritten to list
   exactly the concept notes whose ``parent`` names that index. An index with
   a missing or malformed members block, or with uncommitted changes, is
   skipped.
4. Prune sweep (see below).
5. Journal: when the run made a commit, it commits one ``tx-run`` note with
   ``run: maintain`` under ``<tiromex>/runs/``. It lists the lint findings,
   transitions, index notes, pruned notes and skipped items.
6. State: it writes ``last_maintain`` (see the maintenance warning above).

Each change is its own git commit under the tx git identity
(``tx.git_identity_name``, ``tx.git_identity_email``):
``tx maintain: <path> <field> <old> to <new>`` for a transition,
``tx maintain: reconcile index <name>`` for an index note (``<name>`` is its
file name without ``.md``),
``tx: prune <path>`` for a pruned note and
``tx maintain: run journal <id>`` for the journal.

Prune sweep: a prune candidate is a concept note that is ``fleeting``, is not
``rejected``, has no ``delivered-as``, has no relation link in or out, has no
corroborating source other than its own, and whose ``updated`` (else
``date``) is older than ``tx.prune_window_days``. An outside backlink
protects a note from pruning: maintain scans every ``*.md`` file in the git
work tree except ``.git`` and the tiromex concept and index notes. A
wikilink to the note (by id, vault path or zettelkasten path), or its bare
14-digit id outside a ``tx-run`` note, removes it from the candidates. A
file that cannot be read protects every candidate.

Pruning is off by default (``tx.pruning_enabled: false``). Then ``bim tx
maintain`` only reports the candidates. When it is ``true``, maintain checks
each candidate again and deletes it in one commit with the edits that drop it
from other notes: the ``target`` of each doubt that points at it and its line
in each index members block. It skips a candidate that no longer qualifies,
has a new outside link, or needs an edit to a note that has uncommitted
changes or that it cannot rewrite without other changes.

Output: ``lint: <n>``, then one line per item:
``transition: <path> <field> <old> -> <new>``, ``moc: <path>``,
``candidate: <path>: <reason>``, ``pruned: <path>`` and
``skipped: <text>``. A dry run prints the same ``transition:``, ``moc:`` and
``candidate:`` lines for what a real run would do, and no ``pruned:`` lines.
The candidates are the notes that a run with pruning on would delete. The
command exits 1 when a step fails: git, the state file, the recovery of an
earlier run, or the file system.

bim tx schedule
~~~~~~~~~~~~~~~

Install, show or remove a daily job that runs ``bim tx ingest; bim tx
maintain``. The ``;`` lets maintain run after a failed ingest.

.. code-block:: bash

    bim tx schedule install
    bim tx schedule install --at 05:30
    bim tx schedule status
    bim tx schedule uninstall

``install [--at HH:MM]`` installs the job, daily at ``--at`` (default
``03:00``, from ``00:00`` to ``23:59``). Running it again replaces the job it
installed. The job uses the ``bim`` found on ``PATH`` (symlinks resolved)
and the ``PATH`` of the install shell.

.. list-table::
   :header-rows: 1
   :widths: 15 40 45

   * - Platform
     - Job
     - Log
   * - macOS
     - launchd agent ``~/Library/LaunchAgents/net.buvis.bim.tx.plist``,
       loaded into ``gui/<uid>``
     - ``~/Library/Logs/bim/tx.log`` (stdout and stderr of both commands)
   * - Linux
     - a crontab block between ``# bim-tx-managed begin`` and
       ``# bim-tx-managed end``
     - ``$XDG_STATE_HOME/bim/tx.log``, else ``~/.local/state/bim/tx.log``
       (output of ``bim tx maintain``)

Other platforms are refused with exit 1.

Ownership: install records the job and a hash of its content in
``$XDG_STATE_HOME/bim/tx/schedule.json`` (else
``~/.local/state/bim/tx/schedule.json``). Install refuses to overwrite a job
that it does not own or that was edited by hand. ``uninstall`` removes only
the job it installed, unchanged. Anything else is refused and left in place.

Backend check: the job runs ingest unattended. Before it touches anything,
install builds the ``tx.backend`` entry for an unattended run. A generic
(``command``) LLM backend needs ``llm.<name>.unattended: true``, else
install fails with exit 1 (see `Shared LLM backends`_).

``status`` prints ``schedule: <state>``, ``artifact:``,
``present on disk:``, ``hash matches:``, ``loaded:``, ``scheduled time:``
and ``last maintain:`` lines. It writes nothing.

Tiromex in bim serve and the TUI
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``bim serve`` registers four actions, ``tx_status``, ``tx_validate``,
``tx_ingest`` and ``tx_maintain``, on the generic
``POST /api/actions/<name>`` route. They run the same commands as the CLI.
The bundled ``tx`` query lists the ``tx-run`` journal notes, newest first,
and offers the four actions in the web UI. ``tx_ingest`` and ``tx_maintain``
ask for confirmation first.

An action reads only these ``args``: ``dry_run`` (true or false),
``backend`` (``claude`` or an ``llm:`` entry; ingest only) and
``max_sources`` (1 to 100; ingest only). It ignores other keys and the note
path. The tiromex folder, roots and settings come from the server's own
config. A bad value returns a failed result.

In ``bim query --tui``, press ``t`` to open the Tiromex screen. Pick
``status``, ``validate``, ``ingest`` or ``maintain`` to run it, and use the
``Dry run`` switch to run ingest or maintain as a dry run. The output,
warnings and errors show in the log below. Press ``Escape`` to go back.

