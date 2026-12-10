# Design: 00254 bim tx ingest recovery hardening

PRD: `docs/dev/project-management/prds/wip/00254-bim-tx-ingest-recovery-hardening-v1.md`.
Source review: `docs/dev/project-management/reviews/00153-bim-tiromex-ingest-v1-review-2.md` (rows R1-R4, R6, R7, R9-R12, R14, R16, R19).

## Architecture fit

All work stays inside the bim tool. No library (`src/lib`) change, no new module, no new dependency, no CLI or settings change.

- `src/tools/bim/shared/git_commit.py` is the one git seam of bim (create note, migrate articles and tx all call it). The HEAD probe and the partial-commit rule land here, so every caller gets them.
- `src/tools/bim/commands/tx/shared/staging.py` owns the crash journal (the manifest), apply, rollback and recovery. It turns a `GitCommitError` from the seam into `RecoveryRequiredError` and keeps the manifest. This PRD only changes what it passes to the seam and the order of two reads in `_begin`.
- `src/tools/bim/commands/tx/shared/pipeline.py` owns run control (`_Runner.stopped`, `journal_pending`). The stop rule lands there.
- `sources.py` and `ingest_steps.py` each get one small helper or one changed expression.
- Commands still return `CommandResult`; `CommandTxIngest.execute` and `_run` already map `SourcePathError`, `ApplyError` (and so `RecoveryRequiredError`) to a failed result. No new exception type reaches the CLI.

The recovery rule after this PRD: when git cannot say clearly that a transaction commit landed whole or did not land, bim changes no file, changes no index entry and keeps the manifest. A person clears it.

## Module placement

Edits to existing files:

- `src/tools/bim/shared/git_commit.py`: `_run` (new keyword), new private `_has_head`, `landed_commit`, `unstage_paths`, `commit_paths` (docstring only).
- `src/tools/bim/commands/tx/shared/staging.py`: `_begin`, `apply_and_commit`, `recover_interrupted`.
- `src/tools/bim/commands/tx/shared/pipeline.py`: `_commit_source`, `_move`, `_move_still_valid`, `_ask_backend`; import `read_source`.
- `src/tools/bim/commands/tx/shared/sources.py`: new `read_source`, `file_for_path`; new import `from stat import S_ISREG`.
- `src/tools/bim/commands/tx/shared/ingest_steps.py`: `move_writes` (one expression; no new import).
- `tests/tools/bim/test_git_commit.py`, `tests/tools/bim/tx/test_staging_hardening.py`, `tests/tools/bim/tx/test_sources.py`, `tests/tools/bim/tx/test_move_safety.py`: new and changed tests.
- `docs/source/tools/bim.rst` (section `bim tx ingest`), `CHANGELOG.md`.

New file:

- `tests/tools/bim/tx/test_ingest_stops.py`: the three journal-retry tests and the grown-source test (pipeline level, keeps `test_staging_hardening.py` under 800 lines).

## Interfaces & contracts

### `src/tools/bim/shared/git_commit.py`

`_run` gets one keyword. Nothing else in its body changes.

```python
def _run(
    root: Path,
    args: list[str],
    *,
    extra_env: dict[str, str] | None = None,
    stdin: str | None = None,
    ok_codes: frozenset[int] = frozenset(),
) -> subprocess.CompletedProcess[str]:
    ...
    if completed.returncode != 0 and completed.returncode not in ok_codes:
        raise GitCommitError(f"git {sub} failed: {completed.stderr.strip()}")
    return completed
```

New private helper, placed right before `head_sha`:

```python
def _has_head(root: Path) -> bool:
    """Whether HEAD names a commit; False for an unborn HEAD (a branch that has no ref).

    Raises:
        GitCommitError: Git timed out, is missing, ``root`` is in no repository, git cannot
            read the branch ref, or HEAD names an object that is not a commit.
    """
    quiet = ["rev-parse", "--verify", "-q"]
    if _run(root, [*quiet, "HEAD^{commit}"], ok_codes=frozenset({1})).returncode == 0:
        return True
    try:
        _run(root, ["symbolic-ref", "-q", "HEAD"])
    except GitCommitError as exc:
        raise GitCommitError(f"cannot tell an unborn HEAD from a broken branch ref: {exc}") from exc
    if _run(root, [*quiet, "HEAD"], ok_codes=frozenset({1})).returncode == 0:
        raise GitCommitError("HEAD names an object that is not a commit")
    return False
```

Exit 1 from the first probe has several causes, so two more probes tell them apart. They run only when the first probe exits 1, so a healthy repository pays one git call, as today. Measured on git 2.56.1 (2026-12-09 and 2026-12-10, scratch repositories):

| State | `rev-parse --verify -q HEAD^{commit}` | `symbolic-ref -q HEAD` | `rev-parse --verify -q HEAD` | Answer |
|---|---|---|---|---|
| HEAD at a commit (on a branch or detached) | exit 0 | not called | not called | `True` |
| Unborn HEAD (also an orphan branch in a linked work tree) | exit 1 | exit 0 | exit 1 | `False` |
| A branch that lost its ref: deleted branch, `git checkout --orphan`, a directory at the ref path | exit 1 | exit 0 | exit 1 | `False` (see the `since` rule below) |
| Branch ref file empty (the shape a power loss leaves) or holding garbage | exit 1 | exit 128, `fatal: No such ref: HEAD` | not called | raises |
| Branch ref holds the id of a tree, or of a missing object | exit 1 | exit 0 | exit 0, prints the id | raises |
| Detached HEAD at a missing object | exit 1 | exit 1 | not called | raises |
| A garbage line in `packed-refs`; a directory outside a repository | exit 128 | not called | not called | raises |

A timeout in any probe raises `GitCommitError` from `_run` as today. `symbolic-ref` is not added to `_READS`: reading a symbolic ref takes no lock.

