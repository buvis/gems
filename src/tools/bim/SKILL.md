---
name: bim
description: "Use when reading, searching, creating, editing, or archiving notes in a BUVIS InfoMesh (BIM) vault or zettelkasten, or when asked how the vault is organised. Triggers on \"bim\", \"zettel\", \"query the vault\", \"bim create\", \"archive this note\"."
---

# bim

`bim` manages a zettelkasten of Markdown notes with YAML frontmatter. Notes live
in one directory (default `~/bim/notes/`), archived notes in another (default
`~/Documents/reference/40-archives/`). A note bim creates carries `id` (14
digits, `YYYYMMDDHHMMSS`), `title`, `date`, `tags`, `type`, `publish` and
`processed`, then a `# Title` heading and sections. bim assigns `id` and
`date` itself.
When the notes live in a BIM vault, read "The BIM vault" at the end before you
touch anything.

The notes are private. Their content (notes, inbox, daily notes, archives,
tags, titles, query and search results) must not reach your session without
the user's explicit approval. Read only what the user asked you to read, and
only that. Ask before any other read: tag lookups, duplicate checks, parent
notes, the vault's own docs, or background context. Creating a note needs no
approval; the `--json` report holds only paths and metadata.

One exception: inside `<path_zettelkasten>/<tiromex_folder>/` (default
`notes/tiromex/`) an agent may read and write without asking. That folder holds
the agent-maintained concept notes described in "Tiromex" below. The rule above
still holds for every note outside it.

## Learn the installed CLI

The installed binary is the authority for syntax:

```bash
bim --help
bim <command> --help
bim create -l      # bundled and user templates
bim query -l       # saved queries and their paths
```

Both directories come from settings: `path_zettelkasten` and `path_archive` in
`~/.config/buvis/buvis-bim.yaml`, the environment variables
`BUVIS_BIM_PATH_ZETTELKASTEN` and `BUVIS_BIM_PATH_ARCHIVE`, or `bim --config FILE`.
To experiment, point `BUVIS_BIM_PATH_ZETTELKASTEN` at a scratch directory. Never
test against the real notes.

## Select notes

`show`, `edit`, `format`, `archive`, `delete` and `sync` take note paths, or a
query in their place: `-Q NAME` runs a saved query, `-q 'YAML'` an inline one.
A query is a YAML spec with `filter`, `columns`, `sort` and `output`:

```bash
bim query -q '{filter: {field: type, op: eq, value: project}, columns: [{field: id}, {field: title}], output: {format: json}}'
bim query -Q recent
bim show -q '{filter: {field: title, op: contains, value: cache}}'
```

Use `output: {format: json}` or `jsonl` when you parse the result; `table` is
for humans. Saved queries include `recent`, `inbox`, `unprocessed`, `contacts`,
`active_projects` and `all_open_tasks`. Filter operators, calculated columns and
lookups: https://github.com/buvis/gems/blob/master/docs/source/bim-query-examples.md

## Read

`bim show PATH` prints the note as stored, frontmatter included.

## Create

```bash
bim create -t note --title "Why caches lie" --tags "cache,debugging" --json
bim create -t note --title "Meeting takeaways" --body-file takeaways.md --json
bim create -t note --source ~/bim/inbox/draft.md --json      # title from the file name; file moves to .trash/
bim create -t project --title "Redesign homepage" -a deliverable=enhancement -a ticket=SR-1 --json
bim create -t contact --title "ada lovelace" -a email=ada@example.com --json   # notes/contact/ada-lovelace.md, tag person
bim create -t book --title "Dune" --json                                         # notes/book/dune.md, tag book
bim create -t meeting-minutes --title "Weekly sync" -a location=teams --body-file log.md --json
bim create -t youtube --title "Talk title" -a video=https://youtu.be/dQw4w9WgXcQ --json
bim create -t illustrated-note --title "Sketch" --json
bim create -t problem-resolution-report --title "Outage" --json
bim create -t article --title "Why caches lie" -a web=https://example.com/post --body-file original.md --summary-file facts.md --json
```

