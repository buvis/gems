# Design: bim tx maintenance, scheduling and shared interfaces (PRD 00154)

## Architecture fit

Lands in the existing `bim tx` group (`src/tools/bim/commands/tx/`, helpers in `shared/`), the layering 00150 to 00255 built: `tx_cli.py` (Click, lazy imports) -> `commands/tx/<verb>.py` (class returning `CommandResult`) -> `shared/*` (pure planners, staging, git). Maintenance is a port of `src/tools/klyreon/maintain/*` (read-only reference, never imported) onto the tiromex note model: notes are `TxNote` values from `shared/format.py` read through `read_snapshots` (`shared/staging.py`), not klyreon `Document`s under `wiki/notes`. Lifecycle, assent, `doubts`, `delivered-as`, `updated`, `date` live in `note.data.metadata`; `parent`, `supports` and the other relations and `source` live in `note.data.reference` (read with `relations`, `parents`, `sources` from `shared/format.py`). Writes go through `apply_and_commit` (`shared/staging.py`) with the tx identity from `tx_identity` (`shared/git.py`), under `tx_lock` (`shared/lock.py`).

The all-interface rule is met by one command class per verb, registered in `ACTION_HANDLERS` (`commands/serve/_actions.py`), a Click command (`tx_cli.py`) and a TUI screen (`tui/tx.py`); the adapters only build params and render the `CommandResult`.

The scheduler ports `src/tools/klyreon/schedule/{launchd,cron,installer}.py`. The klyreon installer records ownership in `klyreon.assets.manifest`, which has no bim counterpart; bim records ownership in one JSON file beside the other tx state (`tx_state_dir() / "schedule.json"`).

## Module placement

New files:
- `src/tools/bim/commands/tx/maintain.py` - `CommandTxMaintain`.
- `src/tools/bim/commands/tx/schedule.py` - `CommandTxScheduleInstall`, `CommandTxScheduleStatus`, `CommandTxScheduleUninstall`.
- `src/tools/bim/commands/tx/shared/graph.py` - `TxGraph`.
- `src/tools/bim/commands/tx/shared/rules.py` - `Transition`, `plan_lifecycle`, `plan_assent`.
- `src/tools/bim/commands/tx/shared/moc_sync.py` - member-block planner and applier.
- `src/tools/bim/commands/tx/shared/prune.py` - candidates and the pruning transaction.
- `src/tools/bim/commands/tx/shared/sweep.py` - `run_maintain`, `MaintainResult`.
- `src/tools/bim/commands/tx/shared/schedule/__init__.py`, `launchd.py`, `cron.py`, `installer.py`.
- `src/tools/bim/tui/tx.py` - TUI screen.
- Tests: `tests/tools/bim/tx/test_maintain.py`, `test_prune.py`, `test_schedule.py`, `test_interfaces.py`.

