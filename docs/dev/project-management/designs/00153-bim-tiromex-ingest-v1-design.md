# Design: 00153 bim tx mirror ingestion and conflict handling

PRD: `docs/dev/project-management/prds/wip/00153-bim-tiromex-ingest-v1.md`.
Requirements source: discovery 00149 M10, M22-M24a, M28, M29 (discovery wins over older examples).

## Architecture fit

- Lands in the `bim tx` command group (`src/tools/bim/commands/tx/`), the group-with-`shared/`
  pattern that `commands/doc/` set and 00150 copied. Commands return `CommandResult`; only
  `tx_cli.py` renders through `console`. No cross-tool import: klyreon is a read-only port
  reference until 00155 deletes it.
- Reuses the three seams the earlier tiromex PRDs built:
  - 00150 format and scope: `TiromexPaths`, `confine`, `iter_note_files`, `tx_state_dir`,
    `parse_note`/`read_note`/`serialize`, `collect_claims`, `validate_note`, the closed
    vocabularies and `MEMBERS_OPEN`/`MEMBERS_CLOSE` (`commands/tx/shared/`).
  - 00151 shared LLM layer: `Backend.complete(LLMRequest, schema, timeout=)`, `BackendError`
    with the closed `timeout|exit|parse|schema` reasons, `require_strict_schema`,
    `build_registry`/`LLMRegistry.get(name, unattended=True)` (`bim/shared/llm/`).
  - 00152 mirrors and exact-path git: `MirrorRoots`, `MirrorCitation`, `parse_citation`,
    `MirrorStatus` (`bim/shared/mirrors.py`); `commit_paths`, `dirty_paths`,
    `tracked_paths`, `unstage_paths`, `work_tree_top`, `GitIdentity`, `GitCommitError`
    (`bim/shared/git_commit.py`).
- New state lives under `tx_state_dir()` (`$XDG_STATE_HOME/bim/tx`), keyed by a vault digest so
  two vaults never share records or a lock. The 00150 `state.json` (`last_maintain`) is left
  to 00154; ingest never writes it.
- Interface scope: this PRD wires the CLI only. Serve action registry and TUI registration of
  `ingest` belong to PRD 00154 ("Interfaces" capability), which reuses `CommandTxIngest`
  unchanged. The command class is therefore interface-neutral: all decisions in the command,
  none in `tx_cli.py`.

## Module placement

New files (all under `src/tools/bim/commands/tx/` unless a full path is given):

| File | Purpose |
|---|---|
| `shared/state.py` | Per-vault source hash records; `vault_digest`. |
| `shared/sources.py` | Mirror scan, settle window, pending/move/ambiguous selection, explicit PATH lookup. |
| `shared/lock.py` | Per-vault non-blocking `flock`, shared with 00154 maintain. |
| `shared/git.py` | tx identity from settings, the work-tree gate. |
| `shared/staging.py` | `WriteSet`, recheck, apply manifest, ownership-aware rollback, scoped commit, crash recovery. |
| `shared/journal.py` | The aggregate `tx-run` note in `<tiromex>/runs/`. |
| `shared/payload.py` | `IngestPayload` and its nested strict models. |
| `shared/render.py` | Id allocation, drafts and edits to `ZettelData`, render-time validation. |
| `shared/moc.py` | MOC title resolution to index notes; raw-text member-block update. |
| `shared/conflicts.py` | Target resolution, the three conflict shapes, corroborations, same-source suppression. |
| `shared/pipeline.py` | `run_ingest`: per-source loop, moves, journal commits. |
| `prompts/__init__.py` | `DEFAULT_VOICE`, `load_voice`, `assemble_prompt`. |
| `prompts/ingest.md` | Shipped prompt template (package data, read with `importlib.resources`). |
| `ingest.py` | `CommandTxIngest`. |
| `tools/lib/qualify_bim_tx.py` | Live qualification runner (repo path). |
| `docs/dev/project-management/reviews/00153-bim-tx-backends.md` | Qualification report written by the runner. |
| `tests/tools/bim/tx/fixtures/__init__.py`, `tests/tools/bim/tx/fixtures/ingest.py` | Converted source and conflict fixtures, `RecordingBackend`, git scratch-vault helpers. |
| `tests/tools/bim/tx/test_sources.py`, `test_run_safety.py`, `test_conflicts.py`, `test_ingest.py`, `test_live_ingest.py` | Tests. |

Edited files:

| File | Change |
|---|---|
| `src/tools/bim/commands/tx/shared/settings.py` | Add `mirror_settle_minutes: int = Field(default=10, ge=0)`. |
| `src/tools/bim/commands/tx/status.py` | Pending-sources line from the same selection predicate as ingest. |
| `src/tools/bim/tx_cli.py` | `bim tx ingest` command; `tx status` passes mirrors and settle/cap values. |
| `src/tools/bim/dependencies.py` | `get_tx_backend`. |
| `src/tools/bim/shared/git_commit.py` | `landed_commit`, `index_blobs`; `log` joins `_READS`. |
| `src/tools/bim/SKILL.md`, `docs/source/tools/bim.rst`, `CHANGELOG.md` | Document `bim tx ingest`, `mirror_settle_minutes`, backend choice. |

## Interfaces & contracts

All new modules start with `from __future__ import annotations`, use `X | None` hints, Google
docstrings, `__all__`, and no `print`/`click`/`logging`. Every vault or state write goes through
`buvis.pybase.filesystem.atomic_write_bytes` or `atomic_write_text`.

### settings.py (edit)

```python
class TxSettings(BaseModel):
    ...  # existing fields unchanged
    mirror_settle_minutes: int = Field(default=10, ge=0)
```

### shared/state.py

```python
class StateError(RuntimeError):
    """The source state file exists but cannot be read or parsed."""

@dataclass(frozen=True, slots=True)
class SourceRecord:
    sha256: str          # lowercase hex sha256 of the file bytes
    ingested_at: str     # ISO 8601 aware timestamp of the successful commit

def vault_digest(paths: TiromexPaths) -> str:
    """sha256(str(paths.vault_root.resolve()).encode()).hexdigest()[:12]."""

def state_file(paths: TiromexPaths) -> Path:
    """tx_state_dir() / f"sources-{vault_digest(paths)}.json" (not created)."""

def load_records(paths: TiromexPaths) -> dict[str, SourceRecord]:
    """Records keyed by citation string ``mirror:<root>/<rel>``.

    Missing file -> {}. Creates nothing. Raises StateError on unreadable bytes,
    invalid JSON, or a shape other than
    {"version": 1, "sources": {<citation>: {"sha256": str, "ingested_at": str}}}.
    """

def save_record(paths: TiromexPaths, citation: str, record: SourceRecord) -> None:
    """Read-modify-write the whole file under the caller's run lock; mkdir parents; atomic."""

def move_record(paths: TiromexPaths, old: str, new: str, record: SourceRecord) -> None:
    """Drop ``old``, store ``record`` under ``new``, one atomic write."""
```

Restore path: the state file is a cache, not the only truth. The vault's `source::` citations
are the durable provenance. With the file lost or deleted, every source is pending again;
`select_sources` treats a source that has no record but is cited by a tiromex note as
changed, so the backend receives its own notes and may only edit them, never duplicate them. A
source that produced no notes is simply re-ingested (cost: one backend call). Recovery is
therefore "delete the state file and run ingest", covered by a test.

### shared/sources.py

