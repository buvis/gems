# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

**Upgrade notes.** This release changes how bim reads and writes note dates. Before you upgrade, do these steps:

1. If your notes are not written in Prague time, set `id_naive_timezone` in `~/.config/buvis/buvis-bim.yaml` to your IANA zone (for example `America/New_York`). bim reads every date without an offset in this zone. The default is `Europe/Prague`.
2. Expect new note ids to be the UTC digits of the note date, not the local-time digits of 0.20.0 and 0.21.0. Ids already stored in notes do not change.
3. Expect the first bim run to rebuild the note metadata cache.
4. Before you downgrade, remove `id_naive_timezone` from `buvis-bim.yaml`, and `elevation` and each step's `sudo` from `buvis-sysup.yaml`. Older releases stop on an unknown key.

### Added

- **dot**: seed missing host-specific files from tracked defaults without overwriting existing settings.
- **engram**: engram extra with the ported Engram library; the engram command arrives with the cutover release
- **engram**: read settings from buvis-engram.yaml through the gems config layers; a machine with only the old config.toml gets the equivalent YAML printed and exit 1
- **sysup**: `sysup --unattended` runs daily maintenance from a shell hook without prompting or using sudo, and `elevation: never` in the machine-local `buvis-sysup.yaml` forbids sudo on that host for every run; work that needs sudo is skipped and reported, and the rest of the plan runs
- **bim**: `bim create --backmatter key=value` and `bim edit --backmatter key=value` write source links such as `- web:: URL` into the note's backmatter
- **bim**: the serve `create_note` action takes a `backmatter` map and writes source links such as `- web:: URL` into the note's backmatter
- **bim**: `bim edit --backmatter-add key=value` adds a value to a backmatter field without repeating one it holds, `bim edit --backmatter-del key` removes a field, and a repeated `--backmatter key=...` writes one line per value
- **bim**: `bim create --section NAME=FILE` fills a named template section, for example a project's `## Description` and `## Plan`
- **bim**: `bim create --json` reports a project's resources folder as `resources`
- **config**: `--debug` now names each config file that was read and its layer (`explicit`, `override`, `local`, `shared`) on stderr, and tools that run commands through the shell adapter (`dot`) log each command and its working directory, with the user part of a URL shown as `***`.
- **waypoint**: `waypoint fix`, `done`, `point`, `add`, `wait` and `waits` change and check a worktree plan like `plan.mjs` of Herdr; an edit with `--sum` or an older read is refused with `the plan changed` and writes nothing, a write replaces the file atomically and keeps its mode, and `waits` runs a check only in the agent sandbox or through its launcher, never a check that a person makes
- **waypoint**: `waypoint view --json` has a `freshness` key: commits since the plan changed, uncommitted plan changes, HEAD and whether the plan is stale
- **waypoint**: new tool; `waypoint decision` lets an agent ask the person a question, wait for the reply and add a follow-up, on the same store format as the Herdr decision inbox
- **waypoint**: each `waypoint decision` command prints one JSON line on stdout (a lone surrogate that another program stored appears as its JSON escape), or one sentence on stderr with exit code 1; a text may start with `-`, and a wrong number of arguments exits 2
- **waypoint**: `state_dir` and `decision_store` in `buvis-waypoint.yaml` choose the state folder and the SQLite file of the decisions; both must be absolute paths, and `decision_store` may be a link to a file that does not exist yet
- **waypoint**: a decision title is one line of at most 120 characters, and a question, follow-up or reply is plain text of at most 8000 characters, with the same limits as the Herdr decision inbox
- **waypoint**: decisions are kept in `decisions.sqlite` in the state folder, readable only by its owner; with `decision_store` set to the file of the Herdr decision inbox both programs work on the same requests, and the first write adds the columns `project` and `answered` to that file
- **waypoint**: `waypoint serve` runs a web server on `127.0.0.1:8642` (change it with `--host` and `--port`, or `serve_host` and `serve_port`) with a login; it needs the `waypoint-web` extra, and it refuses to start outside the agent sandbox when the sandbox launcher exists; `waypoint token show` prints the login token, and `waypoint token rotate` replaces it and ends each login
- **waypoint**: `waypoint inbox [--json]` lists the pending decisions of all projects, grouped by project with the oldest first, as text or as one line of JSON
- **waypoint**: `waypoint show` prints the current plan step, `check` reports faults, `view [--json]` prints the plan as JSON and `spec` prints the plan rules. These commands preserve UTF-8 text and file names even when the terminal uses ASCII. Before reading a plan, `show`, `check` and `view` reject a missing path or file passed to `--folder`
- **waypoint**: `waypoint serve` offers the decisions over HTTP to a client with a login: `GET /api/inbox` and `GET /api/decisions/{id}` read them, and `POST /api/actions/decision_reply` and `POST /api/actions/decision_dismiss` answer or dismiss one
- **waypoint**: `GET /api/events` of `waypoint serve` is an event stream that tells a client with a login when the pending decisions change; `waypoint token rotate` also ends open streams, and the server stops at once while a stream is open
- **waypoint**: `waypoint serve` shows a web app for the phone, with a login page; without a login it opens the login page and then goes back to the page that you wanted, and the Back control of the login page keeps that page; added to the home screen it has its own icon and opens without the browser bars, and no text shows behind the clock or the notch; a request without an answer ends after 15 seconds with "No connection."; while the connection to the server is lost, a note at the bottom says so and the app tries again by itself
- **waypoint**: the web app has an inbox and a page for each decision; the inbox shows the pending decisions under project headings with their age, and it stays still while you read: new ones wait behind a bar ("2 new"), and answered ones stay in their place as "Done"; a decision opens with all its messages, and you reply to it or dismiss it there, then the next one of the same project opens; a text that you did not send stays on the phone, also after an answer that the app cannot read, and the page warns you when the phone refuses to keep it; when the agent adds to its question while you write, the app shows what is new before you send again

### Changed

- **bim**: archive and undo require filesystem hard-link support; unsupported filesystems report an error and keep the source note.
- **sysup**: a pipx or uv tool that fails to move to a new python is skipped with a warning for 7 days, then retried, instead of failing every run
- **bim**: note ids are the UTC digits of the note `date`, so they no longer depend on the time zone (this reverses the local-time ids of 0.20.0), and a note without a frontmatter `date` reads its file-name digits as UTC; notes created in the same UTC second get seconds `60` to `99`, and `bim create` never waits for a free id
- **sysup**: the bundled `brew` entry upgrades formulae and casks in separate steps, and only the cask step runs on the terminal for its sudo prompt; formula output now goes to the run log

### Fixed

- **waypoint**: failed wait checks show only the exit code when there is no error text
- **waypoint**: plan checks now match Herdr for parallel steps, emoji in brackets and large step numbers
- **bim**: `bim doc rules test` prints a matching rule's regexes in full, instead of a traceback or missing bracketed text
- **bim**: `bim create` errors show bracketed text such as file names and unknown `-a` keys in full, instead of dropping it or crashing
- **bim**: `bim doc migrate-layout` skips a legacy note that is not UTF-8, and `bim show`, `delete`, `format`, `archive`, `edit`, `import` and `sync` skip a note whose folder cannot be searched, with a warning instead of a traceback; on Python 3.14 and later the warning names the permission error instead of saying that the note doesn't exist
- **bim**: `bim doc migrate-layout` skips a note whose per-issuer target folder cannot be searched, instead of stopping the run with a traceback
- **console**: a failure, warning or success message that holds square brackets (a file name such as `a[/b].txt` or `Album [live]`) prints as written, instead of a traceback or a message with the bracketed part missing. This covers every command that reports through the shared result printer (`fren`, `puc`, `morph`, `bim` and others).
- **bim**: `bim doc rules validate` and `bim doc rules test` now print an error that contains square brackets in full. Before, the bracketed part of a YAML error for a malformed `issuers.yml` was dropped.
- **bim**: interactive `bim import` (no `--tags`, `--force` or `--remove-original`) now exits 1 when the path does not exist, the note has no ID, or the note cannot be read or formatted. Before, it printed the failure and exited 0. A cancelled import still exits 0. The message for a note with no ID prints square brackets in the path as written.
- **bim**: `bim sync -t jira` now prints one error line and exits 1 when Jira is unreachable, answers an HTTP error, or the Jira adapter config is incomplete, instead of a stack trace. The web UI's sync action returns a failed result instead of a 500. The message names the server and the cause and never the token, also when the server echoes it. A long answer from the server, such as an HTML error page, is cut after 500 characters. An incomplete config error names each missing field, including the ones under `defaults` that the project needs.
- **config**: a log record printed under `--debug` or `log_level` is no longer hard-wrapped at the terminal width, so a long path stays in one piece.
- **console**: status messages (success, warning, failure, info) and config warnings no longer pass terminal control characters from file names, query keys or config keys to the terminal; each such character is shown as `?`, and tab and newline are kept.
- **console**: confirmation and choice prompts and progress spinners show terminal control characters as `?` too, for example in the file name of the `bim delete` prompt.
- **bim**: answering `n` to the `bim delete` prompt keeps the note and exits 0, instead of stopping with a traceback, and the prompt shows square brackets in the file name as written.
- **fren**, **morph**, **puc**: `fren slug`, `morph pdf2png` and `puc strip` warn about a missing input path and go on with the rest, instead of stopping before any file is processed. A run where every input failed still fails. `fren slug` reports a missing path through the console instead of Click's `Usage:` error.
- **fren**, **morph**, **puc**: `fren slug`, `morph pdf2png` and `puc strip` go on with the rest when one input has no read permission or sits in a folder that cannot be searched, instead of stopping with Click's `Usage:` error or, on Python 3.11 to 3.13, a traceback. `fren slug` warns about a mail file it cannot read and keeps its name.
- **bim**: `bim import --force` no longer lets two inputs with the same id overwrite each other; the second is left unchanged, also with `--remove-original`
- **bim**: the metadata cache refresh counts a note that fails to parse once, as an error, and no longer rewrites the cache each run; the cache is rebuilt once after the upgrade
- **bim**: interactive `bim import` writes the new id into the note after you accept an id change
- **bim**: the query and kanban screens show square brackets in a file name as written after delete or format
- **bim**: archive and undo batches report destination symlink loops and continue with other notes on Python 3.11 and 3.12.
- **bim**: imports preserve sources already at their destination, including through hard links or case aliases, also when another input in the same batch has the same id, in either order; forced imports never write over another file listed in the same command, preserve unreadable batch inputs, skip destinations whose file identity cannot be checked, and report destination symlink loops while continuing with other notes.
- **bim**: `bim archive` on a note that is already in the archive, and `bim archive --undo` on a note that is already in the zettelkasten, now fails with an error and leaves the note in place. Before, both reported success and deleted the note. The web UI's archive action is covered too.
- **bim**: archive and undo keep the source note when it changes before removal, and rollback keeps a destination that changed.
- **bim**: show backmatter errors with brackets as plain text during create and interactive import
- **bim**: format, import, sync and create previews now check that BIM can read the backmatter they produce before any write or source removal
- **bim**: keep indented source lists and refuse to erase bare URL bullets, times or comment-only text after a final rule
- **bim**: keep horizontal rules in earlier sections and empty final headings when importing or editing notes
- **bim**: stop before saving a note with unreadable backmatter so an edit keeps the original and a failed import leaves no duplicate
- **bim**: the serve patch action rejects a non-string `field` or a missing `value`, and the create action rejects a `null` backmatter value, with HTTP 422 instead of 500
- **bim**: a project note keeps the indentation of nested list items and code blocks; saving it no longer moves every line to the left margin
- **bim**: `bim create --section` reports a file under an unknown home or in a wrong encoding as one error that names the file, instead of a traceback
- **bim**: `bim create --body-file` and `--summary-file` report a file under an unknown home or in a wrong encoding as one error that names the file
- **bim**: `edit`, `archive` and `delete` warn when a note cannot be saved or removed and continue the batch. Archive and undo preserve existing destination notes and roll back a new copy if source removal fails. The destination filesystem must support hard links.
- **bim**: the serve `patch` action rejects an empty, multi-line or badly keyed backmatter value, as `bim edit` does, instead of writing it into the note
- **bim**: `bim edit`, `bim archive`, `bim delete` and `bim show` skip a note they cannot read (for example one that is not UTF-8) with a warning and go on with the other notes, instead of stopping with a traceback after the earlier notes were already changed
- **bim**: `bim format`, `bim import` (scripted and interactive), `bim sync` and the edit and query TUIs report a note they cannot read instead of stopping with a traceback; the batch commands skip it with a warning and go on with the other notes, and the unreadable file is left unchanged
- **bim**: a note whose front matter does not parse (invalid YAML, a block that is not a mapping, or prose between two `---` lines) was rewritten by `bim format`, `bim edit`, `archive`, `import` and `sync` and lost its title, heading and text, and `bim delete` removed it; it is now skipped with a warning (`<file>: <error>`) and left unchanged, the web UI's note view answers HTTP 422, and the Rust and Python parsers fail the same way on inputs that both YAML engines reject
- **bim**: saving a backmatter field that holds `0` or `False`, alone or in a repeated list, no longer turns that value into an empty slot
- **backup**: preserve bracketed text in step labels and messages.
- **backup**: show tags in `--list` and the `[replaces existing]` notice in `--plan`, including when names or paths contain brackets.
- **bim**: `bim serve` installed from PyPI serves its web UI again; the wheel had left out the built frontend
- **dot**: preserve existing host links when pulling their removal from tracking.
- **dot**: a dotfiles root with a space or a shell character in its path now works. Before, every git call broke on the space, and text after a `;` in `DOTFILES_ROOT` ran as a command. `dot` also runs no git setup call in a root that holds no repository.
- **dot**: `dot run` now works in a dotfiles root with a space or a shell character in its path. Before, the root was split by the shell, and text after a `;` in `DOTFILES_ROOT` ran as a command.
- **bim**: report a date that falls outside years 1-9999 in the configured time zone as an error naming the date and zone, instead of crashing `bim query` (including its background refresh), `-Q`/`-q` note selection (which exits 1), the web UI's query and note views, `bim edit` with change flags, the edit and create TUI previews (which show the error in place of the preview), `bim show`, `bim archive`, `bim format`, `bim import` (batch and interactive), `bim sync` (which stops before it creates or updates a Jira issue), or the web UI's field edit and its `format`, `archive` and `import` actions (which answer HTTP 422)
- **bim**: `-Q` with an unknown query name on `bim show`, `format`, `sync`, `edit`, `archive` and `delete` reports the searched paths and exits 1, instead of a traceback
- **bim**: report any other value error raised while a query runs, such as one from a query expression, as a failed `bim query` and as HTTP 422 from the web UI's query routes, instead of a traceback or HTTP 500
- **bim**: keep query sorting, date filters, and elapsed-time calculations correct across daylight-saving clock changes
- **bim**: use the fallback date for a year-zero note filename, including Unicode digits, instead of stopping the vault load
- **bim**: the `data` variable in query expressions now shows dates in the configured zone (id_naive_timezone) instead of UTC
- **bim**: a lookup note's `.data` and `get_data()` dates in query expressions now show in the configured zone (id_naive_timezone) instead of UTC
- **bim**: read offset-free note dates in a configurable zone (default Europe/Prague), so generated ids, saved dates and query output keep the intended instant and local calendar date
- **bim**: save note dates in the configured zone (id_naive_timezone) instead of the host zone, so the saved calendar date matches query and serve output on every machine
- **bim**: date the meeting-minutes title and the project log line in the configured zone (id_naive_timezone) instead of the host zone, so they match the saved note date
- **bim**: query filters, expand filters and lookups read note dates in the configured zone, as columns do
- **bim**: read note dates by the same strict rule in the Rust and Python parsers, and save back-matter values such as `seen::` exactly as written
- **bim**: pick the daily note and stamp the create log line in the configured zone (id_naive_timezone) instead of the host zone, so bim serve on a UTC host logs to the right day
- **bim**: query expressions and nested note values (lists and maps of dates) show dates in the configured zone, as top-level dates already do
- **bim**: a note file name whose id uses non-ASCII digits (for example fullwidth) reads its date and its seconds suffix by value, so seconds below 60 are no longer turned into 59
- **bim**: keep digits that appear later in a note's file name in the title derived from it (only a leading date is removed)
- **bim**: keep a note's front matter when its last line is an empty field such as `tags:`; the Rust parser dropped all of it
- **bim**: preserve trailing spaces in a literal front-matter value without adding a line break.
- **bim**: read the date from a file name written with non-ASCII digits (for example fullwidth) in the Rust parser too, as the Python parser already does
- **bim**: an empty path setting (`BUVIS_BIM_PATH_ZETTELKASTEN=`, or `path_archive: ""` in a config file) stops bim with a configuration error that names the setting. Before, bim silently read and wrote in the working directory.
- **braid**: save completed stale-link removals even when sync later refuses a changed path, and skip state writes on unchanged syncs.
- **config**: an environment variable for one nested key (for example `BUVIS_BIM_ADAPTERS__JIRA__SERVER`) now overrides only that key; YAML values beside it are kept. Before, the whole field was replaced, so bim lost the Jira `token` and fctracker showed the default currency symbol. A variable that sets the whole field still replaces it.
- **config**: preserve numeric mapping keys when merging YAML files.
- **config**: an environment variable for a nested key that the settings model lacks now logs a warning that names the setting. The YAML values for that setting are then ignored, as before, but no longer silently.
- **dot**: `dot setup` with a token in the remote URL no longer prints the token in its `cloned` line; the user part of the URL is shown as `***`.
- **dot**: print `dot run` output with bracketed paths and emoji codes intact, without a Rich markup crash.
- **sysup**: print step labels, step messages, and attention lines with `[bracketed]` text intact.
- **sysup**: a run entry with a skipped sudo step says that its other steps ran, so a skipped cask upgrade no longer hides a successful formula upgrade.
- **sysup**: a failed uv tool Python move now waits a week before retrying, also when the rollback reinstall fails too. Before, a tool left broken by both steps was retried on every run.
- **updater**: right after a release, `--update` and the automatic update no longer fail with "no version of buvis-gems[all]==X" when installed with mise or `uv tool`; the updater clears uv's cached index for buvis-gems before it upgrades, also on uv older than 0.8.20.
- **updater**: two tools started at the same time no longer upgrade buvis-gems in parallel; the second one skips the update, and `--update` reports that another update is running.
- **bim**: `bim create -a` fails on a key the template does not ask for, or on a value without `=`, instead of dropping it silently
- **bim**: `bim edit -s` fails on a value without `=` instead of dropping it silently
- **bim**: editing or archiving a note whose date is not a date no longer fails with "Invalid date format"; the note keeps its text and gets no id
- **bim**: keep the explicit offset of a saved date at midnight; only values written as a date stay date-only, also on a day that skips midnight for a clock change
- **bim**: rebuild the note metadata cache when a release ships new timezone data, so cached ids of offset-free dates follow the new rules
- **zettel**: a note whose back matter has a key that is not text (for example a number) no longer stops the scan
- **bim**: skip a note if its backmatter fails to parse, contains several YAML documents or has prose in place of a list of fields
- **bim**: a note with Windows line endings loads its front matter and back matter instead of ignoring both
- **bim**: a note date written with an explicit !!timestamp tag follows the same date-text rule as untagged text, and an invalid one no longer stops the note from loading
- **bim**: saving a note whose backmatter repeats a key (two `- us::` lines) no longer rewrites it as `- us:: ['A', 'B']`; each value keeps its own line

