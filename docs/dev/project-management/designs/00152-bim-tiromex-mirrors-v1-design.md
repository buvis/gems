# Design: 00152 bim mirror roots and article migration

PRD: `docs/dev/project-management/prds/wip/00152-bim-tiromex-mirrors-v1.md`
Requirements source: discovery 00149, M9, M13 to M17 and "Config shape (decided)". The discovery says `BimSettings` "loses `path_articles`"; the PRD overrides that with a migration-only alias, and this design follows the PRD.

## Architecture fit

- Mirror resolution is bim-wide, not tx-only: article creation, the migration, `bim tx validate` and later ingest (00153) all use it. It lives in `src/tools/bim/shared/mirrors.py`, beside `article_archive.py` and `llm/`. It uses only the stdlib, so `settings.py` can import it. It never imports `bim.commands.*`. It does no console output and no `sys.exit`.
- Config uses the 00122 loader as it is. `mirrors` is a map keyed by root name. `_deep_merge` merges dicts per key, so `~/.local/.config/buvis/buvis-bim.yaml` adds or replaces one root without restating the others. No loader code changes.
- Git writes go through one new bim-wide helper, `src/tools/bim/shared/git_commit.py`. It ports `klyreon/vault/git.py:commit` (exact paths, per-invocation identity, env override, no global config) and adds literal pathspecs, rollback helpers and lock-free reads. Cross-tool imports are forbidden and 00155 deletes klyreon, so the code is ported, not imported. 00153 and 00154 reuse it with the tx identity.
- One creation path: `CommandCreateNote` stays the only article writer. The CLI (scripted and TUI) and the serve `create_note` action pass it a `MirrorRoots` and a root name instead of `path_articles`.
- Migration is a new command class, `CommandMigrateArticles`, that returns `CommandResult`. The CLI (`bim migrate-articles`) and the serve action `migrate_articles` drive the same class. It follows the `CommandMigrateLayout` pattern (skip and report, per-file reasons, `info`/`warnings`/`metadata`).
- Request-derived paths: the serve actions take no path into a mirror. Article file names come from the title through `archive_file_name` plus `MirrorRoots.write_target` confinement. The migration action ignores `file_path` and reads only the server's own settings.

## Module placement

New files:

- `src/tools/bim/shared/mirrors.py` - citation parsing, root resolution, availability, write confinement, exporter-owned guard, settings checks.
- `src/tools/bim/shared/git_commit.py` - `GitIdentity`, `BIM_GIT_IDENTITY`, `GitCommitError`, `work_tree_top`, `tracked_paths`, `dirty_paths`, `commit_paths`, `unstage_paths`. **Not in the PRD path list**: needed so create, migration and 00153/00154 share one exact-path commit implementation. The plan allowlist must include it.
- `src/tools/bim/commands/migrate_articles/__init__.py` - `__all__ = ["CommandMigrateArticles", "MigrateArticlesServices"]`.
- `src/tools/bim/commands/migrate_articles/plan.py` - read-only planning and `article::` line parsing. It makes no writes, so dry-run purity can be reviewed in one file. (The PRD names only `migrate_articles.py`. The split keeps both files well under 800 lines.)
- `src/tools/bim/commands/migrate_articles/migrate_articles.py` - execution phases and the report.
- `tests/tools/bim/test_mirrors.py`, `tests/tools/bim/test_migrate_articles.py`.

Edited files:

- `src/tools/bim/shared/article_archive.py` - mirror-relative naming, crash-safe exclusive write.
- `src/tools/bim/commands/create_note/create_note.py` - mirror target, git gate, scoped commit, rollback.
- `src/tools/bim/settings.py` - `mirrors`, `mirror_articles_root`, validators; `path_articles` stays as a legacy field.
- `src/tools/bim/dependencies.py` - `get_mirror_roots`.
- `src/tools/bim/note_write_cli.py` - create wiring; new `migrate-articles` command.
- `src/tools/bim/tui/create_note.py` - `mirrors`, `mirror_articles_root` replace `path_articles`.
- `src/tools/bim/params/serve.py`, `src/tools/bim/serve_cli.py`, `src/tools/bim/commands/serve/serve.py`, `_app.py`, `_security.py` (`AppState`), `_actions.py` (create wiring, new handler, registry entry).
- `src/tools/bim/commands/tx/validate.py` - availability notices.
- `src/tools/bim/commands/tx/shared/validator.py` - `_check_sources` uses `parse_citation`; new `source_availability`. **Named in the dispatch, not in the PRD list.**
- `src/tools/bim/commands/tx/shared/format.py` - one line: `MIRROR_PREFIX` is imported from `bim.shared.mirrors` (one source of truth). **Not in the PRD list.**
- `src/tools/bim/tx_cli.py` - pass `mirrors=get_mirror_roots(settings)` to `CommandTxValidate`. **Not in the PRD list**: without it the CLI never resolves roots (same reason 00151 edited `doc_cli.py`).
- `src/tools/bim/manifest.toml` - `migrate_articles = "Move article originals into the git mirror"`.
- `src/tools/bim/SKILL.md`, `docs/source/tools/bim.rst`, `CHANGELOG.md`.
- Tests listed in the PRD tasks: `test_settings.py`, `test_article_archive.py`, `test_create_note_vault.py`, `test_create_note_cli_wiring.py`, `test_note_write_cli.py`, `test_bim_cli_handlers.py`, `test_create_edit_round_trip.py`, `create_note_helpers.py`, `tui/test_create_note.py`, `test_serve_app.py`, `test_serve_actions.py`. Also `tests/tools/bim/tx/test_validator.py` for `source-escape` and notices (not in the PRD list).

## Interfaces & contracts

All new modules start with `from __future__ import annotations`.

### `src/tools/bim/shared/mirrors.py`