```python
SOURCE_SUFFIX = ".md"
MAX_SOURCE_BYTES = 1_048_576   # larger files are skipped with a warning, never read whole

class SourcePathError(ValueError):
    """Explicit PATH is missing, not a regular file, or under no registered present root."""

@dataclass(frozen=True, slots=True)
class MirrorFile:
    root: str
    rel: PurePosixPath
    path: Path           # root path / rel (unresolved)
    sha256: str
    mtime: float         # st_mtime

    @property
    def citation(self) -> str:   # str(MirrorCitation(self.root, self.rel))

@dataclass(frozen=True, slots=True)
class Move:
    old: str             # citation of the gone record
    new: MirrorFile

@dataclass(frozen=True, slots=True)
class Selection:
    pending: list[MirrorFile]    # taken this run, <= max_sources, sorted (root, rel)
    deferred: list[MirrorFile]   # pending beyond the cap
    settling: list[str]          # citations inside the settle window
    moves: list[Move]            # all detected moves (not capped)
    ambiguous: list[str]         # citations skipped as ambiguous move candidates
    absent_roots: list[str]      # configured roots not on this host
    warnings: list[str]          # scan warnings (oversize, unreadable), carried from the scan

@dataclass(frozen=True, slots=True)
class Scan:
    files: list[MirrorFile]
    absent_roots: list[str]
    warnings: list[str]          # "skipped <path>: larger than 1048576 bytes" / "unreadable: <err>"

def scan_mirrors(mirrors: MirrorRoots) -> Scan:
    """Walk every root whose ``root_path`` is not None, in ``mirrors.names()`` order.
    Takes regular files named ``*.md`` whose rel path has no part starting with ".",
    whose resolved path stays under the resolved root (symlink escapes are skipped),
    sorted by (root, rel.as_posix()). A file over MAX_SOURCE_BYTES (st_size) or an
    unreadable file is skipped with a warning. Hashes with ``hashlib.file_digest`` (streamed).
    """
    # ponytail: hashes every file each run; cache by (size, mtime_ns) in state if mirrors grow large.

def select_sources(
    scan: Scan,
    records: dict[str, SourceRecord],
    *,
    cited: frozenset[str],
    mirrors: MirrorRoots,
    now: dt.datetime,
    settle_minutes: int,
    max_sources: int,
) -> Selection:
    """The one pending predicate, shared by ingest and status.

    ``cited`` = every citation in a ``source::`` value of a parseable tiromex note.
    1. settling: now - mtime < settle_minutes * 60 seconds -> settling, nothing else
       (still counted as a peer in step 3).
    2. changed: a record exists for the citation and its sha256 differs -> pending.
       unchanged (record exists, same sha256) -> ignored.
       no record but the citation is in ``cited`` -> pending (lost or foreign state).
    3. no record and not cited: candidates = records whose sha256 equals the file's,
       whose root is present (mirrors.root_path not None) and whose citation resolves to
       MirrorStatus.MISSING (a MirrorCitationError counts as no candidate). peers = ALL
       scanned files with that sha256, settling ones and recorded ones included (so a copy
       ingested earlier through an explicit PATH keeps the case ambiguous).
       - len(candidates) == 1 and len(peers) == 1 -> Move(old=candidate, new=file)
       - len(candidates) >= 1 otherwise -> ambiguous (every settled peer listed)
       - len(candidates) == 0 -> pending (an identical copy whose old path still
         exists is a separate source).
    4. pending is cut at max_sources; the rest -> deferred. Moves are not capped: they
       make no backend call and are bounded by the record count.
    """

def file_for_path(mirrors: MirrorRoots, path: Path) -> MirrorFile:
    """Map an explicit PATH to its mirror file, in place, no copy.

    Raises SourcePathError: path missing or not a regular file ("source not found: <path>");
    not under any present root ("<path> is under no mirror root on this host; register its
    parent directory under mirrors in ~/.local/.config/buvis/buvis-bim.yaml first"). The root
    whose resolved path contains the resolved file wins; ties take the longest root path.
    """
```

### shared/lock.py

```python
class LockBusyError(RuntimeError): ...

def lock_path(paths: TiromexPaths) -> Path:
    """tx_state_dir() / f"{vault_digest(paths)}.lock"."""

@contextmanager
def tx_lock(paths: TiromexPaths) -> Iterator[Path]:
    """Non-blocking fcntl.flock(LOCK_EX | LOCK_NB) held for the block; released in
    ``finally`` (every BaseException). Raises LockBusyError naming the lock path."""
```

### shared/git.py

```python
GIT_REFUSAL = (
    "the vault is not inside a git work tree: bim tx ingest refuses to write there; "
    "run 'git init' in the vault root first"
)

class TxGitError(RuntimeError): ...

def tx_identity(settings: TxSettings) -> GitIdentity:
    """GitIdentity(settings.git_identity_name, settings.git_identity_email)."""

def require_work_tree(paths: TiromexPaths) -> Path:
    """Return work_tree_top(paths.vault_root); raise TxGitError(GIT_REFUSAL) when None."""
```

Commits use `bim.shared.git_commit.commit_paths(top, paths, message, identity)`, which already
passes `-c commit.gpgsign=false` and `GIT_AUTHOR_*`/`GIT_COMMITTER_*` overrides and commits only
the named pathspecs, so other staged index entries survive.

### shared/staging.py

```python
class ApplyError(RuntimeError):
    """Apply or commit failed; this source's own writes were rolled back."""

class ConcurrentChangeError(ApplyError):
    """A target changed or became dirty between plan and apply/commit."""

@dataclass(slots=True)
class WriteSet:
    top: Path                                  # git work-tree top
    paths: TiromexPaths                        # confinement root for add()
    writes: dict[Path, bytes]                  # absolute target -> new bytes
    originals: dict[Path, bytes | None]        # bytes the PLAN was built from; None = absent

    def add(self, path: Path, data: bytes, original: bytes | None) -> None:
        """Record a write. ``original`` is the exact bytes the caller parsed to build
        ``data`` (from the source's ``NoteSnapshot``), or None for a new file. It is NOT
        re-read here. Raises ApplyError unless confine_write(paths, path) passes."""

def confine_write(paths: TiromexPaths, path: Path) -> Path:
    """The one gate for every apply and recovery target: ``path`` must be absolute, hold no
    ".." part, lie under paths.folder without resolving, and no component from paths.folder down to it
    (the file included, when it exists) may be a symlink. Raises ApplyError."""

@dataclass(frozen=True, slots=True)
class RecordUpdate:
    """The state change that completes a source once its commit landed."""
    citation: str                 # new citation (the source, or a move's new path)
    sha256: str
    old_citation: str | None = None   # set for a move: drop this record

@dataclass(frozen=True, slots=True)
class NoteSnapshot:
    note: TxNote          # parsed from ``raw``
    raw: bytes            # the exact bytes read; the plan's ``original`` for this path
    file: Path            # absolute path

def read_snapshots(paths: TiromexPaths) -> tuple[dict[str, NoteSnapshot], list[str]]:
    """Read every iter_note_files file once (bytes, then parse_note on the UTF-8 text).
    Keyed by vault-relative path. Unreadable/unparseable files are skipped with a warning
    "skipped unparseable note <path>: <error>" and never become targets."""

def manifest_dir(paths: TiromexPaths) -> Path:
    """tx_state_dir() / "staging" / vault_digest(paths)."""

class RecoveryRequiredError(ApplyError):
    """Unstage or rollback failed; the manifest is kept. The run stops all further writes
    and the next run's recover_interrupted must succeed before any source is processed."""

class RecordPendingError(RuntimeError):
    """The commit landed but the source record could not be stored; the manifest is kept
    so recover_interrupted stores it on the next run. Carries ``sha``."""

def apply_and_commit(write_set: WriteSet, *, subject: str, tx_id: str, identity: GitIdentity,
                     manifest: Path, paths: TiromexPaths, record: RecordUpdate | None) -> str:
    """Write, recheck, commit exactly the write set, then store the record; return the sha.

    ``tx_id`` is unique per transaction: f"{run_id}-{n}" (run_id = run start
    "%Y%m%d%H%M%S" plus 8 hex chars of uuid4, n counts transactions in the run). The commit
    message is f"{subject}\n\nTx-Id: {tx_id}". ``record`` None = journal-only transaction.

    1. Recheck before any write: dirty_paths(top, ALL targets, new ones included, so a
       staged entry for an absent file counts) must be empty and
       every target's current bytes must equal ``originals`` (absent stays absent); else
       ConcurrentChangeError, nothing written.
    2. head_before = HEAD sha ("" when there is none). Write the manifest (atomic JSON:
       tx_id, subject, head_before, record fields or null, per path: vault-relative path,
       original base64 or null, written sha256, written git blob id) to ``manifest``.
    3. atomic_write_bytes each target (mkdir parents).
    4. Recheck before commit: every target's bytes equal what was written; else unwind
       (below) and ConcurrentChangeError.
    5. commit_paths(top, sorted targets, message, identity).
    6. When ``record``: save_record / move_record. A failure here (OSError, StateError)
       raises RecordPendingError(sha) and KEEPS the manifest.
    7. Unlink the manifest.
    Unwind, on GitCommitError or any BaseException raised in steps 3-5:
      a. landed = landed_commit(top, head_before, tx_id) is not None.
      b. landed -> keep the files, run step 6 (its failure -> RecordPendingError), unlink
         the manifest, then re-raise a BaseException (KeyboardInterrupt still stops the
         run) or return the sha for a GitCommitError raised after the commit.
      c. not landed -> unstage only the targets whose index entry still holds the blob we
         wrote (index_blobs(top, targets)[p] == written blob id), then rollback(...).
         Unlink the manifest only when both succeed; otherwise keep it and raise
         RecoveryRequiredError. Raise ApplyError (GitCommitError) or re-raise.
    """

def rollback(writes: dict[Path, bytes], originals: dict[Path, bytes | None]) -> list[str]:
    """Ownership-aware: restore a target only while it still holds our bytes
    (original bytes back, or unlink when it was absent); otherwise leave it and
    return a line "left in place, changed by another writer: <path>"."""

def recover_interrupted(paths: TiromexPaths, top: Path) -> list[str]:
    """Run under the lock before selection. For a leftover manifest, after every path in it
    passes confine_write (a manifest that fails is left in place and the run stops with
    an ApplyError naming it):
    - landed_commit(top, head_before, tx_id) found -> the commit landed: apply the record
      update when present, keep the files.
    - otherwise, per path: bytes == written -> unstage when the index blob is ours, then
      restore original or unlink; bytes != written -> leave it ("left in place, changed by
      another writer").
    Unlink the manifest when done. Return journal lines
    ("recovered interrupted apply: <subject>", one per action)."""
```