Why `HEAD^{commit}` and not `HEAD`: a branch ref that holds a tree id passes `rev-parse --verify -q HEAD` (exit 0), `git log` then prints nothing and exits 0, and "no commit has the id" would start a rollback (measured; `git update-ref` refuses to write such a ref, so it takes a hand edit). The peeled form exits 1 for it, and the third probe turns that into an error.

The second row and the third row give the same three exit codes: "HEAD is a symbolic ref to a branch that has no ref" is git's own meaning of unborn. So `_has_head` cannot tell "never had a commit" from "had a commit and lost the branch"; `landed_commit` closes that with `since` (below).

`head_sha` is unchanged (it still returns `""` on any failure).

`landed_commit` keeps its signature. New body after `top = _toplevel(root)`:

```python
    if not _has_head(root):
        if since:
            raise GitCommitError(f"HEAD named commit {since} when the transaction began and names no commit now")
        return None
    revision = f"{since}..HEAD" if since else "HEAD"
    grep = f"--grep=^{re.escape(needle)}$"
    out = _run(root, ["log", "--format=%H", "-E", grep, revision, "--"]).stdout.split()
    if not out:
        return None
    if not paths:
        return out[0]
    args = ["diff-tree", "--no-commit-id", "--name-only", "-r", "-z", "--root", out[0]]
    changed = {_nfc(top / name) for name in _run(root, args).stdout.split("\0") if name}
    missing = [str(path) for path in paths if _nfc(path.resolve()) not in changed]
    if missing:
        raise GitCommitError(f"commit {out[0]} holds only part of the transaction; it lacks: {', '.join(missing)}")
    return out[0]
```

Docstring: "Returns None when there is no such commit, or when HEAD is unborn and ``since`` is "". Raises `GitCommitError` when git fails (the HEAD probe included), when HEAD is unborn although ``since`` names a commit, or when that commit did not change every one of `paths`."

The `since` rule: both callers pass the HEAD that `_begin` read (`head_before`). When that was a commit and HEAD is unborn now, the branch was deleted or left with `git checkout --orphan` after the transaction began, and the transaction commit may sit on the lost branch. That is "git cannot say", so the seam raises and both callers keep the manifest. When `since` is `""`, the transaction began on an unborn HEAD (or `head_sha` failed then), and an unborn HEAD now is the plain "no commit yet". `unstage_paths` has no `since`; in the tx flows it runs only after `landed_commit` returned None. One case stays open (see `## Risks & edge cases`): a transaction that began on an unborn HEAD, landed the first commit of the repository, and then lost its branch.

The two early returns stay two plain statements (`if not out: return None`, `if not paths: return out[0]`). PRD 00252 asks for exactly that shape, so its `landed_commit` task finds nothing left to change.

`unstage_paths` keeps its signature:

```python
def unstage_paths(root: Path, paths: Sequence[Path]) -> None:
    """Drop ``paths`` from the index back to HEAD, or out of the index when there is no HEAD yet.

    Raises:
        GitCommitError: Git failed. When the HEAD probe fails, no index entry is changed.
    """
    if not paths:
        return
    reset = ["reset", "-q", *_FROM_STDIN]
    remove = ["rm", "--cached", "-q", "--ignore-unmatch", *_FROM_STDIN]
    _run(root, reset if _has_head(root) else remove, stdin="\0".join(_pathspecs(paths)))
```

`commit_paths`: code unchanged. Its docstring gets this paragraph (the words "index lock" must appear):

> Limit: git has no compare-and-stage command. Another writer's stage that lands between the `expected` check above and the moment `git commit` takes the index lock is replaced by this commit. A work-tree write to one of `paths` in that window is committed with it. The replaced blob stays in the object store until git prunes it. The `expected` check compares blob ids only: a stage that changes nothing but the file mode is not seen, at any time, and is replaced too. Closing the window needs bim to write the index under git's lock file by hand, and a crash there leaves the repository locked. Decision 2026-12-09: document the window, do not close it.

The window ends at `git commit`, not at `git add`: the commit is a pathspec commit, which takes the work-tree content of the paths and rewrites their index entries (measured on git 2.56.1 by design review dispatch 1).

The mode sentence is a measured fact, not a new decision (git 2.56.1, 2026-12-10): after `git update-index --chmod=+x a.md` the entry reads `100755 <same blob>`, `index_blobs` returns the same blob id, and the `git add` of the path writes `100644 <our blob>`. `index_blobs` and `expected` keep their blob-only contract in this PRD (see `## Alternatives considered`, option 6).

`__all__` is unchanged. `_has_head` and `ok_codes` are private.

### `src/tools/bim/commands/tx/shared/staging.py`

`_begin`: the first `try` block becomes (order matters: index first, then the plan check, then HEAD):

```python
    try:
        planned = index_blobs(top, targets)
        _check_plan(write_set, targets)
        head_before = head_sha(top)
    except GitCommitError as exc:
        raise ApplyError(f"cannot check the targets: {exc}") from exc
    except OSError as exc:
        raise ApplyError(f"cannot read the targets: {exc}") from exc
```

`ConcurrentChangeError` from `_check_plan` passes through as today (it is neither `GitCommitError` nor `OSError`). The docstring line becomes "Read the index, check the plan, read HEAD, write the manifest; nothing to undo when this raises."

`apply_and_commit`: one new local right after `head_before, expected = _begin(...)`, used in the one `_landed` call:

```python
    must_land = [target for target in targets if write_set.writes[target] != write_set.originals[target]]
    ...
        landed = _landed(top, head_before, tx_id, manifest, must_land)
```

`recover_interrupted`: one new local inside the loop, before the `try`, used in the `landed_commit` call:

```python
        must_land = [
            target
            for target, (original, sha256, _) in journal.targets.items()
            if original is None or hashlib.sha256(original).hexdigest() != sha256
        ]
        ...
            landed = landed_commit(top, journal.head_before, f"Tx-Id: {journal.tx_id}", must_land)
```