```python
MIRROR_PREFIX = "mirror:"
DEFAULT_ARTICLES_ROOT = "git"
LOCAL_CONFIG_HINT = "~/.local/.config/buvis/buvis-bim.yaml"
EXPORTER_OWNED_FOLDERS: frozenset[str] = frozenset({"clippings", "pocket", "readwise", "readwise-unofficial"})
ROOT_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")

class MirrorStatus(str, Enum):
    FOUND = "found"
    MISSING = "missing"
    NOT_ON_HOST = "not-on-host"

class MirrorCitationError(ValueError): ...   # bad citation syntax, or a citation that escapes its root
class MirrorRootError(ValueError): ...       # root not on this host, not a git work tree, forbidden or escaping write

@dataclass(frozen=True, slots=True)
class MirrorCitation:
    root: str
    rel: PurePosixPath
    def __str__(self) -> str            # f"{MIRROR_PREFIX}{root}/{rel.as_posix()}"

@dataclass(frozen=True, slots=True)
class MirrorResolution:
    citation: MirrorCitation
    status: MirrorStatus
    path: Path | None                   # root path / rel (not resolved) for FOUND and MISSING; None for NOT_ON_HOST

def check_root_name(name: str) -> str
    # not ROOT_NAME_PATTERN.fullmatch(name) ->
    #   ValueError(f"mirror root name {name!r} must start with a letter or digit and hold only letters, digits, '-' or '_'")
def check_root_path(name: str, value: str | None) -> str | None
    # None -> None (name declared, no path on this host)
    # blank -> ValueError(f"mirrors.{name} must be a path or null")
    # Path(value).expanduser() not absolute -> ValueError(f"mirrors.{name} must be an absolute path or start with ~: {value!r}")
def parse_citation(value: str) -> MirrorCitation
    # MirrorCitationError(f"{value!r} must be mirror:<root>/<relative path> without '..'") when: no MIRROR_PREFIX;
    # root (text before the first "/") fails ROOT_NAME_PATTERN; path part empty or holds "\x00";
    # PurePosixPath(path) is absolute, has a ".." part, or is "."
def build_mirror_roots(mirrors: Mapping[str, str | None]) -> MirrorRoots   # expanduser only, no I/O

class MirrorRoots:
    def __init__(self, roots: Mapping[str, Path | None]) -> None
    def names(self) -> tuple[str, ...]                     # sorted
    def root_path(self, name: str) -> Path | None          # configured path when it is a directory now; None otherwise (OSError -> None)
    def require_root(self, name: str) -> Path
        # None -> MirrorRootError(f"mirror root {name!r} is not on this host; set mirrors.{name} in {LOCAL_CONFIG_HINT}")
    def resolve(self, citation: MirrorCitation) -> MirrorResolution
        # root_path None -> NOT_ON_HOST. Else candidate = root / rel; candidate.resolve() (OSError/RuntimeError count
        # as escape) must be relative to root.resolve(), else
        #   MirrorCitationError(f"{citation} escapes mirror root {citation.root!r}")
        # FOUND when candidate.is_file(), else MISSING
    def write_target(self, name: str, rel: PurePosixPath) -> Path
        # require_root(name); rel absolute or ".." -> MirrorRootError(f"{rel.as_posix()!r} must be a relative path without '..'")
        # rel.parts[0] in EXPORTER_OWNED_FOLDERS ->
        #   MirrorRootError(f"{rel.as_posix()} is in exporter-owned folder {rel.parts[0]!r}; bim never writes there")
        # (root / rel).resolve() outside root.resolve() -> MirrorRootError(f"{rel.as_posix()} escapes mirror root {name!r}")
        # returns root / rel
```

Rules: `NOT_ON_HOST` covers an unknown name, a `null` value and a configured path that is not a directory. Root ids are never renamed or aliased; there is no rename API.

### Settings: `src/tools/bim/settings.py`

```python
class BimSettings(GlobalSettings):
    ...
    path_articles: str = "~/Documents/reference/40-archives/articles/"   # unchanged default; read only by migrate-articles
    mirrors: dict[str, str | None] = Field(default_factory=dict)
    mirror_articles_root: str = DEFAULT_ARTICLES_ROOT

    @field_validator("mirrors")
    @classmethod
    def _mirrors_valid(cls, value: dict[str, str | None]) -> dict[str, str | None]   # check_root_name + check_root_path per entry
    @field_validator("mirror_articles_root")
    @classmethod
    def _articles_root_name_valid(cls, value: str) -> str                           # check_root_name
```

- `mirror_articles_root` is not checked against `mirrors` at load. A host without the mirror must still run every other bim command. The check runs when an article is created or migrated.
- Shared file: `mirror_articles_root: git` and optionally `mirrors: {git: null}` to declare the name. Machine file: `mirrors: {git: ~/git/src/gitlab.com/buvis/mirror, scans: ~/Scans}`. Env: `BUVIS_BIM_MIRRORS__GIT=/path`.

### `src/tools/bim/shared/git_commit.py`

```python
GIT_TIMEOUT_SECONDS = 120

@dataclass(frozen=True, slots=True)
class GitIdentity:
    name: str
    email: str

BIM_GIT_IDENTITY = GitIdentity(name="bim", email="bim@localhost")

class GitCommitError(RuntimeError): ...

def work_tree_top(path: Path) -> Path | None           # `rev-parse --show-toplevel`, resolved; None when not a work tree or git fails
def tracked_paths(root: Path, paths: Sequence[Path]) -> frozenset[Path]   # `ls-files -z --`; resolved absolute paths
def dirty_paths(root: Path, paths: Sequence[Path]) -> frozenset[Path]
    # `status --porcelain=v1 -z --untracked-files=all --no-renames --`; any entry (staged, modified, deleted,
    # untracked) counts; porcelain paths are top-relative, mapped through work_tree_top(root); resolved absolute paths
def commit_paths(root: Path, paths: Sequence[Path], message: str, identity: GitIdentity) -> str
    # empty paths -> GitCommitError("commit requires at least one path")
    # `add --pathspec-from-file=- --pathspec-file-nul` then
    # `-c user.name=<n> -c user.email=<e> -c commit.gpgsign=false commit --quiet -m <message> --pathspec-from-file=- --pathspec-file-nul`
    # (paths NUL-joined on stdin for both; no argv pathspecs, no explicit --only: pathspecs imply only-mode)
    # returns `rev-parse HEAD`; a rev-parse failure after a successful commit returns "" (never triggers rollback)
def unstage_paths(root: Path, paths: Sequence[Path]) -> None
    # HEAD exists: `reset -q --pathspec-from-file=- --pathspec-file-nul`;
    # no HEAD yet: `rm --cached -q --ignore-unmatch --pathspec-from-file=- --pathspec-file-nul` (paths on stdin)
```