### bim/shared/git_commit.py (edit: two read helpers)

```python
_READS = frozenset({"ls-files", "status", "rev-parse", "log"})

def landed_commit(root: Path, since: str, needle: str) -> str | None:
    """The sha of the newest commit in ``since..HEAD`` (all of HEAD when ``since`` is "")
    with a whole message line equal to ``needle`` (``git log --format=%H -E
    --grep=^<re.escape(needle)>$``); None when there is none or HEAD is unborn.
    Callers pass ``needle = f"Tx-Id: {tx_id}"``; ``landed`` also requires that
    ``git show --name-only --format= <sha>`` lists every planned target."""

def index_blobs(root: Path, paths: Sequence[Path]) -> dict[Path, str]:
    """Index blob id per path (``git ls-files -s -z``), resolved+NFC keys like tracked_paths;
    paths not in the index are absent from the result."""
```

`staging.py` computes our blob id in process as
`hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()`.
<!-- ponytail: SHA-1 object format only; a sha256 repository needs `git hash-object` here. -->

### shared/payload.py

All models `ConfigDict(extra="forbid", populate_by_name=True)`; the wire schema uses aliases;
`require_strict_schema(IngestPayload)` must pass.

```python
class PayloadClaim(BaseModel):
    id: str = Field(min_length=1)
    statement: str = Field(min_length=1)

class DoubtTarget(BaseModel):
    to: str = Field(min_length=1)            # note handle (see conflicts.note_handle)
    claim: str | None = None

class PayloadDoubt(BaseModel):
    mode: str                                 # validated in DOUBT_MODE_VALUES
    claim: str | None = None
    rationale: str = Field(min_length=1)
    target: DoubtTarget | None = None

class NoteDraft(BaseModel):
    title: str = Field(min_length=1)
    type: str = "note"                        # validated in NEW_NOTE_TYPES
    concept_type: str = Field(alias="concept-type")   # validated in CONCEPT_TYPE_VALUES
    claims: list[PayloadClaim] = Field(default_factory=list)
    doubts: list[PayloadDoubt] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    mocs: list[str] = Field(min_length=1)     # index-note titles, with or without "§ "
    body: str = Field(min_length=1)

class NoteEdit(BaseModel):
    target: str = Field(min_length=1)         # handle of a note from THIS source's provenance
    title: str = Field(min_length=1)
    concept_type: str = Field(alias="concept-type")
    claims: list[PayloadClaim] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    body: str = Field(min_length=1)

class ConflictShape(str, Enum):
    APORIA = "aporia"; REFINE = "refine"; SUPERSEDE = "supersede"

class LinkTarget(BaseModel):
    to: str = Field(min_length=1)             # note handle
    claim: str | None = None

class ConflictEntry(BaseModel):
    new_note: int = Field(ge=0, alias="new-note")
    new_claim: str | None = Field(default=None, alias="new-claim")
    target: LinkTarget
    shape: ConflictShape
    rationale: str = ""

class CorroborationEntry(BaseModel):
    new_note: int = Field(ge=0, alias="new-note")
    target: LinkTarget
    rationale: str = ""

class IngestPayload(BaseModel):
    notes: list[NoteDraft] = Field(default_factory=list)
    edits: list[NoteEdit] = Field(default_factory=list)
    conflicts: list[ConflictEntry] = Field(default_factory=list)
    corroborations: list[CorroborationEntry] = Field(default_factory=list)
    # model_validator(after): every new_note < len(notes); edit targets unique.
```

### shared/render.py

```python
class RenderError(ValueError):
    """A draft or edit cannot become a valid tiromex note; fails the source."""

@dataclass(slots=True)
class RenderedNote:
    path: str            # vault-relative, e.g. "notes/tiromex/20261129143000.md"
    data: ZettelData     # mutable until staged
    def text(self) -> str: ...   # format.serialize(self.data)

class IdAllocator:
    """UTC 14-digit ids (master's PRD 00161 rule: ids are UTC); +1 s while the id is reserved
    this run or a file ``<id>.md`` exists anywhere under the tiromex folder (stems read once
    at init)."""
    def __init__(self, paths: TiromexPaths, start: dt.datetime) -> None: ...
    def next(self) -> tuple[str, dt.datetime]:
        """Return (id, created): created = start converted to UTC (``dt.UTC``), microsecond=0,
        bumped; id == created.strftime("%Y%m%d%H%M%S"). Notes write ``date`` as
        created.isoformat() (``+00:00``), so the tx validator's own-offset check agrees."""

def link_for(note_path: str, title: str) -> WikiLink:
    """WikiLink(target=note_path.removesuffix(".md"), title=title)."""

def render_draft(draft: NoteDraft, *, paths: TiromexPaths, allocator: IdAllocator,
                 citation: str, parents: list[WikiLink], max_body_lines: int,
                 warnings: list[str]) -> RenderedNote:
    """metadata: id, title, date (created.isoformat()), tags (forbidden and colon tags dropped),
    type, publish False, processed False, concept-type, assent "tentative", lifecycle
    "fleeting", claims (when any), doubts (when any; mapping keys mode/claim/rationale and
    target {to, claim} when set). reference: parent = format_links(parents), source = citation.
    sections: [(f"# {title}", body)]. Then parse_note(text, path) and validate_note(...,
    max_body_lines=max_body_lines); any diagnostic -> RenderError naming rule and message.
    Path: f"{folder_rel}/{id}.md" where folder_rel = paths.folder relative to vault_root."""

def render_edit(edit: NoteEdit, existing: TxNote, *, now: dt.datetime, max_body_lines: int,
                referenced_claims: frozenset[str]) -> RenderedNote:
    """Keep every metadata key not named below (id, date, type, publish, assent, lifecycle,
    doubts, unknown keys) and every reference key (parent, relations, source);
    replace title, concept-type, claims, tags, body; set updated = now.isoformat(),
    processed False, drop reviewed. ``referenced_claims`` = this note's claim ids named by
    any doubt target (its own or other notes', from the snapshots); dropping one of them
    raises RenderError. Validate as render_draft."""

def validate_final(text: str, path: str, *, max_body_lines: int) -> None:
    """parse_note + validate_note on the FINAL text of a new or edited note (after
    apply_links, conflict-side edits and MOC writes); any diagnostic -> RenderError."""
```