Always pass `-t` plus `--title` or `--source`; a bare `bim create` opens an
interactive TUI. Prefer `--json`: it prints one object with `id`, `type`,
`title`, `tags`, `path`, `relative_path` and `wikilink` (paste the `wikilink`
into other notes), and on failure `{"error": "<reason>"}` with exit 1. Run
with `--dry-run` first to see the rendered note in `content` without writing
anything. A failed create normally writes nothing. A filesystem failure while
inspecting a reserved filename can leave an empty file; ask the user before you
inspect the destination or retry. An error starting with `note saved at` means the note exists,
so do not retry. When the
JSON has `errors`, the note exists but a follow-up step (moving the source to
`.trash/`) failed.

- `--body-file PATH` (`-` for stdin) appends Markdown to the template's body
  section: after the H1 for notes, under `## Solution` for projects, `## Log`
  for meetings, `## Notes` for youtube and `## Gather information` for PRRs.
  `--source PATH` converts a file from `<vault>/inbox/`: its frontmatter is
  dropped, its name is the default title, and it moves to `.trash/` once the
  note is written. Never combine the two.
- `-a key=value` answers a template question; a missing required answer fails
  with `Missing required answer: <key>`.
- Tags: comma-separated, `#` optional, lowercased, deduplicated. Use letters,
  digits, `-` and `_`, and `/` to nest; a tag with spaces or only digits fails.
  `person` and `book` belong to contacts and books, are added automatically
  and are rejected on any other template.
- The id is the UTC digits of `date`. Seconds `60` to `99` mark notes created
  in the same second. A create never waits.
- Every create logs the note under `## Log` in today's daily note
  (`path_daily`, default `~/bim/notes/calendar/daily/`; never created, a
  missing note is reported as `skipped`) and wikilinks the first mention of
  each person from `notes/contact/` in the body: title, multi-word aliases
  and `Last, First`, case- and diacritic-insensitive, never inside code,
  links or URLs, never one-word names or names two contacts share. The JSON
  reports `daily_log` and `linked_contacts`; mention both to the user. Pass
  `--no-link-contacts` for an exact copy that must stay verbatim and
  `--no-daily-log` when the note should not appear in the daily log. When a
  sender's full name is known but was not linked, write it in full in the body.

Articles (published prose to read and keep: a post, an announcement, a
newsletter) are a pair: `-t article` stores the original (`--body-file` or
`--source`, frontmatter dropped) as `articles/<YYYY>/<YYYYMM>00/<title>.md` in
the git mirror root named by `mirror_articles_root` (default `git`), commits
only that file as `bim <bim@localhost>` (never pushed), and writes a `note`
with the `--summary-file` core facts whose backmatter has
`article:: mirror:<root>/articles/...` and `web::`. Keep the article's own
title with its casing: it names the original's file. Leave the H1 out of both
files. The JSON has `archive.path`, `archive.citation` and `archive.commit`
(`content` instead of `commit` on a dry run); report the path with the
`wikilink`. When the mirror root is not on this host the create fails with
`set mirrors.<name> in ~/.local/.config/buvis/buvis-bim.yaml`: tell the user,
do not set it yourself. When the commit fails, the note and the original are
both removed. `path_articles` is legacy: only `bim migrate-articles` reads it.

`bim migrate-articles --dry-run` reports how the originals in `path_articles`
(or `--from PATH`) would move into the mirror and which `article::` lines
would change; it writes nothing. Run the real `bim migrate-articles` only when
the user asks: it commits in the mirror and the vault and deletes the
originals it moved. It keeps an original, with a `kept <path>: <reason>`
line, when anything may still link to it. Report the first output line and
every `kept`, `skipped` and `unmatched` line to the user.

Never write into the mirror folders `clippings/`, `pocket/`, `readwise/` or
`readwise-unofficial/`: their exporters own them.

Bundled templates and their answers:

- `note`, and the plain kinds `definition`, `how-to`, `list`, `procedure`,
  `quote`, `recipe`, `snippet`, `cheatsheet`, `course`, `wiki-article`: no
  answers.
- `article`: `web` (optional source URL); needs `--summary-file` and the
  original text through `--body-file` or `--source`.
- `project`: `deliverable` (`fix`, `enhancement`, `support`; required) and
  `ticket` (optional). The note links a resources folder
  `<path_projects>/<id>-<slug>` (`path_projects` defaults to
  `~/Documents/reference/10-projects/`); when that root is missing the JSON
  carries a `warnings` entry and the note is still written.
- `contact`: full name as `--title` (every word is capitalised); optional
  `company`, `job-title`, `email`. Written to `notes/contact/<slug>.md`.
- `book`: the title as printed on the cover. Written to `notes/book/<slug>.md`.
- `meeting-minutes`: `location` (`webex`, `teams`, `phone`, `face to face`;
  required) and `organizer`. Give only the subject as `--title`; the note is
  titled `YYYY-MM-DD | <Subject> meeting minutes`.
- `youtube`: `video` (URL or 11-character id; required).
- `illustrated-note`, `problem-resolution-report`: no answers.

A contact or book whose slug already exists fails with `Zettel already
exists`; tell the user the note exists (open it only if they approve)
instead of retrying with another title. A
YAML file in `~/.config/buvis/templates/` with the same `name` overrides a
bundled template.

## Edit metadata

```bash
bim edit PATH --title "Better title"
bim edit PATH --tags "a,b" --processed
bim edit PATH -s "priority=high"
bim edit -q '{filter: {field: type, op: eq, value: note}}' --processed
```

Without a change flag `bim edit PATH` opens a TUI. Edit the body with your file
tools, then run `bim format PATH` to normalise frontmatter and spacing;
`bim format PATH -d` shows the diff first. Both keep tags in place and in
order, and keep the keys after `processed` in the note's own order.

## Import

`bim import FILE --tags "a,b"` copies a Markdown note into the zettelkasten as
`<id>.md`, normalised. The file needs an `id` in its frontmatter; otherwise it
is skipped with a warning. `--force` overwrites an existing target and
`--remove-original` deletes the source. Any flag makes the run non-interactive;
a bare `bim import FILE` prompts.

## Archive, delete, sync

- `bim archive PATH` marks the note processed and moves it to the archive
  directory; `--undo` moves it back.
- `bim delete PATH` is permanent. Prefer `archive`. `--force` skips the
  confirmation; without it a prompt waits for a human.
- `bim sync -t jira PATH` synchronises a project note with Jira using the
  `adapters.jira` settings.

`bim serve` starts the web dashboard and `bim doc` is the document ingestion
pipeline; both have their own `--help`.

## Tiromex

Tiromex is the concept-note folder `<path_zettelkasten>/<tiromex_folder>/`
(default `notes/tiromex/`; setting `tiromex_folder`). Its notes are bim notes
with extra frontmatter, so `bim show`, `bim query` and `bim format` read them.

```bash
bim tx new --title "Knowledge is justified belief" --concept-type thesis   # prints the new path only
bim tx validate            # exit 1 with "<path>: [rule] message" lines; --json for a report
bim tx export-claims       # claim index as JSON on stdout; --out FILE writes it outside the vault
bim tx status              # counts, links, prune candidates, git, maintenance
bim tx ingest [PATH] [--backend NAME] [--max-sources N] [--timeout SECONDS] [--dry-run]
bim tx maintain [--dry-run] # lifecycle and assent transitions, index sync, prune report
bim tx schedule install [--at HH:MM] | status | uninstall   # daily ingest, then maintain
```

- `bim tx maintain` lints the folder (findings are warnings, not failures),
  moves `lifecycle` (`fleeting` to `literature` to `evergreen`) and `assent`
  (`tentative` to `accepted`) when the graph supports it, and rewrites each
  index note's members block to match the concepts whose `parent` names it.
  Each change is its own commit under the tx git identity. A run with commits
  adds one `tx-run` journal note under `<tiromex>/runs/`. Each finished run
  that is not a dry run records `last_maintain`. When another tx run holds the
  lock, maintain prints `nothing done` and exits 0.