Every call is `git -C <root> -c core.fsmonitor=false <args>` through `subprocess.run(..., capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS, check=False)`. Paths are passed absolute and resolved. Writes are never chunked: `add`, `commit`, `reset` and `rm --cached` receive every path in ONE call through `--pathspec-from-file=- --pathspec-file-nul` with the NUL-joined paths on stdin (git >= 2.26), so `commit_paths` makes exactly one commit however many paths it gets. Only the read helpers (`ls-files`, `status`, which lack `--pathspec-from-file`) pass paths as argv, in chunks of 200, and union the per-chunk results. Env = `os.environ` without `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_COMMON_DIR`, `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_NAMESPACE`, plus `GIT_LITERAL_PATHSPECS=1` (a title like `What is [x]?` never globs), `GIT_OPTIONAL_LOCKS=0` (reads never rewrite `.git/index`) and `GIT_TERMINAL_PROMPT=0`. Commits also set `GIT_AUTHOR_NAME/EMAIL` and `GIT_COMMITTER_NAME/EMAIL` to the identity, because the caller's env outranks `-c user.*`. Errors: non-zero exit -> `GitCommitError(f"git {args[0]} failed: {stderr.strip()}")`; `TimeoutExpired` -> `GitCommitError(f"git {args[0]} timed out after {GIT_TIMEOUT_SECONDS}s")`; `FileNotFoundError` -> `GitCommitError("git is not installed")`. No push, no `git config` writes and no `--no-verify` (repo hooks run; a failing hook is a commit failure).

### `src/tools/bim/shared/article_archive.py`

```python
ARTICLES_FOLDER = "articles"
def archive_file_name(title: str) -> str                         # unchanged
def archive_rel_path(title: str, now: datetime) -> PurePosixPath # articles/<YYYY>/<YYYYMM>00/<archive_file_name(title)>.md
def archive_text(title: str, original: str, web: str) -> str     # unchanged
def write_exclusive(target: Path, data: bytes) -> None
    # tempfile.mkstemp(prefix=".bim-", suffix=".tmp", dir=target.parent); fchmod 0o644; write; flush; fsync;
    # os.link(tmp, target) (FileExistsError when target exists, never replaces); tmp unlinked in `finally`
def archive_original(target: Path, title: str, original: str, web: str) -> None
    # target.parent.mkdir(parents=True, exist_ok=True); write_exclusive(target, archive_text(...).encode("utf-8"))
```

`archive_path` is removed (its only callers were create and tests). `__all__` = `ARTICLES_FOLDER`, `archive_file_name`, `archive_original`, `archive_rel_path`, `archive_text`, `write_exclusive`.

### `CommandCreateNote`

```python
def __init__(self, params, path_zettelkasten, repo, templates, hook_runner, formatter, *,
             path_daily: Path | None = None, mirrors: MirrorRoots | None = None,
             mirror_articles_root: str = DEFAULT_ARTICLES_ROOT) -> None   # mirrors None -> MirrorRoots({})
```

- `path_articles` is removed from the signature. `_Plan` gains `citation: MirrorCitation | None`; `archive: Path | None` stays (absolute target).
- Article branch of `_execute` (before the dry-run fork): `rel = archive_rel_path(title, now)`; `target = self.mirrors.write_target(name, rel)`; `work_tree_top(self.mirrors.require_root(name)) is None` -> `MirrorRootError(f"mirror root {name!r} is not a git work tree: {root}")`; `answers["archive_link"] = str(MirrorCitation(name, rel))`. The note backmatter then reads `- article:: mirror:git/articles/2026/20261100/Big News.md`.
- `_create` order: `archive_original` -> note (`use_case.execute`; any `BaseException` unlinks the original, as today) -> `commit_paths(root, [target], f"bim: add article original {rel.as_posix()}", BIM_GIT_IDENTITY)` -> metadata and `_after_save`. A commit failure (`GitCommitError`, or any `BaseException`, re-raised after cleanup) unstages and unlinks the original and unlinks the note, then returns `CommandResult(success=False, error=f"cannot commit the article original in mirror root {name!r}: {exc}; the note and the original were removed")`. A cleanup error appends `f"; cleanup failed: {err}"`.
- Metadata (additive to scripting contract v1): real run `archive = {"path": str(target), "citation": str(citation), "commit": sha}`; dry run `archive = {"path", "citation", "content"}`. A dry run checks root and work tree (read-only) and writes nothing.

### Migration: `src/tools/bim/commands/migrate_articles/plan.py`

```python
@dataclass(frozen=True, slots=True)
class MigrateArticlesServices:
    legacy_root: Path            # expanded, not resolved
    zettelkasten: Path           # resolved
    archive: Path | None         # settings.path_archive, expanded and resolved; None when unset or absent on disk
    mirrors: MirrorRoots
    mirror_name: str
    identity: GitIdentity = BIM_GIT_IDENTITY
    archive_unreadable: bool = False   # True when path_archive is empty or is not a directory

class SourceState(str, Enum):
    COPY = "copy"        # destination absent
    ADOPT = "adopt"      # destination untracked with identical bytes (left by an interrupted run): stage it, do not copy
    PRESENT = "present"  # destination tracked, clean, identical bytes: nothing to copy

@dataclass(frozen=True, slots=True)
class PlannedSource: source: Path; destination: Path; citation: MirrorCitation; sha256: str; state: SourceState
@dataclass(frozen=True, slots=True)
class LinkEdit: line: int; old: str; new: str; source: Path          # line is 1-based; old/new without EOL
@dataclass(frozen=True, slots=True)
class PlannedNote: note: Path; sha256: str; edits: tuple[LinkEdit, ...]
@dataclass(frozen=True, slots=True)
class Skip: path: Path; reason: str
@dataclass(frozen=True, slots=True)
class UnmatchedLink: note: Path; line: int; value: str; reason: str
@dataclass(frozen=True, slots=True)
class MigrationPlan:
    mirror_root: Path; legacy_in_git: bool
    sources: tuple[PlannedSource, ...]; notes: tuple[PlannedNote, ...]
    skipped: tuple[Skip, ...]; unmatched: tuple[UnmatchedLink, ...]
    kept_links: tuple[KeptLink, ...]

class PremiseError(ValueError): ...

def build_plan(services: MigrateArticlesServices) -> MigrationPlan
def article_lines(text: str) -> list[tuple[int, str]]      # (1-based line, value) for backmatter `- article::` lines
def link_target(value: str) -> Path | None                 # decoded file path, or None when not a file:// link
def rewrite_lines(data: bytes, edits: Sequence[LinkEdit]) -> bytes
```