No handler changes. `_landed` already maps `GitCommitError` to `RecoveryRequiredError(f"cannot tell whether the commit landed, kept {manifest}: {exc}")`. `recover_interrupted` already maps it to `RecoveryRequiredError(f"recovery of {manifest} failed, manifest kept: {exc}")`. Both messages then hold the manifest path, the commit sha and the missing paths. In both, nothing is restored, nothing is unstaged and the manifest stays.

The `Raises` text of `apply_and_commit` and `recover_interrupted` for `RecoveryRequiredError` gains: "or a commit with the transaction id holds only part of the transaction".

`__all__` is unchanged.

### `src/tools/bim/commands/tx/shared/pipeline.py`

`_commit_source` starts with:

```python
    runner.retry_journal()
    if runner.stopped:
        return
```

`_move` gets the same two lines in place of its bare `runner.retry_journal()` (after the `why is not None` return, before `saved = copy.deepcopy(journal)`).

`_move_still_valid`: `same = hashlib.sha256(read_source(move.new.path)).hexdigest() == move.new.sha256`.

`_ask_backend`: the read block becomes

```python
    try:
        raw = read_source(file.path)
    except OSError as exc:
        return f"unreadable: {exc}"
    if hashlib.sha256(raw).hexdigest() != file.sha256:
        return "changed during the run"
    try:
        source_text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return f"unreadable: {exc}"
```

Import line: `from bim.commands.tx.shared.sources import Selection, read_source, scan_mirrors, select_sources`.

### `src/tools/bim/commands/tx/shared/sources.py`

```python
def read_source(path: Path) -> bytes:
    """Read a source, at most ``MAX_SOURCE_BYTES + 1`` bytes, so a file that grew is never read whole."""
    with path.open("rb") as handle:
        return handle.read(MAX_SOURCE_BYTES + 1)
```

A scanned or explicit source is at most `MAX_SOURCE_BYTES` long, so an unchanged file is read whole and its hash matches. A file that grew past the cap gives `MAX_SOURCE_BYTES + 1` bytes, another hash, and so "changed".

`file_for_path` gets two `try` blocks. The first replaces the opening `if not path.is_file():` check. It reads `path.stat()`, not `path.is_file()`:

```python
    try:
        present = S_ISREG(path.stat().st_mode)
    except (FileNotFoundError, NotADirectoryError, ValueError):
        present = False
    except OSError as exc:
        msg = f"source unreadable: {path}: {exc}"
        raise SourcePathError(msg) from exc
    if not present:
        msg = f"source not found: {path}"
        raise SourcePathError(msg)
```

Module import: `from stat import S_ISREG` (not `import stat`: the function already has a local named `stat`).

Why not `is_file()`: for a file in a directory without search permission it raises `PermissionError` on Python 3.11, 3.12 and 3.13, but returns `False` on Python 3.14 and 3.15, so the user would read "source not found". `Path.stat()` raises `PermissionError` there on every version (measured 2026-12-10 on 3.11.18, 3.13.18, 3.14.10 and 3.15.2). `stat()` follows symlinks like `is_file()`. `FileNotFoundError` (missing file, dangling symlink), `NotADirectoryError` (a path under a file) and `ValueError` (a NUL byte in the path) keep the `source not found` answer that `is_file()` gave. One answer changes: a symlink loop was "not found" on Python 3.11 and 3.12 and is now `source unreadable: ... Too many levels of symbolic links`.

The middle of the function (root lookup) is unchanged. The tail (after `target = root / rel`) becomes

```python
    try:
        stat = target.stat()
        if stat.st_size > MAX_SOURCE_BYTES:
            msg = f"source too large: {path} is larger than {MAX_SOURCE_BYTES} bytes"
            raise SourcePathError(msg)
        digest = _hash(target)
    except OSError as exc:
        msg = f"source unreadable: {path}: {exc}"
        raise SourcePathError(msg) from exc
    return MirrorFile(name, rel, target, digest, stat.st_mtime)
```

`SourcePathError` is a `ValueError`, so the `except OSError` does not catch the "too large" error. The docstring `Raises` adds "or cannot be read". The module has no `__all__`.

### `src/tools/bim/commands/tx/shared/ingest_steps.py`

In `move_writes`, the several-lines guard becomes

```python
        if len(lines) > 1 and old in sources(snap.note.data):
            return {}, f"{rel}: cites it on one of several {SOURCE_LINE} lines"
```

`sources` is already imported in this module, and `format.py` does not change. The guard now asks the same question as the `citing` filter two lines below it: does the parsed note cite `old`? The rewrite (`_with_source`) replaces only the last `- source::` line, so a citing note with several such lines must be refused; a note that only holds a longer citation (`mirror:git/a.md.bak`) does not cite `old` and no longer blocks. The refusal text is unchanged. The unparseable-note check above it (`old.encode("utf-8") in current`) stays a substring match on purpose: bim cannot parse that note, so it stays careful.

Change from the first PRD wording (PRD amended 2026-12-10): the PRD first named a helper `split_sources` that split the raw line text. Design review dispatch 1 showed that a raw split misses a quoted citation (`- source:: "mirror:git/a.md"`): the YAML parse strips the quotes, so the note cites `old`, the raw guard does not refuse, and the rewrite leaves the quoted line citing the old path. The parsed list has no such gap and needs no new helper.

### Messages (exact)

- Partial commit: `commit <sha> holds only part of the transaction; it lacks: <path>, <path>`
- Branch ref that git cannot read: `cannot tell an unborn HEAD from a broken branch ref: git symbolic-ref failed: <git error>`
- HEAD lost its branch after the transaction began: `HEAD named commit <sha> when the transaction began and names no commit now`
- Branch ref that holds no commit id: `HEAD names an object that is not a commit`
- Unreadable target in `_begin`: `cannot read the targets: <os error>`
- Unreadable explicit PATH: `source unreadable: <PATH as given>: <os error>`
- Grown or changed source: `changed during the run` (unchanged text)

### Documentation (`docs/source/tools/bim.rst`, section `bim tx ingest`)

Add, in Simplified Technical English, the six statements the PRD names:

1. The partial-commit stop: the run exits 1 with the message above; no note is restored. To clear it: look at the named commit and the notes it lacks. Commit or restore those notes by hand first; the manifest file holds the bytes each note had before the run (`paths[].original`, base64). Delete the named manifest file under `$XDG_STATE_HOME/bim/tx/staging/<digest>/` last, when the vault is in the state that you want. State the result of that deletion: bim stores no ingest record for that source, so the next run takes the source again and can change its notes again.
   Two more stops keep the manifest and are cleared without a deletion. `HEAD named commit <sha> when the transaction began and names no commit now`: check out the branch that holds that commit, then run again. `cannot tell an unborn HEAD from a broken branch ref: <git error>`: the text after the colon is git's own error. When it is `No such ref: HEAD`, the branch ref is damaged; restore it to its last commit (`git rev-parse --git-path logs/HEAD` prints the file that lists the last commit ids), then run again. For any other git error, correct that error and run again. `HEAD names an object that is not a commit` is the same damage with the same repair.
2. The index limit (the paragraph above, user wording): bim refuses an index entry whose content another writer changed after the plan check; a stage that changes only the file mode is not seen.
3. `PATH` refuses a file over 1 MiB, and an unreadable file (`source unreadable:`).
4. A `voice.md` that is a symlink or cannot be read gives the default voice with a warning.
5. A move is refused for a note with several `source::` lines that cites the old path, and when a note cannot be read.
6. `PATH` skips the settle window and the cap on the count of sources for one run (already present; keep it). The 1 MiB size limit of item 3 still applies.

`CHANGELOG.md`, `[Unreleased]` / `### Fixed`, one line each, prefix `**bim**:`: recovery stops at a partial or unverifiable commit instead of restoring old bytes; a run that needs recovery starts no further transaction; content that another writer stages right after the plan check is refused; an unreadable target fails one source; an unreadable `PATH` is a clear error; a source that grows during a run is not read whole; a longer citation no longer blocks a move.

## Data flow

Apply (one transaction): `_Runner.apply` builds the `WriteSet` → `_begin` reads the index blobs of the targets (`planned`), then `_check_plan` (git status + byte compare with the plan), then HEAD, then writes the manifest → targets are written → `commit_paths(expected=...)` compares the index again and refuses a blob that is neither `planned` nor ours → git add, git commit → `_finish` stores the record and deletes the manifest.

On any exception after `_begin`: `_landed(must_land)` asks the seam. The seam answers one of three ways:

- a sha: the commit holds every changed target → `_finish`.
- `None`: no commit has the id, or HEAD is unborn and was unborn when the transaction began → `_unwind` (unstage ours, roll back, delete the manifest).
- `GitCommitError` (probe failed, the branch ref is unreadable or holds no commit id, HEAD lost its branch, git failed, or the commit lacks a changed target) → `RecoveryRequiredError`; files, index and manifest stay.

Recovery (start of each run): for each manifest, the same three answers. The third stops the run before any source, every time, until the manifest is deleted by a person (partial commit) or git answers again (timeout, repaired ref, branch checked out again).

Run control: `fail` → `commit_journal` fails with `ApplyError` → `journal_pending`. Next transaction → `retry_journal` → on `RecoveryRequiredError` `stopped` is set → `_commit_source` / `_move` return → the loops in `run_ingest` break → no final journal commit → the command reports the warning `run journal not committed: ...`.

Source read: scan hashes the file (≤ 1 MiB) → `_ask_backend` reads at most 1 MiB + 1 byte → hash compare → decode → prompt.

## Reuse inventory

- `_run` (`src/tools/bim/shared/git_commit.py`): extended with `ok_codes`; all env scrubbing, timeout and error mapping are reused. No second subprocess wrapper.
- `index_blobs`, `dirty_paths`, `head_sha`, `_nfc`, `_pathspecs`, `_FROM_STDIN` (same file): used as they are.
- `_landed`, `_unwind`, `_finish`, the two existing `except` handlers (`staging.py`): reused unchanged; the new failure travels through them.
- `_hash` (`sources.py`): reused in `file_for_path`. It streams the whole file, so it is not the bounded read.
- `sources` (`format.py`): the guard reuses the parsed citation list, the same call that picks the citing notes, so the guard and the rewrite cannot drift. No split helper is added.
- `_Runner.stopped`, `retry_journal`, `commit_journal` (`pipeline.py`): reused; only two early returns are new.
- Test helpers, reused: `_crash_in_commit`, `_stage_theirs`, `_land_without_record`, `_git_state`, `_index_blob`, `_manifest`, `_write_set`, `_apply`, `read_only` (`tests/tools/bim/tx/test_staging_hardening.py`); `make_ingest_bed`, `RecordingBackend`, `write_source`, `draft`, `journals`, `subjects`, `citing`, `changed_files`, `git`, `head` (`tests/tools/bim/tx/fixtures/ingest.py`); the `fake_run` + `_subcommand` pattern (`tests/tools/bim/test_git_commit.py`).
- Not reused, with reason: `_git` + `_ignored` in `src/tools/bim/commands/migrate_articles/plan.py` accept exit 0 or 1 for `git check-ignore`, but through their own wrapper inside another command package; folding the two wrappers together is a refactor outside this PRD. `handle.read(CONTACT_HEAD_BYTES)` in `src/tools/bim/shared/vault_links.py` is the same idiom inline, not a helper.
- Nothing found for a HEAD probe that raises, or a capped whole-file read helper. Greps tried: `ok_codes|allowed_codes|returncode in|returncode not in|has_head|unborn`, `\.read\(MAX|read_bounded|read_capped|read_limited|_BYTES\b`, `split_sources|_MIRROR_SPLIT|MIRROR_PREFIX|split_citations`. Controls that hit: `unborn` (3 lines in `git_commit.py`), `_BYTES` (24 lines), `_MIRROR_SPLIT` (2 lines). Synonym sets were my own (probe/check/verify, read/load, split/parse); `~/.claude/rules-library/rationalizations.md` exists and was not needed beyond that.

## Alternatives considered