Dropped tags are returned to the caller through `RenderedNote`-independent warnings: `render_draft`
appends `"dropped tag <tag> on <path>"` to a caller-supplied `warnings: list[str]` keyword.

### shared/moc.py

```python
INDEX_TITLE_PREFIX = "§ "

@dataclass(slots=True)
class MocTarget:
    key: str                  # moc_key of the name
    path: str                 # vault-relative index note path
    title: str                # "§ <Name>"
    created: dt.datetime | None   # set for a new index note (id taken from the allocator)

@dataclass(slots=True)
class MocWrite:
    path: str
    new_text: str | None      # full new file text; None = block malformed, skip the write
    created: bool

def moc_key(name: str) -> str:
    """Strip a leading "§", surrounding whitespace, casefold."""

def resolve_mocs(names: list[str], index_notes: list[TxNote], *,
                 paths: TiromexPaths, allocator: IdAllocator) -> dict[str, MocTarget]:
    """Step 1, BEFORE any draft is rendered. Keyed by moc_key. Map each distinct name to
    the index note whose moc_key(title) matches (first by path), else take an id from the
    allocator for a new index note at f"{folder_rel}/{id}.md", title "§ <name, § stripped>".
    Draft parents are then [link_for(t.path, t.title) for each named target]."""

def fill_member_blocks(targets: dict[str, MocTarget], members: dict[str, list[WikiLink]],
                       snapshots: dict[str, NoteSnapshot]) -> list[MocWrite]:
    """Step 2, AFTER the drafts are rendered. ``members`` maps moc_key -> member links.
    New target: full index note text (type index, H1, members block). Existing target:
    edit the RAW snapshot bytes: replace only the span between MEMBERS_OPEN and
    MEMBERS_CLOSE, appending "- [[<target>|<title>]]" for each member not already linked
    inside the block; no block -> insert a new block before the backmatter separator (the
    first line equal to "---" after the front matter) or at the end. A block that fails
    the validator's members-block rule (not exactly one open before one close) ->
    new_text None."""
```

### shared/conflicts.py

```python
class TargetError(ValueError):
    """A backend-named target is outside tiromex, a symlink, missing, or not a concept note."""

@dataclass(slots=True)
class LinkPlan:
    edits: dict[str, ZettelData]   # existing note path -> edited data (conflict side)
    lines: list[str]               # journal lines

def note_handle(paths: TiromexPaths, vault_rel: str) -> str:
    """The prompt-facing name of a note: its path relative to the tiromex folder, without
    ``.md`` (e.g. "20261129143000", "sub/20261129143000"). No vault path reaches the backend."""

def handle_path(paths: TiromexPaths, handle: str) -> str:
    """Inverse of note_handle: f"{folder_rel}/{handle}.md". Raises TargetError for an empty,
    absolute, "..", "\\x00" or ".md"-suffixed handle."""

def resolve_target(paths: TiromexPaths, handle: str, concepts: dict[str, TxNote]) -> TxNote:
    """to = handle_path(paths, handle); confine(paths, to); confine_write(paths, vault_root/to)
    (no symlink component); ``to`` must be a key of ``concepts`` (concept notes read this
    source). Else TargetError."""

def require_claim(note: TxNote, claim: str | None, *, what: str) -> None:
    """None passes; otherwise ``claim`` must be an id in the note's claims, else
    TargetError(f"{what}: claim {claim!r} is not on {note.path}")."""

def apply_links(payload: IngestPayload, new: list[RenderedNote], *, paths: TiromexPaths,
                concepts: dict[str, TxNote], provenance: set[str], now: dt.datetime) -> LinkPlan:
    """For each conflict and corroboration, in payload order:
    - target in provenance -> drop, line "same-source match ignored: <new> -> <target>".
    - resolve_target fails, or require_claim fails for ``new_claim`` on the new note or
      ``target.claim`` on the target -> raise TargetError (fails the source).
    - target assent "rejected" -> drop, line "conflict <new> -> <target>: target already
      rejected; dropped, corroborates the existing rejection".
    - aporia: `contradicts` link both ways; a disagreement doubt on both sides
      (mode, claim, rationale or "aporia: both sides defensible", target {to, claim});
      existing side: updated = now, processed False, reviewed dropped.
    - refine: `narrower-than` link on the new note only.
    - supersede: `supersedes` link on the new note; existing assent -> "rejected" only.
    - corroboration: `supports` link on the new note only.
    Links merge into the reference value via parse_links/format_links without duplicates;
    titles come from the target note's title."""
```

Doubt targets on drafts (`PayloadDoubt.target.to`) pass through `resolve_target` and
`require_claim` too; a bad one raises `TargetError`. Rendered doubt targets store the
vault-relative path (`handle_path`), which the validator expects.

`apply_links` checks the target with `provenance` before `resolve_target`, comparing
`handle_path(target)` to the provenance paths.

### shared/journal.py

```python
RUNS_DIR = "runs"

@dataclass(slots=True)
class RunJournal:
    note_id: str
    created: dt.datetime
    path: str                       # f"{folder_rel}/runs/{note_id}.md"
    committed: list[str]; failed: list[str]; moved: list[str]
    deferred: list[str]; ambiguous: list[str]; skipped: list[str]
    notes_created: list[str]; notes_edited: list[str]
    conflicts: list[str]; corroborations: list[str]; mocs: list[str]; recovered: list[str]

    def has_work(self) -> bool:
        """True when committed, failed, moved, skipped or recovered is non-empty."""

    def text(self) -> str:
        """A tx-run note: id, title "Ingest run <YYYY-MM-DD HH:MM>", date created.isoformat(),
        tags [], type "tx-run", publish false, processed false; body H1 + "run: ingest" +
        one "## <Section>" per list ("_none_" when empty). Must pass validate_note."""
```

The journal id is the first id the run's `IdAllocator` hands out.

### prompts/__init__.py and prompts/ingest.md

```python
DEFAULT_VOICE: str          # klyreon's default voice text, unchanged
VOICE_FILE = "voice.md"     # in the tiromex folder
STARTER_MARKER = "Describe the voice every concept zettel is drafted in"

def load_voice(paths: TiromexPaths) -> tuple[str, str | None]:
    """Read <folder>/voice.md; with front matter use the body minus its H1. Empty text or
    text containing STARTER_MARKER -> (DEFAULT_VOICE, warning)."""

MAX_PROMPT_BYTES = 2_000_000

class PromptTooLargeError(ValueError): ...

def assemble_prompt(*, source_text: str, citation: str, claim_set: str, own_notes: str,
                    voice: str, max_body_lines: int) -> str:
    """Fill ingest.md with str.format; response_schema = json.dumps(wire_schema(IngestPayload)).
    Raises PromptTooLargeError when the UTF-8 prompt exceeds MAX_PROMPT_BYTES; the pipeline
    fails that source ("prompt too large: <n> bytes") without a backend call."""
```