- Pruning is off by default (`tx.pruning_enabled: false`): maintain then only
  lists `candidate:` lines. A candidate is a `fleeting` concept note, not
  `rejected`, without `delivered-as`, with no relations, no corroborating
  source besides its own, and an `updated` (else `date`) value older than
  `tx.prune_window_days` (default 365). A link from any Markdown file in the
  vault work tree, other than the tiromex concept and index notes, protects
  it from pruning.
- `bim tx maintain --dry-run` writes nothing. It lists the transitions, the
  index changes and the prune candidates. Use it first.
- `bim tx schedule install` installs a recurring job on the host: a launchd
  agent on macOS, a crontab block on Linux. Do not run it unless the user asks.
  It refuses to overwrite a job it does not own or that was edited by hand, and
  `uninstall` removes only what it installed. A `command` backend needs
  `unattended: true`, else install fails before it changes anything.

- `bim tx ingest` turns mirror files (`*.md` under the `mirrors` roots of this
  host) into concept notes through an LLM backend. It takes files sorted by
  root, then path. It leaves a file alone until it is unchanged for
  `tx.mirror_settle_minutes` (default 10), and takes at most
  `tx.max_sources_per_run` files (`--max-sources`); the rest wait for the next
  run. `--timeout` sets the backend seconds per source
  (`tx.source_timeout_seconds`).
- An explicit `PATH` must be a file under a configured mirror root, else exit
  1. bim reads it in place and never copies it. `PATH` skips the settle window
  and the cap.
- A file whose content moved to a new path is a move: bim repoints the
  `source::` citations by hash, with no LLM call. A changed source edits only
  its own notes (the notes that cite it). Each source gets one commit under
  the tx git identity (`tx.git_identity_name`, `tx.git_identity_email`).
- bim never edits a note that another writer changed. It skips it and
  journals `skipped changed file: <path> (<why>)`.
- Each run with work writes one `tx-run` journal note under
  `<tiromex>/runs/`. A failed source exits 1 with `<n> source(s) failed`.
- `--dry-run` lists `would ingest`, `move`, `settling`, `deferred` and
  `ambiguous` lines and writes nothing. Use it first.
- One run at a time per vault: a second run warns
  `another bim tx run holds the lock: <path>`, does nothing and exits 0.
- Backend: `--backend`, else `tx.backend` (default `claude`). Other names come
  from the `llm:` map. A `command` backend needs `unattended: true`.
- State: `$XDG_STATE_HOME/bim/tx/sources-<digest>.json` (else
  `~/.local/state/bim/tx/`) holds the hash of each ingested file. To restore
  it, delete it and run `bim tx ingest`: cited sources re-ingest as changed
  and edit their own notes, with no duplicate notes.
- `bim tx status` adds a line
  `sources: <p> pending, <s> settling, <m> moves, <a> ambiguous`
  (or `sources: no mirror roots configured`).

- `bim tx new` takes `--type` (`note`, `definition`, `procedure`, `cheatsheet`,
  `snippet`, `course`, `ai-prompt`; default `note`) and `--concept-type`. It
  refuses an invalid note with `[rule]` ids and writes nothing.
- A concept note carries `concept-type` (`thesis`, `argument`, `aporia`,
  `question`, `example`, `observation`), `assent` (`accepted`, `tentative`,
  `rejected`, `unknown`) and `lifecycle` (`fleeting`, `literature`,
  `evergreen`). A new concept note starts `tentative` and `fleeting`.
- `claims` is a list of 1 to 3 mappings with `id` and `statement`. `thesis`,
  `argument` and `observation` need claims; `aporia` holds none.