Edited files:
- `shared/staging.py`: `WriteSet.writes` accepts `None` (delete); see `shared/prune.py` contract.
- `commands/serve/_security.py` and the serve startup module that builds `AppState`: add `bim_settings`.
- `shared/journal.py`: add `MaintainJournal` (the `RunJournal` section loop reads `fields(self)[3:]`, so a new class is safer than a new field).
- `shared/state.py`: add `write_last_maintain` (the reader `read_last_maintain` is in `shared/paths.py`).
- `status.py`: replace the private `_corroboration` / `_is_prune_candidate` with `find_candidates` from `shared/prune.py` (one predicate, per the PRD's own-source exclusion).
- `shared/settings.py`: unchanged field set (all thresholds and the git identity already exist); no new setting.
- `tx_cli.py`: add `maintain`, `schedule install|status|uninstall`.
- `dependencies.py`: add `build_tx_command` (see Interfaces); the existing `get_tx_backend` supplies the generic-backend refusal at schedule install.
- `commands/serve/_actions.py`, `tui/query.py`, `manifest.toml`, `SKILL.md`, `docs/source/tools/bim.rst`, `CHANGELOG.md`, `tests/tools/bim/test_serve_actions.py`, `tests/tools/bim/test_serve_security.py`.

## Interfaces & contracts

All paths below are under `src/tools/bim/commands/tx/` unless absolute-looking. Every module opens with `from __future__ import annotations`; type-only imports sit under `TYPE_CHECKING`.

### shared/graph.py

```python
@dataclass(frozen=True, slots=True)
class InboundLink:
    source: str      # vault-relative path of the linking note
    rel: str         # a Relation value, or "parent"

@dataclass(slots=True)
class TxGraph:
    concepts: dict[str, NoteSnapshot]   # vault-relative path -> snapshot, NoteKind.CONCEPT only
    indexes: dict[str, NoteSnapshot]    # NoteKind.INDEX only
    all_notes: dict[str, NoteSnapshot]  # every parsed note in the tiromex folder
    unparsed: list[str]                 # warnings from read_snapshots

    @classmethod
    def build(cls, paths: TiromexPaths) -> TxGraph: ...
    def inbound(self, path: str) -> list[InboundLink]: ...
    def outbound_count(self, path: str) -> int: ...
    def own_sources(self, path: str) -> set[str]: ...
    def supporters(self, path: str) -> list[str]: ...
    def corroborating_sources(self, path: str, *, include_own: bool) -> set[str]: ...
    def open_disagreements(self, path: str) -> bool: ...
```

- `build` calls `read_snapshots(paths)` once and classifies by `NoteSnapshot.note.kind`. `RUN` and `PLAIN` notes appear only in `all_notes`; the rules never act on them, so plain agent notes are preserved. An unparseable note appears only in `unparsed`; it is reported through lint, never planned.
- A link target resolves to a path with `link_file(link.target)` (`shared/format.py`). `inbound(path)` holds every `relations(...)` link (relations only; `parent` is NOT a link for the rules, matching klyreon where MOC membership was never a link and today's `status._is_prune_candidate`), from any note in `all_notes` (concept, index or plain), whose resolved target equals `path`; `rel` is the relation value. `parents(...)` is used only by `plan_moc_sync` to compute desired members. (Every ingested concept has a `parent`, so counting it would promote every sourced note on the first run and make no ingested note ever prunable.)
- `outbound_count(path)` = number of `relations(data)` links of the concept (no `parent`).
- `own_sources(path)` = `set(sources(data))`.
- `supporters(path)` = paths of concepts with a `supports` relation whose target resolves to `path`.
- `corroborating_sources(path, include_own)`: with `include_own=True`, own sources union the own sources of every supporter; with `include_own=False`, (union of the supporters' own sources) minus `own_sources(path)` (matches `status._corroboration` and the PRD's "distinct non-own sources"; a supporter citing the note's own source adds nothing).
- `open_disagreements(path)` is True when the concept holds a `doubts` entry of mode `disagreement`, or any concept's `disagreement` doubt has `target["to"] == path` (`to` is a vault-relative path ending in `.md`, per `validator._check_references`; no `link_file`).

### shared/rules.py

```python
@dataclass(frozen=True, slots=True)
class Transition:
    path: str
    field: str    # "lifecycle" or "assent"
    old: str
    new: str
    reason: str

CORROBORATION_THRESHOLD = 2
def plan_lifecycle(note: TxNote, graph: TxGraph) -> Transition | None: ...
def plan_assent(note: TxNote, graph: TxGraph) -> Transition | None: ...
```

Predicates (exact port of `src/tools/klyreon/maintain/rules.py:52-115`, with the graph swapped):
- `plan_lifecycle`: current is `metadata["lifecycle"]`, must be a `str`. `fleeting` -> `literature` when `own_sources(path)` is non-empty AND (`outbound_count(path) > 0` OR `inbound(path)` non-empty). `literature` -> `evergreen` when `len(corroborating_sources(path, include_own=True)) >= 2`. Anything else, `None`.
- `plan_assent`: only when `metadata["assent"] == "tentative"`; `None` when `open_disagreements(path)`; `tentative` -> `accepted` when `len(corroborating_sources(path, include_own=False)) >= 2`.
- Neither planner writes `rejected`, `processed` or `updated`.

### shared/moc_sync.py

```python
@dataclass(frozen=True, slots=True)
class MocDrift:
    moc_path: str
    desired: tuple[str, ...]   # sorted member note paths
    added: tuple[str, ...]
    removed: tuple[str, ...]

def plan_moc_sync(graph: TxGraph) -> list[MocDrift]: ...
def reconciled_text(snapshot: NoteSnapshot, drift: MocDrift, graph: TxGraph) -> str | None: ...
```

- Desired members of an index = concept paths whose `parents(data)` link resolves to the index path, sorted. (This is how ingest attaches a concept to an index: `fill_member_blocks` in `shared/moc.py` lists the concept as an index member; the concept's `parent` link names the index.)
- Current members = `parse_links` over the text between `MEMBERS_OPEN` and `MEMBERS_CLOSE`, resolved with `link_file`. Drift exists when the sets differ. A set-equal block is never rewritten, so a second run is a no-op.
- `reconciled_text` returns the full new file text with only the span between the markers replaced by `"\n" + "".join(f"- {format_links([WikiLink(target, title)])}\n" ...)` in sorted target order (title = the concept's `metadata["title"]`, str). Returns `None` when the block is malformed (open/close count not exactly one each, or close before open) or when the index body has neither marker (maintain never authors a block; ingest does). A `None` is reported as a skipped MOC, and lint (`members-block`) already reports a malformed block.
- Prose before and after the block is preserved byte for byte.

### shared/prune.py

```python
@dataclass(frozen=True, slots=True)
class PruneCandidate:
    path: str
    reason: str

def find_candidates(graph: TxGraph, *, window_days: int, now: dt.datetime) -> list[PruneCandidate]: ...
def build_reference_index(top: Path, paths: TiromexPaths) -> ReferenceIndex: ...   # one scan per run
class ReferenceIndex:
    def external_inbound(self, target: str) -> list[str]: ...                      # lookup, no I/O
def external_inbound(top: Path, paths: TiromexPaths, target: str) -> list[str]: ...  # fresh rescan, used by prune's recheck
def prune(top: Path, paths: TiromexPaths, candidate: PruneCandidate, *, window_days: int, now: dt.datetime, identity: GitIdentity) -> PruneOutcome: ...  # derives tx_id (uuid4 hex) and the manifest path itself

@dataclass(frozen=True, slots=True)
class PruneOutcome:
    path: str
    sha: str | None        # commit sha when pruned
    skipped: str | None    # reason when the premise changed or the target is dirty
```

- `find_candidates` predicate (port of `klyreon/maintain/prune.py:61-89` with the PRD's own-source exclusion, matching today's `status._is_prune_candidate`): sorted by path; concept notes with `lifecycle == "fleeting"`; skip `assent == "rejected"`; skip a non-empty `delivered-as`; skip when `outbound_count(path) > 0` or `inbound(path)`; skip when `corroborating_sources(path, include_own=False)` is non-empty; anchor = `as_datetime(metadata["updated"]) or as_datetime(metadata["date"])`, skip when `None`; candidate when `now - anchor > timedelta(days=window_days)`. `reason = f"fleeting, unlinked, uncorroborated, idle {days}d (window {window_days}d)"`.
- `external_inbound(paths, target)` scans every `*.md` file under `top` (the git work-tree top from `require_work_tree`; bounded by the repository, `.git` skipped; `paths.vault_root` is only the zettelkasten parent and may be `$HOME`) that is NOT a concept or index note of `paths.folder` (PLAIN and RUN notes inside the folder ARE scanned, so a body link in an agent note protects the target); a bare 14-digit note id token also counts as a reference, except inside `type: tx-run` notes (run journals list every created note's path; only real wikilinks count there); sweep builds one index of referenced ids/paths per run for detection and `prune` rescans only at the execution-time recheck (a local read-only walk, no content leaves the process) and returns the vault-relative paths whose text holds a wikilink `[[...]]` whose target, after dropping an optional `|title`, `#heading` and a trailing `.md`, equals the candidate's note id (file stem) or its vault-relative path without `.md` (also its zettelkasten-relative form). Unreadable files are treated as links (fail closed: the candidate is protected). `find_candidates` never calls it (pure); `sweep.py` and `prune` call it.
- A candidate with any `external_inbound` is dropped from the report and never deleted.
- `prune` is the execution-time recheck and the write. In order: rebuild `TxGraph.build(paths)`; the candidate must still be in `find_candidates(...)` AND have no `external_inbound` AND `dirty_paths(top, [file])` (`bim.shared.git_commit`) must not contain the file, nor any referrer it will rewrite; otherwise return `PruneOutcome(path, None, <reason>)` and write nothing. Then build one `WriteSet` (`shared/staging.py`) holding: every concept note with a `doubts[].target.to == target` (rewritten by `strip_target`), every index whose block lists the target (rewritten by `reconciled_text` with `desired` minus the target; a `None` result cancels the prune like a `None` from `strip_target`), and the target itself as a DELETE. The candidate has no relation links (so no relation referrer exists); `parent` links and members blocks are the only other references and are handled via the index rewrite. A referrer that is dirty, or whose `strip_target` returns `None`, cancels the whole prune: `PruneOutcome(path, None, <reason>)`, nothing written, nothing deleted.
- Deletion support in staging (the PRD requires one grouped commit with the 00153 helpers): `WriteSet.writes` becomes `dict[Path, bytes | None]`; `None` means delete the file. `WriteSet.add(path, data: bytes | None, original)`. Changes in `shared/staging.py`: `apply_and_commit` deletes (`Path.unlink(missing_ok=True)`) instead of `atomic_write_bytes` when the planned value is `None`, and its post-write check treats an absent file as equal to `None`; `_write_manifest` records a null written sha256/blob for a delete; `_undo` and `_undo_journal` restore the original bytes when the current file is absent and the manifest says the entry was a delete (and leave a re-created file alone as "changed by another writer"); `must_land` and `_landed` already compare by path name, so a deleted path counts as changed; `commit_paths` stages the removal through `git add --pathspec-from-file` (git records a deletion for a removed pathspec). The delete sentinel is defined once: manifest entry `{"sha256": null, "blob": null, "deleted": true}`; `_load_manifest` keeps `None` (never `str(None)`); `_begin` builds `expected[path] = frozenset({planned_blob, None})` for a delete (the index may already lack the entry); `_blob_id` is never called on `None`; `_unstage_ours` (used by both `_unwind` and `_undo_journal`) treats "index entry absent" as ours when the planned blob is `None`, and restores the index entry to HEAD's blob (`git reset -q HEAD -- path`, or `unstage_paths`) so recovery never leaves a staged removal behind. The `expected` baseline for a non-deleted path is its current index blob as for any write. A test interrupts after `git add` and before the commit, runs `recover_interrupted`, and asserts `git status --porcelain` is clean for the path and the file bytes equal the original. On a failed commit the unwind restores the deleted file's bytes and `_unstage_ours` unstages it. 00153's existing tests must stay green; new staging cases (delete lands, delete rolled back, delete recovered after interruption) go in `tests/tools/bim/tx/test_prune.py`.
- `strip_target(note: NoteSnapshot, target: str) -> bytes | None` removes only the `target` key of every `doubts[]` entry whose `target.to == target`; the doubt entry itself stays (doubt history retained; port of `_strip_doubt_targets`). It re-serializes with `RenderedNote(path, data).text()` (`shared/render.py`, which keeps tiromex dates in UTC; `shared/format.serialize` writes local time) and returns `None` unless the unedited parse re-renders byte-equal to the snapshot's `raw` (a note that cannot round-trip is never rewritten).

### shared/sweep.py

```python
@dataclass(slots=True)
class MaintainResult:
    dry_run: bool
    lint: list[Diagnostic]
    transitions: list[Transition]
    moc_reconciled: list[str]
    moc_skipped: list[str]
    prune_candidates: list[PruneCandidate]
    pruned: list[str]
    prune_skipped: list[str]
    commits: list[str]
    journal: str | None
    warnings: list[str]

def run_maintain(
    paths: TiromexPaths, top: Path, *, identity: GitIdentity, now: dt.datetime,
    max_body_lines: int, prune_window_days: int, pruning_enabled: bool, dry_run: bool,
) -> MaintainResult: ...
```

Order (the PRD's): (1) lint = `validate_tiromex(paths, max_body_lines=...)` (`shared/validator.py`), never fixes, never blocks the rest; (2) lifecycle rounds; (3) assent rounds; (4) MOC sync; (5) prune detection and, when `pruning_enabled`, pruning.

- Lifecycle and assent each run to a fixed point: loop `for _ in range(MAX_ROUNDS)` (`MAX_ROUNDS = 4`; the ladder has two lifecycle steps and one assent step so the bound is never reached): build `TxGraph`, plan `plan_lifecycle` (resp. `plan_assent`) over `sorted(graph.concepts)`, stop when nothing is planned, else apply each transition as its own commit and loop. A path whose apply failed or was skipped goes into a per-run `failed: set[str]` and is not planned again this run (no repeated warnings). A fleeting note that qualifies for evergreen therefore ends the same invocation at evergreen with two commits, and the second run plans nothing.
- Applying one transition: `set_front_matter_field(raw: str, field: str, old: str, new: str) -> str | None` (in `rules.py`) replaces only the single front-matter line `^<field>: <old>$` (quotes tolerated) and returns `None` when that line is absent or not a plain scalar; `None` is reported as a warning and the note is skipped. The bytes go through a one-note `WriteSet` and `apply_and_commit(subject=f"tx maintain: {path} {field} {old} to {new}", tx_id=<new uuid4 hex>, manifest=<manifest_dir(paths) / f"{tx_id}.json">, record=None)`.
- `dry_run=True`: plans every step against one graph, so convergence beyond the first step is shown by simulating the planner on a copied in-memory metadata (a transition's `new` is applied to a copy of the snapshot's `TxNote.data.metadata` before the next round's plan); writes and commits nothing, writes no journal, does not write `last_maintain`.
- MOC sync: for each `MocDrift` with a non-`None` `reconciled_text`, one `apply_and_commit` per index, subject `tx maintain: reconcile index <stem>`. Dirty indexes (`dirty_paths`) are skipped and reported in `moc_skipped` (preserve other agents' work).
- Prune: `candidates = [c for c in find_candidates(...) if not external_inbound(...)]` is always reported. Deletion only when `pruning_enabled and not dry_run`, one `prune(...)` call per candidate, re-reading the graph each time.
- Run journal: only when `result.commits` is non-empty and not `dry_run`, one `MaintainJournal` note under `<folder>/runs/<id>.md` (id from `IdAllocator(paths, now).next()`, `shared/render.py`), committed with `apply_and_commit(subject=f"tx maintain: run journal {id}", ...)`. A run that commits nothing writes no journal.
- `last_maintain`: written at the end by `write_last_maintain(now)` unless `dry_run`, on every non-dry run including a no-op (`result.commits == []`).

### shared/journal.py (addition)

```python
@dataclass(slots=True)
class MaintainJournal:
    note_id: str
    created: dt.datetime
    path: str
    lint: list[str]
    transitions: list[str]
    mocs: list[str]
    pruned: list[str]
    skipped: list[str]

    def text(self) -> str: ...
```
`text()` renders the same front matter as `RunJournal.text` (`type: tx-run`, `publish: false`, `processed: false`, title `Maintain run <YYYY-MM-DD HH:MM>`), then `run: maintain`, then one `## <Name>` section per list, `_none_` when empty.

### shared/state.py (addition)

```python
def write_last_maintain(now: dt.datetime) -> None
```
Reads `tx_state_dir() / "state.json"` (a missing or non-object file starts from `{}`; a present unreadable file raises `StateError`), sets `last_maintain = now.isoformat()`, writes with `atomic_write_text`.

### maintain.py

```python
class CommandTxMaintain:
    def __init__(self, paths: TiromexPaths, *, identity: GitIdentity, max_body_lines: int,
                 prune_window_days: int, pruning_enabled: bool, dry_run: bool = False,
                 now: dt.datetime | None = None) -> None: ...
    def execute(self) -> CommandResult: ...
```
`execute`: `require_work_tree(paths)` (a `TxGitError` becomes `CommandResult(success=False, error=str(exc))`); `tx_lock(paths)`, a `LockBusyError` becomes `CommandResult(success=True, output="nothing done", warnings=[f"another bim tx run holds the lock: {lock_path(paths)}"])` (same as `CommandTxIngest`); unless `dry_run`, `recover_interrupted(paths, top)` runs first under the lock and its lines go to warnings; under `dry_run` recovery is skipped (it writes) and the result only warns `"<n> interrupted apply(ies) pending"` from `manifest_dir(paths).glob("*.json")`; then `run_maintain`. Expected failures (`GitCommitError`, `ApplyError`, `StateError`, `OSError`) map to `CommandResult(success=False, error=...)` exactly as `CommandTxIngest.execute` does. Result: `success = not result.lint` is NOT used: lint findings are warnings (a maintain run that applied transitions must exit 0); `success=True` unless a step raised. `output` lines: `lint: <n>`, `transition: <path> <field> <old> -> <new>`, `moc: <path>`, `candidate: <path>: <reason>`, `pruned: <path>`, `skipped: <text>`; `metadata` keys `dry_run`, `lint`, `transitions`, `moc_reconciled`, `prune_candidates`, `pruned`, `commits`, `journal`.

### schedule modules

```python
# shared/schedule/launchd.py
LABEL = "net.buvis.bim.tx"
def scheduled_command(binary: str) -> str          # f"{binary} tx ingest; {binary} tx maintain"
def render_plist(*, binary: str, hour: int, minute: int, path_env: str, log_path: str) -> str

# shared/schedule/cron.py
MANAGED_MARKER = "# bim-tx-managed"
def render_cron_line(*, binary: str, hour: int, minute: int, path_env: str, log_path: str) -> str

# shared/schedule/installer.py
@dataclass(frozen=True, slots=True)
class ScheduleResult: success: bool; message: str; artifact_path: str | None
@dataclass(frozen=True, slots=True)
class ScheduleInfo: installed: bool; message: str; artifact_path: str | None; present_on_disk: bool; hash_matches: bool; loaded: bool; scheduled_time: str | None; last_maintain: str | None
class UnsupportedPlatformError(RuntimeError): ...
def install(*, binary: str, hour: int, minute: int, path_env: str | None = None, now: dt.datetime | None = None) -> ScheduleResult
def status(*, last_maintain: str | None = None) -> ScheduleInfo
def uninstall() -> ScheduleResult
```

- macOS: `~/Library/LaunchAgents/net.buvis.bim.tx.plist`, `ProgramArguments = ["/bin/sh", "-c", scheduled_command(binary)]`, `StandardOutPath` and `StandardErrorPath` = `~/Library/Logs/bim/tx.log`, `EnvironmentVariables.PATH` = captured `path_env` (default `os.environ["PATH"]` at install). Linux: crontab fragment of three lines: `# bim-tx-managed begin`, `MM HH * * * PATH=<q_path> <q> tx ingest; PATH=<q_path> <q> tx maintain >> <log> 2>&1` (PATH is inline so no environment line leaks to user entries; a `%` in the binary, PATH or log path is refused because cron turns it into a newline), `# bim-tx-managed end` (markers sit on their own comment lines because cron keeps a trailing comment as part of a value; `MANAGED_MARKER = "# bim-tx-managed"` is the line prefix; uninstall strips the begin..end block only when its hash equals `schedule.json`). Log growth is accepted (one short daily run). On macOS, install does `launchctl bootout` of an owned loaded label before `bootstrap`; `schedule.json` is written (with the rendered hash) before the artifact, so a crash in between leaves an owned, re-installable artifact, and an existing artifact whose hash equals the freshly rendered one is accepted. `<q>` = `shlex.quote(binary)` (also in `scheduled_command`). The installer creates `~/Library/Logs/bim` (macOS) or the log's parent (Linux) before installing, since launchd does not create the parent of `StandardOutPath`. `log` = `$XDG_STATE_HOME/bim/tx.log` else `~/.local/state/bim/tx.log` (the existing platform convention; `tx_state_dir()` parent). The `;` (not `&&`) lets maintain run after a failed ingest.
- Ownership: `tx_state_dir() / "schedule.json"` holds `{"version": 1, "platform": ..., "artifact": ..., "sha256": ..., "binary": ..., "installed_at": ...}`. `install` refuses (`success=False`, message names the artifact) to overwrite an existing artifact that has no manifest entry (unowned) or whose current sha256 differs from the recorded one (changed by hand). `uninstall` removes only an owned, hash-matching artifact (cron: only lines carrying `MANAGED_MARKER`), else refuses and leaves it. Status reports `present_on_disk`, `hash_matches`, `loaded` (`launchctl print gui/<uid>/net.buvis.bim.tx` return code 0, or the cron fragment present), `scheduled_time`, `last_maintain`.
- Every subprocess call (`launchctl`, `crontab`) goes through one module function `_run(args, *, check, input_text=None)` so tests patch it; the home directory comes from `Path.home()` so tests set `HOME`. No code path installs on the developer host under test.

### schedule.py

```python
class CommandTxScheduleInstall:
    def __init__(self, *, at: str = "03:00", binary: str | None = None, path_env: str | None = None,
                 backend_error: str | None = None, now: dt.datetime | None = None) -> None: ...
    def execute(self) -> CommandResult: ...
class CommandTxScheduleStatus:
    def execute(self) -> CommandResult: ...
class CommandTxScheduleUninstall:
    def execute(self) -> CommandResult: ...
def resolve_binary() -> str   # shutil.which("bim") resolved, else an absolute sys.argv[0], else "bim"
```
`--at` must be `HH:MM` (0-23, 0-59): otherwise `CommandResult(success=False, error=...)`. `backend_error` is computed by the CLI/adapter from `get_tx_backend(settings)` (`dependencies.py`: it raises `LLMConfigError` for a generic command backend without `llm.<name>.unattended: true`); when set, `execute` returns `success=False, error=backend_error` before touching the platform. Status reads `read_last_maintain()` (`shared/paths.py`).

### Interfaces: CLI, actions, TUI

CLI (`tx_cli.py`), lazy imports inside handlers, `ctx.exit(1)` on a failed result, rendering through `console.report_result`:
- `bim tx maintain [--dry-run]`
- `bim tx schedule install [--at HH:MM]`, `bim tx schedule status`, `bim tx schedule uninstall` (a nested `schedule` Click group under `tx`).

Actions (`commands/serve/_actions.py`): add `"tx_status"`, `"tx_validate"`, `"tx_ingest"`, `"tx_maintain"` to `ACTION_HANDLERS`, handlers `handle_tx_status`, `handle_tx_validate`, `handle_tx_ingest`, `handle_tx_maintain` with the existing signature `async (file_path: str, args: dict[str, Any], app_state: AppState) -> dict[str, Any]`. `file_path` is ignored and never used to select a root: the tiromex paths come from `get_tiromex_paths(app_state.bim_settings)`. `AppState` (`commands/serve/_security.py`) gains `bim_settings: BimSettings | None = None`, filled at serve startup from the server's own loaded config (edit the serve startup module that builds `AppState`, plus `_security.py`); a handler returns `CommandResult(success=False, error="bim settings are not loaded").to_dict()` when it is `None`; no handler loads config from request data. Handlers run the command with `await run_in_threadpool(cmd.execute)` (as `handle_sync_note` does) because ingest can run long, and `build_tx_command` maps `LLMConfigError` to a failed `CommandResult` (returned as `(command | CommandResult)`: a `Protocol` `TxCommand` with `execute() -> CommandResult` types the command). `app_state` here is Starlette `request.app.state` (`_routes.py` passes it), not the `AppState` dataclass: the field is set in `commands/serve/_app.py` (`create_app` takes `bim_settings` and sets `app.state.bim_settings`) and the serve entry that calls it; handlers read `getattr(app_state, "bim_settings", None)`, and a `ValueError` from `get_tiromex_paths` becomes a failed `CommandResult`. WebUI exposure: the SvelteKit action menu is filled from `spec.actions` of a query spec (no endpoint lists `ACTION_HANDLERS`), so ship a bundled query spec named `tx` (the tiromex run journals/notes list) whose `actions:` declares `tx_status`, `tx_validate`, `tx_ingest`, `tx_maintain` at scope `both`, each with an explicit `handler: tx_<verb>` (the `ActionSpec.handler` default is `"patch"` and the frontend posts to `/actions/{handler}`); `test_serve_actions.py` asserts `GET /queries/tx` returns those four names AND their `handler` values. The spec file lives under `commands/query/` (the `BUNDLED_QUERY_DIR` of `_routes.py`). No frontend source is edited. Serve wiring chain edited: `serve_cli.py` -> `params/serve.py` (`ServeParams`) -> `commands/serve/serve.py` -> `_app.py:create_app`. The `build_tx_command` return type is `TxCommand | CommandResult`; `max_sources` rejects `bool`. Accepted `args` keys, validated before use: `dry_run: bool` (maintain, ingest), `backend: str` (ingest, must be a name in `settings.llm` or `"claude"`), `max_sources: int` (ingest, `1 <= n <= 100`). Anything else is ignored. The handlers call the same command classes and return `result.to_dict()`. A non-str `backend` or out-of-range `max_sources` returns `CommandResult(success=False, error=...).to_dict()`.

Composition: the three adapters share one helper `build_tx_command(verb: str, settings: BimSettings, args: Mapping[str, object]) -> TxCommand | CommandResult` placed in `dependencies.py`, which owns every `Command*` construction (status/validate/ingest/maintain) so the CLI, action handlers and TUI build identical commands (`verb` in `{"status", "validate", "ingest", "maintain"}`; an unknown verb raises `ValueError`). `tx_cli.py` handlers for these four verbs call it.

TUI (`tui/tx.py`): `class TxScreen(Screen[None])` listing the four verbs; selecting one runs `build_tx_command(verb, settings, {"dry_run": <toggle>}).execute()` in a worker thread and renders `result.output`/`error`/`warnings` in a `RichLog`; no decisions in the screen. `tui/query.py` gets a binding `t` on `QueryTuiApp` (not `KanbanTuiApp`) that pushes `TxScreen(settings)`; `QueryTuiApp` gains a `bim_settings` constructor argument, passed by the `bim query` CLI handler that builds it (`BimSettings` from `get_settings(ctx, BimSettings)`). Textual headless tests (`run_test`) drive it.

Manifest (`manifest.toml`): add `tx_maintain = "Run the tiromex maintenance sweep"`, `tx_schedule_install`, `tx_schedule_status`, `tx_schedule_uninstall` next to the existing `tx_*` entries.

## Data flow

`bim tx maintain` -> `CommandTxMaintain.execute` -> `require_work_tree` -> `tx_lock` -> `recover_interrupted` -> `run_maintain`: `validate_tiromex` (lint) -> loop {`TxGraph.build` (one `read_snapshots` pass) -> `plan_lifecycle` -> per-transition `apply_and_commit`} -> same for `plan_assent` -> `plan_moc_sync` -> per-index `apply_and_commit` -> `find_candidates` -> `external_inbound` filter -> (opt-in) `prune` (recheck, then one grouped commit) -> `MaintainJournal` commit if anything committed -> `write_last_maintain` -> `CommandResult`. The CLI, serve handler and TUI differ only in how they collect params and show the result.

Schedule: `install` -> platform artifact render -> hash check against `schedule.json` -> write `schedule.json` (rendered hash) -> write artifact -> `launchctl bootout` (owned loaded label) then `bootstrap`, or `crontab -`. Scheduled job at run time: `bim tx ingest; bim tx maintain`.

## Reuse inventory

- `shared/staging.py`: `WriteSet`, `apply_and_commit`, `read_snapshots`, `manifest_dir`, `recover_interrupted`, `NoteSnapshot` - all maintain commits.
- `bim/shared/git_commit.py`: `commit_paths`, `dirty_paths`, `GitIdentity`, `work_tree_top`, `GitCommitError`, `IndexChangedError` - prune delete commit and dirty rechecks.
- `shared/git.py`: `tx_identity`, `require_work_tree`, `TxGitError`.
- `shared/lock.py`: `tx_lock`, `lock_path`, `LockBusyError`.
- `shared/format.py`: `parse_links`, `format_links`, `relations`, `parents`, `sources`, `link_file`, `as_datetime`, `serialize`, `MEMBERS_OPEN`, `MEMBERS_CLOSE`, `Lifecycle`, `Assent`, `DoubtMode`, `NoteKind`.
- `shared/validator.py`: `validate_tiromex` (lint) and `Diagnostic`.
- `shared/render.py`: `IdAllocator` for the journal id. `shared/journal.py`: header layout to mirror.
- `shared/paths.py`: `read_last_maintain`, `tx_state_dir`, `iter_note_files`; `shared/state.py` atomic JSON pattern.
- `shared/moc.py`: `_member_lines`/`_edit_index` own the add-only ingest path; maintain does not reuse them (it rewrites the block in sorted order) but must keep `MEMBERS_*` parsing compatible.
- `commands/tx/status.py`: `staleness`, `_corroboration`, `_is_prune_candidate` (replaced by `shared/prune.find_candidates`).
- `commands/serve/_actions.py`: `ACTION_HANDLERS`, `confine_path` pattern, `CommandResult.to_dict()`.
- `dependencies.py`: `get_tiromex_paths`, `get_tx_backend`, `get_mirror_roots`.
- klyreon source (read-only port reference): `maintain/{graph,rules,moc_sync,prune,sweep}.py`, `commands/{maintain,schedule}.py`, `schedule/{launchd,cron,installer}.py`.
- Greps tried: `rg "maintain|prune|last_maintain|schedule" src/tools/bim` (only `status.py`, `paths.py`, `tx_cli.py` staleness hits; no maintain command exists), `rg "launchd|crontab" src/tools/bim` (nothing), `rg "unattended" src/tools/bim` (the registry guard in `shared/llm/registry.py`, reused through `get_tx_backend`).

## Alternatives considered

1. Smallest diff: call klyreon's code through an adapter. Rejected: klyreon is deleted at 00155 and its `Document`/`wiki/` model differs from tiromex notes.
2. Chosen: port the planners onto `TxNote` snapshots, reuse `apply_and_commit` for every write, add a delete step only for prune. Buys convergence in one run, the dirty/concurrency protection already in `staging.py`, and one predicate shared with `status`.
3. Two-commit prune (referrers, then delete) without touching staging. Rejected: the PRD requires one grouped commit and the 00153 rollback helpers, and a crash after the unlink would leave an uncommitted deletion no run can see. Chosen instead: `None` = delete in `WriteSet` (small, contained change in `staging.py`).
4. Build one generic `Action` registry for all interfaces. Rejected: `ACTION_HANDLERS` and the dot seam already exist; a single `build_tx_command` helper is enough.

Extra size over the minimum: the graph module (needed because the rules read inbound links and supporter sources), the schedule ownership file (klyreon's manifest does not exist in bim), and the serve/TUI adapters (PRD-required).

## Risks & edge cases

- Block rewrite drops hand additions inside `tx:members` (same as klyreon). Only the marked block is touched; prose outside survives.
- `set_front_matter_field` cannot edit a lifecycle/assent written in a form other than a plain line; those notes are skipped with a warning (and lint stays quiet), so the transition is retried next run.
- `external_inbound` is a text scan for wikilinks; a markdown-style `[text](path.md)` link is not seen. Decision: also match the bare note id as a whole-word token (14 digits) so an id mention protects the note (fails closed).
- The staging delete change touches 00153's recovery path (`_write_manifest`, `_undo`, `_undo_journal`): the highest-risk edit here; the existing staging suites must stay green. `status.py` reports the candidates of `find_candidates` before the backlink check (its count is labelled so); maintain drops candidates that `external_inbound` protects. A wikilink in a concept's body prose to a candidate is neither a relation nor scanned, so it can dangle after a prune (klyreon parity, accepted).
- A scheduled run overlaps a manual run: `tx_lock` returns the busy warning, exit 0.
- `apply_and_commit` for each transition needs a tx id and a manifest path; a failed note must not stop other transitions: catch `ApplyError`/`GitCommitError` per transition, add to `warnings`, continue (but `RecoveryRequiredError` and `RecordPendingError` stop the run and are returned as failures).
- Time zone: `now` is `dt.datetime.now(dt.UTC)`-based like ingest; `date`/`updated` may be naive (CalendarDate) - `as_datetime` normalizes; the age comparison uses aware values.
- Likely next changes: 00155 retires klyreon (delete `src/tools/klyreon`), adding a `--prune-now` or per-note maintain; nothing here blocks that: `prune()` is the single deletion site and `WriteSet` already carries deletes.
- The nested `schedule` group name must not collide with a future top-level `bim schedule`.

## Test strategy outline

All tests use a scratch git vault (`tmp_path`, `git init`), isolated `HOME` and `XDG_STATE_HOME`, never the private vault. Existing fixtures: `tests/tools/bim/tx/conftest.py`, `fixtures/ingest.py`.
- `test_maintain.py`: rule parity table (fleeting needs source plus link; literature needs 2 distinct sources including own; tentative needs 2 distinct non-own sources, no open disagreement, own sources excluded), `rejects_*` negatives, fleeting-to-evergreen in one run as two commits, second run changes no byte and no HEAD but stamps `last_maintain` and writes no journal, dry run writes nothing (not `last_maintain`), malformed note/MOC reported and skipped, plain notes untouched, dirty index skipped, lock busy, settings override (`-k settings`, one parametrized case per `TxSettings` field: `max_zettel_body_lines` -> lint, `prune_window_days` and `pruning_enabled` -> candidates/deletion, `git_identity_name`/`git_identity_email` -> commit author, `maintenance_window_days` -> staleness line, `max_sources_per_run`, `source_timeout_seconds`, `mirror_settle_minutes`, `backend` -> the `IngestLimits`/backend that `build_tx_command` passes, asserted in `test_interfaces.py`); a supporter that shares the note's own source gives no assent; a note with only a `parent` and a source stays fleeting.
- `test_prune.py`: default-off reports only, external wikilink protects, private note bytes unchanged, dirty target skipped, `delivered-as` exempt, own-source exclusion, doubt `target` key removed with the doubt kept, premise changed between detection and delete (patched `external_inbound`) skipped and reported, one grouped commit contents (target deletion plus rewritten referrers), a dirty or unrewritable referrer cancels the prune, staging delete cases (lands, rolled back, recovered after interruption).
- `test_schedule.py`: launchd and cron round trip with fake `HOME` and patched `_run`, exact `LABEL`/`MANAGED_MARKER`, captured PATH, `;` between ingest and maintain, log paths, hash ownership (changed/unowned artifact not overwritten or deleted, unrelated crontab lines preserved), generic backend refusal and `unattended: true` acceptance, `--at` validation, `-k settings` for identity override.
- `test_interfaces.py`: `ACTION_HANDLERS` has the four keys; each handler result equals the CLI `CommandResult` for the same vault; `dry_run` propagates; Textual headless `TxScreen` shows the maintain output; auth/TrustedHost/path-confinement cases extend `tests/tools/bim/test_serve_security.py`; `args` with an unknown `backend` or a path-like value is refused.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 6, non-blocker 7, question 2
- Fixed: two-commit prune replaced by delete support in `WriteSet` (one grouped commit); `parent` no longer counts as a link; `include_own=False` subtracts own sources; `AppState.bim_settings` added; dry run skips recovery; `strip_target` uses `RenderedNote`, and a skipped referrer cancels the prune.
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 2, non-blocker 8, question 2
- dispatch 2: codex unavailable, Claude fallback (codex could not read the checkout: `sandbox-exec: sandbox_apply: Operation not permitted`).
- Fixed: delete sentinel defined across `_load_manifest`/`_begin`/`_unstage_ours` with a recovery test; WebUI exposure via a bundled `tx` query spec. Non-blockers folded in: `app.state` wiring, scan root `top`, PLAIN/RUN notes scanned, prune index rewrite minus target, inline cron PATH and `%` refusal, bootout and schedule.json ordering, log growth accepted.
- Non-blockers folded in (dispatch 1: doubt `target.to` is a path, failed-set per run, cron marker comment lines, `shlex.quote` plus log dir creation, one backlink index per run, threadpool plus `LLMConfigError` mapping, full `-k settings` list); questions answered in place (scan root = git work-tree `top`, see dispatch 2).

dispatch 3 (claude-fallback): cardinal-sin 0, blocker 2, non-blocker 8, question 1
- dispatch 3: codex unavailable, Claude fallback (same sandbox failure as dispatch 2). The 3-dispatch ceiling was reached with two blockers reported; both were fixed in the doc afterwards and NOT re-verified by a fourth dispatch (ceiling): the `external_inbound` scan skips `type: tx-run` notes for the bare-id rule and counts only wikilinks in them (a note named in its own ingest journal stays a candidate; test added); the bundled query spec sets `handler: tx_<verb>`. Non-blockers folded in: stale two-commit text, schedule ordering, status label, serve wiring chain, TUI app named, return type, `build_reference_index(top, paths)` plus `lookup`, `tx_id` derived inside `prune`.