Template placeholders exactly: `{voice}`, `{max_body_lines}`, `{claim_set}`, `{own_notes}`,
`{citation}`, `{source_text}`, `{response_schema}`; any literal brace in the template is doubled.
The template states: notes are tiromex concept notes, `mocs` are index titles, conflict and
corroboration `target.to` and doubt `target.to` must be a `note` handle from the claim set,
`edits` may only target a `note` handle from the own-notes list, never emit
ids/dates/sources/paths for new notes, the split rule (one to three claims on
thesis/argument/observation, none on aporia, body at most `{max_body_lines}` non-blank lines),
and the never-emit tags `person`/`book`/colon tags.
`claim_set` is `json.dumps({"claims": rows})`, each row of `collect_claims(notes outside
provenance)` with `zettel` replaced by `"note": note_handle(paths, zettel)`; `own_notes` is a
JSON list of `{"note", "title", "concept-type", "claims", "body"}` (handle, not path) for
provenance notes. The citation is `mirror:<root>/<rel>` (a mirror name, not a host path).
`citation` and `source_text` are the only source inputs. No structured field of the prompt
(handles, citation) carries an absolute or vault-relative path (tested with a sentinel
vault path). Free text (source text, voice, tiromex bodies and claims) is content the PRD
allows and is sent as is; the private-note sentinel test proves no note outside tiromex
is read.

### ingest.py

```python
@dataclass(frozen=True, slots=True)
class IngestLimits:
    max_sources: int
    timeout_seconds: int
    max_body_lines: int
    settle_minutes: int

class CommandTxIngest:
    def __init__(self, paths: TiromexPaths, mirrors: MirrorRoots, *, backend: Backend | None,
                 identity: GitIdentity, limits: IngestLimits, path: Path | None = None,
                 dry_run: bool = False, now: dt.datetime | None = None) -> None: ...

    def execute(self) -> CommandResult:
        """Return CommandResult; never raises for expected failures.
        - not a git work tree -> success False, error GIT_REFUSAL.
        - path given and file_for_path fails -> success False, error from SourcePathError.
        - dry_run -> selection only (no backend call, no lock, no state, no temp dirs),
          output lists would-ingest / moves / settling / deferred / ambiguous; success True.
        - lock busy -> success True, warnings ["another bim tx run holds the lock: <path>"],
          output "nothing done".
        - StateError -> success False.
        - otherwise run_ingest; success = no failed source; error "<n> source(s) failed"
          when any failed; output = summary lines; metadata = {"committed", "failed",
          "moved", "deferred", "settling", "ambiguous", "journal", "commits"}.
        ``backend`` may be None only with dry_run (the CLI builds none for a dry run)."""
```

### shared/pipeline.py

```python
@dataclass(slots=True)
class IngestContext:
    paths: TiromexPaths
    mirrors: MirrorRoots
    backend: Backend
    identity: GitIdentity
    limits: IngestLimits
    top: Path
    now: dt.datetime

@dataclass(slots=True)
class IngestRun:
    journal: RunJournal
    commits: list[str]
    warnings: list[str]
    settling: list[str]

def run_ingest(ctx: IngestContext, *, only: MirrorFile | None) -> IngestRun:
    """Caller holds tx_lock. Order: require_strict_schema(IngestPayload) ->
    recover_interrupted (a RecoveryRequiredError stops here, no source runs) -> load_records
    -> scan + selection -> moves -> pending sources in
    order -> a journal-only transaction when the journal changed after the last commit.
    ``only`` (explicit PATH): bypasses the settle window and the cap; an unchanged hash ->
    warning "unchanged, nothing to ingest: <citation>"; a unique move -> that move only;
    an ambiguous move candidate -> ingested as a new source (the human chose the file;
    no record is moved). A RecordPendingError stops the run: remaining sources are not
    processed, the result fails naming the landed sha, and the next run recovers it."""
```

Per source (`_ingest_one`), with `KeyboardInterrupt` and every other `BaseException` from the
backend call propagating untouched (nothing has been written yet):

1. Read the file as UTF-8 (decode/OS error fails the source). Re-hash; a hash that changed
   since the scan fails the source with "changed during the run".
2. `snapshots = read_snapshots(paths)` (fresh per source, so the claim index includes
   earlier commits). Every later read of an existing note uses these snapshots.
   `provenance` = paths of concept notes whose `sources(data)` contains the citation.
3. `payload = ctx.backend.complete(LLMRequest(prompt), IngestPayload, timeout=limits.timeout_seconds)`.
   `BackendError` fails the source with `backend failed (<reason>): <detail>`.
4. Target filter, right after the backend call and BEFORE planning: `blocked` = snapshot
   paths in `dirty_paths(top, all snapshot paths)` (modified, staged or untracked) or whose
   current bytes differ from `snapshots[path].raw` (another writer changed them during the
   call), plus existing index notes that fail `confine_write`. Planning never builds an
   existing-file write for a blocked path: the edit, conflict-side edit or MOC write is
   dropped with journal line `skipped changed file: <path> (<why>)` (links and doubts on
   the new notes still land). New files always land. When a dropped target was a provenance
   edit, the source record is held: `record=None`, journal line
   `record held, own-note edit skipped: <path>`; the source stays pending and the next run
   retries it with its own notes (the new notes committed now are among them).
5. Plan the survivors, in this order: `IdAllocator` (shared across the run); `resolve_mocs`
   over the union of every draft's `mocs`; `render_draft` per note with its parents from the
   resolved targets; `apply_links`; `render_edit` per surviving edit (target handle must map
   into provenance and resolve via `resolve_target`, else `TargetError`;
   `referenced_claims` = ids named by doubt targets in the snapshots PLUS by this payload's
   draft doubts and conflict `target.claim`s, so a same-transaction reference cannot lose
   its claim); `fill_member_blocks` with the rendered members; `validate_final` on every
   new and edited note text (MOC writes included). A MOC write with `new_text None` is
   skipped with `skipped malformed members block: <path>`. `RenderError`/`TargetError` fail
   the source.
6. Build the `WriteSet`: each existing target with `original = snapshots[path].raw`, each
   new file with `original=None`; add the journal (`journal.text()`, with this source listed
   as committed; its own original is the bytes this run last committed, or None).
   `apply_and_commit(subject=f"tx ingest: {citation}", tx_id=..., record=RecordUpdate(citation,
   sha256) or None)`. A `ConcurrentChangeError` (the milliseconds between step 4 and the
   write) or other `ApplyError` fails the source; its committed entry is replaced by a
   failed one. `RecoveryRequiredError` and `RecordPendingError` stop the run at once: no
   further transaction (journal included), result failure naming the kept manifest.
7. After any failed source: a journal-only transaction (`record=None`, subject
   `tx ingest: run journal <note_id>`) commits the journal at once, so a later interrupt
   cannot lose the failure.

Moves (each one its own transaction, before the pending sources):
- Recheck at move time: the old citation still resolves to MirrorStatus.MISSING, the new
  file's hash is unchanged, and no other scanned file has gained the same hash; otherwise
  skip with `skipped move: <old> (changed)` and leave both as they are.
- Every parseable tiromex note whose `sources(data)` contains `old` gets exactly that element
  replaced by the new citation (other citations kept, order kept, joined with ", "); notes
  are rewritten from their snapshot raw bytes by replacing the `- source:: ` line value, so
  nothing else in the file changes.