1. **Smallest diff: the PRD's expressions, one seam change (chosen).** About 50 changed source lines in five files. Every fix is one expression or one helper of one to three lines, and each new failure reuses an existing handler. Nothing larger is chosen.
2. **`landed_commit` returns a three-way result (an enum or a small dataclass: landed, absent, partial).** Callers would branch on "partial" explicitly, which reads well. It costs a new public type, a changed return contract for `landed_commit`, and a third branch in both callers that would do exactly what the existing `GitCommitError` handlers already do. Rejected: more code for the same behavior, and PRD 00252 expects the current signature.
3. **Close the index window fully** by building the commit away from the shared index (`GIT_INDEX_FILE` scratch index, `write-tree`, `commit-tree`, `update-ref` with the old HEAD as a compare value), or by writing the index under `index.lock` by hand. The first skips repository hooks, which this module promises to run, and still has to sync the real index afterwards (the same race, moved). The second leaves the vault locked after a crash. Rejected; the PRD records the decision to document the window.
4. **Make `head_sha` raise and use it as the probe.** It has a third caller (`_begin`) that relies on `""` for any failure, and the PRD keeps that contract. Rejected.
5. **Judge "landed whole" by the commit's tree, not by its changed names** (`git ls-tree` blob ids against the manifest's `blob` values; raised by design review dispatch 2). It answers right in two cases where the name check does not. Case A, measured: another writer commits one target with exactly our bytes before our commit; our commit then changes only the other targets, `diff-tree --name-only` lacks that target, and recovery stops as "partial" although the history holds every planned byte. Case B: a work-tree write in the documented index window puts other bytes into the transaction commit; the name check reads it as landed. Rejected for this PRD: it needs blob ids in `landed_commit`, so its signature changes (the PRD and PRD 00252 keep it), and in a repository where git normalizes content (a clean filter, `text=auto`) no tree blob equals the blob of the raw bytes, so every crash after a landed commit would stop as "partial". Case A needs another writer's commit inside one apply plus a crash, and it fails on the safe side (stop, nothing changed). Case B equals what a run without a crash already does (the documented window). Open item, see `## Review log`.
6. **Compare index modes too** (a `"<mode> <blob>"` baseline; raised by design review dispatch 2). It would refuse a mode-only stage made after the plan check. Rejected for this PRD: `index_blobs` and the `expected` map of `commit_paths` are a blob-id contract with other callers and tests, the mode that "our" entry gets depends on the writer that stages it, and the loss is one executable bit on a Markdown note that `git update-index --chmod` restores. Documented instead. Open item, see `## Review log`.

## Risks & edge cases

- **A partial commit blocks every later run.** Intended. The message names the commit, the missing paths and the manifest; the docs say how to clear it. No code path deletes that manifest.
- **A write that git normalizes away** (a clean filter or `text=auto` that makes new bytes equal to the committed blob) is absent from the commit, so after a crash it reads as partial and blocks. Without a crash nothing calls `landed_commit`, so normal runs are not affected. Accepted: stopping is the safe side, and tiromex notes are plain UTF-8 with LF.
- **Ctrl-C in the partial case** surfaces as `RecoveryRequiredError` (the interrupt is the `__context__`). This is the existing behavior of `_landed` for any git failure during an interrupt; `transact` then stops the run and the command exits 1.
- **Exit code 1 as "unborn"** rests on git behavior, so exit 1 alone is not trusted: `symbolic-ref -q HEAD` must also name a branch, and `rev-parse --verify -q HEAD` must also find nothing. `test_without_head_removes_the_given_paths_from_the_index` and `test_unborn_head_gives_none` run real git on an unborn HEAD, and `test_broken_branch_ref_is_not_an_unborn_head` runs real git on a damaged branch ref, so a git that changes one of these answers fails those tests loudly. A test that fakes a broken probe must use `TimeoutExpired` or exit 128, never exit 1.
- **A branch ref that git cannot read, or that holds no commit id** (an empty or garbage file under `.git/refs/heads/`, the shape a power loss leaves; a tree id written by hand) stops recovery and `unstage_paths` with `GitCommitError`; nothing is restored or unstaged. Before this design both read as "no commit": recovery put old bytes over a landed commit's files and deleted the manifest. The `reftable` ref format has no loose ref file; a damaged table is not tested here.
- **A branch that lost its ref** (a deleted branch, `git checkout --orphan`) gives git's unborn answer. `landed_commit` raises when `since` names a commit, so recovery of a transaction that began on a commit stops and keeps the manifest. Two cases keep the unborn answer. One: the transaction began on an unborn HEAD, its commit landed as the first commit of the repository, and the branch was lost before recovery; recovery then removes the new notes and the manifest, and the commit stays in the reflog only. It needs a vault with no commit, a crash after the commit, and a branch deletion before the next run. Two: `unstage_paths` from another caller in that state runs `git rm --cached`, as before this design and as git itself would. Open item, see `## Review log`.
- **A branch switch between the crash and the recovery** (existing behavior, not changed here): the commit landed on branch A, the user checks out branch B at or before `head_before`, and `since..HEAD` holds no transaction commit. Recovery then reads "not landed": it restores only files that still hold our bytes (after the switch none do, as a rule), unstages only our blobs, deletes the manifest and stores no record. The commit on branch A is not touched; back on A the source is unrecorded but cited, so the next run takes it again. No review row of PRD 00153 covers this and the PRD does not ask for it. Open item, see `## Review log`.
- **The name check for a partial commit has two known wrong answers** (option 5 in `## Alternatives considered`): a false "partial" when another writer committed one target with our exact bytes inside the apply (stop, nothing changed, a person clears it), and "landed" for a transaction commit that took another writer's work-tree bytes in the documented window (the same result as a run without a crash).
- **A mode-only stage** on a target is not seen by the blob comparison and is replaced by the commit (option 6 in `## Alternatives considered`). Documented in the `commit_paths` docstring and in `bim.rst`.
- **Other callers of `unstage_paths`** (`create_note.py`, `migrate_articles.py`): a failed probe now raises `GitCommitError` before any index write. Both already catch `GitCommitError` around the call. Before, the same failure ran `git rm --cached` in a repository with commits and staged a deletion.
- **`_check_plan` now runs after the index read.** A stage before the read makes the target dirty (also a stage of the file mode only: `git status` then lists the target, measured). A stage after the read is refused when its blob id is neither the planned one nor ours; a stage of the file mode only is not seen there (the mode-only bullet above). Our own blob staged by someone else still commits (`test_our_own_bytes_staged_after_the_check_still_commit` stays green).
- **`journal_pending` stays set when the run stops.** Nothing reads it after `stopped`. The failure line of the earlier source is then in no committed journal: when recovery later finds that the retried journal commit did not land, it restores the journal file, and the warning `run journal not committed: ...` of that run is the only report of the failed attempt. The source stays pending, so the next run takes it again. `test_journal_retry_that_needs_recovery_stops_before_the_next_source` asserts that warning.
- **The stop check runs after the backend call.** In `_ingest_one` the backend answers before `_commit_source` retries the journal, so one backend request is spent on the source that the stop then drops. That source is in no journal list; it stays pending and the next run takes it. Accepted: the path needs two journal failures in a row, and the PRD puts the check in `_commit_source` and `_move`.
- **`tests/tools/bim/tx/test_staging_hardening.py` is 528 lines.** The six new staging tests add about 200. The pipeline tests go to the new file. To stay under the 800-line limit, the new staging tests share one helper that asserts the state after a partial commit. Moving existing test classes to another file is outside this PRD.
- **Likely next changes.** PRD 00252 (git errors in a move, a backstop in `CommandTxIngest._run`, a `commit_paths` check for a path missing from `expected`): it edits `_move` next to the new early return and `commit_paths` above the docstring paragraph; no conflict in meaning. PRD 00154 (maintain shares the lock and the apply): it calls `apply_and_commit` as is. A scan cache by size and mtime (`ponytail:` note in `scan_mirrors`): `read_source` does not depend on the scan. Nothing here boxes these in.