## [0.21.0] - 2026-11-25

**Upgrade notes.** This release makes config loading strict. Before you upgrade, do these steps:

1. Move each `*.local.yaml` file to `~/.local/.config/buvis/` and remove `.local` from its name.
2. Move each `config.yaml`, `buvis.yaml` or `buvis-<tool>.yaml` out of project directories into `~/.config/buvis/`.
3. Run `chmod o-w` on each world-writable config file and config directory.
4. Move braid sources from `~/.config/braid` to `sources` and `policies` in `~/.config/buvis/buvis-braid.yaml`.
5. Run each tool once. An unknown key in a `buvis-<tool>.yaml` file now stops the tool and names the key. Remove or move that key.
6. If you bind `bim serve` to a non-loopback address, connect through an SSH tunnel and sign in with the token file.

Scripts that ran a failed command now see a non-zero exit code.

### Added

- **config**: a new machine-local config directory, `~/.local/.config/buvis`, layers between the shared `~/.config/buvis` directory and `$BUVIS_CONFIG_DIR`, so a machine-only override lives in its own untracked directory instead of a sibling file.

### Changed

- **BREAKING - bim serve**: non-loopback binds now authenticate every HTTP request, including note/query reads, health, events, and the browser bootstrap. Connect through an SSH tunnel with a loopback Host; arbitrary Hosts and direct LAN Host names are rejected. Sign in as `bim` using the per-process token from a private temporary file, or send `X-Buvis-Token` from API clients. Tokens are no longer printed at startup; access logging is disabled for every bind, loopback included. Browser requests and event streams reuse HTTP Basic credentials, with cross-origin mutation protection. Loopback authentication behavior is unchanged.
- **BREAKING - config**: reject YAML before reading it when a directory that holds it, or holds any file or directory link on its path, is world-writable; discovered files, `--config FILE` and `--config-dir` are checked through their unresolved paths. On POSIX, a sticky directory is allowed only when both the directory and the entry in it are owned by root or the effective user. Remove other-user write permission from the named directory (`chmod o-w`) or move the config to a private directory. This applies to discovered and explicit files. A world-writable config file is now rejected too (it used to warn and load); fix it with `chmod o-w <file>`. Platforms without Unix permission semantics skip these checks.
- **BREAKING - config**: a tool-specific config file (`buvis-<tool>.yaml` or an explicit `--config FILE`) with a key the tool does not know now stops the tool with `unknown configuration key(s): <key>` instead of silently ignoring it; misspelled directives and braid's removed `config_root` are caught too. A file named `config.yaml` or `buvis.yaml` counts as shared even when passed with `--config`. Delete the key, or move it: a setting every tool reads goes to `config.yaml` / `buvis.yaml`, another tool's value to that tool's own `buvis-<tool>.yaml`. Shared files and separately validated sysup/backup plan keys are unaffected.
- **BREAKING - config**: tools no longer read `config.yaml`, `buvis.yaml` or `buvis-<tool>.yaml` from the working directory. A file there could add `sysup` commands or point a tool at another host. Move a per-directory file to `~/.config/buvis/` or `~/.local/.config/buvis/`, or pass `--config FILE` or `--config-dir DIR`. A config file linked to a target under the working directory, outside the config directories, is now skipped with the unsafe-path warning.

### Removed

- **BREAKING - config**: the `config.local.yaml` / `buvis.local.yaml` / `buvis-<tool>.local.yaml` sibling-twin convention is removed; these files are not loaded.
  Migration: move each file's values into the same name without `.local` under `~/.local/.config/buvis/` (for example `buvis-sysup.local.yaml` -> `~/.local/.config/buvis/buvis-sysup.yaml`, `config.local.yaml` -> `~/.local/.config/buvis/config.yaml`).
- **braid**: `--config-root`, `BUVIS_BRAID_CONFIG_ROOT` and the `~/.config/braid` directory (`sources.d`, `.braidignore`); list sources under `sources` and extra policy files under `policies` in `~/.config/buvis/buvis-braid.yaml`, machine-only ones as `sources+:` in `~/.local/.config/buvis/buvis-braid.yaml`.

### Fixed

- **docs**: correct nested photo environment examples to join the prefix directly to the field (`BUVIS_PHOTO_DB__HOST`).