- `doubts` is a list of mappings with `mode`, `claim` and `rationale`. `mode` is
  `disagreement`, `regress`, `context-relative`, `assumption` or `circular`. A
  `disagreement` doubt may carry `target: {to: notes/tiromex/<id>.md, claim: c1}`.
- The body has exactly one H1 equal to `title`, at least one line under it, and
  at most 60 non-blank lines (`tx.max_zettel_body_lines`).
- Relations are backmatter lines, one line per key; several targets share the
  line, joined with `, `:
  `- supports:: [[notes/tiromex/<id>|Title]], [[notes/tiromex/<id>|Other]]`.
  Keys: `supports`, `contradicts`, `exemplifies`, `supersedes`, `defines`,
  `analogous-to`, `causes`, `requires`, `broader-than`, `narrower-than`. Every
  link has a title and no `.md`. `requires`, `broader-than` and
  `narrower-than` may not form a cycle.
- Each concept note links its index note with `- parent:: [[notes/tiromex/<id>|§ Title]]`.
  An index note has `type: index`, a title that starts with `§ `, and at most
  one members block between `<!-- tx:members -->` and `<!-- /tx:members -->`.
- `source` values start with `mirror:<root>/` and a relative path.
  `bim tx validate` fails a source that escapes its root (`source-escape`) and
  only notes a root that is not on this host or a missing file; those two
  never fail the run.
- A conflict between claims resolves into one of three shapes: aporia (neither
  side wins: `disagreement` doubts on both notes, optionally an `aporia` note),
  refine (the new claim qualifies the old one: `narrower-than`), or supersede
  (the new claim replaces the old one: `supersedes`, and the old note moves to
  `assent: rejected`).
- Run `bim tx validate` after each change and fix every reported rule.
  `bim tx new`, `validate`, `export-claims` and `ingest` warn on stderr when
  maintenance is overdue.

## Rules

- Never run `bim create`, `bim edit PATH` or `bim import FILE` without flags in
  automation: they open a TUI or a prompt and hang.
- Do not invent ids and do not edit `id` or `date` by hand.
- Delete only when the user asked for deletion; archive otherwise.
- Write procedures, how-tos, and any other instructions in Simplified Technical
  English (ASD-STE100): one instruction per sentence, imperative mood, present
  tense, at most 20 words per sentence, one word for one meaning, no idioms.
  State the expected result of a step when the reader needs it to continue.
- Every note command exits 1 on failure. Human-facing lines are prefixed with
  status markers such as `✓` and `✘`; with `--json` read the `error` key.

## The BIM vault

A BIM vault is an Obsidian vault that blends GTD, Zettelkasten and PARA. Its
root is the parent of `path_zettelkasten` (default `~/bim/`). The vault
documents itself in `notes/system/` (start at `notes/system/index.md`, after
the user approves that read). Work without Obsidian running.

### Layout