- An unparseable tiromex note whose raw bytes contain `old`, or a dirty or changed citing
  note, aborts the move: journal `skipped move: <old> (<path>: <why>)`, record unchanged.
- `apply_and_commit(subject=f"tx ingest: move {old} -> {new}", record=RecordUpdate(new, sha256, old))`.

### status.py (edit)

```python
class CommandTxStatus:
    def __init__(self, paths, *, maintenance_window_days=7, prune_window_days=365,
                 pruning_enabled=False, now=None,
                 mirrors: MirrorRoots | None = None, settle_minutes: int = 10,
                 max_sources: int = 5) -> None: ...
```

A tenth line after `git:`: `sources: <p> pending, <s> settling, <m> moves, <a> ambiguous`
(p = len(pending) + len(deferred)), or `sources: no mirror roots configured` when
`mirrors` is None or has no names, with ` (not on host: a, b)` appended when roots are absent.
`StateError` -> line `sources: state unreadable` plus a warning. Metadata gains `pending_sources`.
Status stays read-only. It computes `cited` from the notes it already reads and passes it to
`select_sources`; scan warnings and ambiguous citations go to `CommandResult.warnings`, the
same as ingest and dry-run.

### dependencies.py (edit)

```python
def get_tx_backend(settings: BimSettings, name: str | None = None) -> Backend:
    """name = name or settings.tx.backend. Entries = settings.llm; when name == "claude"
    and it is absent, add ClaudeBackendSettings(kind="claude"). Return
    build_registry(entries).get(name, unattended=True); raises LLMConfigError."""
```

### tx_cli.py (edit)

```
bim tx ingest [PATH] [--backend NAME] [--max-sources N] [--timeout SECONDS] [--dry-run]
```

`PATH` is `click.Path(path_type=Path)` without `exists=True`. Callback validates
`--max-sources >= 1` and `--timeout >= 1` with `console.panic`; defaults come from
`settings.tx`. Builds the backend with `get_tx_backend` (skipped on `--dry-run`), catching
`LLMConfigError` -> `console.panic`. Renders with `console.report_result(result, literal=True)`
and `ctx.exit(1)` on failure. Calls `_warn_if_overdue` like the other commands.

### tools/lib/qualify_bim_tx.py

`uv run python tools/lib/qualify_bim_tx.py [--report PATH]`. `RUNS = 3` is a constant (no
flag lowers it). For each provider in `("claude", "llamacpp")`: three consecutive runs, each in
a fresh temp vault (`git init` under `tempfile.mkdtemp()`, never inside the checkout) seeded by
the fixture module loaded with `importlib.util.spec_from_file_location` from
`<repo>/tests/tools/bim/tx/fixtures/ingest.py` (that module imports no pytest), with an isolated
`XDG_STATE_HOME`, ingesting every fixture source with `CommandTxIngest`. Backends are built from
explicit settings, never the user's config: `ClaudeBackendSettings(kind="claude",
model=QUAL_CLAUDE_MODEL)` (module constant, default `"sonnet"`, recorded) and
`HttpBackendSettings(kind="llamacpp", endpoint="http://127.0.0.1:8080", model=<id>)`, where
`<id>` is `data[0].id` from `GET http://127.0.0.1:8080/v1/models`; an unreachable endpoint or an
empty model list fails the provider. A run passes when `validate_tiromex` returns no
diagnostic, every source committed, and each conflict fixture produced exactly its one expected
shape. Probe `claude --version` and llama.cpp `GET /props` (`build_info` when present,
else recorded as "not reported"). Writes the report (versions, model ids, backend settings,
per-run results, timestamp) and exits 1 when any provider is missing or any run fails; a
missing provider is a failure, never a skip.

## Data flow

```text
bim tx ingest
  tx_cli -> settings, get_tiromex_paths, get_mirror_roots, get_tx_backend
  CommandTxIngest.execute
    require_work_tree ------------------------------ refuse outside git
    [PATH] file_for_path --------------------------- in place, no copy
    dry_run? scan_mirrors + load_records + select_sources -> report, write nothing
    tx_lock(paths)
      run_ingest
        recover_interrupted(manifest)
        scan_mirrors -> select_sources(records, cited) -> pending | deferred | settling | moves | ambiguous
        moves: rewrite source:: citations -> apply_and_commit -> move_record
        per pending source (sorted, <= cap):
          read text, re-hash
          read_snapshots -> provenance, claim set (excluding provenance)
          assemble_prompt(source, voice, claim set, own notes, schema)
          Backend.complete(LLMRequest, IngestPayload, timeout)  <- no vault path, no tools
          resolve_mocs / render_draft / apply_links / render_edit / fill_member_blocks
          validate_final; target filter (dirty or changed -> skip) -> WriteSet (+ journal)
          apply_and_commit (recheck vs snapshot, manifest, atomic writes, recheck,
                            exact-path commit, save_record only after the commit)
        journal-only transaction after a failure and at the end if needed
  CommandResult -> console.report_result
```

## Reuse inventory

- `bim/commands/tx/shared/paths.py`: `TiromexPaths`, `confine(paths, rel)` (rejects `..`,
  absolute, resolved-outside), `iter_note_files`, `to_vault_rel`, `tx_state_dir()`.
- `bim/commands/tx/shared/format.py`: `parse_note`, `read_note`, `serialize`, `parse_links`,
  `format_links`, `relations`, `parents`, `sources`, `link_file`, `WikiLink`, enums,
  `CONCEPT_TYPE_VALUES`, `DOUBT_MODE_VALUES`, `NEW_NOTE_TYPES`, `FORBIDDEN_TAGS`,
  `MEMBERS_OPEN`/`MEMBERS_CLOSE`, `TX_RUN_TYPE`, `INDEX_TYPE`.
- `bim/commands/tx/shared/claims.py`: `collect_claims(notes)` builds the claim set rows.
- `bim/commands/tx/shared/validator.py`: `validate_note` gates every rendered note and the journal.
- `bim/shared/mirrors.py`: `MirrorRoots.root_path/resolve/names`, `MirrorCitation`,
  `parse_citation`, `MirrorStatus.MISSING`, `LOCAL_CONFIG_HINT`.
- `bim/shared/git_commit.py`: `commit_paths`, `dirty_paths`, `tracked_paths`, `unstage_paths`,
  `work_tree_top`, `GitIdentity`, `GitCommitError`.
- `bim/shared/llm`: `Backend`, `LLMRequest`, `BackendError`, `LLMConfigError`,
  `build_registry`, `require_strict_schema`, `wire_schema`, `ClaudeBackendSettings`.
- `buvis.pybase.filesystem.atomic_write_bytes`/`atomic_write_text`.
- `buvis.pybase.zettel...ZettelData`, `MarkdownZettelFormatter` via `format.serialize`.
- Port references (read, never imported): klyreon `ingest/pipeline.py`, `ingest/render.py`,
  `ingest/conflicts.py`, `ingest/moc.py`, `run/staging.py`, `run/lock.py`, `run/trail.py`,
  `backends/base.py`, `prompts/`, and fixtures under `tests/tools/klyreon/fixtures/ingest/`.
- Id allocation: greps `allocate`, `collision`, `unique_id`, `free_id` over `src/tools/bim` and
  `src/lib/buvis/pybase/zettel` found only doc's `resolve_collision` (filename slug + PDF, not
  note ids) and `CreateZettelUseCase` retry (template-driven, writes the file itself), so a
  small `IdAllocator` is written instead.
- Locking: greps `flock`, `vault_lock`, `LockBusy` over `src/tools/bim` and `src/lib` found
  nothing outside klyreon, so `shared/lock.py` ports klyreon's 20-line lock.

## Alternatives considered