## Test strategy outline

Fail-first is mandatory for each fault test (the PRD's success metric). Real git in scratch repositories; fakes only for the single git call or function a test needs to break. Three tests are pins, not fault tests (they pass on the old code and guard the new code against a wrong fix): `test_journal_retry_that_fails_again_rides_the_next_commit`, `test_quoted_citation_on_one_of_several_source_lines_blocks_the_move` and the renamed R14 test `test_staged_targets_on_unborn_branch_are_refused_before_commit`. `test_read_source_stops_one_byte_past_the_cap` tests a new function.

`tests/tools/bim/test_git_commit.py`:

- `test_failed_head_probe_is_not_an_unborn_head`: one commit; `subprocess.run` raises `TimeoutExpired` only for argv that holds both `rev-parse` and `--verify` (the HEAD probes; `head_sha` and `_toplevel` pass no `--verify`); `landed_commit` raises `GitCommitError`. Old code returns `None`.
- `test_unstage_keeps_the_index_when_the_head_probe_fails`: same fake; `unstage_paths` raises `GitCommitError`; `git ls-files -s` is byte-equal before and after. Old code runs `rm --cached`.
- `test_landed_commit_raises_for_a_commit_that_lacks_a_path`: a needle commit that changed one of two given paths; the error text holds the sha and the missing path. Old code returns `None`.
- `test_broken_branch_ref_is_not_an_unborn_head`, parametrized over two ids (`empty-ref`, `tree-id-ref`): real git, one commit with a clean tracked target. The test makes its own repository with the `files` ref backend (`GIT_DEFAULT_REF_FORMAT=files` in the environment of its `git init`; measured to select the backend on git 2.56.1, and a git that does not know the variable has only that backend), finds the branch ref file (`git symbolic-ref HEAD`, then `git rev-parse --git-path <ref>`), asserts that the file exists (no skip), and writes nothing or the id of `HEAD^{tree}` into it. `landed_commit` raises `GitCommitError`; `unstage_paths` raises `GitCommitError` and `git ls-files -s` is byte-equal before and after. Old code returns `None` from `landed_commit` in both cases (measured), and its `unstage_paths` runs `rm --cached` for the empty ref. Fail-first for the `tree-id-ref` case rests on `landed_commit`; what the old `unstage_paths` does there was not measured.
- `test_lost_branch_raises_when_the_transaction_began_on_a_commit`: real git, one commit `base`, then `git symbolic-ref HEAD refs/heads/nowhere` (HEAD names a branch with no ref). `landed_commit(top, base, needle)` raises `GitCommitError` whose text holds `base`; `landed_commit(top, "", needle)` returns `None`. Old code returns `None` for both.

`tests/tools/bim/tx/test_staging_hardening.py`:

- The two parametrized tests of `TestLandedNeedsEveryTarget` keep `near-miss-tx-id` and `every-target` (premise check from the PRD first).
- `test_partial_commit_keeps_the_manifest_and_every_file` (apply path) and `test_recovery_stops_at_a_partial_commit_until_the_manifest_is_removed` (recovery path), each over the two partial shapes (`[A_REL]`, `[A_REL, UNRELATED_REL]`): `RecoveryRequiredError`; manifest exists; `a.md` and `sub/n.md` hold the new bytes; HEAD is the crash commit; no record; a second `recover_interrupted` raises again; after the manifest is deleted it returns `[]`.
- `test_unchanged_write_does_not_make_a_landed_commit_partial`: a write set with one extra write whose bytes equal its original, crash after the commit; the commit counts as landed and the record is stored. Old code rolls back.
- `test_probe_failure_after_a_landed_commit_keeps_files_and_manifest`, parametrized over two ids (`probe-timeout`, `lost-branch`): land the commit with the manifest left (`_land_without_record`), then break the answer: the HEAD probe times out inside `recover_interrupted`, or `git symbolic-ref HEAD refs/heads/nowhere` points HEAD at a branch with no ref. `recover_interrupted` raises `RecoveryRequiredError`; files, index (`git ls-files -s`) and manifest are kept. After the fault is removed (no fake; HEAD pointed back at the first branch), a plain second call stores the record and removes the manifest. Old code undoes a landed commit's files in both cases.
- `test_entry_staged_right_after_the_plan_check_is_refused_and_kept`: wrap `staging._check_plan`; after the real check returns, stage another blob for a target with `git update-index --cacheinfo`; `ConcurrentChangeError`, their blob still in the index, HEAD unchanged, no manifest. Old code commits over it.
- `test_unreadable_target_fails_only_that_source`: `staging._read` raises `PermissionError` for one target; `ApplyError` that is not `RecoveryRequiredError`; git state unchanged; no manifest. Old code lets `PermissionError` escape.
- R14: `test_git_error_reading_head_is_raised_as_apply_error_without_a_commit` asserts `pytest.raises(ConcurrentChangeError)`. That class is an `ApplyError` and not a `RecoveryRequiredError`, so it is the exact form of what the PRD asks. The test points HEAD at an unborn branch; `git status` then shows every index entry as added, and the plan check refuses the targets before any write. No git call fails in it, and the refusal comes from the staged targets, not from HEAD, so the test gets the name of the rule it enforces: `test_staged_targets_on_unborn_branch_are_refused_before_commit` (a one-line rename in the same edit; all three review dispatches raised the name). It is a pin: it passes on the old code with the tight assert too. The HEAD-probe failure is tested by the timeout, broken-ref and lost-branch tests in `test_git_commit.py` and by `test_probe_failure_after_a_landed_commit_keeps_files_and_manifest`. R12: the root skip becomes `marks=` on the `unreadable` parameter only.

`tests/tools/bim/tx/test_ingest_stops.py` (new; `bed` fixture built like the one in `test_run_safety.py`):

- `test_journal_retry_that_needs_recovery_stops_before_the_next_source`: source 1 fails in the backend; a wrapper on `pipeline.apply_and_commit` raises `ApplyError` for the first journal commit and `RecoveryRequiredError` for the retry, and passes every other call to the real function. Assert: no commit after the base, no note and no record for source 2, and a warning in the run result that starts `run journal not committed:` (the only report of source 1's failure, see `## Risks & edge cases`). Old code commits source 2.
- `test_journal_retry_that_needs_recovery_stops_before_a_move`: two moves; the wrapper fails move 1 (`ApplyError`), its journal commit (`ApplyError`) and the retry (`RecoveryRequiredError`). Assert: no commit, the notes citing move 2's old path are unchanged, no record moved. Old code commits move 2.
- `test_journal_retry_that_fails_again_rides_the_next_commit` (pin): the retry raises `ApplyError`; source 2 commits and its commit holds the journal with source 1's failure line. It passes on the old code too; it proves that the new early return does not stop a run that needs no recovery.
- `test_source_that_grows_after_the_scan_is_not_read_whole`: the backend callable must not run (it raises `AssertionError`); a wrapper on `pipeline.select_pending` grows the source past `MAX_SOURCE_BYTES` right after the real selection returns; `pathlib.Path.read_bytes` is patched to raise `AssertionError` for that source path only. Assert the journal line `changed during the run` and zero backend requests. Old code calls `read_bytes` on the source and fails.

`tests/tools/bim/tx/test_sources.py`:

- `test_unreadable_explicit_path_is_a_source_path_error`, parametrized over two cases (ids `mode-000-file`, `mode-000-parent-directory`), skipped as root: `SourcePathError` whose text starts `source unreadable:`. Old code fails both: it raises `PermissionError` for the mode-000 file on every Python version and for the parent-directory case on Python 3.11 to 3.13, and it reports `source not found` for the parent-directory case on Python 3.14 and later. The test restores the modes in a `finally`, so the temporary directory can be removed.
- `test_read_source_stops_one_byte_past_the_cap`: a file of `MAX_SOURCE_BYTES + 10` bytes gives exactly `MAX_SOURCE_BYTES + 1` bytes; a file of 10 bytes gives all 10. This binds the cap itself; the pipeline test above binds that the pipeline does not read the source whole.

`tests/tools/bim/tx/test_move_safety.py`:

- `test_longer_citation_does_not_block_a_move`: a note with two source lines, one of them `mirror:git/a.md.bak`, none of them `mirror:git/a.md`; the move of `mirror:git/a.md` runs. Old code refuses.
- `test_quoted_citation_on_one_of_several_source_lines_blocks_the_move` (pin): a note with the lines `- source:: "mirror:git/a.md"` and `- source:: mirror:git/other.md`; the move of `mirror:git/a.md` is refused and nothing is written. It passes on the old code; it fails for a guard that splits the raw line text.
- `test_note_with_several_source_lines_blocks_the_move_and_writes_nothing` stays green.

Gate at the end (once): `pytest tests/tools/bim`, the project's full suite, `uv run mypy src/lib/ src/tools/`, and `uv run sphinx-build -b html docs/source docs/build/html`.

## Review log

Dispatch 1 (fresh Claude subagent, 2026-12-10). One blocker, fixed in this doc; four non-blockers and two questions, recorded here with what was done.

- Blocker, fixed: the move guard split the raw line text and missed a quoted citation that the parser reads. The guard now uses `sources(snap.note.data)`; `split_sources` is gone; the PRD Behavior line was amended. See `## Interfaces & contracts`, `ingest_steps.py`.
- Non-blocker: the documented index window lasts until `git commit` takes the index lock, not `git add`, and a work-tree write in the window is committed too. Wording corrected in the `commit_paths` paragraph.
- Non-blocker: `path.is_file()` raises `PermissionError` for a file in a mode-000 directory, before the new `try`. A first `try` now covers the probe, and the test has a second case.
- Non-blocker: the stop check runs after the backend call, and the dropped source is in no journal list. Not changed; stated as an accepted cost in `## Risks & edge cases`.
- Non-blocker: the grown-source test proves "`read_bytes` was not called", not the cap. `test_read_source_stops_one_byte_past_the_cap` now binds the cap.
- Question: `test_journal_retry_that_fails_again_rides_the_next_commit` cannot fail on the old code. It is now labeled a pin.
- Question: the tightened R14 test passes through `ConcurrentChangeError` from the plan check, not through a HEAD read error. The test now asserts `ConcurrentChangeError`; its name stays (a rename is outside the PRD). Superseded: dispatches 2 and 3 asked for the rename, see `## Test strategy outline`.

dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 4, question 2

Dispatch 2 (codex `gpt-6.2-sol`, read-only sandbox, 2026-12-10; raw output in `docs/dev/tmp/design-codex-output-00254-d2.txt`). The codex sandbox could not open the work tree, so codex judged the doc text against upstream git and Python behavior. Each claim was then measured here in scratch repositories (git 2.56.1; Python 3.11.18, 3.13.18, 3.14.10, 3.15.2). Five blockers and three non-blockers were reported.

- Blocker, fixed: a broken branch ref reads as an unborn HEAD. Measured true: an empty or garbage ref file makes `rev-parse --verify -q HEAD` exit 1 with no output. `_has_head` now also runs `symbolic-ref -q HEAD`, which exits 128 there and 0 for an unborn HEAD. New test `test_broken_branch_ref_is_not_an_unborn_head`. See `## Interfaces & contracts`, `git_commit.py`.
- Blocker, fixed: `Path.is_file()` hides an unreadable parent directory on Python 3.14. Measured true (3.14.10 and 3.15.2 return `False`; 3.11 to 3.13 raise). `file_for_path` now reads `path.stat()`. See `## Interfaces & contracts`, `sources.py`.
- Blocker, fixed as a false claim; the gap itself stays open as a non-blocker: a mode-only stage passes the `expected` check and is replaced. Measured true. The doc said that any stage after the index read is refused; it now says that the check compares blob ids, in the `commit_paths` docstring text, in the `bim.rst` list and in `## Risks & edge cases`. Comparing modes is option 6 in `## Alternatives considered`.
- Reported as a blocker, judged a non-blocker, open: a branch switch between the crash and the recovery hides the landed commit. True, and it is the behavior of `since..HEAD` before this design; this design does not touch it, no review row asks for it, and recovery then restores a file only when its bytes equal the transaction's bytes (a byte check; it does not know which branch owns the file). See `## Risks & edge cases`.
- Reported as a blocker, judged a non-blocker, open: the changed-name check gives a wrong answer in two cases. Case A measured true (another writer commits one target with our exact bytes; `diff-tree --name-only` then lacks it). Both cases, their cost and the reason to keep the PRD's check are option 5 in `## Alternatives considered`.
- Non-blocker, done: the failure line of the first source can disappear. Stated in `## Risks & edge cases`; the first journal-retry test now asserts the warning.
- Non-blocker, done: the R14 test exercises a dirty-target refusal, not a HEAD read error. The test is renamed and classed as a pin. See `## Test strategy outline`.
- Non-blocker, done: the clearing instructions ended at "delete the manifest". Documentation item 1 now says to repair the notes first and to delete the manifest last.

Open after dispatch 2, each for a follow-up PRD before this branch ships: recovery after a branch switch; a tree-content check for "landed whole" (option 5); index mode in the `expected` baseline (option 6).

dispatch 2 (codex): cardinal-sin 0, blocker 5, non-blocker 3, question 0

Dispatch 3 (codex `gpt-6.2-sol`, read-only sandbox, verification, 2026-12-10; raw output in `docs/dev/tmp/design-codex-output-00254-d3.txt`). The sandbox again could not open the work tree; the prompt held the current code of every changed function. Verdict on the five dispatch-2 blockers: one resolved (`is_file()`), three accepted as non-blockers (branch switch, changed-name check, mode-only stage), one still a blocker (the HEAD probe). One blocker and six non-blockers were reported. Each claim was measured here before the edit (git 2.56.1).

- Blocker, fixed: HEAD can still be read wrong before a recovery write, in two ways. One: a branch that lost its ref (a directory at the ref path, a deleted branch, `git checkout --orphan`) gives the unborn answer on both probes (measured true). `landed_commit` now raises when `since` names a commit and HEAD is unborn. Two: a branch ref that holds a tree id passes `rev-parse --verify -q HEAD`, and `git log` then prints nothing (measured true). `_has_head` now probes `HEAD^{commit}` and raises when HEAD names an object that is not a commit. New tests: `test_lost_branch_raises_when_the_transaction_began_on_a_commit`, the `tree-id-ref` case of `test_broken_branch_ref_is_not_an_unborn_head`, the `lost-branch` case of `test_probe_failure_after_a_landed_commit_keeps_files_and_manifest`. What stays open is in `## Risks & edge cases` (a transaction that began on an unborn HEAD).
- Non-blocker, done: the broken-ref test could skip without notice on another ref backend. The test now selects the `files` backend and asserts the ref file.
- Non-blocker, done: the new R14 name still pointed at HEAD. The name is now `test_staged_targets_on_unborn_branch_are_refused_before_commit`.
- Non-blocker, done: the index statement was still too wide. `## Risks & edge cases` and the changelog line now say "content" and "blob id".
- Non-blocker, done: the branch-switch reason said more than the byte check gives. The dispatch-2 entry above is corrected.
- Non-blocker, done: the probe error was documented as a damaged loose ref only. Documentation item 1 now tells the reader to read git's own error first.
- Non-blocker, done: manual repair left the ingest record open. Documentation item 1 now states that the next run takes the source again; item 6 names which cap `PATH` skips.

Open after dispatch 3, each for a follow-up PRD before this branch ships: recovery that knows the branch of the transaction (a branch switch; a lost branch for a transaction that began on an unborn HEAD); a tree-content check for "landed whole" (option 5); index mode in the `expected` baseline (option 6).

dispatch 3 (codex): cardinal-sin 0, blocker 1, non-blocker 6, question 0