- **config**: the automatic update check now honours `auto_update: false`/`true` from a YAML config file, not only the `BUVIS_AUTO_UPDATE` environment variable. It also honours `--config-dir` (for the check, an empty `--config-dir=` counts as absent instead of reading a config file from the working directory; the command itself then rejects it), and the global `BUVIS_AUTO_UPDATE` keeps working for tools with their own env prefix (the tool's own `<PREFIX>_AUTO_UPDATE` still wins).
- **config**: an environment variable now beats a YAML value even when it sets the field's default, so `BUVIS_<TOOL>_AUTO_UPDATE=true` switches the update check back on over `auto_update: false`, and `BUVIS_<TOOL>_DEBUG=false` beats `debug: true`. Before, the YAML value won in exactly that case. A YAML value for a setting with a computed default (fctracker's `foreign_currencies`) now applies too; it used to be ignored without a word.
- **config**: `--debug` and `log_level` now take effect: log records print on stderr from `DEBUG` up with `--debug`, or from an explicitly set `log_level`. Before, both were accepted and ignored. `log_level` accepts any letter case in a config file or environment variable, as `--log-level` already did; a lowercase value used to stop the tool.
- **config**: library configuration warnings (a retired `*.local.yaml` twin, an unsafe config path, an unknown shared config key) now print with the console's ` ⚠ ` marker instead of as a bare, unmarked log line, and repeated identical warnings print once per process. They stay on stderr, so they never enter machine-read stdout such as a `dot filter` payload or `bim create --json`.
- **config**: the global `BUVIS_AUTO_UPDATE` is read in any letter case, like every other setting; `buvis_auto_update=false` used to be ignored by tools with their own env prefix.
- **config**: configuration errors print on stderr for every tool (sysup and backup plan errors and braid's error line too), so stdout stays clean for machine-read output such as `bim create --json`. Exit codes do not change.
- **sysup**: shared config keys (`debug`, `log_level`, other tools' sections in `config.yaml` / `buvis.yaml`) no longer stop the plan; a list directive on a plan mapping (`commands-:`) or a type error (`prime: 5`) prints one line naming the file that supplied the bad entry and the field instead of a traceback or a pydantic dump, and typos in `buvis-sysup.yaml` are still rejected.
- **backup**: global settings keys (`debug`, `log_level`) in `buvis-backup.yaml` are accepted, and a plan type error prints one line naming the file that supplied the bad entry and the field instead of a pydantic dump.
- **backup**: a list directive on `instances` (`instances-:`) no longer prints a misleading "possible typo" warning before the real error.
- **pybase**: a typo'd key in a shared config file (`config.yaml` / `buvis.yaml`) now produces a warning naming the file and key, instead of being silently ignored; a key that is a valid field of the resolving tool or a global field produces no warning. A `<tool>:` section in a shared file warns that it is ignored and names `buvis-<tool>.yaml`, and another tool's key written flat warns too: a tool's values belong in its own file.
- **sysup**: preserve literal `[run]` and `[use:...]` kind labels in `--list` output by escaping them before console markup rendering (audit finding 13).
- **bim docs**: document saved-query lookup and listing precedence, including `~/.local/.config/buvis/queries/` and direct file paths (audit finding 12).
- **config docs**: describe the actual directory and filename merge order, per-key precedence, and list directives instead of claiming the first discovered file wins (audit finding 11).
- **bim serve**: remove the private token file when the server stops on SIGTERM or SIGHUP, not only on Ctrl-C; SIGHUP shuts down gracefully like SIGTERM, without a traceback, on loopback binds too. A server started under `nohup` (SIGHUP ignored) keeps running on SIGHUP.
- **config**: a config path that exists but cannot be read (an entry in an unreadable directory, a dangling symlink, a directory) stops the tool with `<path>: cannot read config` instead of being skipped silently.
- **config**: a missing, directory or unreadable `--config FILE`, and an empty, missing or non-directory `--config-dir`, are reported through the console with the tool's config-error exit code instead of Click's `Usage:` error.
- **config docs**: say that a discovered config file linked to a target outside the search directories is skipped with a warning, and that linking the whole directory works.
- **config docs**: stop documenting `<tool>:` sections in shared files; tools read only top-level keys, so tool settings belong in `buvis-<tool>.yaml`.
- **bim serve**: the `sync_note` action uses the configured Jira adapter (`adapters.jira`) and ignores any `jira_config` in the request, so a caller cannot send the sync to another server; the sync runs off the event loop, so a slow Jira no longer blocks other requests.
- **bim**: `bim query` reports a missing notes directory or an unknown query name as a console error instead of a traceback.
- **bim**: an invalid inline query (`-q` on `bim query` and on the note commands) is a console error instead of a traceback.
- **bim**: `bim archive` reports a missing or already archived note as a console error instead of a traceback.
- **bim**: the `bim doc` commands report a missing, malformed or empty `issuers.yml` as a console error instead of a traceback, and the missing-section error names the `doc` section (console markup used to swallow the bracketed name).
- **bim**: `bim import` of a note with no date gives it an id in local time, matching its date and `bim create`; before, the id was in UTC.
- **console**: when every input of a batch command failed, each failure prints once, as an error; before, the same sentence printed as a warning and again as the error (`bim show`, `edit`, `delete`, `import`, `archive`).
- **fren**, **morph**, **puc**: `fren slug`, `fren flatten`, `morph pdf2png` and `puc strip` fail (a ` ✘ ` line, non-zero exit) when every input failed, instead of printing a success line and exiting 0. A run where some inputs succeed still exits 0 with warnings, and a `pdf2png` output that already exists is skipped, not failed.
- **dot**: `dot status`, `dot pull` and `dot commit` skip the git-secret steps in a dotfiles repository that has no `.gitsecret` directory, instead of failing there.
- **dot**: `dot status` fails when the dotfiles root holds no repository, instead of reporting "No modifications found"; `dot unstage` fails for a path that is neither on disk nor known to git, instead of reporting success.
- **postup**: `postup brief` says that `data.json` is not valid when the file exists but cannot be used, instead of claiming it is missing.
- **klyreon**: the never-ran maintenance warning names `klyreon maintain` instead of a command "once it ships".
- **muc**: `muc tidy` never writes macOS metadata through a symlinked data file; the `._` file is kept with a warning.
- **muc**: `muc tidy` reports an unreadable directory as such instead of calling it an empty directory, and prints each step's warnings before later steps' actions.
- **muc docs**: say that tidy asks for confirmation only for trees over 100 files or 3 levels deep.
- **braid**: warn with the path when an explicit policy is missing or not a regular file, while continuing sync, skipping special files without reading them, and keeping absent implicit policies silent.
- **braid**: report unknown users in source, policy and root paths (configured, `--source`, `--policy`, `--claude-root`) and embedded NUL characters in configured paths as clean exit-2 errors before changing files or links.
- **config**: explicit `--config FILE` uses the discovered-file environment substitution and list-directive pipeline (`sources+`, `policies+`, `policies-`) while remaining the exclusive file layer, and reports YAML errors in the same one-line form.
- **config**: reject non-mapping YAML roots and report YAML, missing-variable, settings-validation, unreadable-file, and non-UTF-8 failures with their source filename at the CLI boundary; braid exits 2 for configuration errors and retains exit 1 for drift.
- **braid**: warn when the retired `~/.config/braid` directory or `BUVIS_BRAID_CONFIG_ROOT` is present, directing migration to `sources` and `policies` in `buvis-braid.yaml` while continuing sync.
- **config**: warn once per run for each retired `*.local.yaml` sibling in config search directories, naming its replacement (the same file name without `.local` under `~/.local/.config/buvis/`).
- **braid**: exclude the current directory from config discovery so cloned repositories cannot inject skill sources or redirect the Claude root.
- **muc**: `muc tidy` reports cleanup actions and recoverable failures through the standard console instead of losing log messages or aborting on individual filesystem errors. Warnings keep exit status 0.
- **bim**: `bim --skill` no longer lets agents read the inbox or vault docs freely; agents read notes, tags and search results only when the user asked for that read or approved it
- **console**: a CLI command whose failure is reported through `report_result` now exits non-zero, instead of always exiting 0 after printing a ` ✘ ` failure line. `muc tidy` is unchanged: it reports its cleanup results in step order, and recoverable filesystem problems stay warnings that keep exit status 0. The `bim doc` subcommands keep their own behaviour for pipeline failures too: `ingest` and `promote` exit non-zero only with `--strict`, and `triage --approve` exits 0. A failure before the pipeline starts (a missing file, a missing `doc` config section, an unreachable model server) exits non-zero. Scripts, hooks, or cron jobs that relied on the old exit-0-after-failure behavior will now see non-zero exits.

## [0.20.0] - 2026-11-10

### Fixed

- **bim**: keep YAML anchors unique across frontmatter fields, preserve Unicode separators in daily logs and contact names inside multiline inline code, and report failed home-directory expansion through the create command's JSON or console error output.
- **CI**: run development tooling tests, fail the final gate when path detection fails, handle docs-only changes, and explicitly run the full suite for reusable workflow calls. Tool jobs no longer wait for the library matrix.
- **bim**: keep create/edit Markdown stable: omit empty backmatter separators, end notes with one newline, and preserve body text without adding hard-break spaces, including inside Excalidraw code fences.

- **bim**: write `tags` the way most vault notes do: a one-line flow list (`tags: [a, b]`) before `type`, in the order given. `bim create`, `bim edit` and `bim format` no longer sort tags or turn them into a block list after `type`.

- **bim**: keep frontmatter keys after `processed` in the note's own order instead of sorting them alphabetically, so meeting, contact, book and YouTube notes keep the order of the vault's templates; a new project writes `completed`, `resources`, `deliverable` like `page.create-project.tpl`.

- **bim**: preserve body/source conflict validation before expanding scripted source paths.

- **bim**: exit 1 for missing or conflicting note paths, interactive multi-file import, and invalid TUI edit requests.

- **bim**: create notes with normal umask permissions, confine template destinations, and validate question answers and tags. Keep saved notes successful when daily-log decoding fails, clean up failed or interrupted article archives, preserve original whitespace after stripping frontmatter, and protect contact links and daily-log headings in Markdown.

### Added

- **bim**: `bim create` is scriptable: `--body-file PATH` (or `-` for stdin) appends a body, `--source PATH` converts an inbox file (frontmatter dropped, title from the file name, file moved to `.trash/`), `--dry-run` renders without writing, and `--json` prints one object with `id`, `type`, `title`, `tags`, `path`, `relative_path` and `wikilink` (plus `dry_run`/`content`, `trashed_source`, `errors` when relevant) or `{"error": ...}` on failure.
- **bim**: `bim create --tags` are normalised (`#` dropped, lowercased, deduplicated) and validated; a tag with spaces or only digits fails before anything is written. Two creates in the same second no longer fail: the second waits for the next free id.
- **bim**: `bim create` templates reproduce the vault's Templater notes: new `book`, `illustrated-note`, `youtube` and `problem-resolution-report` templates; `contact` writes `contact/<slug>.md` with a capitalised name and the `person` tag, `book` writes `book/<slug>.md` with the `book` tag, and those two tags are rejected on other templates. YAML templates may set `folder`, `file_stem` (`id` or `slug`; anything else is reported and the template skipped), `default_tags`, `body_section` and `reference`, and use `{slug}`.
- **bim**: `path_projects` setting (`BUVIS_BIM_PATH_PROJECTS`, default `~/Documents/reference/10-projects/`): a new project links and creates `<path_projects>/<id>-<slug>` as its resources folder; a missing root is reported as a warning (`warnings` in the `--json` output) and the note is still written.
- **bim**: `bim create` logs every new note under `## Log` in today's daily note (`path_daily`, `BUVIS_BIM_PATH_DAILY`, default `~/bim/notes/calendar/daily/`; `--no-daily-log` skips it, a missing daily note is reported as skipped) and wikilinks the first mention of each known contact in the body (`--no-link-contacts` keeps it verbatim); the JSON reports `daily_log` and `linked_contacts`.
- **bim**: `bim create -t article --summary-file FACTS` archives the original text under `path_articles` (`BUVIS_BIM_PATH_ARTICLES`, default `~/Documents/reference/40-archives/articles/`) as `<YYYY>/<YYYYMM>00/<title>.md` and writes a `note` whose backmatter links the archive (`article::`) and the source (`web::`); the archive is removed again when the note cannot be written.
- **bim**: `bim --skill` also describes the BIM vault: layout, note anatomy, type vocabulary, body shape per type, links, GTD task and log syntax, the Obsidian plugins that act on files, and the rules agents follow in the vault.
- **bim**: the `bim serve` `create_note` action accepts `body`, `summary`, `dry_run`, `daily_log` and `link_contacts` in its `args`, so the web UI drives the same create as the CLI (`source` stays CLI-only because it names a path).
- **sysup**: update Herdr app mods through hmod (`herdr-mods`, macOS); skipped when Herdr is closed or hmod is not installed

### Changed

- **bim**: the `article` template writes `type: note` with `article::` and `web::` backmatter instead of `type: article`, and needs `--summary-file` plus the original text.
- **bim**: new note dates and IDs use local time, matching the vault's Templater notes, in both the Python and the Rust `_core` paths; a 14-digit filename is read back as local time; existing IDs are preserved. ID generation rejects date-only and other non-datetime values.
- **bim**: `project` asks `deliverable` (`fix`, `enhancement`, `support`) and an optional `ticket` instead of `dev_type`, and writes Description, Log, Plan and Solution sections with `parent`, `ticket`, `us` and `psd` backmatter; `contact` drops the `contact_type` question; `meeting-minutes` is titled `YYYY-MM-DD | <Subject> meeting minutes`, asks `location` as `webex`, `teams`, `phone` or `face to face`, and carries the GTD post-processing block. Template hooks now run before the note is saved, so their metadata lands in the file.
- **bim**: `create`, `import`, `edit`, `archive`, `delete`, `format`, `sync`, `show` and `query` without a spec exit 1 on failure instead of 0.
- **CI**: group tool tests into three jobs per OS/Python combination, collect only selected test directories, omit development dependencies from test jobs, and cancel superseded PR runs. Preserve the full platform matrix and per-tool coverage thresholds.

## [0.19.2] - 2026-11-08

### Fixed

- **muc**: `muc tidy` restores Finder info, the resource fork and every extended attribute from `._` AppleDouble files instead of storing the whole `._` file as the resource fork, and keeps a `._` file it cannot read rather than deleting it.

### Changed

- **gems**: drop the `xattr` dependency, so installing on Python 3.15 no longer needs a C compiler for it.

## [0.19.1] - 2026-11-08

### Added

- **braid**: compose agent skills from sources.d into ~/.agents and project them to Claude Code and Kiro (ported from agent-skills); sources.d now lives in ~/.config/braid, and the old ~/.config/agent-skills location and env names are not read
- **braid**: compose always-on rules from rules/ and hosts/<host>/rules/ into Claude Code, Kiro and generated Codex, Copilot, Pi and Gemini instruction files

### Fixed

- **bim**: with `backend: llamacpp`, `bim doc` no longer fails with "Could not parse classifier JSON response" when the model wraps its JSON in a markdown fence; the request now sends a JSON schema, which llama-server enforces.

## [0.19.0] - 2026-11-08

### Added

- **bim**: `bim --skill` prints the bundled agent skill (`SKILL.md`) verbatim, like `herdr --skill`, and `bim --help` ends with a pointer to it for AI agents.
- **bim**: `doc.classifier.backend: llamacpp` runs `bim doc` classification and extraction against a llama.cpp `llama-server` (OpenAI-compatible `/v1/chat/completions`, thinking off) instead of Ollama; the health check probes `/v1/models`. `ollama` stays the default.

## [0.18.1] - 2026-11-08

## [0.18.0] - 2026-11-06

### Changed

- **bim**: the default note directory is `~/bim/notes/` instead of `~/bim/zettelkasten/`, the bundled contacts query reads `~/bim/notes/contact`, and a migrated project `parent` reference is written as `[[notes/<id>|<title>]]`. Set `path_zettelkasten` (or `BUVIS_BIM_PATH_ZETTELKASTEN`) to keep a `zettelkasten` folder; existing `[[zettelkasten/...]]` links are not rewritten.
- **bim**: the default archive directory is `~/Documents/reference/40-archives/` instead of `~/bim/reference/40-archives/`, and `bim doc` writes zettels under `<vault_root>/notes/documents/` by default instead of `<vault_root>/Zettelkasten/documents/`. Set `path_archive` or `doc.paths.vault_documents_subdir` to keep the old locations.

## [0.17.2] - 2026-11-05

### Added

- **sysup**: on macOS, an `obsidian-plugins` step updates community plugins through the Obsidian CLI when `obsidian` is installed and the app is running; it skips when Obsidian is closed.

### Fixed

- **klyreon**: vault commits keep the klyreon identity when `GIT_AUTHOR_*` or `GIT_COMMITTER_*` is set in the environment, so they are no longer mistaken for human edits.
- **backup**: distinct hard-linked output names outside selected items are allowed without changing the selected source file; case aliases of selected paths remain rejected.
- **gems**: macOS wheels target macOS 11 instead of the build runner's macOS 26, so older Macs install the wheel without a Rust toolchain.

## [0.17.0] - 2026-11-04

### Added

- **sysup**: on macOS, `rustup update` runs before `mise upgrade` when `rustup` is installed, so the Rust toolchain stays current and mise's `cargo:` tools build with it.
- **gems**: wheels for Python 3.15 (macOS arm64, Linux x64 and arm64, Windows x64), so installing on 3.15 no longer needs a Rust toolchain; `pyyaml` and `xattr` publish no 3.15 wheels yet, so pip and uv build them from source on 3.15 (a C compiler is needed for `xattr`).
- **backup**: TTY runs show per-instance live progress and elapsed time, with input-byte percentages capped at 99% for Python archives and activity only for system tar; `--quiet` hides live status while preserving final results and summary counts.
- **backup**: `--jobs` controls concurrent archive instances (default three); cancellation stops new work, joins workers, stops tar and cleans temporary files while preserving completed results and backups; interruption exits with status 130.
- **backup**: `--plan` previews metadata-only run/skip/fail decisions, reasons and existing-output replacement markers; selected outputs share one timestamp and colliding paths are rejected before plan, run or dry-run execution. Missing inputs report the same errors as a run; a metadata error fails only its instance, keeping its expanded source, while preserving collision checks.
- **backup**: optional `items` bundle literal source-relative files and directories into one archive, preserving empty directories and symlinks while applying inherited exclusions and `.bkpignore` rules.
- **backup**: per-instance `inherit_excludes`, `exclude_remove` and `exclude_add` control inherited exclusions for archives and `--show-excludes`, which still lists the resolved patterns sorted.

### Changed

- **backup**: missing sources and bundles with no surviving members now warn and skip without touching previous archives; each run reports archived or previewed, skipped, and failed step counts. Existing non-directory sources, unreadable sources and unreadable selected items still fail instead of counting as missing; a skipped bundle names its source.

### Fixed

- **backup**: a bundle's `out` may now lie under `source` when it is outside every selected item (for example `~/.local/backup/settings.tar.gz` for `items: [.gitconfig, .npmrc]`); an `out` equal to or inside a selected item still fails in run, `--dry-run` and `--plan`.
- **backup**: progress returns to archiving when a failure after system tar finishes triggers the Python fallback.
- **backup**: interruption during submission or result collection preserves every instance's outcome and finishes cleanup without waiting for a lost completion notification.
- **sysup**: a `timeout` on a captured multi-command shell step now stops the whole step; before, only bash died and the command it was waiting on kept running. Such a step runs in its own process group, so Ctrl-C is forwarded to it, a terminal prompt it raises stops it until the timeout, and a command it runs as root through `sudo` is still out of reach and survives. Interactive steps and steps without a timeout are unchanged

## [0.16.0] - 2026-10-29

### Added

- **sysup**: a step in a run entry, and a refresh command, may be written as a plain shell line such as `HOMEBREW_NO_UPGRADE_AUTO_UPDATES_CASKS=1 brew upgrade --quiet`, run by `bash -eo pipefail -c`, so variables, pipes, `&&` and `VAR=1 cmd` prefixes work as typed and a failing command anywhere in a pipe fails the step; an argv array still runs without a shell, and either may be an `{argv, env}` object whose `env` is merged over the parent environment for that step only (`~` expanded). An empty step is rejected when the config loads instead of failing mid-run

### Changed

- **sysup**: the bundled entries are written as shell lines; `brew` upgrades with `HOMEBREW_NO_UPGRADE_AUTO_UPDATES_CASKS=1` and `--quiet`, leaving self-updating casks to their own updater; sudo priming triggers on any step that invokes `sudo`, not only one whose argv starts with it

## [0.15.3] - 2026-10-28

### Fixed

- **sysup**: the bundled `brew upgrade` passes `--no-ask`, so Homebrew no longer stops the run with a "Do you want to proceed with the upgrade?" prompt now that the step is interactive
- **sysup**: the pipx-python step also walks `config.local.toml` beside the mise config, so pipx tools kept in the machine-local file follow the global python minor bump too

## [0.15.2] - 2026-10-28

### Fixed

- **sysup**: the bundled `brew` step runs interactively, so the sudo password prompt Homebrew raises for casks is visible instead of hiding behind the spinner and freezing the run

## [0.15.1] - 2026-10-27

### Fixed

- **sysup**: `uv-tool-python` now moves editable and otherwise customized uv tool installs with `uv tool upgrade --python`, so a host with an editable tool no longer ends every run red; only malformed receipts are skipped; tools already on the global minor are left alone, and a failed move restores the receipt uv deleted before rolling back

## [0.15.0] - 2026-10-25

### Added

- **sysup**: `uv-tool-python` runs before uv upgrades on macOS, moving supported plain freestanding uv tools with older numeric Python pins or no pin to the global mise Python minor. Equal and newer pins stay unchanged. Failed moves attempt rollback and report recovery failures; customized or malformed receipts are visibly skipped untouched and may still fail during later uv upgrades.
- **dot**: `dot localize --shared <path>` opts a tracked file into a git clean/smudge filter instead of moving it: the file stays where it is, git stores the reserved `@HOME@` token in place of this host's home path, and each host's work tree gets its own home back on checkout. Combining `--shared` with `--to` is refused before any change. The attribute line is staged before the file is renormalized, so a failed share never leaves a tokenized file in the index without its attribute. The filter itself is hidden plumbing git calls (`dot filter clean|smudge <path>`): a pure byte transform that preserves line endings, BOM and non-UTF-8 content, and refuses any file that already contains `@HOME@`.
- **sysup**: a `sudo: true` flag on an entry (or any step starting with `sudo`) primes a cached sudo ticket before the run, refreshed in the background past sudo's 5-minute timeout; press Ctrl-D at the password prompt to skip priming (later steps then prompt for themselves as before), or Ctrl-C to abort the run entirely. A missing `sudo` binary or a declined prompt is not an error. Each run writes a per-run log under `$XDG_STATE_HOME/sysup/logs` (falling back to `~/.local/state/sysup/logs`), keeping the newest 10 files; a same-second filename collision gets a `-1`, `-2`, ... suffix. `sysup` prints the log path after every run that reaches one, clean, amber or red. A captured step's stdout/stderr lines starting with `error:` (case-insensitive) are flagged even on a zero exit code; up to 5 are printed inline, any more are summarized as `+N more, see log`. One entry producing any such lines reports a single `warned` result (amber, not red) instead of the usual success.

### Changed

- **sysup**: a `run:` entry now yields exactly one final `StepResult` for its whole `steps` list (success, failure, or `warned`), not one per step
- **sysup**: a run-log write failure now stops the run instead of continuing silently

## [0.14.2] - 2026-10-17

### Added

- **sysup**: an `expiry:` registry of credentials with a hard expiry, checked before every ordinary run and fed into the attention summary, state, push and exit code: built-in `gh-token-expiry` (expiration header plus a private-repository grant probe; a disabled `gh-agent` template ships, enable it locally with your probe) and `x509-expiry` (PEM file or TLS endpoint, needs the new `sysup-cert` extra); commands can declare `needs: [item]` and are skipped with a `sysup refresh <item>` hint while the item is expired or unknown; `sysup refresh <item>` walks through renewal on a terminal, passes a pasted secret only on the stdin of the command that declares `stdin: secret`, and re-checks the item
- **dot**: `dot setup [URL]` brings up dotfiles on a fresh host: bare-clones the repo (URL argument or `BUVIS_DOT_REMOTE_URL`) into `<dotfiles_root>/.buvis`, hides untracked files, sets the upstream, checks out (refusing, never forcing, when existing files conflict, ignored ones included) and materializes host links and hooks. Every dot command now sets git `core.hooksPath` to `<dotfiles_root>/.config/buvis/hooks` when unset, never changing a set value, and `dot status` warns when the hooks dir or its `pre-commit` hook is missing.
- **sysup**: an end-of-run summary of everything unresolved, persisted in $XDG_STATE_HOME/sysup/attention.json until the failing command completes cleanly, pushed through ntfy (config `ntfy:` url/topic/credentials_file, env NTFY_URL/NTFY_TOPIC) once per run, and `sysup status` to read it back without running anything
- **dot**: `dot localize <target> [--to <source>]` command converts a tracked file to a host-specific link in one step: untrack, move to source location, create symlink, append to manifest, stage the manifest. `dot pull` now detects incoming deletions of host-link targets and rescues local bytes before the merge — moves become automatic, and collisions (both target and source exist with different content) prompt for resolution: keep-source (backup target), keep-target (backup old source), or cancel. The TUI (key `P`) shows a modal for each collision. Warning: raw `git pull` bypasses rescue — always use `dot pull` to protect host-specific files.
- **dot**: host-specific config links: a tracked `~/.config/buvis/host-links` manifest of `<target> => <source>` lines (both `$HOME`-relative); bad lines are reported as `host-links:<line>: <reason>` and skipped. New `dot materialize [--hook]` makes each target a link to its host-local source (a junction for directories on Windows); real files, wrong links, dangling links and missing sources are reported, never deleted or overwritten. Outside `--hook` it also installs missing `post-checkout`, `post-merge` and `post-rewrite` hooks into git `core.hooksPath` so links refresh after git operations; existing hook files are never changed. `dot status` lists link problems; the TUI status bar shows their count and `L` relinks.

### Changed

- **sysup**: exits 1 when a step failed during the run (was 0); "expiring" outcomes and entries retained from earlier runs keep exit 0
- **dot**: `dot pull` no longer fails with "would be overwritten" when an uncommitted edit touches a file the incoming commits change: it saves those edits to a `git apply`-able divergence patch in `~/.local/share/dot/divergence/`, resets the files to `HEAD` and lets upstream win. A file with both staged and unstaged changes stops the pull untouched. `dot status` and the TUI status bar warn while a patch is pending.

### Fixed

- **dot**: pull no longer overwrites a locally edited git-secret file whose upstream copy changed; the edit is saved encrypted in the divergence patch
- **dot**: `dot add <file>` tracks a file the repository has never seen instead of answering `No changes.`; a path relative to the current directory resolves there before the dotfiles root; an ignored file is refused with the matching rule and the `git add -f` escape; paths are shell-quoted and matched literally, so `file[1].txt` no longer also stages `file1.txt`; a path that exists nowhere is an error instead of a fall-through to the whole-tree picker; afterwards the command prints what is currently staged for the path, or warns when nothing is.
- **sysup**: the mise step updates mise itself without a confirmation prompt, which sysup could never answer, so it no longer fails with "self-update cancelled".
- **pybase**: config merge no longer mutates an earlier layer's nested dict when a later layer overrides the same key.
- **pybase**: auto-update asks the installer's index (mise, uv, pip) what it can install, not PyPI, so a lagging mirror or release-age gate no longer costs a useless upgrade and restart on every run. An upgrade that installs nothing is logged as an error and skipped for that version for 24 hours. `--update` says when PyPI is ahead of the installer's index and fails when the upgrade did not apply.

## [0.14.1] - 2026-10-12

### Fixed

- **pybase**: stop every CLI hanging in an endless silent restart loop when the installer reports success without installing (e.g. mise hides releases younger than its `minimum_release_age`); the auto-update now runs at most once per invocation.

## [0.14.0] - 2026-10-12

### Added

- **sysup**: upgrade uv-managed pythons and move mise pipx tools pinned with `--managed-python --python X.Y` onto the global mise python minor, reverting any tool that fails to install on it.

### Fixed

- **postup**: read PRD/spec signals from the migrated spec-bundle layout (specs/NNNNN/.specflow.json) and the reviews/ brush report.

### Security

- **deps**: resolved both audited CVEs by upgrading rather than suppressing (PRD 00086). `oauthlib` is floored to `>=4.0.0` via a `[tool.uv]` `constraint-dependencies` entry — it is purely transitive (`jira` → `requests-oauthlib` → `oauthlib`) and its CVE-2026-49265 fix in 4.0.0 has only OAuth2 provider-side breaking changes that gems does not use (the Jira adapter authenticates with server+token, not any OAuth flow). The stale `--ignore-vuln CVE-2026-4539` (pygments, already fixed by 2.21.0 in the lock) is removed from the CI audit step. To keep suppressions from going stale, ignored CVEs now live only in a dated/justified `tools/lib/audit/pip-audit-ignores.toml` (cve, package, reason, date_added) — currently empty — and a deterministic guard (`tools/lib/check_audit_ignores.py`, with tests under `tests/dev/`) both generates pip-audit's ignore flags from that file and fails the build if any listed CVE later gains an available fix in the resolved tree.

### Added

- **klyreon**: new `klyreon maintain` and `klyreon schedule` commands, closing the autonomy loop (PRD 00077, 4/4 — the final PRD in the klyreon chain). `klyreon maintain` is the idempotent, cron-safe sweep over the whole vault and **makes no LLM call** — every rule is deterministic, so maintenance runs in a vault with no operator CLI installed and costs nothing per run. It refuses in a non-git vault through the autonomy gate, takes the single-instance lock (released in `finally`), and runs in a fixed order: **lint** (reusing the spec validator — findings are reported in the trail, never auto-fixed, and do not block the transitions below), **lifecycle promotion** (`fleeting` → `literature` once a zettel cites a source and carries a link; `literature` → `evergreen` once two distinct source documents back it), **assent transitions** (`tentative` → `accepted` once two distinct source documents OTHER than its own corroborate it, held by any open `disagreement` doubt on it or targeting it; maintain never writes `rejected` and never resets `processed`), **MOC membership sync** (each `<!-- klyreon:members -->` block reconciled to the zettels that actually anchor to it, rewriting only the marked block so human prose survives; a MOC named but absent from disk is a lint finding, never a create), and **prune detection** (a `fleeting`, unlinked, uncorroborated, non-`rejected`, no-`delivered-as` zettel idle past `prune_window_days`). Each transition is its own scoped commit and a prune is one GROUPED commit (file deletion + inbound `links` cleanup + `doubts[].target` cleanup + MOC membership removal together), so an interrupted sweep always leaves a `validate`-clean vault and the re-run finishes the remainder. Pruning is **report-only by default** (`pruning_enabled: false`): the candidate count stays visible in `status` so the backlog never grows silently, and no machine deletes without explicit consent. The run writes one `kind: trail`, `run: maintain` journal and stamps `last_maintain` into state; `--dry-run` reports every transition and candidate and writes nothing, not even the trail; exit 1 when lint found errors (the transitions still applied). `klyreon schedule install|status|uninstall` writes the platform scheduler artifact — on macOS a `~/Library/LaunchAgents/net.buvis.klyreon.plist` bootstrapped with `launchctl bootstrap gui/<uid>`, on Linux one `# klyreon-managed` crontab fragment — recording it in the manifest with `kind: schedule`. The scheduled command is `/bin/sh -c '<klyreon> ingest; <klyreon> maintain'` (a semicolon, not `&&`, so a failed source never stops maintenance) and both artifacts carry an explicit `PATH` captured at install time, because neither cron nor launchd inherits a login shell's PATH. Install is re-runnable (it boots out its own label / strips its own marked lines first), works before `init` (it never touches the vault), and fails on an unsupported platform with the manual equivalent named; `schedule status` reports present / loaded / hash-matched (an edited artifact is reported, not silently rewritten) plus when maintenance last ran, and `schedule uninstall` removes the artifact and the manifest entry. `klyreon init` gains `--schedule` / `--at HH:MM` to offer the schedule during setup (TTY-only, skipped under `--no-input`), and `klyreon status` gains the prune-candidate count (and whether deletion is enabled) and the maintenance-freshness line. No new runtime dependency; core install. **CI uses the stub backend and a fixture-corpus stand-in for discovery criterion 4**; the live `claude` backend and the 7-day cron soak are a documented post-merge soak the owner runs.
- **klyreon**: new `klyreon ingest` command and the agent-backend seam — source documents become interrogated, claim-bearing zettels with contradiction and corroboration detection (PRD 00075, 2/4 of the klyreon chain). A **backend contract** (`klyreon.backends`) turns a prompt into a schema-validated `IngestPayload` (`zettels[]` + `conflicts[]` + `corroborations[]`) or a `BackendError` carrying a closed reason (`timeout`/`exit`/`parse`/`schema`); the backend gets no vault access and writes nothing — klyreon renders, validates, stages, and commits every file. A shipped `StubBackend` returns canned payloads so the **whole pipeline runs offline in CI** (no network, no `claude` binary). The **ingest prompt** ships inside the package (`klyreon.prompts`, loaded via `importlib.resources`) with a built-in default voice used (and warned about) when `<root>/voice.md` is absent. A non-blocking **single-instance `flock`** guard (released in `finally`, kernel-released on process death) means overlapping cron ticks exit cleanly rather than colliding. **Rendering is code**: klyreon allocates each collision-bumped 14-digit id, sets archive-first `sources` so no path is ever rewritten, applies the `tentative`/`fleeting`/`processed: false` defaults, writes the H1, and enforces the **split rule** (one to three claims, body within `max_zettel_body_lines`) before any file is staged. Every detected conflict resolves into exactly one shape — **aporia** (`contradicts` + a targeted `disagreement` doubt on both sides, resetting the edited zettel's `processed`), **refine** (`narrower-than`, target untouched), or **supersede** (`supersedes`, loser to `assent: rejected` with no `processed` reset) — and a conflict against an already-`rejected` target is dropped and logged, never silently coexisting. Corroboration records a `supports` link on the new zettel only. **MOC authoring** creates a missing MOC and appends members inside a `<!-- klyreon:members -->` block, rewriting only that block so human prose survives. **Atomic staging** writes new/edited zettels, MOC updates, and the archive move together, committing exactly those paths with the scoped identity; any mid-apply failure rolls the vault back byte-for-byte and leaves the source in the inbox. The **Claude adapter** runs `claude -p --output-format json --json-schema <IngestPayload> --tools ""` (plus `--model` when set) with the prompt on stdin and a hard timeout, mapping a missing binary / non-zero exit / timeout / unparseable stdout / schema-mismatch each to its own `BackendError` reason.
- **klyreon**: new `klyreon assets` command group — operator asset packs installed, refreshed, inspected, and removed outside the vault (PRD 00076, 3/4 of the klyreon chain). An interactive Claude Code session working a klyreon vault by hand needs to know the format spec, the two file species, the closed vocabularies, the claim/doubt rules, and the command surface, or it writes files `klyreon validate` rejects; this ships that knowledge as a `SKILL.md` pack and manages its lifecycle so the owner never hand-copies it per machine or re-copies it after a release. `klyreon assets install [--operator claude]` writes the pack under `~/.claude/skills/klyreon/` (honouring `$CLAUDE_CONFIG_DIR`) and records every file in a typed, `schema_version`ed manifest at `$XDG_STATE_HOME/klyreon/manifest.json` with a sha256 and the installing klyreon version; a second install reports every file **current** and rewrites nothing. A file the user edited (hash drifted from the manifest) or a pre-existing untracked file at a target path is **backed up to `<file>.klyreon-backup-YYYYMMDDHHmmSS` before being overwritten**, and the displaced path is reported — a human edit is never silently clobbered. `klyreon assets status` prints per file the operator, path, recorded version, whether it still matches its hash, and whether it is behind the running CLI (`packaging.version` compare); `klyreon assets refresh` re-installs exactly the operators in the manifest; `klyreon assets uninstall` removes klyreon's untouched files, **keeps edited ones** with a reason, drops the manifest entries either way, and prunes only directories it emptied. `klyreon init` gains `--operator` (repeatable) and `--no-input` to install packs during setup — prompting via `console.confirm` only on a real TTY, printing the follow-up `klyreon assets install` command otherwise; no autonomous run reaches that path. `klyreon status` grows one line warning when any installed asset is behind the CLI. Payload files are package data resolved through `importlib.resources`, so they load from an installed wheel (proven by a wheel-build test), not just the source tree; the `kind` manifest field is reserved for PRD D's installed schedule. The `SKILL.md` points at `docs/reference/klyreon/zettel-format-specification.md` as normative and states plainly that klyreon's own autonomous loop does not read it (the loop's prompts ship inside the package). No new runtime dependency; core install.
- **klyreon**: new gem — an **Autonomous Memex-Zettelkasten** (PRD 00074, root of the 4-PRD klyreon chain). Ships the spec engine, the vault contract, the git layer, and five commands, all on the core install (no extra). The **spec engine** (`klyreon.spec`) is the only code that knows the file format: a YAML loader that strips the sexagesimal int resolver and keeps `id` as a string (so `id: 20260411145300` never becomes an int), lossless round-trip that preserves unknown frontmatter keys and re-emits them after the known keys in spec order, and a validator covering every file-level rule (required fields, id↔filename, 14-digit id agreeing with `created` to the second, exactly-one-H1 matching `title`, closed enums for `type`/`concept-type`/`assent`/`lifecycle`/doubt `mode`/link `rel`, claims required on `thesis`/`argument`/`observation` and absent on `aporia`, concept fields forbidden on source documents) plus the graph-level rules (dangling `sources`/`links.to`/`mocs`/`doubts[].target.to`, `links.to` pointing at a source document, a cycle in any transitive relation, colon-prefixed legacy tags, orphan concept zettels, oversized bodies, stale reviews). Every write goes through `pybase.filesystem.atomic_write` — no bare `Path.write_text` anywhere (grep-test enforced). The **vault contract** (`klyreon.vault`) resolves the root (`$KLYREON_ROOT` wins, else `$XDG_CONFIG_HOME/klyreon/config.yaml` key `root`), confines every root-relative path (rejecting `..` and escapes), allocates collision-bumped 14-digit ids whose filename and `created` always agree, commits exactly the paths klyreon wrote under a per-invocation `klyreon`/`klyreon@localhost` identity (never `git add -A`, never touching global git config, machine commits unsigned by design so authorship stays detectable), gates autonomous commands behind `is_git_vault`, and reads `$XDG_STATE_HOME/klyreon/state.json` for the maintenance-staleness warning. The five commands: `klyreon init` (idempotent skeleton + config, warns on a non-git root, **never** runs `git init`), `klyreon new` (unique-id spec-valid zettel; concept zettels get `tentative`/`fleeting`/`processed: false` + a starter claim), `klyreon validate` (whole-vault, `--json`, exit 1 on any error), `klyreon export-claims` (JSON claim index including labelled `assent: rejected` claims; `--out` refuses any path under the vault root), and `klyreon status` (dashboard computed on demand). The format spec gains **section 3.3** defining auxiliary files (`wiki/mocs/`, `wiki/trails/`: required `id`/`title`/`created`/`kind`, no `type`), replacing the 3.1 "deliberately not specified" sentence.
- **postup**: meta-budget attribution now counts sessions in configured `meta_repos` as meta, in addition to `~/.claude`. A new `meta_repos` setting (`BUVIS_POSTUP_META_REPOS`, YAML/env/CLI-layered, default `[]`) lists Claude-tooling repo roots whose sessions attribute to meta rather than product; the `meta_share` collector matches a session's transcript cwd against the encoded set of `~/.claude` plus each configured root, and both `postup collect` (snapshot) and `postup brief` (live) pass the configured list through. Default empty preserves the exact prior behaviour (`~/.claude` only).

- **postup**: the deterministic brief now raises a **brush-audit cadence nag** — a maintenance todo when a repo's brush report was never generated or is past the 30-day cadence, mirroring the existing purge-trash nag. The derive layer previously defined the brush cadence constant but never consumed it (`brush_last_run` was collected but never surfaced as a todo), so the Python text brief and TUI silently dropped the brush nag that the earlier JS surface showed; this wires it in and covers the never-brushed / at-threshold / within-threshold cases with tests.

- **postup**: the brief now surfaces the **meta-budget share** — Claude-on-Claude ("meta") spend as a percentage of total spend over a trailing window, with a green/red state at an inclusive 30% ceiling, in both the text brief and the web dashboard. A new pure, UI-free `postup.domain.meta_share` collector reads the cost ledger written by `track_cost.py` at `~/.local/share/agents/metrics/costs.jsonl` (ledger dir and transcripts dir are both constructor-overridable, never hardcoded). Ledger rows are **cumulative per session** — a session's spend is the MAX (last-by-`ts`) `cost_usd` for that `sid`, never the sum of its rows — and carry no project/cwd field, so attribution uses a documented **sid→transcript-dir join**: it globs Claude's `~/.claude/projects/<encoded-cwd>/<sid>.jsonl`, and a session whose cwd is at or under `~/.claude` counts as **meta** while every other cwd — and any session with no locatable transcript — counts as **product**, so the meta share is never silently inflated. An absent or empty ledger (for the window) renders **"meta n/a"**, never an error. The share is a `MetaShare` typed model added optionally and additively to the `PortfolioData` contract (no `schema_version` bump); the text brief (`postup` / `postup brief`) computes it fresh from the live ledger at render time, and `postup collect` snapshots it into `data.json` so the web tile reads the collected contract. The web frontend gains a **Meta budget** tile on the Brief consuming `MetaShare` through the existing payload seam, with the same green/under-ceiling, red/over-ceiling, and n/a states. Covered by domain unit tests (meta/product/no-transcript attribution, cumulative-per-sid max-not-sum, empty ledger → n/a, a fixture ledger reproducing a known 25%, the inclusive 30.0% → red boundary, and window filtering — all against fixture ledger + transcript roots, never the real `~/.local`/`~/.claude`), a text-brief render test (percentage + state, and n/a), and a Svelte component test for the tile.

- **postup**: `postup collect` now tracks the migrated `docs/dev/project-management/` project-management layout, keeping it a faithful superset of the `brief-portfolio` skill after that skill's path migration. The PRD-pipeline and brush-report readers prefer the migrated `docs/dev/project-management/{prds,audit-results/brush-report.md}` locations and fall back to the legacy `dev/local/` locations (a mid-migration repo reads the migrated one), so both migrated and not-yet-migrated repos report correctly. A new **purge/trash cadence** signal is read — `purge_last_run`, the newest dated (`YYYY-MM-DD`) subdirectory name under `docs/dev/tmp/.trash` (legacy fallback `dev/local/.trash`), a name-based signal — added to the `RepoData` contract (additive, no schema bump), wired into `postup collect`, and surfaced by the derive layer as a maintenance nag when the trash was never purged or the cadence is overdue, mirroring the brush cadence. All new reads stay pure-filesystem in the domain layer (interface-agnostic invariant).

- **postup**: new `postup serve` command — a FastAPI + SSE web server that delivers the SvelteKit brief UI (built in 00065/00066) over localhost, following bim's serve pattern. It serves the committed production build from `src/tools/postup/adapters/web/frontend/build/` and exposes the exact `/api` endpoints the frontend prod loader fetches: `GET /api/data`, `/api/epics`, `/api/data-prev`, and `/api/history`. It **serves the last collected data until refreshed** — it never auto-collects on start (no startup latency or surprise network calls; the UI has a collect trigger + live SSE) and a never-collected `out_dir` returns an **explicit empty-portfolio state** (`repos: []`, HTTP 200), not a 500. `GET /api/events` streams Server-Sent Events: a `watchfiles` watcher over `out_dir` pushes a single `file_change` event per logical refresh so the browser re-fetches without a manual reload, and the collector's atomic-replace write (00063) coalesces into exactly one event rather than a storm. `POST /api/actions/collect` and `/api/actions/enrich` trigger a run from the UI by driving the **same command classes as the CLI** (`CommandCollect` / `CommandEnrich`) through the composition root (the all-interface rule — no business logic reimplemented in routes); a concurrent trigger while a run is active is rejected with an *already running* status (HTTP 409) rather than launching a second run. The 00042 confinement posture is applied from day one: localhost bind, `TrustedHostMiddleware` (non-loopback Host headers rejected), a per-process auth token guarding the mutating trigger routes (injected into `index.html` on loopback), and every request-derived filesystem path `resolve()`d and asserted under `out_dir` before any read. `CommandServe` returns a `CommandResult` for every outcome and never raises or exits; fastapi/uvicorn/watchfiles are optional dependencies behind a new **`postup-web`** extra (mirroring `bim-web`, and added to `all`), and a missing extra yields a `console.require_import()` install hint rather than a traceback. The wheel build hook (`hatch_build.py`) is generalized to build and package **both** tool frontends (bim and postup) for release wheels, honoring `BUVIS_SKIP_FRONTEND`, with a build-hook test covering both tool dirs.

- **postup**: web frontend feature parity — the four remaining tabs, the per-repo drill-down, and the temporal features, completing the SvelteKit rebuild started in 00065. New routes: **Matrix** (solo-dev Eisenhower quadrants from the merged todo set; when `epics.json` is absent it degrades to a mechanical-todo list with a *not enriched* cue), **Activity** (per-repo commit-heat grid + recent releases, with each repo's `errors[]` surfaced as an inline collection-warning badge rather than a silent gap), **Work** (in-flight work grouped by repo — local dirty/ahead-behind/stash state, stray branches/worktrees, open PRs — plus portfolio-external review-requested/authored PRs, and a *clean* empty state instead of a blank page), **PRDs** (per-repo `backlog`/`wip`/`done` pipeline counts, omitting repos with no `dev/local/prds` tree rather than zero-filling them), and **`/repo/[owner/name]`** (a `RepoDetail` drill-down reachable from Repos/Activity/Work that renders one repo's full slice with its `errors[]` shown VERBATIM). Temporal features land on the Brief: an **Attention Horizon** strip presenting the derive layer's ranked attention queue, **since-last diff** badges (Brief + Repos) computed against the rotated `data-prev.json` (first run with no prev renders no markers), and a **trend sparkline** from `history.jsonl` (a single history line renders as a dot, not an error). The `derive` layer gains the PRD-named temporal functions test-first — `diffSinceLast`, `trendSeries`, `attentionHorizon`, plus the `weekStart`/`monthLabels` commit-heat helpers — and the payload loader now also loads `data-prev.json` and parses `history.jsonl` (tolerant of a torn tail) in both dev-fixture and prod-`/api` modes. Every view ships a Svelte **component test** (mounted via `@testing-library/svelte` + `jsdom`, added as test-only dev-deps with the toolchain pins untouched), covering the Matrix deterministic fallback, the Work empty state, RepoDetail's verbatim errors, and the temporal with-prev/without-prev/thin-history cases; the committed production build is refreshed. A per-component SPA parity sweep is recorded under `dev/local/audit-results/`.
- **postup**: new web frontend core — a SvelteKit SPA rebuild of the portfolio brief, mirroring bim's frontend subtree convention (static adapter, no SSR, same toolchain pins) at `src/tools/postup/adapters/web/frontend/`. Lands the app skeleton, the ported pure-logic `derive` layer (ported tests first, then wired), a single payload-loader seam, and the first three tabs — **Brief**, **Todos**, **Repos** (the rest are 00066). The `derive` layer is a framework-free parity port of the old brief-portfolio SPA's only tested module (attention scoring with human-readable reasons, mechanical todos, external PRs, since-last diff, quick wins), with its localStorage done-state moved to a `postup-`namespaced key and pruned to the current payload's ids. Views never read files or URLs themselves: the loader is the one seam — in dev it loads committed fixtures (a missing `epics.json` renders the deterministic, *not enriched* subset; a missing `data.json` renders a *run postup collect first* cue), and in prod it fetches from the future `postup serve` (00067) `/api` endpoints. The fixtures are byte-generated from the Python `data.json` contract, and a **JS↔Python derive parity test** — the seam PRD 00068 deferred — asserts the same fixture yields the same derived view-model (per-repo summaries, ranked attention queue, mechanical + judgment todos, portfolio errors) on both sides. The production build is committed (so 00067 can serve it without a node toolchain — unlike bim, which builds on-demand); vitest is the JS test harness (`npm test`), not part of the pytest CI gate (`BUVIS_SKIP_FRONTEND`). (`postup.domain.derive`) so the two surfaces render identical facts for the same `data.json` (the all-interface rule). The derive layer folds `data.json` + optional `data-prev.json` + optional `epics.json` into a typed, UI-free view-model (attention queue, mechanical todos, per-repo summary, since-last diff); a missing `epics.json` yields the deterministic subset with a *not enriched* cue, and a missing `data.json` yields a *run postup collect first* state rather than an exception. The text brief is the default surface and imports **no Textual** on that path (enforced by an import-isolation test, not convention), so it runs on the core-only install; `postup tui` needs the new `postup` extra (Textual) and reports a standardized install hint via `console.require_import()` when the extra is absent — never a traceback. The Textual layout is covered by snapshot tests (main, degraded `errors[]`, and not-enriched states) that run only on the canonical CI env and auto-skip elsewhere. The JS/Python derive parity test is deferred until the JS derive (00065) exists; the Python derive owns the canonical fixture payloads until then.
- **postup**: new `postup enrich` command — an optional LLM step that shells out to the `claude` CLI (`claude -p`, the only LLM path; no cloud SDK, no new dependency) to add the model-authored portion of the brief on top of the deterministic `postup collect` output. It detects `claude` on `PATH` before building anything and alerts which mode/model will run; when `claude` is absent it warns that narrative/epics/judgment-todos will be missing, continues deterministically, and still exits successfully — enrichment never blocks the brief. It reads `data.json` + `commits-digest.md`, builds a versioned prompt owned by the gem (ported from the old brief-portfolio skill, with the commit digest treated as untrusted data), invokes `claude`, and validates the response against a new `EpicsPayload` pydantic schema (portfolio `summary`, per-repo `epics` with exact commit `shas`, and judgment `todos` with `urgency`/`importance`/`effort`). Every epic SHA is cross-checked against the collected commit set so a hallucinated reference is rejected, and each todo id is recomputed deterministically from `(repo, action)` so done-state survives re-enrichment. On a parse/validation failure it retries exactly once with the errors appended to the prompt; a second failure warns and continues without writing a partial file. `epics.json` is written atomically (`pybase.filesystem.atomic_write`). The `model` setting is passed to `claude` only when set — otherwise the CLI's own default model is used (postup pins nothing). A large portfolio's digest is capped per-repo (largest repos trimmed first, each repo kept present) rather than chunked, so enrichment stays a single coherent call. A missing `data.json` is the one hard failure: the command tells the user to run `postup collect` first.
- **postup**: new gem — **PO**rtfolio **ST**and**UP**, scaffolded as the first four-interface gem (cli/tui/rest/web in its manifest; CLI implemented here, the rest land in later PRDs). Ships `postup collect`: a deterministic, LLM-free portfolio collector. It discovers repositories by scanning settings-defined `roots` for `.git` (minus an `excludes` list; no `gita` dependency), then gathers each repo's signals in a bounded thread pool via local `git` and an authenticated `gh` CLI — commits/releases/last-tag/unreleased, open issues and PRs, CI runs, security alerts, stray branches and worktrees, the `dev/local/prds` pipeline counts, CHANGELOG `[Unreleased]` state, brush-hygiene recency, local branch/dirty/ahead-behind/stashes, and portfolio-external review-requested/authored PRs. A per-repo failure (`gh` unauthenticated, network, odd repo state) degrades into that repo's `errors[]` and a console warning — the run never crashes and exits successfully. Outputs are four atomically-written (`pybase.filesystem.atomic_write`) file contracts under `out_dir` (XDG `~/.local/share/postup` by default): a typed, versioned `data.json` (`schema_version`, unknown version rejected loudly on read), `commits-digest.md`, a `data-prev.json` rotated **before** the new snapshot lands, and an appended `history.jsonl` trend line. `--no-fetch` skips the remote refresh and `--days` narrows the commit window. Zero new runtime dependencies — it runs on the core-only install. `PostupSettings` layers CLI > env (`BUVIS_POSTUP_`) > YAML config > defaults.
- **bim**: new `bim doc triage` review surface. `bim doc triage` lists pending `*.proposed.yml` proposals under `<business_root>/_triage/` (issuer, doc type, date, triage reasons, path); `bim doc triage --approve <id-or-path>` sets `approved: true` and promotes the proposal through the existing collision-safe promote path — replacing the manual "edit the YAML, then run `bim doc promote`" flow. Both verbs are registered in the `bim serve` action registry (`triage_list`, `triage_approve`) and reachable through the generic `POST /api/actions/{name}` route, so the WebUI drives the same command classes as the CLI (200 on success, 422 + envelope on failure). `triage_approve` confines its proposal path in two stages: the shared request allow-list (vault, archive, and now `<business_root>/_triage/`), then a narrowing check that the resolved path lies **under `<business_root>/_triage/` specifically** — a `.proposed.yml` placed elsewhere in the vault or archive, or an unconfigured triage root, is refused with HTTP 403. The broader `bim serve` token/TrustedHost rework (00042) is intentionally out of scope. `httpx` is added to the test dependency group so the serve `TestClient` suite actually runs.
- **bim**: new `bim doc migrate-layout` command finishes the migration promised by `bim doc audit`'s `legacy_layout_zettels` list — it moves each legacy flat-layout document zettel (`<vault>/<doc-subdir>/<basename>.md`) into its per-issuer subfolder (`<vault>/<doc-subdir>/<issuer-slug>/<basename>.md`), reading the issuer slug from the zettel's own `file-path` link. Dry-run by default (prints the plan, changes nothing); `--apply` performs the moves atomically (write per-issuer copy, then drop the legacy file). A zettel with unparseable frontmatter, a missing `file-path`, or a pre-existing target is skipped and reported — never partially migrated. After a successful apply, a re-run of `bim doc audit` shows those zettels are no longer legacy.
- **backup**: `--source PATH` / `--out PATH` override the single selected instance's source / out for a one-shot run (flag wins over config); requires exactly one instance selected via `--only`, and erroring via `console` when more than one is selected rather than silently picking one. With no override flags the run is byte-identical to before.
- **backup**: `--show-excludes <instance> --for <path>` prints, read-only (writing no archive), the instance's resolved global exclude set (already post-`excludes+` / `excludes-`) and the `.bkpignore` add / `!`-unignore rules effective under `<path>`, resolved with the same layering the archive walk uses. Without `--for` it prints the global set only and notes that path-dependent `.bkpignore` rules are omitted.
- **backup**: `tar-archive` gains an opt-in `engine: system-tar` input (default `python-tarfile`) that keeps file selection and `.bkpignore` scoping in Python but hands the exact include list to system `tar -T` for speed on large trees, preserving the `chmod 600` atomic-replace guarantee; a missing or failing `tar` falls back to the Python engine and notes the fallback in the step result. Default / unset engine is byte-identical to before.
- **backup**: new gem — a config-driven archiver that runs configured capabilities, mirroring sysup's pattern (own `config.py`, `runner.py`, `capabilities/`, `cli.py`, `default.yaml`) while sharing no code with it. Ships one `tar-archive` capability: it `os.walk`s a source tree, filters each path against a composed exclude set, and streams the survivors into a `chmod 600`, atomically-written (`tempfile` + `fsync` + `os.replace`) `.tar.gz`. git-src ships as a config instance reproducing the former `backup-git` script (`~/git/src` → timestamped `~/.local/backup/git-src-*.tar.gz`, same 32 excludes). Global excludes ship as a plain `excludes:` list and layer via `excludes+` / `excludes-` across gem → user → machine config; a per-repo `.bkpignore` (gitignore-style) adds a repo-local exclude with a bare line and cancels an inherited default with `!pattern`, both path-scoped to that file's subtree. CLI is `--only` / `--tag` / `--list` / `--dry-run` plus `buvis_options`; `--dry-run` reports the resolved out-path, file count, total bytes, and applied `.bkpignore` rules while writing nothing.
- **pybase**: config merge now supports list directives. A key suffixed `+` appends to its list-valued base key (order-preserving, dedup) and a key suffixed `-` removes from it, so a lower layer can extend or trim a shared list without re-listing it — e.g. `excludes+: [foo]`. Within one layer a plain `key` resets the list first, then same-layer `+`/`-` apply (append before remove, so removal wins). Directive keys are stripped from the merged result. `merge_configs` gains an optional `known_keys` set that warns when a directive targets an unknown base key (a cheap typo guard). A directive on a non-list key raises `ConfigurationError`.
- **sysup**: updaters are now defined in configuration (`buvis-sysup.yaml` in the buvis config stack), not code. Entries are a flat map keyed by name, deep-merged over a bundled default, so a machine can add, reorder, or disable (`enabled: false`) an updater without editing Python. A sibling `buvis-sysup.local.yaml` (never `dot add`ed) overrides shared values per machine. Each entry is either a `run` entry (a list of argv arrays, no shell) or a `use` entry naming a built-in capability (`helm-repo-update`, `nvim-mason`, `pip-outdated`, `sudo-prime`) with optional `with:` inputs. `sysup --list` prints the resolved plan for the host and `sysup --dry-run` shows what would run without running it.

### Changed

- **postup**: postup is now the portfolio-brief implementation of record — it supersedes the standalone `brief-portfolio` Claude skill (PRD 00070 cutover). A data-level parity gate (`dev/bin/parity_brief_portfolio.py` + `tests/tools/postup/test_parity.py`) proves postup's collector covers every per-repo signal field the skill's collector produces over the same gita-derived portfolio snapshot, and blocks the cutover if any field the skill emits is absent from postup; enrichment is compared structurally (a schema-valid `epics.json` exists) and narrative/epic content is excluded. The 2026-09-29 real-portfolio run recorded full coverage across all 25 collected repos. The skill's actual deletion is an owner action outside gems (documented in the PRD completion notes); postup's trend/diff history restarts fresh with no migration of the skill's history.
- **dot**: the diff pane's viewport math (hunk→line-offset map, index/line/selection clamping, and scroll-reveal target) is extracted into a pure `DiffLayout` model (`dot.tui.widgets.diff_layout`, no Textual dependency); `DiffView` is now a thin renderer that asks `DiffLayout` where things are and holds no inline offset arithmetic. Behaviour is unchanged — the coordinate math is now unit-tested without a TUI, covering every edge that previously shipped as a scroll/offset bug (headerless diff, single hunk, reveal past the last hunk, clamp at both ends, empty diff).
- **sysup**: the `mac`, `pip`, `nvim`, and `wsl` subcommands (and their `sys.platform` guards) are removed. `sysup` with no argument now runs every updater whose `when` guard matches the host, in order; `--only <names>` and `--tag <t>` narrow the run. With no user config the behaviour is unchanged — on macOS `sysup` runs the former `sysup mac` steps (brew → npm-check → pip → uv → helm → mise, mise last among the tool managers) and on Linux the former `sysup wsl` steps (apt → snap), now host-selected by each entry's `when` instead of a subcommand. The former standalone `sysup nvim` (headless Mason update) is also restored to the default plan as a cross-platform `use: nvim-mason` entry that runs after mise wherever nvim resolves.

### Removed

- **hello-world**: the sample `hello-world` tool is gone, and with it the `hello-world` console script and the `hello-world` optional-dependency extra (`pyfiglet`). New tools are scaffolded from `dev/bin/scaffold.py`, which never depended on it.
- **pidash**: the autopilot-dashboard TUI is retired from gems (tool, tests, docs page, console script, `pidash` extra and its membership in `all`, pytest marker). Its function moved to `tracon` in the buvis home repo, next to the autopilot state schema it reads; no gems-side replacement ships.
- **pybase**: the unused `UvAdapter` / `UvToolManager` uv adapter is removed (superseded by the updater subsystem); it had no production or out-of-repo consumers.
- **pybase**: the `configuration/examples` sample settings (`MusicSettings`, `PhotoSettings`) are removed; they were consumed only by their own tests.
- **pybase**: the dead `StringOperator` surface is pruned — `slugify`, `prepend`, `humanize`, `as_graphql_field_name`, and all word-level singularize/pluralize helpers had no production callers and are gone. The six live helpers (`collapse`, `shorten`, `underscore`, `as_note_field_name`, `camelize`, `replace_abbreviations`) are kept. The `suggest_tags` Ollama client moved out of `formatting` into `bim` (`bim/shared/suggest_tags.py`), its only consumer, so the bottom-layer formatting package no longer imports `console` or `urllib`.

### Fixed

- **dot** (and **pybase**): shell quoting now holds end to end. `ShellAdapter` (pybase) no longer runs `os.path.expandvars` over the whole command — expansion is confined to the registered alias body — so a `$VAR` inside a caller's `shlex.quote`d argument can no longer be expanded back inside its own quotes (which defeated quoting at every call site and allowed injection via a crafted filename such as `my$EVIL file`). `dot delete` now `shlex.quote`s its path in both the plaintext (`cfg rm`) and encrypted (`cfg secret remove -c`) branches, which were previously interpolated raw. Both `dot rm` and `dot delete` now pass `--` before the pathspec so a file named `-c`, `-f`, or `--force` is treated as a path, not a flag.
- **dot**: `dot`'s secret registration now also passes `--` before the path — `DotGitService.register_secret` / `unregister_secret` / `encrypt_and_stage` emit `cfg secret add -- <path>` / `cfg secret remove -- <path>` — so a secret whose filename begins with a dash (`-c`, `-f`) is treated as a pathspec by git-secret's option parser rather than as a flag. `encrypt_and_stage` (the `dot encrypt` path) additionally now `shlex.quote`s its path in both the `cfg secret add` and `cfg add <path>.secret` steps, which were previously interpolated raw. Completes the `--` guard started for `rm`/`delete`.
- **pybase**: `--config FILE` / `--config-dir DIR` now select both the settings source and the tool's own config plan. The `buvis_options` wrapper publishes the resolved selection on the Click context (additive — existing readers are untouched), and `ConfigurationLoader.find_config_files_ranked` accepts an explicit `config_path`. An explicit `--config FILE` is exclusive — it is the sole config layer and directory discovery is skipped, matching the settings resolver so a tool's plan and its settings resolve from the same single file (a discovered user config no longer leaks into the plan under `--config`).
- **backup**: `backup --config FILE` now runs the backup plan from FILE (and `--config-dir DIR` discovers it under DIR), instead of resolving `BackupSettings` from the selection while silently running the default plan.
- **sysup**: `sysup --config FILE` / `--config-dir DIR` now likewise select the updater plan, not just the settings, closing the same latent split.
- **backup**: the `system-tar` engine now passes the include list to `tar` NUL-delimited (`--null -T -`), so a filename containing a newline can no longer split into an extra line and inject an outside or absolute path into the archive. Both engines now produce identical member sets for such names.
- **backup**: `.bkpignore` rules now follow gitignore precedence — a descendant directory's rule overrides an ancestor's, so a repo that re-includes `target/` with `!target` can still exclude a nested `target/` again, and a later line within one `.bkpignore` beats an earlier one. Previously an ancestor un-ignore won permanently.
- **backup**: an unknown `tar-archive` `engine` value is now rejected with a clear error instead of silently falling back to the Python engine (so a typo like `system_tar` no longer looks like it succeeded).
- **backup**: a dry-run and a real run now report the same `total_bytes` (uncompressed input bytes); the compressed on-disk size appears only in the step message, no longer overloading the same field with two meanings.
- **backup**: the `system-tar` engine now `fsync`s its temporary archive before the atomic replace, matching the Python engine's durability guarantee.
- **backup**: malformed YAML, a merge/directive error, a missing required env var, or an unreadable / non-UTF-8 config file (bundled default or user config) now surfaces as a clean fatal error naming the file, instead of an uncaught traceback.
- **backup**: `--show-excludes --for <path>` no longer applies the source-root `.bkpignore` to a path outside the instance source; such a path now resolves to the global excludes only.
- **backup**: the bundled default config now expands `${HOME}` (it is loaded through the same environment-substituting loader as user config), so the zero-config `backup` no longer looks for a literal `${HOME}/git/src` and reports "source not found".
- **backup**: `backup` now exits non-zero when any archive step fails (missing source, invalid engine, permission error, or a caught archive exception), after still rendering every step — so cron and other automation no longer treat an incomplete backup as success.
- **backup**: an `out` path inside the backup `source` is now rejected before walking, so a repeated run can no longer embed the previous archive into the new one and grow recursively.
- **backup**: an unreadable directory in the source tree now fails the backup instead of being silently omitted from an otherwise "successful" archive (`os.walk` errors and per-file `stat` errors propagate to a failed step).
- **backup**: a `source` containing `.` or `..` is now normalized lexically before walking, so a path like `parent/child/..` can no longer produce unsafe `..`-prefixed archive member names.
- **backup**: a shared `config.yaml` / `buvis.yaml` carrying global fields (e.g. `debug`, `log_level`) no longer makes `backup` fail configuration validation — only backup's own top-level keys (`instances`, `excludes`) are read from the merged config, while backup-specific directives like `excludes+` still apply. A misspelled key in a backup-specific file (`buvis-backup*.yaml`, e.g. `instnaces:` or `exclude:`) is still rejected with a clear error rather than silently ignored.
- **backup**: directories are now archived as non-recursive members (the source root and every surviving subdirectory, including empty ones), matching the former `tar -C ... source`, so an empty directory — and an empty source tree's own top-level entry — no longer disappears on restore. The reported file count still counts only regular files.
- **backup**: symlinks are now archived as the link itself (not followed), matching the former `tar` backup, so restoring an archive preserves both file and directory links; directory symlinks are still not descended and their `.bkpignore` is not read.
- **backup**: `.bkpignore` handling now resolves symlinks and stays inside the source tree — a symlink inside the source pointing outside it can no longer cause `.bkpignore` files outside the source to be read and applied, whether via `--show-excludes --for`, a directory symlink encountered during the archive walk, or a symlinked `.bkpignore` file itself.
- **backup**: `--for` supplied without `--show-excludes` is now rejected instead of being silently ignored while a backup runs, so a read-only inspection attempt can no longer create an archive unexpectedly.
- **backup**: `--show-excludes` with an unknown instance (or an instance with no configured source) now exits non-zero instead of 0, so a typo is distinguishable from a successful inspection.
- **backup**: an unknown `--only` name now makes the run exit non-zero (valid names still run), so a mistyped selector can no longer let a scheduled backup silently do nothing; the `--source`/`--out` "exactly one instance" usage error also now exits non-zero.
- **backup**: `--show-excludes --for <path>` no longer reports `.bkpignore` rules from a directory the archive walk would prune (an excluded directory on the path), so introspection matches what the backup actually archives.

## [0.13.0] - 2026-08-17

### Added

- **pybase**: `atomic_write_text` / `atomic_write_bytes` — new public helpers in `buvis.pybase.filesystem` for crash-safe (tempfile + fsync + `os.replace`) writes.
- **bim**: `doc` gains a `claim_max_age_minutes` setting (default 60, a whole number of minutes, rejects zero or less). An ingest claim left behind by a run that died without cleaning up is treated as abandoned once it passes that age, so re-running the document proceeds instead of reporting it as a duplicate forever. The reclaim is a compare-and-delete that never removes a live claim another run legitimately took over in the meantime, and it tolerates a corrupt or unreadable stored `claimed_at` timestamp (including one stored as a BLOB) by treating the claim as abandoned instead of crashing the run.
- **bim**: `doc ingest` now recognises a resent copy of a document that is still awaiting triage review in `_triage/` as a duplicate, instead of re-running the whole pipeline on it. The duplicate sidecar and the recorded dedup entry name it as pending review rather than as an already-filed document.

### Changed

- **bim**: `serve` action and PATCH endpoints now answer with the command's own result envelope and a matching HTTP status — 200 when it succeeded, 422 when it failed — instead of always answering 200 with a hand-built `{"status": "error"}` body. Anything reading these endpoints sees the real outcome, including the warnings the old shape dropped.

### Security

- **bim**: `serve` confines every request-derived filesystem path to the configured vault and archive directories, so its API can no longer read, overwrite, delete, open, or import files outside them. Paths outside the vault are rejected with 403.
- **bim**: `serve` requires a per-run auth token (`X-Buvis-Token`) on its mutating and query-executing routes, and installs a Host allowlist so a web page cannot reach the default loopback-bound server by DNS rebinding. The WebUI sends the token automatically; read-only `GET` routes stay token-free.
- **bim**: `serve` no longer embeds the auth token in the page it serves when bound to a non-loopback host, so a LAN caller (or a DNS-rebinding page) can no longer read the token and gain write access; the token is printed to the operator's console instead.
- **dot**: `rm` now shell-quotes the filename instead of interpolating it raw, so a dotfile name containing a space, `;` or a backtick is passed through literally instead of running as shell. This is necessary but not yet sufficient: the shell adapter still expands `$VAR` and `${VAR}` after the quoting is applied, so a name containing one is still mis-handled — that half is not fixed here.

### Fixed

- **pybase**: config-file precedence is now correct — a tool-specific `buvis-<tool>.yaml` overrides the generic `buvis.yaml`/`config.yaml`, and `$BUVIS_CONFIG_DIR` overrides `~/.config/buvis`. The resolver previously reversed a mixed-order file list, silently inverting both precedences so the generic file won and the override directory lost. Only machines with more than one config file setting the same key were affected.
- **bim**: the WebUI now shows the real reason an action failed instead of reporting it as done — a failed archive, delete, format, sync, import, create, or open surfaces the server's own error text.
- **bim**: the WebUI now treats an error HTTP response as a failure even when its body claims success, so a save can no longer appear to succeed on a 4xx/5xx reply. It also announces a failed "open" to screen readers instead of showing the error only visually.
- **bim**: the TUI now reports a failed create, edit, archive, delete, or format as an error notification instead of showing nothing, or a success-looking message, when the command failed.
- **bim**: creating a note from the TUI now runs the same required-answer validation and default-filling as `bim create` does, so a blank required answer is rejected instead of producing a note with empty fields.
- **fctracker**: transactions are now rejected with a clear error when the CSV is not newest-first, instead of being silently processed in the wrong order and reporting wrong cost basis and rates. The error now names the offending row by the data row number as it appears in the file (header excluded, first data row = 1), instead of an internal reversed-list index that pointed at the wrong row.
- **fctracker**: an overdrawn account, a zero-amount withdrawal, a malformed amount cell, or a non-newest-first CSV now returns a friendly error naming the account, instead of crashing with a raw traceback (`balance`) or a blank/garbled cause (`transactions`). A malformed amount cell now names the offending value and a zero-amount cell says so explicitly, instead of both collapsing into the same generic message.
- **fctracker**: a structurally broken CSV — a ragged/short row, a missing `date`, `amount`, `rate`, or `description` column, or a malformed `rate` cell — now returns a friendly error naming the account, file, and offending row or column, instead of crashing with a raw `TypeError`/`KeyError` traceback. A malformed `rate` cell now names the offending value and says `rate`, instead of being reported as a malformed amount. A ragged row missing only its `rate` cell is now reported as a missing value rather than as a malformed one. A CSV with a UTF-8 BOM header is now read correctly instead of failing on a missing `date` column, and a non-UTF-8 file now names the file and says it is not valid UTF-8 instead of a bare codec message.
- **bim**: `serve` returns 404 instead of crashing with a 500 when its static directory has no `index.html`, and warns instead of silently dropping the auth token when the served page has no `</head>`.
- **bim**: `serve` answers a request whose auth-token header contains a non-ASCII character with the documented 401 instead of crashing into a 500 with a raw stack trace.
- **bim**: `serve` path confinement expands `~` in both the request path and the configured vault/archive directories, so a tilde-form directory no longer locks out every legitimate path with a 403.
- **bim**: `import` writes the imported note atomically, so an interrupted import (crash, kill, disk full) no longer truncates an existing note.
- **pybase**: atomic writes clean up their temp file when interrupted by Ctrl-C, no longer leak a file descriptor if the permission step fails, and no longer replace the real write error with a cleanup error.
- **zettel**: note saves are now atomic — the single write path behind `bim edit`, note creation, archive, the TUI, and the WebUI's action endpoint; an interrupted save no longer truncates the note.
- **bim**: `sync`, `format`, and the WebUI's PATCH endpoint now write notes atomically instead of each using their own bare write, so an interrupted write no longer truncates them.
- **pybase**: updater state is now written atomically, so an interrupted update can no longer leave the shared state JSON torn.
- **bim**: `doc promote` no longer overwrites an already-filed document and its zettel when a second document resolves to the same canonical filename — it files the newcomer under the next free name, and fails without writing anything if no free name is available.
- **bim**: `doc promote` reports a filesystem failure while picking the filed name (read-only vault, permissions, disk full) as a plain error message instead of crashing with a stack trace.
- **bim**: interrupting a `doc ingest` with Ctrl-C no longer parks the document permanently. The claim is released on every exit path, so a re-run proceeds instead of reporting the document as a duplicate that never gets filed.
- **bim**: a document filed through `doc` triage and then `doc promote` is now recognised as a duplicate when the same source arrives again (a re-download or re-export), instead of re-running the whole pipeline and filing a second archive copy under an incremented name.
- **dot**: `rm` on an encrypted (git-secret) file now only untracks it, matching the plain `rm --cached` path — it no longer also deletes the decrypted plaintext copy from disk. The plaintext keeps its `.gitignore` entry, so the surviving cleartext secret is not offered for staging by the next `dot add`, and the committed `<file>.secret` ciphertext is untracked too, so the file really does leave the repo. If untracking the ciphertext fails, the error now says the git-secret mapping was already changed and names the command that restores it, instead of leaving a blind retry to silently take the plaintext path.
- **dot**: the TUI now shows a changed git-secret file in its unstaged pane on first render, instead of only after a prior CLI `dot status` call has hidden it. A failure while hiding secrets no longer leaves the displayed status stale — the file panes still populate and the failure is surfaced in the status bar, where it stays visible until the next refresh instead of being buried by the next keystroke (#92).
- **pybase**: the updater now reports a re-exec failure after a successful upgrade and exits with status 1, instead of exiting 0 silently and leaving the user unaware the restart failed.
- **pybase**: a user-initiated `--update` upgrade is no longer killed after 120 seconds; it now runs for up to 30 minutes before being reported as timed out.
- **zettel**: `find_all` no longer silently drops a note that fails to parse — it returns the remaining notes and prints one warning naming the file(s) that failed. The Python fallback now isolates an unparseable note and reports it instead of crashing the whole scan, and the parse errors the Rust scanner already returned are no longer discarded by the caller.
- **pybase**: updater messages (`--update`, interactive upgrade) now print through the console adapter's styled success/failure/info output on stdout, instead of `click.echo`, some of it previously on stderr.

## [0.12.6] - 2026-08-06

### Security

- **deps**: bump `cryptography` 49.0.0 -> 50.0.0 (PYSEC-2026-3552), pulled in by `pdfminer.six`.

## [0.12.5] - 2026-08-06

### Fixed

- **gems**: publish a source distribution alongside the wheels, so package indexes that list versions from `.tar.gz` filenames (Artifactory mirrors, mise's `pipx` backend) can see new releases.

## [0.12.4] - 2026-08-02

### Added

- **morph**: `morph pdf2png` command — renders every page of a PDF into one tall stacked PNG (poppler `pdftoppm` + Pillow).

## [0.12.3] - 2026-07-19

### Fixed

- **sysup**: `sysup mac` no longer reports a failed helm step on machines with no helm repositories configured — an empty `helm repo list` now reports "no helm repos configured, skipping" instead of helm's "no repositories found" error.

## [0.12.2] - 2026-07-19

### Added

- **sysup**: `sysup mac` caches sudo credentials upfront (`sudo -v` plus a background refresh) so brew cask installs no longer stop for a password mid-run; the prompt now appears once, predictably, at the start.

## [0.12.1] - 2026-07-19

### Fixed

- **deps**: bump `cryptography`, `idna`, `msgpack`, `pillow`, `pip`, `pydantic-settings`, `soupsieve`, `starlette` to patched versions, closing 20 known CVEs flagged by `pip-audit`.
- **sysup**: `sysup nvim` no longer crashes with a raw traceback when a concurrent `mise upgrade` replaces the nvim binary mid-run — the path is re-resolved before each step and a vanished binary reports a failed step instead. Terminal escape sequences are also stripped from the mason timeout message.
- **sysup**: the pip step now upgrades every mise-managed Python (PATH `python3` as fallback) instead of sysup's own interpreter — under a mise pipx install that venv is uv-built and has no pip, so `sysup mac`/`sysup pip` always failed with "No module named pip". Interpreters without pip are reported and skipped.
- **sysup**: `sysup mac` runs `mise upgrade` last. Running it early deleted replaced tool version directories still referenced by the shell's PATH, making later steps falsely report `uv not found` / `helm not found`.

## [0.12.0] - 2026-05-11

### Added

- **pidash**: bundled hook runtime (``pidash hooks run <event>``) plus ``pidash hooks install``/``uninstall``/``status`` admin commands. Run ``pidash hooks install`` after ``pip install buvis-gems[pidash]`` to wire the autopilot dashboard hooks into ``~/.claude/settings.json`` in one step. Existing legacy entries (``python3 ~/.claude/hooks/<name>.py`` paths from the dotfiles repo) are detected and replaced during install, with unrelated hook entries preserved in place.
- **bim**: `bim doc audit` command — read-only walk of the Business folder reporting drift between filed PDFs and zettels. Checks per spec §9: filename canonical, issuer registered, doc-type valid, per-issuer zettel exists, OCR present, sha256 in state.db. Plus rule-engine checks: registry loadability, priority conflicts, freshness (90-day default). Writes a structured JSON report to `<state_dir>/audit/<iso-timestamp>.json`; the report's `legacy_layout_zettels` array is the input contract for the future migration command.

### Fixed

- **pidash**: `pidash hooks install` now fails with a clear error and leaves `settings.json` untouched when the existing `hooks` key is not a JSON object (array, string, or `null`). Previously it silently overwrote the value with `{}` and rewrote the file, which could discard the user's hook config.
- **pidash**: bundled hooks (`set-attention`, `clear-attention`, `update-tasks`, `sync-agent-return`) now write `dev/local/autopilot/state.json` atomically via tempfile + `os.replace`. Previously a hook killed mid-write (SIGKILL, disk full) could leave a truncated `state.json`, which is the source of truth for every subsequent hook and the dashboard. The session-file writer (`~/.pidash/sessions/{id}.json`) was already atomic.
- **pidash**: bundled session hooks (`mirror_to_session_dir`, `cleanup-session`) now reject a `session_id` containing an embedded null byte instead of propagating `ValueError` from `tempfile.mkstemp`. The existing `except OSError` did not catch `ValueError`, so a malformed hook input could crash the hook with a stack trace; it now no-ops silently like other invalid-input paths.
- **pidash**: `pidash hooks install`/`uninstall` legacy-entry detection now matches by basename equality (`Path(token).name in LEGACY_HOOK_FILENAMES`) rather than substring. A user-written script whose filename happens to suffix one of the five legacy names (e.g. `backup-set-pidash-attention.py`) is no longer falsely flagged and removed.
- **bim**: `bim doc audit` walker now resolves each candidate path and skips entries (files or directories) whose target lies outside `<business_root>` after symlink resolution. Without this, a symlinked issuer subdir could make the audit traverse and report PDFs from anywhere on disk; the audit is documented as read-only against the Business folder and that boundary is now enforced.
- **bim**: `bim doc audit` now surfaces OCR/hash adapter failures as `ocr_check_failed` / `hash_check_failed` findings instead of silently treating the offending PDF as clean. Previously, an unreadable PDF, permission error, or buggy OCR adapter would produce no finding and bump the clean count, hiding the real failure mode. Read errors now flow into both stdout (✘ row) and JSON `pdf_findings` so the operator sees them.
- **bim**: `bim doc promote` now refreshes `state.db rule_matches` for triage proposals that originated from a rule-engine match. The pipeline records the winning rule_id on the `TriageProposal` (`applied_rule_id` field), and promote writes a fresh `last_matched_at` timestamp during the write path. Previously, only the auto-filing path refreshed rule freshness, so any rule whose matches consistently went to triage would falsely trigger the audit's 90-day staleness warning. Pre-existing proposals without `applied_rule_id` (default null) skip the refresh and behave as before.
- **bim**: `bim doc promote` now uses the triage proposal's `ingested-at` date for the `doc-date` fallback when a document has no extracted date (previously used `date.today()`, which made the same logical document yield different `doc-date` values when promoted on a different day from when it was triaged). Pipeline+promote consistency now holds for date-less documents too.
- **bim**: rule-engine conflict detection now flags two same-priority same-partial-ness rules pinning any shared field (was: only `issuer_slug`). Two rules pinning different `doc_type`, `doc_currency`, etc., are now correctly routed to triage with `rule_conflict: <id1> vs <id2>` instead of one silently winning.
- **bim**: `bim doc audit` walker now tolerates per-directory `OSError` (e.g. `PermissionError`) on `iterdir()` and continues with sibling directories, instead of aborting the entire audit on the first unreadable subtree. One misconfigured folder no longer blocks the rest of the report.
- **bim**: `bim doc audit` stdout no longer prints `0 low OCR confidence` when the OCR-quality reader cannot expose a confidence value for any walked PDF. The production pdfminer-based reader always returns `None` confidence, so the old line falsely implied the check ran successfully and found nothing. The reporter now emits `low OCR confidence: not assessed (reader does not expose confidence)` when no PDF was assessable, and the existing `{n} low OCR confidence` line whenever at least one PDF returned a real confidence value.
- **bim**: `bim doc audit` stdout no longer renders the `Watcher: not configured` stub row. The watcher heartbeat row appears only in spec §10's illustrative sample output, not in the normative §9 audit table that PRD 00037 imports, so emitting a stub line for it added noise. Sections now correspond 1:1 to §9; a watcher row will be reintroduced when the watcher heartbeat is wired up.

### Changed

- **pidash**: ``pidash`` is now a Click group. The TUI is still the default (``pidash`` with no args); to pass a project path explicitly, use ``pidash --project-path <path>`` or ``pidash tui <path>``. The previous positional ``pidash <path>`` form is no longer accepted.
- **bim**: `bim doc audit` JSON report adds a `non_clean_pdf_count` field so consumers have an exact partition with `clean_pdf_count` (`clean + non_clean == walked`). The audit's stdout is unchanged. Documentation now states explicitly that `pdf_findings` is one-entry-per-finding (a PDF with multiple findings appears multiple times sharing `pdf_path`), not one-entry-per-PDF, eliminating the previous doc/impl drift that PRD 00036 consumers might trip over.
- **bim**: `bim doc audit` "No conflicts" check now detects overlapping match clauses per spec §9, not only pinned-constant disagreement. Two enabled rules at the same priority are flagged whenever their `match` clauses are not statically provably disjoint (only `email_from_domain` literal-list disjointness is currently decidable; regex/substring clauses are conservatively treated as potentially overlapping). Disagreeing pinned `extract` values continue to be surfaced in the finding detail to help authors locate the conflict.
- **bim**: `Classifier.classify`/`classify_with_model`/`classify_with_pinned` now take a `SourceMetadata` dataclass instead of a `dict[str, object]` for `source_metadata`. The pipeline builds source metadata in one place (`Pipeline._build_source_metadata`) and feeds it to both the rule engine and the classifier, eliminating the previous parallel `_build_source_metadata` (dict) + `_build_rule_source_metadata` (dataclass) builders that could drift if a new metadata field was added to only one. Public CLI behaviour is unchanged.
- **bim**: triage proposals now carry the LLM-generated `summary` from extraction in their `zettel_preview.summary` field, and `bim doc promote` threads that summary into the promoted zettel body. Documents promoted from triage now match the ingest-path body shape (summary paragraph between the H1 and the `## OCR text` callout). Existing proposals without a `summary` field load unchanged (defaults to `None`).
- **bim**: `bim doc` zettels embed the source-file link in `file-path` frontmatter as `"[Open file](file://...)"` instead of an `[Open PDF]` link in the body (file-type-agnostic). The internal `DocumentZettelFrontmatter.file_path` attribute keeps a raw absolute path; the Markdown-link wrapping happens only at YAML serialisation time. Existing zettels are not rewritten.
- **bim**: zettel `ingested-at` frontmatter is now serialised with PyYAML's default space-separated form (`2026-05-04 14:30:22+02:00`) instead of T-separated. Round-trips via `datetime.fromisoformat` on Python 3.11+. v1 zettels written before this change (T-separated) still parse correctly; existing zettels are not rewritten.
- **bim**: default `classifier.primary_model` is now `qwen3:30b-a3b` (was `qwen2.5:7b-instruct`) and `classifier.fallback_model` is now `qwen3:14b` (was `qwen2.5:14b-instruct`). Users running with the default config will need `ollama pull qwen3:30b-a3b` (and `qwen3:14b` for the fallback) before `bim doc ingest` passes health check; users with an explicit `classifier.primary_model`/`fallback_model` override in their bim config are unaffected.

### Removed

- **build**: dropped Python 3.10 support. `requires-python` is now `>=3.11,<4.0`. The motivating constraint was the `ingested-at` `fromisoformat` round-trip in zettels, which on 3.10 required a custom YAML dumper to emit the T-separated form. With 3.11+ as the floor, the dumper is gone and the writer uses `yaml.safe_dump` directly. Users on 3.10 should upgrade to 3.11+ before installing 0.12+.

## [0.11.1] - 2026-05-10

### Added

- **bim**: doc rule engine v1 — deterministic per-issuer extraction before LLM fallback. New `bim doc rules` subcommand group (`list`, `validate`, `test`, `backtest`) for authoring and verifying rules. Existing `issuers.yml` files without `rules:` blocks load unchanged; full-rule matches set `extraction_method: rule:<id>:v<n>` and skip both Ollama calls, partial-rule matches set `extraction_method: rule+llm:<id>:v<n>` and reduce the prompt scope.
- **bim**: `bim doc ingest` shows a Rich spinner with per-stage labels (running OCR → classifying document → extracting fields) when stdout is a TTY; stays silent in batch/piped runs
- **bim**: `bim doc ingest` extractor now receives a `Hints:` block containing the original filename and email subject when known; the LLM uses these to ground field values when OCR text is noisy or numbers span line breaks (downloaded invoices often carry the invoice number as the filename)
- **bim**: `doc.ocr.extra_args` config field passes any extra `ocrmypdf` flags verbatim into both the redo and full-OCR branches (e.g. `--clean`, `--remove-background`, `--tesseract-pagesegmode 6`); the user owns flag correctness, the pipeline schema stays small

### Changed

- **bim**: doc zettel frontmatter and body switched to v1 shape: kebab-case keys (`doc-type`, `ingested-at`, `file-path`, ...), single `issuer` field (no more `issuer_slug`/`issuer_display`; the slug is in the canonical filename and `tags`), required `title` field, ISO 8601 datetime `ingested-at` with offset, source-file link in `file-path` frontmatter, optional LLM-generated summary paragraph, and per-issuer vault subfolder (`<vault>/<doc-subdir>/<issuer-slug>/<basename>.md`) mirroring the business-folder layout. `bim doc promote` preserves the triage proposal's `ingested-at`, so the same logical document driven through ingest vs promote now yields equivalent frontmatter (modulo `extraction-method`).
- **bim**: `bim doc ingest` extractor system prompt now spells out date/amount/currency formatting rules with examples (15.11.2024 → 2024-11-15, "1 234,56" → 1234.56, Kč → CZK), names the OCR-noise reconstruction expectation, and distinguishes invoice issue date from payment due date

### Removed

- **bim**: doc zettel body no longer renders `**Date:**` and `**Amount:**` metadata lines (information already lives in frontmatter)

### Fixed

- **bim**: `bim doc rules validate` now rejects `issuers: []` (and other falsy non-mapping shapes such as `issuers: ""` or `issuers: 0`) with a friendly `CommandResult` error, instead of silently collapsing them to "no issuers" via a `... or {}` short-circuit before the type guard ran
- **bim**: `doc ingest` now runs the LLM extractor whenever the classifier produced a `doc_type`, even when the issuer is unknown or classifier confidence is below `triage_threshold`. Triage proposals previously emitted nulls for `number`, `date`, `amount`, `currency`, and `title` because extraction was short-circuited; now the human reviewer sees the model's field-level output (full or partial) instead of a wall of nulls
- **bim**: `doc ingest` extractor now returns whatever fields it successfully coerced when raising `IncompleteExtraction` for missing/unparseable required fields; the pipeline surfaces this partial result in the triage proposal so coerced fields aren't discarded just because one required field is missing
- **bim**: `doc ingest` triage proposals now pre-fill the issuer slug with the classifier's slugified guess (when the LLM returned a slug not in the registry) so the human reviewer has a starting point instead of a blank field; `register_issuer` still defaults to `false` so registration requires explicit confirmation
- **bim**: expand `~` on every user-provided path in `doc.paths` (state_dir, vault_root, business_root, inbox_*, issuers_file, originals_dir) so `bim doc ingest` and `bim doc promote` no longer fail with `FileNotFoundError: '~/...'` when the config uses tilde paths
- **bim**: `doc ingest` and `doc promote` route missing-file errors through buvis console instead of Click's default `Usage: ... Error: ...` formatting
- **morph**: `html2md` and `deblank` route missing-path errors through buvis console
- **puc**: `strip` routes missing-file errors through buvis console
- **sysup**: `sysup nvim` no longer misreports successful mason installs as failures when `mason-tool-installer.nvim`'s `ensure_installed` mixes lspconfig names (`bashls`, `lua_ls`, `dockerls`, …) with mason package names. The probe now subscribes to `mason-registry`'s `package:install:failed` event before `MasonToolsUpdateSync` instead of querying `ensure_installed` entries by raw name, so the resolved mason package names are checked. Also strips iTerm2 OSC user-var escapes injected around the probe sentinels by shell integration

## [0.11.0] - 2026-05-06

### Added

- **bim**: doc subsystem v1 — ingest pipeline, triage workflow, issuer registry, OCR + LLM via Ollama/qwen2.5

### Changed

- **bim**: `bim doc ingest --strict` / `bim doc promote --strict` exits 1 on pipeline failure for scripting; default still exits 0
- **bim**: `bim doc ingest` and `bim doc promote` retry transient classifier/extractor failures up to `classifier.max_retries` times against `classifier.primary_model`, then fall back once to `classifier.fallback_model`. Semantic failures (JSON parse errors, missing/uncoercible fields from the classifier; field-derivation failures from the extractor) and timeouts now short-circuit to triage on the first attempt, no longer consuming the retry budget.
- **bim**: `DocPaths.business_root` must be under `Path.home()`; misconfigured paths now fail loudly at settings load instead of silently writing malformed `~<absolute>` strings into zettel frontmatter

## [0.10.0] - 2026-04-14

### Added

- **all tools**: `--update` flag force-checks PyPI and upgrades if a newer buvis-gems release is available; prints status or "already up to date"

## [0.9.0] - 2026-04-14

### Added

- **dot**: revert hunk or selected lines from diff pane with `r` (#78)

### Fixed

- **dot**: scroll diff pane to reveal content past the last hunk; add `ctrl+d`/`ctrl+u` half-page, `pagedown`/`pageup`, `g` (top), `G` (bottom) bindings (#77)
- **sysup**: capture mason probe output from stderr so per-tool OK/FAIL/INCONCLUSIVE states are reported again (#86)
- **sysup**: read mason ensure_installed from lazy.nvim plugin spec so per-tool install failures are detected (#87)

## [0.8.7] - 2026-04-14

### Changed

- **sysup**: `sysup nvim` mason step now fails when individual mason tools fail to install, reporting the missing tool names and a tail of `mason.log` instead of silently returning success

## [0.8.6] - 2026-04-12

### Added

- **dot**: persist diff pane scroll position when switching between files

### Fixed

- **dot**: scroll TUI panes to keep selected item visible during navigation
- **pidash**: scroll TUI panels and sidebar when content overflows viewport

## [0.8.5] - 2026-04-10

### Fixed

- **updater**: preserve installed extras when auto-updating in `pip` or `uv pip` venvs. Previously the upgrade command ran `pip install --upgrade buvis-gems` without extras, which silently removed previously installed extras (e.g. `dot`) on every upgrade and left tools like `dot` erroring with `dot TUI requires the 'dot' extra`

## [0.8.4] - 2026-04-10

### Fixed

- **sysup**: `sysup nvim` no longer hangs until the mason step timeout when `mason-tool-installer.nvim` is lazy-loaded. Force-loads mason plugins via `Lazy load` and uses the synchronous `MasonToolsUpdateSync` command so the subprocess exits as soon as the update completes

### Changed

- **sysup**: raise `sysup nvim` mason step timeout from 300s to 600s to accommodate slow package mirrors and cold proxy caches

## [0.8.3] - 2026-04-10

### Fixed

- **updater**: resolve the new binary path via `mise where pipx:buvis-gems` before re-exec, so upgrades on mise-managed installs no longer fail with `ENOENT`
- **updater**: exit cleanly instead of continuing after a successful upgrade when re-exec fails, avoiding cascading import errors from a partially-replaced venv

## [0.8.2] - 2026-04-10

### Changed

- **updater**: run auto-update check on every invocation (including `--version`, `--help`, and other eager callbacks) via a `click.Command.parse_args` patch scoped to `buvis_options` commands
- **updater**: silent operation — all update events now land in `~/.config/buvis/updater.json` (cache + rolling 100-entry log) instead of stderr, so tool output is never disturbed

## [0.8.1] - 2026-04-09

### Fixed

- **updater**: detect mise-managed pipx installations for auto-update
- **cli**: add missing CRITICAL log level to --log-level option

## [0.8.0] - 2026-04-09

### Added

- **gems**: auto-update check on CLI startup with installer detection and re-exec

## [0.7.0] - 2026-04-08

### Added

- **config**: `--feedback` flag on all CLI tools to open browser-based feedback form

### Fixed

- **dot**: only highlight selected file and update diff in the focused TUI pane
- **dot**: show GPG passphrase prompt before pull decryption in CLI mode

## [0.6.1] - 2026-04-08

### Fixed

- **sysup**: report nvim update progress per step instead of waiting until all steps finish
- **sysup**: include captured output in mason timeout error message

## [0.6.0] - 2026-04-07

### Added

- **sysup**: `nvim` command to update neovim plugins, mason tools, and treesitter parsers headlessly

## [0.5.2] - 2026-04-04

### Fixed

- **dot**: scroll file list panes to keep selected file visible when list overflows

## [0.5.1] - 2026-04-01

### Changed

- **pidash**: redesign state schema - rename description to issue, add cycle/consensus/action/reason/status/research fields, replace done_prds with BatchInfo, show resolution counts and batch progress

### Fixed

- **dot**: remove console import from commands layer (commands return CommandResult, CLI handles output)

## [0.5.0] - 2026-04-01

### Added

- **pidash**: multi-session mode - `pidash` (no args) watches `~/.pidash/sessions/` and shows all active sessions in sidebar + detail layout
- **pidash**: session sidebar with project name, phase badge, attention indicator, stale/done dimming
- **pidash**: keyboard navigation (up/down) to switch between sessions
- **pidash**: stale session detection (5min threshold, dimmed in sidebar)
- **pidash**: `--cleanup` flag to remove session files older than 24h
- **pidash**: auto-cleanup of stale session files on multi-session startup
- **pidash**: doubt-review phase in pipeline (CATCHUP → PLANNING → WORKING → REVIEWING → DOUBT → DONE)
- **pidash**: dedicated Doubts panel for doubt review findings
- **pidash**: render `[C{n}]` cycle tags in magenta, `[DOUBT]` tags in cyan
- **pidash**: render `[D{n}]` decision tags in task panel
- **dot**: `delete` command for removing files from tracking and disk (handles git-secret cleanup)
- **dot**: TUI mode - interactive terminal UI for dotfiles management (`dot` or `dot tui`)
- **dot**: TUI colored diff preview with auto-update on cursor movement
- **dot**: TUI commit modal, gitignore modal, delete confirmation dialog
- **dot**: TUI push/pull/refresh keybindings (p/P/r)
- **dot**: TUI space key as stage/unstage toggle
- **dot**: TUI hunk-level staging/unstaging (enter on focused hunk in diff pane)
- **dot**: TUI line-select mode for fine-grained staging (v to enter, space to toggle lines, enter to stage)
- **dot**: TUI file browser for discovering untracked files (b key, browse directories with tracking status)
- **dot**: TUI secrets panel for git-secret management (S key, reveal/hide/register/unregister)
- **dot**: TUI quick encrypt from any view (e key, register file with git-secret)
- **dot**: TUI configurable theme via `BUVIS_DOT_THEME` env var
- **dot**: TUI confirm-quit dialog on unsaved changes
- **dot**: TUI unpushed/unpulled arrow indicators in status bar

### Changed

- **dot**: `rm` command now keeps file on disk (uses `--cached`), use `delete` to remove from disk

### Fixed

- **pidash**: correct STATE_DIR from `.local/autopilot` to `dev/local/autopilot`
- **pidash**: escape brackets in task names to prevent Rich markup swallowing
- **dot**: GPG passphrase prompt in TUI instead of blocking on pinentry
- **dot**: auto-configure fetch refspec for bare repo remote tracking
- **dot**: fall back to `origin/<branch>` when `@{u}` upstream not set
- **dot**: refresh widgets immediately after list updates
- **dev**: `release local` reliably restores pyproject.toml after build
- **dev**: extract changelog from CHANGELOG.md for release notes
- **ci**: bump requests for CVE-2026-25645, ignore unfixable pygments CVE

## [0.4.0] - 2026-03-22

### Added

- **pidash**: new Textual TUI dashboard for monitoring autopilot PRD cycle status
- **pidash**: attention overlay when Claude needs permission approval
- **pidash**: animated braille spinner for active phases, task list with status markers
- **dot**: report unpushed/unpulled commits in status
- **dot**: skip push when nothing to push, hint GPG on pull failure
- **dev**: `release local` for .devN test builds
- **dev**: automate pyproject.toml tool wiring for new tools
- **ci**: split test matrix into lib + per-tool jobs

### Changed

- **zettel**: flatten fixers/upgrades directory structure
- **config**: consolidate paths, source, generators into fewer modules
- **pybase**: move DirTree from shared library to muc (sole consumer)
- **fctracker**, **pinger**: return CommandResult on error instead of raising exceptions
- **console**: exit with code 1 in panic()
- **deps**: replace bincode with rmp-serde, bump cache version to 4
- **deps**: upgrade textual 3.7→8.1, vite 8, marked 17

### Fixed

- **fren**: decode RFC 2047 encoded EML headers before slugifying
- **fren**: slug lowercase and eml timestamp format
- **bim**: run svelte-kit sync before vite build
- **dot**: replace pexpect with subprocess.run in shell interact
- **dot**: stage .gitignore in encrypt to prevent plaintext staging
- **dot**: push when upstream unknown, add supports dirs
- **dot**: add untracked files when adding a directory
- **pybase**: return actual stderr on failure, discard stderr on success

## [0.3.2] - 2026-02-24

### Added

- **dot**: staged/unstaged status, unstage command, commit positional arg

## [0.3.1] - 2026-02-24

### Added

- **dot**: encrypt and run commands

### Fixed

- **dot**: show deleted/new/renamed files in status, add missing pull steps

## [0.3.0] - 2026-02-24

### Added

- **fren**: file renamer toolkit — slug, directorize, flatten, normalize commands
- **morph**: file conversion toolkit — html2md and deblank commands
- **netscan**: network scanner tool
- **puc**: photo utility collection tool
- **sysup**: system update tool
- **vuc**: video utility collection tool
- **muc**: cover command for duplicate cover cleanup
- **dot**: pull, commit, push commands
- **ci**: SLSA build provenance attestation and SBOM generation

### Changed

- **console**: extract report_result, require_import, validate_path helpers

### Fixed

- **fren**: narrow broad except in EML slug fallback
- **morph**: avoid unlinking before restore in deblank
- **ci**: downgrade upload/download-artifact to v4

## [0.2.3] - 2026-02-20

### Fixed

- **jira**: populate environment field on issue creation

## [0.2.2] - 2026-02-20

### Fixed

- **bim**: sync description from zettel to linked jira issue
- **rust**: preserve reference section order using IndexMap

## [0.2.1] - 2026-02-20

### Fixed

- **config**: skip world-writable check on Windows

## [0.2.0] - 2026-02-20

Initial release.

### Added

- **pybase**: shared library — adapters, configuration, filesystem, formatting utilities
- **zettel**: subsystem with domain logic, Jira integration, and Rust extension (PyO3) for YAML scanning
- **bim**: BUVIS InfoMesh CLI — query engine with expression language, multiple output formats (table, json, jsonl, html, pdf, tui, kanban), web dashboard (SvelteKit), create/edit/show/delete/archive/format/import/sync commands
- **dot**: dotfiles manager with status and add commands
- **fctracker**: foreign currency account tracker
- **hello_world**: sample script template
- **muc**: music collection tools
- **outlookctl**: Outlook CLI
- **pinger**: ICMP ping utilities
- **readerctl**: Readwise Reader CLI
- **zseq**: Zettelsequence utilities
- **zettel**: metadata cache for fast filtered queries, recurrence parsing, expand directive, subclass instantiation
- **config**: Pydantic-based settings with Click option generation
- **ci**: GitHub Actions with test matrix, coverage, ruff lint, mypy, dep audit, GitHub releases

[Unreleased]: https://github.com/buvis/gems/compare/gems-v0.21.0...HEAD
[0.21.0]: https://github.com/buvis/gems/compare/gems-v0.20.0...gems-v0.21.0
[0.20.0]: https://github.com/buvis/gems/compare/gems-v0.19.2...gems-v0.20.0
[0.19.2]: https://github.com/buvis/gems/compare/gems-v0.19.1...gems-v0.19.2
[0.19.1]: https://github.com/buvis/gems/compare/gems-v0.19.0...gems-v0.19.1
[0.19.0]: https://github.com/buvis/gems/compare/gems-v0.18.1...gems-v0.19.0
[0.18.1]: https://github.com/buvis/gems/compare/gems-v0.18.0...gems-v0.18.1
[0.18.0]: https://github.com/buvis/gems/compare/gems-v0.17.2...gems-v0.18.0
[0.17.2]: https://github.com/buvis/gems/compare/gems-v0.17.1...gems-v0.17.2
[0.17.1]: https://github.com/buvis/gems/compare/gems-v0.17.0...gems-v0.17.1
[0.17.0]: https://github.com/buvis/gems/compare/gems-v0.16.0...gems-v0.17.0
[0.16.0]: https://github.com/buvis/gems/compare/gems-v0.15.3...gems-v0.16.0
[0.15.3]: https://github.com/buvis/gems/compare/gems-v0.15.2...gems-v0.15.3
[0.15.2]: https://github.com/buvis/gems/compare/gems-v0.15.1...gems-v0.15.2
[0.15.1]: https://github.com/buvis/gems/compare/gems-v0.15.0...gems-v0.15.1
[0.15.0]: https://github.com/buvis/gems/compare/gems-v0.14.2...gems-v0.15.0
[0.14.2]: https://github.com/buvis/gems/compare/gems-v0.14.1...gems-v0.14.2
[0.14.1]: https://github.com/buvis/gems/compare/gems-v0.14.0...gems-v0.14.1
[0.14.0]: https://github.com/buvis/gems/compare/gems-v0.13.0...gems-v0.14.0
[0.13.0]: https://github.com/buvis/gems/compare/gems-v0.12.6...gems-v0.13.0
[0.12.6]: https://github.com/buvis/gems/compare/gems-v0.12.5...gems-v0.12.6
[0.12.5]: https://github.com/buvis/gems/compare/gems-v0.12.4...gems-v0.12.5
[0.12.4]: https://github.com/buvis/gems/compare/gems-v0.12.3...gems-v0.12.4
[0.12.3]: https://github.com/buvis/gems/compare/gems-v0.12.2...gems-v0.12.3
[0.12.2]: https://github.com/buvis/gems/compare/gems-v0.12.1...gems-v0.12.2
[0.12.1]: https://github.com/buvis/gems/compare/gems-v0.12.0...gems-v0.12.1
[0.12.0]: https://github.com/buvis/gems/compare/gems-v0.11.1...gems-v0.12.0
[0.11.1]: https://github.com/buvis/gems/compare/gems-v0.11.0...gems-v0.11.1
[0.11.0]: https://github.com/buvis/gems/compare/gems-v0.10.0...gems-v0.11.0
[0.10.0]: https://github.com/buvis/gems/compare/gems-v0.9.0...gems-v0.10.0
[0.9.0]: https://github.com/buvis/gems/compare/gems-v0.8.7...gems-v0.9.0
[0.8.7]: https://github.com/buvis/gems/compare/gems-v0.8.6...gems-v0.8.7
[0.8.6]: https://github.com/buvis/gems/compare/gems-v0.8.5...gems-v0.8.6
[0.8.5]: https://github.com/buvis/gems/compare/gems-v0.8.4...gems-v0.8.5
[0.8.4]: https://github.com/buvis/gems/compare/gems-v0.8.3...gems-v0.8.4
[0.8.3]: https://github.com/buvis/gems/compare/gems-v0.8.2...gems-v0.8.3
[0.8.2]: https://github.com/buvis/gems/compare/gems-v0.8.1...gems-v0.8.2
[0.8.1]: https://github.com/buvis/gems/compare/gems-v0.8.0...gems-v0.8.1
[0.8.0]: https://github.com/buvis/gems/compare/gems-v0.7.0...gems-v0.8.0
[0.7.0]: https://github.com/buvis/gems/compare/gems-v0.6.1...gems-v0.7.0
[0.6.1]: https://github.com/buvis/gems/compare/gems-v0.6.0...gems-v0.6.1
[0.6.0]: https://github.com/buvis/gems/compare/gems-v0.5.2...gems-v0.6.0
[0.5.2]: https://github.com/buvis/gems/compare/gems-v0.5.1...gems-v0.5.2
[0.5.1]: https://github.com/buvis/gems/compare/gems-v0.5.0...gems-v0.5.1
[0.5.0]: https://github.com/buvis/gems/compare/gems-v0.4.0...gems-v0.5.0
[0.4.0]: https://github.com/buvis/gems/compare/gems-v0.3.2...gems-v0.4.0
[0.3.2]: https://github.com/buvis/gems/compare/gems-v0.3.1...gems-v0.3.2
[0.3.1]: https://github.com/buvis/gems/compare/gems-v0.3.0...gems-v0.3.1
[0.3.0]: https://github.com/buvis/gems/compare/gems-v0.2.3...gems-v0.3.0
[0.2.3]: https://github.com/buvis/gems/compare/gems-v0.2.2...gems-v0.2.3
[0.2.2]: https://github.com/buvis/gems/compare/gems-v0.2.1...gems-v0.2.2
[0.2.1]: https://github.com/buvis/gems/compare/gems-v0.2.0...gems-v0.2.1
[0.2.0]: https://github.com/buvis/gems/releases/tag/gems-v0.2.0