1. **Smallest diff: wrap klyreon's pipeline.** Call klyreon's `ingest_source` with an adapter.
   Rejected: klyreon writes `wiki/notes` with frontmatter relations, moves sources into an
   archive, and is deleted by 00155; the tiromex format and mirror model differ in every layer.
2. **Port klyreon module by module, adding a provenance layer (chosen).** Keeps the proven
   staging/conflict/MOC logic shapes, swaps the format to bim notes, replaces the archive move
   with hash records, and adds what the PRD asks beyond klyreon: provenance-bound edits, dirty
   targets, ownership-aware rollback, crash recovery, aggregate journal. The extra size buys the
   M23a/M24/M24a guarantees the discovery calls blocking.
3. **Single transaction per run.** One commit holding every source. Simpler rollback, but one
   bad source would void the others and later sources could not see earlier claims
   (discovery nice-to-have). Rejected.

Smaller choices: dry-run previews selection without calling the backend (the only way to keep
"writes nothing anywhere": every CLI backend runs in a temp dir); provenance is derived from
notes' `source::` values rather than stored in state (one source of truth that moves keep
current); MOCs are named by title, not path (no path input to confine); MOC blocks are edited
as raw text so human prose survives byte for byte.

## Risks & edge cases

- **Provenance trust**: an edit naming a note outside provenance fails the whole source, never
  applies. Same-source conflict and corroboration rows are dropped and journaled.
- **Hard kill mid-apply**: the manifest lets the next run roll back uncommitted writes it owns,
  keeping committed ones; when the commit landed it also stores the record the manifest
  carries, so a kill between commit and `save_record` does not re-ingest the source.
- **Interrupt during commit**: `apply_and_commit` checks whether HEAD moved to its own commit
  before unwinding, so it never rolls back a landed commit and never leaves its blobs staged.
- **Change during the backend call**: originals are the bytes the plan was built from; a
  note another agent changed (committed or not) during the call is skipped and journaled at
  step 5, never overwritten from a stale parse, and the rest of the source still lands.
- **Lost state file**: citations in the vault rebuild provenance; a cited source without a
  record is treated as changed, so a lost ledger costs backend calls, not duplicate notes.
- **Prompt size**: a source over 1 MiB is never read. The claim set grows with tiromex.
  ponytail: the whole claim set goes in every prompt; trim to a budget (or a retrieval step)
  when the backend starts rejecting prompts for size.
- **Kill during the backend call**: no write has happened; `run_cli` kills the CLI group in
  `finally`; lock released in `finally`.
- **Concurrent writers**: the lock serializes tx only. Recheck before write and before commit,
  ownership-aware rollback, and exact-path commits keep other agents' bytes and index entries.
- **Dirty conflict target**: the new note keeps its one-sided link while the target is skipped;
  validate stays clean because relations need no reciprocity.
- **Symlinked targets**: every write and recovery target passes `confine_write`; named targets
  also pass `resolve_target`.
- **Ambiguous moves** stay pending and are reported in the command warnings and `tx status`
  (not journaled: they change nothing). The exit is an explicit `bim tx ingest PATH`, which
  ingests the chosen file as a new source; no owner is guessed.
- **Large mirrors**: every run hashes every `*.md` (ponytail note with the cache upgrade path).
- **Local model payload size**: the one-call payload may be too large for the local model. Task 5
  measures it; on failure it splits drafting and conflict detection into two calls and repeats
  the full qualification.
- **Next changes**: 00154 maintain reuses `tx_lock`, `apply_and_commit`, `tx_identity` and the
  journal; 00154 also registers `CommandTxIngest` in serve and TUI, which the constructor's plain
  values allow. Master's 00161 UTC ids are already followed by `IdAllocator`. A
  per-file hash cache would extend `state.py`'s record without changing callers.

## Test strategy outline

- `test_sources.py`: sorted cap and deferral; settle window by mtime (`os.utime`); changed hash
  pending again; unchanged ignored; absent root reported, not scanned; hidden dirs and non-`.md`
  skipped; explicit PATH in place (bytes unchanged), unregistered parent and missing path
  errors; move by hash with record and `source::` rewrite and no backend call; deleted old path
  without a new file leaves the record; identical copies both present stay separate sources;
  ambiguous candidates skipped (a settling identical copy counts as a peer) and explicit PATH on
  one ingests it as new; move recheck; multi-source note keeps its other citations; unparseable
  citing note aborts the move; oversize source skipped with a warning; deleted state file
  re-ingests cited sources as changed (edits, no duplicate notes); `tx status` pending count
  equals ingest's selection; mirror files byte-identical after every test; read-only commands
  create no state file.
- `test_run_safety.py`: git refusal; lock busy and release on `BaseException`; interrupted
  backend (`KeyboardInterrupt` from `RecordingBackend`) leaves no note, commit or record and the
  next run ingests; commit failure (failing pre-commit hook) rolls back byte for byte and
  unstages; unrelated staged file and dirty file bytes unchanged; untracked existing target
  skipped and journaled; a note changed and committed during the backend call is skipped,
  not overwritten; a skipped own-note edit holds the record; concurrent change between plan
  and commit; a target staged by another writer keeps its index entry after rollback;
  recovery after HEAD advanced past the landed commit keeps the files and stores the record;
  record write failure after commit stops the run and the next run recovers; a manifest path
  outside the folder is refused; caught failure then interrupt keeps the failure journaled;
  manifest recovery;
  identity and unsigned commit under hostile `GIT_AUTHOR_*` and `commit.gpgsign=true`;
  dry-run zero-write (snapshot of the whole tmp tree including state, no lock file).
- `test_conflicts.py`: aporia, refine, supersede shapes on both sides; rejected target dropped;
  bad targets (outside folder, `..`, symlink, missing, plain note) fail only their source; doubt
  target confinement; same-source suppression; MOC create, append, prose preserved, malformed
  block skipped.
- `test_ingest.py`: happy path note validity; unchanged rerun makes no backend call, commit or
  journal; changed source edits only its own notes; edit outside provenance fails; next source
  sees the earlier source's claims; private-note sentinel never in recorded prompts and no
  absolute or vault-relative path in prompts (handles only); unknown claim ids fail the source;
  final-text validation catches an invalid link added by `apply_links`; voice fallback and starter text not sent; one journal per run
  included in commits; failed-only run journals; `-k cli` tests for `--backend`,
  `--max-sources`, `--timeout`, `--dry-run`, missing PATH and bad option values.
- `test_live_ingest.py`: runs the qualification only with `BUVIS_BIM_TX_LIVE=1`; otherwise
  skipped (the runner script, not this test, is the completion gate).
- Fixtures (`fixtures/ingest.py`) rebuild klyreon's conflict cases (aporia doubt, aporia note,
  refine, supersede, rejected target) and sources as tiromex notes and mirror files in code,
  with no klyreon import, plus `RecordingBackend(payloads | callable)` that records every
  `LLMRequest`.

## Review log

Dispatch 1 (Claude) blockers, all fixed in this doc:
- B1 MOC parents needed before `render_draft`, but `plan_mocs` ran after: split into
  `resolve_mocs` (before drafts) and `fill_member_blocks` (after), step 4 order fixed.
- B2 originals snapshotted after the backend call let a concurrent committed change be
  overwritten: `NoteSnapshot`/`read_snapshots` added; `WriteSet.add` takes the plan's bytes.
- B3 interrupt in `apply_and_commit` could leave blobs staged or roll back a landed commit:
  `head_before` + landed check, unstage before rollback, manifest kept until rollback
  succeeds; `RecordUpdate` in the manifest so the record is stored after a landed commit
  (folds in non-blocker N1).