- `PremiseError` messages (whole run stops, nothing written): `f"legacy article archive not found: {legacy_root}"`; `require_root` message; `f"mirror root {name!r} is not a git work tree: {root}"`; `f"vault is not a git work tree: {zettelkasten}"`; `f"mirror root {name!r} and the vault share one git repository; not supported"`; `f"legacy article archive {legacy_root} is inside mirror root {name!r}"`.
- Sources: every entry under `legacy_root` (sorted `rglob("*")`). Skips: a symlink -> `"symbolic link; not moved"`; a name starting with `.` -> `"hidden file; not moved"`; read error -> `f"cannot read: {exc}"`. Destination = `write_target(name, PurePosixPath("articles") / rel_to_legacy_root)`, so today's `<YYYY>/<YYYYMM>00/<title>.md` naming carries over unchanged. A different-content destination -> `f"destination exists with different content: {destination}"`. An identical destination that is tracked and dirty -> `f"destination has uncommitted changes: {destination}"`.
- Links: every `*.md` under `zettelkasten`, skipping paths with a `.`-prefixed part. Only files whose bytes contain `b"article::"` are read. Backmatter = lines after the last `---` line that is not the front-matter close. Line regex `^- article::[ \t]*(?P<value>.*?)[ \t]*$`. A value starting with `mirror:` is ignored. `link_target` accepts `[text](file://<url>)` (matched at the end of the value) and a bare `file://<url>`, decoded with `urllib.parse.unquote`. A match = `link_target(value).expanduser().resolve() == source.resolve()` for a planned source. Unmatched reasons: `"not a file:// link"`, `"no original at this path in the legacy archive"`. A link to a skipped source stays and is not listed as unmatched. Note skips: undecodable UTF-8 -> `f"cannot read note: {exc}"`; symlink -> `"symbolic link; not edited"`; in `dirty_paths` -> `"note has uncommitted changes"`.
- Kept links (links that will NOT be repointed but still point at a planned source). `@dataclass(frozen=True, slots=True) class KeptLink: source: Path; note: Path; line: int; reason: str`, collected in `MigrationPlan.kept_links: tuple[KeptLink, ...]`. Every note that is read but not edited is still scanned read-only with the same `article_lines` / `link_target` rules, decoding with `errors="surrogateescape"` so an undecodable note is still matched:
  - a vault note skipped at plan time (dirty, symlink, undecodable) -> `reason = "a note that links to it was not repointed"`;
  - when `archive` is set, every `*.md` under `archive` (skipping the `legacy_root` subtree and `.`-prefixed parts), NEVER edited (archived notes live outside the vault repository and this PRD defines no commit path for them) -> `reason = f"linked from an archived note: {note}:{line}"`.
  A source with any `kept_links` entry is still copied and committed to the mirror, but phase 3 keeps its original with that entry's reason, and the report lists it under `kept`. Archived notes with unmatched links are not reported (they were never in scope).
- Archive availability: `archive is None` while `settings.path_archive` is configured but not a directory (for example an unmounted volume) is unsafe, so the caller passes `archive_unreadable: bool` in the services (`MigrateArticlesServices.archive_unreadable: bool = False`). When it is True, the run warns `"archive is not readable; every original is kept"` (an empty `path_archive` also counts as unreadable, never as `.`) and phase 3 keeps every original with reason `"archive is not readable"`.
- `legacy_in_git = work_tree_top(legacy_root) is not None`.
- Purity: `build_plan` calls no write API, no `mkdir`, and only git `rev-parse`, `ls-files`, `status` (with `GIT_OPTIONAL_LOCKS=0`).

### `src/tools/bim/commands/migrate_articles/migrate_articles.py`

```python
class CommandMigrateArticles:
    def __init__(self, services: MigrateArticlesServices, *, dry_run: bool = False) -> None
    def execute(self) -> CommandResult
```

Execution-time skip reasons: `"source changed since the plan"` (not a regular file under `legacy_root.resolve()`, or a different sha256); `f"destination appeared since the plan: {destination}"` (`FileExistsError`); `f"copy failed: {exc}"` (e.g. ENOSPC); `"note changed since the plan"`; `"note has uncommitted changes"`; `f"cannot write note: {exc}"`. Kept-original reasons: `"a note that links to it was not repointed"`, `f"linked from an archived note: {note}:{line}"`, `"archive is not readable"`, `"legacy archive is inside a git work tree; remove the originals with git rm"`, `f"could not remove: {exc}"`, and `"source changed since the plan"`.

Commit messages: mirror `f"bim: migrate {n} article originals into mirror:{name}"` (n = COPY + ADOPT count); vault `f"bim: repoint article links in {n} notes to mirror:{name}"` (n = notes written). Both use `services.identity`.

Commit failures (`success=False`): mirror `f"mirror commit failed: {exc}; the copies were removed and every original is untouched"`; vault `f"vault commit failed: {exc}; the notes were restored, mirror commit {sha} stays and every original is kept; run again to finish"`.

Report:

- `output` dry: `f"dry-run: {m} original(s) would move, {a} already in the mirror, {r} link(s) in {n} note(s) would change, {s} skipped, {u} unmatched"`; real: `f"moved {m} original(s), {a} already in the mirror, repointed {r} link(s) in {n} note(s), removed {d} original(s), {s} skipped, {u} unmatched"`. `a` counts PRESENT and ADOPT.
- `info`: `would copy {src} -> {citation}` / `copied ...`, `would repoint {note}:{line} -> {citation}` / `repointed ...`, `would remove {src}` / `removed {src}`, `kept {src}: {reason}`.
- `warnings`: `archive is not readable; every original is kept` (when `archive_unreadable`), `skipped {path}: {reason}`, `unmatched article link {note}:{line}: {value} ({reason})`.
- `metadata`: `dry_run`, `mirror_root` (name), `legacy_root`, `moved` / `already` (`[{source, destination, citation}]`), `repointed` (`[{note, line, old, new}]`), `removed` (`[str]`), `kept` (`[{source, reason}]`), `skipped` (`[{path, reason}]`), `unmatched` (`[{note, line, value, reason}]`), `mirror_commit` and `vault_commit` (sha or `None`). In a dry run the lists hold planned items.
- `success` is False only for a `PremiseError` or a commit failure. Skips do not fail the run.

### CLI, composition root, serve

```python
# dependencies.py
def get_mirror_roots(settings: BimSettings) -> MirrorRoots      # build_mirror_roots(settings.mirrors), imported lazily

# note_write_cli.py (registered in register_note_write_commands)
@click.command("migrate-articles", help="Move article originals from path_articles into the git mirror and repoint article:: links")
@click.option("--from", "legacy_root", default=None, help="Legacy article archive (default: path_articles)")
@click.option("--dry-run", is_flag=True, default=False, help="Plan and report; write nothing")
```