| Path | Holds | Rules |
|------|-------|-------|
| `inbox/` | Raw material: any file name, rarely frontmatter. Obsidian and automations (`inbox/automated/`) put new files here. | Read an item only when the user asks you to process it. Processing turns an item into notes and then moves it to `.trash/`; `bim create --source` does both when the note keeps the item's text. |
| `notes/` | `<id>.md` zettels, `contact/<slug>.md`, `book/<slug>.md`, `documents/` (`bim doc`), `kanban/` (Kanban plugin boards), `index.md`, `.base` files (Obsidian Bases) | See "Note anatomy". |
| `notes/calendar/` | `daily/YYYY-MM-DD.md`, `weekly/YYYY-Www.md` | Obsidian creates these; never create them. Append to a daily `## Log` only when asked; `bim create` logs its own notes. |
| `notes/system/` | System docs, `templates/` (Templater `.tpl`), `scripts/` | Read-only unless asked. |
| `resources/<category>/` | Assets: `book-cover/`, `contact-picture/`, `notes-attachments/` (Obsidian's attachment folder), `screenshots/`, `icon/`, `media-lib/`, and topic folders | Put a new asset in the matching category and link it from a note. Leave `media-lib/` alone. |
| `.obsidian/` | App and plugin config | Never edit. |
| `.trash/` | Obsidian's local trash | Move files here instead of deleting them. |

PARA reference material lives outside the vault, in
`~/Documents/reference/{10-projects,20-areas,30-resources,40-archives}`.
`path_projects`, `path_archive` and `path_articles` point into it. Notes never
go there.

### Note anatomy

```markdown
---
id: 20260105093012
title: Sourdough starter care
date: 2026-01-05T09:30:12+01:00
tags: [cooking, bread]
type: note
publish: false
processed: false
---

# Sourdough starter care

Body in Markdown.

---

- parent:: [[notes/20251220181544|§ Baking]]
- web:: [Starter basics](https://example.com/starter)
```

- The file name is the `id` and never changes. A rare variant carries a
  suffix (`<id>_a.md`); prefer a new note. Hub and table-of-contents notes may
  be named `<slug>.hub.md` or `<slug>.toc.md`; they still carry an `id`.
- One note, one idea: split a note that grows unrelated sections. The title
  stands alone, like a line in an index.
- Every note has `id`, `title`, `date` and `type`. Keys are lowercase with
  dashes; quote a value only when YAML needs it (a colon); booleans are
  `true` and `false`.
- The H1 matches `title` exactly. Older problem resolution reports prefix it
  with `PRR: `. Index (MOC) titles start with `§`.
- Tools write `publish: false` and `processed: false` only; the owner flips
  them after review.
- Tags: three to five (more than seven is a smell), kebab-case, nested broad
  to narrow with `/` (`lang/rust`), `tags: []` when there are none. Reuse
  existing tags when the user approves looking them up. They are a flow list before `type`, in the order written, as
  above; some older notes use a block list.
- Backmatter is everything after the last `---`: Dataview fields written as
  `- key:: value`, where the value is text, a URL, a Markdown link or a
  wikilink. bim omits the rule when the backmatter is empty. Common keys:
  `parent`, `project`, `ticket`, `sr`, `us`, `psd`, `web`, `teams`, `article`,
  `book`, `referral`, `twitter`, `intranet`, `repo`, `shop`. Put Microsoft
  Teams URLs in `teams::`, never `web::`. A note that comes from a web page
  keeps the URL in `web::`, not only in the body. Keep every key you do not
  recognise when you rewrite a note.
- `type` is a closed vocabulary: the bundled templates plus `configuration`,
  `customizing`, `project-tracker`, `tracker`, `index`, `toc`, `ai-prompt`,
  `budget`, `meter-reading`, `itinerary`, `poem`, `joke` and `application`
  (older reports use `problem-resolution`). When unsure, use `note`; never
  invent a type. Some older notes carry one-off types; report an unknown
  type, do not coerce it.

Type-specific frontmatter:

- `project`: `completed`, `deliverable`, `resources`.
- `meeting-minutes`: `location`, `start` and `end` (`HH:mm`), `organizer`,
  `attendees` (list), `summary`.
- `contact`: `contact-type` (comma-separated: `person`, `colleague`, `author`,
  `schoolmate`, `friend`, `family`, `business`), `summary`, `company`,
  `job-title`, `email`; rarely `birthday`, `location`, `socials`.
- `book`: `summary`, `author`, `last-read` (`9999-12-31` means unread).
- YouTube note: `origin: youtube`, `source` (watch URL), `author`, `summary`.
- `snippet`: `language` (the fence language). `course`: `provider`, `length`,
  `status`.

Body shapes:

| Type | Body |
|------|------|
| `note` | A short essay or structured explainer. |
| `definition` | One term in one or two paragraphs, then an optional `## Example`. Longer explanations are a `note`. |
| `procedure` | One numbered list; sub-steps are nested numbered lists; prose between steps stays short. Written in Simplified Technical English (see "Rules"). |
| `wiki-article` | One setting, tweak or trick in two to ten lines, plus at most one code block. Grown past that, it becomes a `note` or a `procedure`. |
| `cheatsheet` | Bullets or a table, no long paragraphs. |
| `list` | A short lead-in, then bullets; sub-headings group the items. |
| `snippet` | One code block with one or two lines above it. |
| `recipe` | Ingredients, then steps. |
| `project` | `## Description` (why the project exists, rarely revised), `## Log` (the working record, newest on top), `## Plan` (a checklist; an item moves to the Log once acted on), `## Solution` (written at closure; the placeholder may stay while open). |
| `meeting-minutes` | `## Agenda` (may be empty), `## Log` (plain bullets as things happen), `## Post-processing` (a fixed block: move the actions under its GTD tags and write `summary`). |

### Links

- Internal links are wikilinks with the vault-absolute path and the title as
  alias: `[[notes/<id>|Title]]`, `[[notes/contact/<slug>|Name]]`,
  `[[notes/book/<slug>|Title]]`, `[[notes/<slug>.hub|Title]]`. The alias is
  optional but preferred.
- External URLs and local paths are Markdown links: `[Title](https://...)`.
- Embeds: `![[note#Heading]]` for a section, `![alt|240](path.jpeg)` for a
  sized image.

### GTD tasks and logs

- Tasks follow the Tasks plugin: `- [ ] text`, then `📅` (due), `⏳`
  (scheduled), `🛫` (start), `✅` (done) or `❌` (cancelled) with a date, and
  priority `⏬ 🔽 🔼 ⏫ 🔺`.
- States: `[ ]` open, `[x]` done, `[i]` information, `[>]` forwarded,
  `[-]` cancelled, `[/]` in progress. Any other state is an error; report it.
- GTD lists are tags on tasks: `#gtd/act/now` (today), `#gtd/act/next` (once
  the now items clear), `#gtd/act/later` (reconsider at the next review),
  `#gtd/act/someday` (maybe), `#gtd/wait` (blocked on someone or something
  else). `#gtd/inbox` marks a note whose checkboxes still need processing;
  `#gtd/ignore` keeps checkboxes that are not actions out of the lists.
- Project log entry, newest on top, never rewritten (new understanding goes
  on a new line):
  `- [STATE] YYYY-MM-DD HH:mm - what happened => next action | #gtd/act/now 📅 YYYY-MM-DD`.
  The fact comes first, in the past tense; `=>` and the decision, the GTD
  tag, and the date markers are optional. A line may carry a planning and a
  closure marker (`📅 2026-05-11 ✅ 2026-05-14`).
- Daily log entry (QuickAdd): `- [ ] _DD.MM.YYYY HH:mm:ss_ - entry` under
  `## Log` in `notes/calendar/daily/YYYY-MM-DD.md`.

### Plugins that act on files

- Auto Note Mover moves notes tagged `#person` to `notes/contact/` and `#book`
  to `notes/book/`. Never put those tags on other notes.
- Linter formats on save: it strips trailing spaces, sets blank lines around
  headings and rules, and drops empty list markers. Write output that already
  passes.
- Dataview, Tasks and Checklist read `type`, `processed`, `status` and task
  tags. Keep them accurate.
- Front Matter Title shows `title` in place of the file name, so no `aliases`
  key is needed. Excalidraw owns the drawing section of illustrated notes.

### Vault rules

1. Create notes with `bim create` so ids and shapes match the vault's
   Templater templates (`notes/system/templates/`).
2. Never overwrite, rename or move an existing note: ids and slugs are link
   targets.
3. When the user asks to delete a note, move it to `.trash/` and keep its
   name; on a clash add a space and a number (`Untitled 1.md`). Run
   `bim delete` only when they ask for permanent deletion.
4. Do not edit `.obsidian/`, `notes/system/templates/`,
   `notes/system/scripts/`, Kanban board structure or Excalidraw JSON unless
   asked.
5. Write UTF-8 with LF line endings and one trailing newline.
6. The vault is private. Do not copy note content into shared repos, tickets
   or third-party services unless asked.