Dispatch 1 non-blockers (recorded, not fixed unless noted):
- N1 kill between commit and `save_record` re-ingests the source (folded into the B3 fix).
- N2 `atomic_write` is a module, not a function (editorial fix applied: `atomic_write_bytes`).
- N3 work-tree gate anchored at `vault_root`, not the tiromex folder; prefer
  `work_tree_top(paths.folder)`.
- N4 closed vocabularies typed `str` give the llama.cpp grammar no enum; `complete()` skips
  `require_strict_schema`, so call it once at `run_ingest` start.
- N5 `render_draft` warnings keyword missing (editorial fix applied); notes changed by
  `apply_links` and conflict-side edits are never re-validated before commit.
- N6 `voice.md` inside the tiromex folder is scanned as a note; define its required shape.
- N7 ambiguous moves have no exit and `has_work` omits them; explicit PATH on an ambiguous
  file undefined.
- N8 mirror scan: in-root symlinks duplicate sources, silent unreadable skips, uncaught
  `MirrorCitationError` on record keys.
- N9 existing MOC index notes are not symlink-checked before `fill_member_blocks` edits them.
- N10 the new status line breaks tests pinning 9 lines and `lines[8]`; append it last and
  update `test_new_status.py`/`test_cli.py` deliberately.
- N11 PRD asks deterministic smoke tests for the other adapter kinds (command/ollama/openai).
- N12 qualification runner cannot import `tests/` fixtures as a package and needs explicit
  claude/llamacpp settings rather than user config.
- N13 `max_sources_per_run`/`source_timeout_seconds`/`max_zettel_body_lines` unbounded in config.
- N14 citations not NFC-normalized (macOS NFD filenames break provenance matching).
- N15 a caught failure is lost from the journal if a later source is interrupted.

Dispatch 1 questions (recorded):
- Q1 should the rejected-target drop apply to corroborations (klyreon drops conflicts only)?
- Q2 do vault-relative tiromex paths in the prompt count as "vault paths"?
- Q3 per-host state against a shared vault re-ingests everything on a second host.
- Q4 a dirty provenance edit is skipped and the hash still saved, so the update is lost.
- Q5 `render_edit` coverage of assent/lifecycle/unknown keys and renamed claim ids.

dispatch 1 (claude): cardinal-sin 0, blocker 3, non-blocker 15, question 5

Dispatch 2 (codex; read-only sandbox could not read local files, so it judged the doc, the
PRD summary and git docs only). Cardinal sins and blockers, all fixed in this doc:
- C1 state ledger had no restore path: documented restore (citations are the durable truth;
  a cited source without a record counts as changed) plus a test; `select_sources(cited=)`.
- C2 unbounded scan/prompt: `MAX_SOURCE_BYTES` skip with warning, streamed hashing; claim-set
  growth recorded as a ponytail ceiling with its upgrade path.
- B1 recovery trusted HEAD's subject: unique `Tx-Id` trailer and `landed_commit(since..HEAD)`.
- B2 unstage could clear another writer's index entry: unstage only paths whose index blob is
  ours (`index_blobs`).
- B3 a target dirtied during the backend call failed the whole source: step 5 target filter
  now runs after the call and skips dirty or changed targets.
- B4 a skipped own-note edit still saved the hash: record held (`record=None`), source stays
  pending (also answers dispatch 1 Q4).
- B5 record write failure after a landed commit had no outcome: `RecordPendingError`, manifest
  kept, run stops, next run recovers.
- B6 journal-only commits had no transaction shape and failures could be lost to a later
  interrupt: `record: RecordUpdate | None`; journal committed right after each failure (also
  closes dispatch 1 N15).
- B7 moves ignored settling peers and lacked a move-time recheck: peers include settling files;
  recheck before each move; explicit PATH on an ambiguous file ingests it as new (also closes
  dispatch 1 N7).
- B8 moves could drop other citations or miss unparseable notes: replace only the matching
  element in the `source::` line; an unparseable citing note aborts the move.
- B9 no common write confinement: `confine_write` gates every WriteSet and manifest path
  (also closes dispatch 1 N9).
- B10 final note text bypassed validation and claim ids were unchecked: `validate_final`,
  `require_claim`, `render_edit(referenced_claims=)` (also closes dispatch 1 N5 and Q5).
- B11 the prompt carried vault-relative paths: opaque note handles (`note_handle`/`handle_path`)
  (also answers dispatch 1 Q2).
- B12 qualification could run fewer than three times and not pin the model: `RUNS = 3`,
  llamacpp settings pinned to the `/v1/models` id, explicit settings (also closes dispatch 1 N12).

Dispatch 2 non-blockers (recorded): ambiguous-only runs vs the journal (resolved by B7's text:
reported, not journaled); scan omissions invisible (scan warnings now flow to status, dry-run
and ingest); voice fallback for missing/unreadable/symlinked voice.md unspecified.

Dispatch 2 questions (recorded): repository contracts unverified by codex (dispatch 1 verified
them against the code); moves bypass the cap (answered in `select_sources`: no backend call,
bounded by records); no Windows lock contract (`fcntl` is POSIX-only, as klyreon was).

dispatch 2 (codex): cardinal-sin 2, blocker 12, non-blocker 3, question 3

Dispatch 3 (codex verification; again judged the doc text only, local reads failed).
Adjudicated after the ceiling, every item closed by a doc fix or a recorded rejection; the
fixes below were not re-reviewed by a further dispatch (ceiling reached):
- C1 restore after a move with the ledger lost, and changed cited sources may still add notes:
  REJECTED as a cardinal sin. A restore path exists (delete state, run ingest); the double
  failure (ledger lost AND file moved) can only produce duplicate notes, which validate and
  maintain surface, never data loss. A changed source adding notes for new material is the
  PRD's M23a behavior.
- C2 scan and prompt work: FIXED in part, `MAX_PROMPT_BYTES` + `PromptTooLargeError` fail the
  source before any backend call. Scan cost stays O(mirror) with a 1 MiB per-file cap and
  streamed hashing; REJECTED as unbounded (per-run cap, per-file cap, timeout, single user).
- B1 index-only change during apply: FIXED the real part, step 1 checks `dirty_paths` for ALL
  targets (a staged entry of an absent file counts). A same-bytes stage by another writer is
  REJECTED: the committed content equals the validated bytes.
- B2 blob equality vs another writer staging identical content, clean filters, sha256 repos:
  REJECTED (identical content loses nothing; the vault has no clean filters; the sha256 case
  carries a ponytail note with the `git hash-object` upgrade).
- B3 confinement: FIXED, `..` rejected, `WriteSet.paths` carries the root. Path-component
  races between check and write are REJECTED for a single-user vault.
- B4 `Tx-Id` substring match: FIXED, whole-line regex match plus target-set check.
- B5 run continued after failed rollback: FIXED, `RecoveryRequiredError` stops the run and the
  next run recovers first.
- B6 target filter ran after validation: FIXED, filter is step 4 before planning.
- B7 same-transaction claim references: FIXED, `referenced_claims` includes this payload's refs.
- B8 explicit PATH turned ambiguity into a later guessed move: FIXED, peers include recorded files.
- B9 move recheck cannot see peers created after the scan: REJECTED (seconds-wide window in a
  single-user vault; the recheck covers the old path and the new hash).
- B10 free text may contain paths: wording FIXED; scrubbing source or tiromex content is
  REJECTED as outside the PRD, which forbids vault paths as structured context, not content.
- B11 qualification model identity: FIXED, Claude model pinned by `QUAL_CLAUDE_MODEL`,
  llama.cpp `/props` build info recorded.

Merge note (2026-11-29, peer session merged master into this branch during the review): master
made bim ids UTC (00161); `IdAllocator` now allocates UTC ids with `+00:00` dates so the tx
validator's own-offset check agrees.

dispatch 3 (codex): cardinal-sin 2, blocker 11, non-blocker 0, question 0