The handler imports lazily. It builds `MigrateArticlesServices(legacy_root=Path(legacy_root or settings.path_articles).expanduser(), zettelkasten=Path(settings.path_zettelkasten).expanduser().resolve(), archive=<settings.path_archive expanded and resolved when it is a directory, else None>, archive_unreadable=<True when settings.path_archive is empty or is not a directory>, mirrors=get_mirror_roots(settings), mirror_name=settings.mirror_articles_root)` and renders with `console.report_result(result, literal=True, exit_on_failure=True)`. `_dispatch_create`, `_create_note_scripted` and `_create_note_interactive` take `mirrors: MirrorRoots` and `mirror_articles_root: str` in place of `path_articles`. `CreateNoteApp.__init__` likewise takes `mirrors: MirrorRoots | None = None, mirror_articles_root: str = DEFAULT_ARTICLES_ROOT`.

Serve: `ServeParams`, `create_app(...)` and `AppState` gain `mirrors: dict[str, str | None] | None = None` and `mirror_articles_root: str | None = None`. `path_articles` stays with the new description "Legacy article archive, read only by the migrate_articles action". `serve_cli` passes `dict(settings.mirrors)` and `settings.mirror_articles_root`. `handle_create_note` passes `mirrors=build_mirror_roots(getattr(app_state, "mirrors", None) or {})` and `mirror_articles_root=getattr(app_state, "mirror_articles_root", None) or DEFAULT_ARTICLES_ROOT`. New entry `ACTION_HANDLERS["migrate_articles"] = handle_migrate_articles`. That handler ignores `file_path`, uses `dry_run = bool(args.get("dry_run", True))` (safe default over HTTP), refuses with `CommandResult(success=False, error="path_articles is not configured")` when the state has none, builds `archive` and `archive_unreadable` from `app_state.archive_directory` by the same rule as the CLI (`serve_cli.py` already passes `archive_directory`; no new plumbing), uses `zettelkasten=Path(app_state.default_directory).expanduser().resolve()` and never accepts a request-supplied legacy root, and runs `cmd.execute` through `run_in_threadpool`.

### tx validate

```python
# validator.py
def source_availability(paths: TiromexPaths, mirrors: MirrorRoots) -> tuple[list[Diagnostic], list[Diagnostic]]
    # (errors, notices) for concept notes; a value that fails parse_citation is skipped (source-shape reports it)
    # error  "source-escape":      str(MirrorCitationError)
    # notice "source-not-on-host": f"source {value} is not on this host"
    # notice "source-missing":     f"source {value} is missing from mirror root {root!r}"
# _check_sources: parse_citation; message f"source {exc}" (byte-identical to today's source-shape text)

# validate.py
class CommandTxValidate:
    def __init__(self, paths, *, as_json: bool = False, max_body_lines: int = 60, mirrors: MirrorRoots | None = None) -> None
```

`mirrors=None` skips availability (today's behavior). Escape errors join `errors` and fail. Not-on-host notices go to `result.info`, missing-file notices to `result.warnings`, each as `f"{path}: {message}"`; neither fails. JSON gains `"notices": [{"path", "rule", "message", "line"}]`.

## Data flow

```
buvis-bim.yaml (mirror_articles_root, optional mirrors: {git: null})
  + ~/.local/.config/buvis/buvis-bim.yaml (mirrors: {git: <path>})   --00122 loader, per-key merge-->
BimSettings.mirrors --dependencies.get_mirror_roots--> MirrorRoots

bim create -t article | TUI | serve create_note
  -> CommandCreateNote(mirrors, mirror_articles_root)
     -> archive_rel_path -> MirrorRoots.write_target (on host, not exporter-owned, confined)
     -> work_tree_top(root) gate -> [dry run: report path + citation, stop]
     -> archive_original (tmp + fsync + os.link) -> note with `- article:: mirror:<root>/<rel>`
     -> commit_paths(root, [target], bim identity) -- failure: unstage, unlink original and note
     -> daily log, metadata.archive {path, citation, commit}

bim migrate-articles [--from] [--dry-run] | serve migrate_articles
  -> build_plan (read-only): premises, sources -> destinations + state, notes -> LinkEdits, skips, unmatched
  -> [dry run: report, stop]
  -> phase 1 mirror: per source recheck premise -> write_exclusive copy (COPY) -> commit_paths(COPY+ADOPT)
        failure or BaseException: unstage, unlink this run's copies, stop (vault untouched, originals untouched)
  -> phase 2 vault: drop edits whose source is not committed -> recheck note sha + dirty_paths
        -> atomic_write_bytes(note, rewrite_lines(...)) -> commit_paths(notes)
        failure or BaseException: restore old bytes (atomic_write_bytes), unstage, stop (mirror commit stays, originals kept)
  -> phase 3 originals: legacy_in_git -> keep all; else per source with destination committed, every vault link
        repointed, no kept_links entry and archive readable: recheck sha -> unlink; otherwise keep with reason
  -> CommandResult (counts, info, warnings, metadata with both shas)

bim tx validate -> validate_tiromex (unchanged) + source_availability(paths, mirrors) -> errors / info / warnings
```

## Reuse inventory

- `src/lib/buvis/pybase/configuration/loader.py:_deep_merge` / `ConfigResolver` - per-key machine-local override of `mirrors`. Used as is; tests drive it through `ConfigResolver().resolve(BimSettings)` with `HOME` isolated (pattern from `tests/tools/bim/test_settings.py:48-62`).
- `src/tools/bim/commands/tx/shared/paths.py:confine` - pattern for "PurePosixPath not absolute, no `..`, resolve, `is_relative_to`". Ported into `MirrorRoots.resolve`/`write_target`. It is not imported: its root is the tiromex folder, and `bim.shared` must not import from `bim.commands`.
- `src/tools/bim/commands/serve/_security.py:confine_path` - HTTP-403 confinement for request paths. Unchanged; no new request path reaches a mirror.
- `src/tools/bim/commands/tx/shared/validator.py:_check_sources` and `format.py:MIRROR_PREFIX` - folded into `parse_citation` / `mirrors.MIRROR_PREFIX`, so one parser owns the syntax.
- `src/lib/buvis/pybase/filesystem/atomic_write.py:atomic_write_bytes` - note rewrites and rollback restores. It replaces files, so it is not used for originals.
- Exclusive create: `create_zettel_use_case.py:76` and `sysup/runlog.py:188` (`O_CREAT|O_EXCL`), `doc/migrate/migrate_layout.py:215` and `create_note.py:262` (`os.link` no-clobber). `write_exclusive` combines them (temp + fsync + `os.link`), so a crash never leaves a partial file under the final name. The current `archive_original` (`open("xb")`) can leave a partial file and is replaced.
- `src/tools/klyreon/vault/git.py:commit` / `is_git_vault` - exact-path add + commit, `-c user.*`, `GIT_AUTHOR_*`/`GIT_COMMITTER_*` override, `commit.gpgsign=false`. Ported to `git_commit.py`; `tests/tools/klyreon/test_vault_git.py` fixture shape (temp repo, local `user.*`, local `commit.gpgsign false`) ported to `create_note_helpers.py`.
- `src/tools/bim/commands/tx/status.py:_git_tracked` - same rev-parse probe. Left alone (surgical); a follow-up can switch it to `work_tree_top`.
- `src/tools/bim/commands/doc/migrate/migrate_layout.py:CommandMigrateLayout` - command shape: skip-and-report, `_apply` never raises, `info`/`warnings`/`metadata` report, dry-run wording.
- `buvis.pybase.result.CommandResult` + `console.report_result` (prints `info`, then `warnings`, then the outcome) - rendering for the migration and validate notices.
- `src/tools/bim/commands/doc/shared/hashing.py:sha256_file` - not used: the migration hashes bytes it has already read (`hashlib.sha256(data).hexdigest()`), and importing doc internals would couple two command groups.
- Greps run (all with known-hit controls): `rg "O_EXCL|\"xb\"|os\.link\(|no_overwrite|exclusive"`; `rg "\"git\"|GIT_AUTHOR|GIT_COMMITTER|--only|pathspec" -l src`; `rg "GIT_OPTIONAL_LOCKS|GIT_LITERAL_PATHSPECS|porcelain|show-toplevel|is-inside-work-tree"` (control hit: `tx/status.py:90`); `rg "is_relative_to|confine|escape" -l`; `rg -i "mirror"` over `src/tools/klyreon` (5 files, all ingest/status wording, no resolver); `rg "def sha256|hashlib.sha256"`; `rg "backmatter"` in `bim/shared` and tx `format.py` (no line-level backmatter editor exists; nothing found for a byte-preserving one). No existing `--only`, literal-pathspec or optional-lock usage was found.

## Alternatives considered

1. **Smallest diff: point `path_articles` at `<mirror>/articles` and add one commit call.** Keeps the `file://` link and the setting. A few dozen lines. Rejected: no `mirror:` citation (M9/M16), no host-local roots (M13), no "not on this host" (M15), and `file://` paths break on every other host. Migration would then only need `mv`. It is too small to meet the PRD.
2. **Move-first migration (`os.link` + `unlink` per file, like `migrate_layout`), then rewrite notes.** Fewer bytes copied and no ADOPT state. Rejected: `~/Documents` and the mirror repo may sit on different volumes (`os.link` raises `EXDEV`). More important, a vault or mirror commit failure after the move would leave originals only in an uncommitted location, which breaks "retain/recover originals".
3. **Chosen: copy -> commit mirror -> rewrite and commit notes -> remove originals; state rebuilt from disk on rerun.** About 450 lines over two migration files plus about 150 for `git_commit.py`. The extra size buys three things. Originals stay until both repositories hold the change. A rerun converges without a journal (identical destinations are PRESENT or ADOPT, rewritten notes carry `mirror:`). And dry run stays trivially pure because no state file exists.

Also weighed: a resumable journal under `$XDG_STATE_HOME/bim/` (rejected: extra state, and disk already holds the truth); a per-vault lock (deferred to 00153, which defines the lock it shares with maintain).

## Risks & edge cases

- **Two repositories, no atomic pair.** The order (mirror first, vault second, originals last) means every failure point leaves the old links working or the new citation committed, never a link to nothing. A SIGKILL between the vault write and its commit leaves rewritten notes dirty. The rerun then skips them as `"note has uncommitted changes"` and keeps their originals. The owner commits or checks out those notes. This is truthful and recoverable, but not automatic.
- **Hooks run.** Pre-commit hooks in either repo run under the bim identity. A failing hook is a commit failure and triggers rollback. `--no-verify` is not used.
- **`os.link` on filesystems without hard links** (exFAT, some network mounts) makes `write_exclusive` fail. Create returns an error; migration skips with `copy failed`. A crash between `mkstemp` and `unlink` can leave a `.bim-*.tmp` in the articles folder (untracked; safe to delete).
- **Ctrl-C after a successful article commit but before return** triggers rollback, which deletes a committed file from the work tree (recoverable with `git checkout`). Accepted as rare.
- **Root names are stricter than the 00150 `source-shape` rule** (`[A-Za-z0-9][A-Za-z0-9_-]*`). No tiromex note carries a source yet (ingest is 00153), so nothing breaks today.
- **Bare-path or hand-written `article::` values** are reported as unmatched, not rewritten. Removing the original then leaves that link stale; the content is safe in the mirror.
- **Legacy archive inside a git work tree** keeps every original, so no uncommitted deletions appear in a third repository.
- **`path_articles` keeps its default** so the owner's migration works with no flags. Only `migrate-articles` and the serve migration action read it; a test asserts `CommandCreateNote` has no `path_articles` parameter.
- **Serve default differs:** the HTTP action defaults to `dry_run=True`, the CLI to a real run (the PRD defines only `--dry-run`).
- **PRD eligibility line** names `86b758d9`, which can never be an ancestor (PR #275 was squash-merged as `c570e042`, per the capsule). Operators must run with an explicit PRD filename; the design does not depend on it.
- **Next changes and what this boxes in:**
  1. 00153 ingest walks `MirrorRoots.names()` / `root_path()` in sorted order, adds the settle window and hash records, commits with `commit_paths(..., GitIdentity(tx.git_identity_name, tx.git_identity_email))`, and uses `dirty_paths` for M24a. Fixed now: the citation string form and the root-name regex. Ingest must never call `write_target` (read-only roots). Ingest also introduces the per-vault lock; `migrate-articles` should take it then, or the docs must say not to run them together.
  2. 00154 maintenance reuses `commit_paths` per transition and `source_availability` to skip notes whose source is not on this host.
  3. 00155 deletes klyreon (including `vault/git.py`); nothing here imports it. Removing the `path_articles` alias is a later, separate change after the owner has migrated, not part of 00155.

## Test strategy outline

Shared fixtures in `tests/tools/bim/create_note_helpers.py`: `git_repo(path)` runs `git init -q` with `subprocess` inside `tmp_path` (never the checkout) and sets repo-local `user.name`, `user.email`, `commit.gpgsign false`. It skips with a reason when `git init` fails. An `isolated_env` step monkeypatches `HOME`, `XDG_STATE_HOME`, `GIT_CONFIG_GLOBAL` (an empty file in `tmp_path`), `GIT_CONFIG_NOSYSTEM=1`, deletes `BUVIS_CONFIG_DIR`, and sets `GIT_AUTHOR_NAME="Leaky Human"` to prove the identity override. Scratch vault via the existing `scratch_vault`. The private vault and real mirror are never read, and the migration never runs against them during implementation.

- `tests/tools/bim/test_mirrors.py`: `parse_citation` accepts the canonical form and rejects missing prefix, bad root name, empty path, absolute path, `..`, `.` and NUL with the pinned message. `resolve` returns NOT_ON_HOST for an unknown name, a `null` value and a missing directory; FOUND and MISSING in a present root; `MirrorCitationError` for a file symlink and a directory symlink that leave the root; and accepts an inside symlink. `write_target` refuses each of the four exporter folders and escapes. Settings: through `ConfigResolver`, the shared file declares `git: null` and `scans: /x`, and the machine file sets `git` -> `git` is overridden and `scans` is kept. The env var overrides. A bad root name or relative path fails load. Validate: `CommandTxValidate(mirrors=...)` gives an info line for not-on-host and a warning for a missing file, and both stay `success=True`. Escape gives `source-escape` and fails. JSON `notices`. `mirrors=None` gives today's output.
- `tests/tools/bim/test_article_archive.py`: `archive_rel_path` naming; `archive_text` unchanged; `write_exclusive` refuses an existing file (bytes unchanged), leaves no target and no temp when `os.fsync` raises, and sets mode 0o644. `commit_paths` commits exactly one path while an unrelated staged change stays staged and outside the commit; the author is `bim <bim@localhost>` despite `GIT_AUTHOR_NAME`; a `[x]*?.md` name does not glob a sibling; the global config file is unchanged; there is no `push` in any argv (spy on `subprocess.run`); `dirty_paths` after `status` leaves `.git/index` bytes unchanged.
- `tests/tools/bim/test_create_note_vault.py` (adapted, assertions kept): the original lands at `articles/YYYY/YYYYMM00/T.md` in a scratch mirror repo; the backmatter has `- article:: mirror:git/...`; HEAD touches only that path; dry run creates no file and no commit. Error strings for not on this host, not a git work tree and collision. Note failure removes the original with no commit. Commit failure (a pre-commit hook that exits 1) removes note and original and leaves the index clean.
- `test_create_note_cli_wiring.py`, `test_note_write_cli.py`, `test_note_write_cli_exit_code.py`, `test_bim_cli_handlers.py`, `tui/test_create_note.py`: `mirrors` / `mirror_articles_root` kwargs replace `path_articles`. `migrate-articles` wiring: `--from` default is `path_articles`, `--dry-run` is passed, failure exits 1.
- `test_serve_actions.py`, `test_serve_app.py`: create builds roots from app state; `migrate_articles` is registered, defaults to dry run, ignores `file_path`, and reports a missing `path_articles`.
- `test_settings.py` (and `tx/test_settings.py`): defaults (`mirrors == {}`, `mirror_articles_root == "git"`, `path_articles` default kept); an old config that sets `path_articles` still loads.
- `test_create_edit_round_trip.py`: article round trip with a scratch mirror repo.
- `tests/tools/bim/test_migrate_articles.py`. Fixture: a legacy tree (two months, a `[bracket]` name, a non-`.md` file, `.DS_Store`, a symlink); a vault repo with notes linking by markdown `file://` (URL-quoted), by bare `file://`, a body `article::` outside backmatter, a dirty note, a link to a missing original, a `mirror:` value, an unrelated note; a mirror repo with four exporter folders. Both repos hold an unrelated staged change. Cases:
  - Dry run: a full snapshot of `tmp_path` (every path, type and byte hash, `.git` included) is identical before and after, and the counts match.
  - Real run: copies are byte-identical. The mirror commit holds exactly the destinations and the vault commit exactly the changed notes. Unrelated staged changes remain staged and uncommitted. Note diffs touch only `article::` lines. Exporter tree hashes are unchanged. Removed and kept originals match their reasons. Unmatched links are reported.
  - Collision: the original is kept and its links are unchanged.
  - Rerun after success: no change, no commit.
  - Mirror hook failure: copies are gone, originals and vault are untouched. Vault hook failure: notes are restored byte-identical, the mirror commit stays, originals are kept. Rerun after removing the hook: PRESENT, no duplicate commit content, originals removed.
  - ENOSPC (patched `write_exclusive`) on one source: that source only is skipped. KeyboardInterrupt mid-copy: copies are removed and the interrupt re-raised.
  - Premise drift via a wrapped `build_plan` that edits a source, creates a destination or edits a note after planning: each gives its pinned skip reason.
  - An untracked identical destination is adopted. A shared repository is refused. A legacy root inside git keeps originals.
  - Dirty, symlinked and undecodable (latin-1 byte in the body) vault notes each link to a planned original: each original is copied and committed, the note bytes are unchanged, and the original is kept with `a note that links to it was not repointed`.
  - Configured `path_archive` that does not exist: warning, every original kept with `archive is not readable`.
  - Serve (`test_serve_actions.py`): `migrate_articles` with `dry_run=false` and an archived note linking to an original keeps that original.
  - Archived note: a note under a scratch `path_archive` links to a planned original. The original is copied and committed, its archived note bytes are unchanged, and the original is kept with `linked from an archived note: ...`.
  - One commit per repository: a migration of 205 originals (and 205 linking notes) makes exactly one mirror commit and one vault commit (`rev-list --count` grows by one in each).
- Closeout: the PRD acceptance commands, then one full `uv run pytest` and `uv run mypy src/lib/ src/tools/`. Report git-skip counts if `git init` is denied.

## Review log

Dispatch 1 fixed blockers: (B1) archived notes under `path_archive` are now scanned read-only and keep the originals they link to (`archived_links`, since renamed `kept_links`; `KeptLink`); (B2) write commands take every path in one call via `--pathspec-from-file`, so each repository gets exactly one commit.

Dispatch 1 non-blockers (recorded, not fixed):
- NB1 Source hidden rule tests only the leaf name; contents of `.git`/`.trash`/`.obsidian` under `legacy_root` would migrate. Use the vault scan's "any `.`-prefixed part" rule.
- NB2 Phase 3 rechecks only the source sha; an ADOPT destination changed between plan and commit could be committed while the original is unlinked. Re-hash ADOPT destinations before `add`, and unlink only when the committed destination bytes equal the planned sha.
- NB3 A destination left staged by a crash (in index, not in HEAD) reads as "tracked + dirty" and blocks every rerun. Treat index-only identical bytes as ADOPT (`cat-file -e HEAD:<path>`).
- NB4 `ROOT_NAME_PATTERN` accepts a trailing `-`, which the 00122 loader's `_split_directive` reads as a remove directive. Use `[A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9_])?`.
- NB5 `BUVIS_BIM_MIRRORS__GIT` replaces the whole `mirrors` map (`ConfigResolver._merge_overrides`), not one key. Document it and assert it in the test.
- NB6 `ls-files` paths are relative to `-C`; vault root is often a repo subdirectory. Use `ls-files --full-name -z` and map through `work_tree_top`.
- NB7 Path-set comparisons ignore Unicode normalization (macOS NFD vs git NFC). Normalize both sides to NFC; test a diacritic title.
- NB8 The 120 s timeout covers commit hooks; a kill can leave `.git/index.lock` and orphan hook children. Use no timeout for `commit` or a process group; document `index.lock` recovery.
- NB9 Serve `handle_create_note` would run git and hooks on the event loop; wrap it in `run_in_threadpool` like `handle_sync_note`.
- NB10 Links written on another host or under an older `path_articles` value are unmatched, yet their original is removed. Keep any source whose `<YYYY>/<YYYYMM>00/<name>` suffix appears in an unmatched link.
- NB11 `write_target`'s exporter-folder guard checks the unresolved, case-sensitive first part; a symlink `articles -> readwise` or `Readwise/` on APFS passes. Also check the resolved relative first part, casefolded.
- NB12 The Risks bullet about the PRD eligibility commit is stale: the PRD now names `c570e042`.

Dispatch 1 questions (recorded):
- Q1 Serve `migrate_articles`: zettelkasten = `Path(app_state.default_directory).resolve()`, legacy root = `app_state.path_articles`, no request-supplied legacy root?
- Q2 Migration sources: regular files only, directories traversed, other types skipped with a reason?
- Q3 Commits skipped when nothing to commit (phase 1 only when COPY+ADOPT > 0, phase 2 only when a note was written; sha `None` in metadata)?
- Q4 All-interface rule: record that `migrate-articles` is deliberately CLI plus REST only (one-time operator migration, `doc migrate-layout` precedent).

dispatch 1 (claude): cardinal-sin 0, blocker 2, non-blocker 12, question 4

dispatch 2: codex unavailable, Claude fallback (codex could not start: `sandbox-exec: sandbox_apply: Operation not permitted` under the session's Seatbelt profile)

Dispatch 2 fixed blockers: (B3) serve `migrate_articles` now builds `archive` from `app_state.archive_directory` by the CLI rule (also answers Q1); (B4) vault notes skipped at plan time (dirty, symlink, undecodable) are scanned read-only (`surrogateescape`) into `kept_links` and keep their originals. Also folded in with B1/B3: an unreadable configured `path_archive` keeps every original (`archive_unreadable`), and the `git_commit.py` contract lines now show the `--pathspec-from-file` form with no explicit `--only`.

Dispatch 2 non-blockers (recorded, not fixed):
- NB13 Gitignored or submodule notes/destinations make `git add` fail and block every rerun. Edit only notes in `tracked_paths`; check destinations with `git check-ignore -z --stdin` and skip with `"destination is ignored by git"`.
- NB14 The hidden-file skip would skip a real original titled `.NET internals` (`archive_file_name` keeps leading dots). Skip dot-directories and known junk (`.DS_Store`, `._*`, `.bim-*.tmp`) only.
- NB15 Missing premises: mirror root inside `legacy_root`, vault inside `legacy_root`. Add PremiseErrors for both.
- NB16 `text=True` without `errors=` lets a non-UTF-8 hook message raise after a successful commit and trigger a false rollback. Use `encoding="utf-8", errors="replace"`; decide on return code only.
- NB17 `GitCommitError(f"git {args[0]} ...")` names `-c` for commits. Pass the subcommand name explicitly.
- NB18 Planning-time git/OS errors have no failure contract. `CommandMigrateArticles.execute` catches Exception and returns `CommandResult(success=False, error=str(exc))`; test a failing `git status`.
- NB19 `ROOT_NAME_PATTERN` allows names that env (lowercased) and YAML (int/bool keys) cannot carry. Use lowercase with a leading letter, combined with NB4: `[a-z](?:[a-z0-9_-]*[a-z0-9_])?`.
- NB20 `GIT_LITERAL_PATHSPECS` and `GIT_OPTIONAL_LOCKS` leak into repository hooks. Use `:(literal)` pathspec magic; keep `GIT_OPTIONAL_LOCKS=0` for reads only.

Dispatch 2 questions (recorded):
- Q5 `tx validate --json`: are notices only in JSON (not also in stderr warnings), is `clean` unaffected by notices, and are unparseable notes skipped by `source_availability` (already reported as `parse-error`)?
- Q6 `parse_citation` must use `ROOT_NAME_PATTERN.fullmatch(root)`, like `check_root_name`.

dispatch 2 (claude-fallback): cardinal-sin 0, blocker 2, non-blocker 8, question 2

dispatch 3: codex unavailable, Claude fallback (same Seatbelt refusal)

Dispatch 3 verified B1-B4 FIXED. It found one new blocker, fixed: (B5) `archive_unreadable: bool = False` sat before the non-default `mirror_name` in `MigrateArticlesServices`, a `TypeError` at class definition; moved to the end. Also aligned in the same edit: the warning no longer formats a path the services do not hold, an empty `path_archive` counts as unreadable, `"archive is not readable"` is listed among kept reasons and warnings, and the B1 log line notes the `kept_links` rename. Dispatch 3 non-blockers NB21 (warning path not carried) and NB22 (missing list entries, stale log name) were resolved by that same edit.

dispatch 3 (claude-fallback): cardinal-sin 0, blocker 1, non-blocker 2, question 0
