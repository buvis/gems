from __future__ import annotations

import hashlib
import importlib.util
import itertools
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

# migrate_ids.py is a standalone spike script, not a package — load directly,
# reusing the module another test file may already have registered
_mod = sys.modules.get("migrate_ids")
if _mod is None:
    _script = Path(__file__).with_name("migrate_ids.py")
    _spec = importlib.util.spec_from_file_location("migrate_ids", _script)
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["migrate_ids"] = _mod
    _spec.loader.exec_module(_mod)

plan_migration = _mod.plan_migration
MigrationError = _mod.MigrationError

NOW = datetime(2026, 11, 24, 21, 30, tzinfo=UTC)
RUN = "20261124T213000Z"
NOW2 = datetime(2026, 11, 25, 6, 5, 9, tzinfo=UTC)
RUN2 = "20261125T060509Z"
RUNS = [(NOW, RUN), (NOW2, RUN2)]
# summer notes: Europe/Prague ids move two hours back, Asia/Tokyo ids nine hours back
A, A2 = "20240715100000", "20240715080000"
B, B2 = "20240716100000", "20240716080000"
D, D2 = "20240718100000", "20240718080000"
ZONES = [
    ("Europe/Prague", {A: A2, B: B2}),
    ("Asia/Tokyo", {A: "20240715010000", B: "20240716010000"}),
]
_FRESH = itertools.count()
# every link form the rewrite covers; {o} sits in protected spans (fenced and inline code) and never changes
FORMS = "[[{a}|al]] [[{a}\\|al]] [[{a}#h]] [[notes/{a}]] [[{a}.md]] ![[{b}]]\n```\n[[{o}]]\n```\nx `[[{o}]]` y\n"
NO_NOTE = "20240720100000"  # a 14-digit stem no note has: nothing migrates it


def _fresh() -> object:
    """A new copy of the script, as a new process loads it: no state left by apply."""
    name = f"migrate_ids_inbox_fresh_{next(_FRESH)}"
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("migrate_ids.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _vault(root: Path) -> Path:
    (root / "vault" / "notes").mkdir(parents=True)
    return (root / "vault").resolve()


def _fm(*lines: str, body: str = "Body.\n") -> bytes:
    return ("---\n" + "\n".join(lines) + "\n---\n" + body).encode()


def _put(vault: Path, rel: str, data: bytes) -> Path:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(root: Path) -> dict[Path, bytes | None]:
    return {p: (p.read_bytes() if p.is_file() else None) for p in root.rglob("*")}


def _date(stem: str) -> str:
    return f"{stem[:4]}-{stem[4:6]}-{stem[6:8]} {stem[8:10]}:{stem[10:12]}:{stem[12:14]}"


def _note(vault: Path, stem: str) -> Path:
    return _put(vault, f"notes/{stem}.md", _fm(f"id: {stem}", f"date: {_date(stem)}"))


def _migrated(old: str, new: str) -> bytes:
    return _fm(f"id: {new}", f"date: {_date(old)}+02:00")


def _files(vault: Path) -> set[str]:
    return {p.relative_to(vault).as_posix() for p in vault.rglob("*") if p.is_file()}


def _abs(vault: Path, path: Path) -> Path:
    return path if path.is_absolute() else vault / path


def _temps(vault: Path) -> list[Path]:
    return [p for p in vault.rglob("*") if p.name.endswith(".migrating")]


def _maps(map_dir: Path) -> list[Path]:
    return [p for p in map_dir.rglob("*") if p.is_file()] if map_dir.exists() else []


def _who(vault: Path, paths: tuple[Path, ...], notes: dict[str, tuple[Path, Path]]) -> list[str]:
    found = [k for p in paths for k, pair in notes.items() if _abs(vault, p) in pair]
    assert len(found) == len(paths)
    return sorted(found)


def _links_resolve(vault: Path) -> None:
    for path in [*(vault / "notes").rglob("*.md"), *(vault / "inbox").rglob("*.md")]:
        for stem in re.findall(rb"\[\[(\d{14})\]\]", path.read_bytes()):
            assert (vault / "notes" / f"{stem.decode()}.md").is_file(), (path, stem)


def _inbox_record(vault: Path, rel: str, before: bytes) -> dict:
    return {
        "old_path": rel,
        "new_path": rel,
        "temp_path": None,
        "sha256_before": hashlib.sha256(before).hexdigest(),
        "sha256_after": _sha(vault / rel),
        "old_id": None,
        "new_id": None,
        "old_date_line": None,
        "new_date_line": None,
    }


@pytest.mark.parametrize(("now", "run"), RUNS, ids=["run-1", "run-2"])
@pytest.mark.parametrize(("zone", "new"), ZONES, ids=["prague", "tokyo"])
def test_apply_rewrites_inbox_links_and_maps_the_inbox_files(
    tmp_path: Path, zone: str, new: dict[str, str], now: datetime, run: str
) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    _note(vault, B)
    texts = {
        "inbox/one.md": "see [[{a}]]\n",
        "inbox/sub/two.md": "[[{b}]] and [[{a}]]\n",
        # an inbox file with frontmatter is never renamed and never gets an id
        "inbox/draft.md": "---\nid: 20240720100000\ndate: 2024-07-20 10:00:00\n---\n[[{b}]]\n",
        "inbox/near.md": "[[{a}-meeting]] [[x|{a}]]\n",
        "inbox/plain.md": "no links\n",
        "inbox/keep.txt": "[[{a}]]\n",
        "inbox/forms.md": FORMS,
        "inbox/code.md": "```\n[[{a}]]\n```\nx `[[{b}]]` y\n",
        "inbox/a/b/c/d.md": "[[{a}]]\n",
    }
    before = {rel: _put(vault, rel, tpl.format(a=A, b=B, o=A).encode()).read_bytes() for rel, tpl in texts.items()}
    state = tmp_path / "state"

    result = _mod.apply_migration(plan_migration(vault, zone), state, now=now)

    assert result.map_file.resolve() == (state / f"{run}.json").resolve()
    rewritten = {"inbox/one.md", "inbox/sub/two.md", "inbox/draft.md", "inbox/forms.md", "inbox/a/b/c/d.md"}
    for rel, tpl in texts.items():
        stems = new if rel in rewritten else {A: A, B: B}
        assert (vault / rel).read_bytes() == tpl.format(a=stems[A], b=stems[B], o=A).encode(), rel
    assert _files(vault) == set(texts) | {f"notes/{new[A]}.md", f"notes/{new[B]}.md"}
    doc = json.loads(result.map_file.read_text("utf-8"))
    inbox = [e for e in doc["files"] if e["old_path"].startswith("inbox/") or e["new_path"].startswith("inbox/")]
    assert len(inbox) == len(rewritten)
    assert {e["old_path"]: e for e in inbox} == {rel: _inbox_record(vault, rel, before[rel]) for rel in rewritten}
    assert list(result.outside_references) == []


@pytest.mark.parametrize("linker", ["inbox/stray.md", "inbox/sub/deep/odd.md", "inbox/a/b/c/d.md"])
@pytest.mark.parametrize("form", ["[[{a} ]]", "[[ {a}]]", "[[{a}.md ]]", "[[sub/{a} extra]]", "[[prefix {a}]]"])
def test_inbox_leftover_fails_apply_before_any_write(tmp_path: Path, form: str, linker: str) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    _note(vault, B)
    ok = _put(vault, "inbox/ok.md", f"[[{A}]] [[{B}]] [[{A}|x]]\n".encode())
    # the linker links A only in a form the rewrite leaves, so the rewrite never touches it
    bad = _put(vault, linker, (form.format(a=A) + "\n").encode())
    state = tmp_path / "state"
    before = _snapshot(vault)

    with pytest.raises(MigrationError, match=re.escape(linker)) as err:
        _mod.apply_migration(plan_migration(vault), state, now=NOW)

    assert err.value.map_file is None
    assert _maps(state) == []
    assert _snapshot(vault) == before

    # the same vault with near-miss links that are no reference applies
    near = f"[[{A}-meeting]] [[x|{A}]]\n".encode()
    bad.write_bytes(near)
    result = _mod.apply_migration(plan_migration(vault), state, now=NOW)

    assert result.map_file.resolve() == (state / f"{RUN}.json").resolve()
    assert bad.read_bytes() == near
    assert ok.read_bytes() == f"[[{A2}]] [[{B2}]] [[{A2}|x]]\n".encode()
    assert _files(vault) == {f"notes/{A2}.md", f"notes/{B2}.md", "inbox/ok.md", linker}


@pytest.mark.parametrize(
    ("rel", "data"),
    [
        ("inbox/one.md", f"see [[{A}]] edited\n"),
        # the same byte length as before: only the content changed
        ("inbox/one.md", f"see [[{B}]]\n"),
        ("inbox/plain.md", "edited\n"),
        ("inbox/new.md", "new\n"),
        ("inbox/sub/added.md", f"[[{B}]]\n"),
        ("inbox/a/b/c/d.md", f"[[{B}]]\n"),
        ("inbox/one.md", None),
        ("inbox/sub/two.md", None),
    ],
    ids=[
        "edited-linking",
        "edited-same-size",
        "edited-plain",
        "added",
        "added-deep-linking",
        "added-4-deep",
        "removed",
        "removed-deep",
    ],
)
def test_inbox_drift_after_plan_fails_apply_before_any_write(tmp_path: Path, rel: str, data: str | None) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    _note(vault, B)
    _put(vault, "inbox/one.md", f"see [[{A}]]\n".encode())
    _put(vault, "inbox/sub/two.md", f"[[{B}]]\n".encode())
    _put(vault, "inbox/plain.md", b"text\n")
    state = tmp_path / "state"
    plan = plan_migration(vault)
    target = vault / rel
    if data is None:
        target.unlink()
    else:
        _put(vault, rel, data.encode())
    before = _snapshot(vault)

    with pytest.raises(MigrationError, match=re.escape(target.name)) as err:
        _mod.apply_migration(plan, state, now=NOW)

    assert err.value.map_file is None
    assert _maps(state) == []
    assert _snapshot(vault) == before

    # a new plan of the drifted vault applies
    result = _mod.apply_migration(plan_migration(vault), state, now=NOW)

    assert result.map_file.is_file()
    assert {f"notes/{A2}.md", f"notes/{B2}.md"} <= _files(vault)


@pytest.mark.parametrize(
    ("links", "expected"),
    [
        (f"[[{A}]] [[{NO_NOTE}]]\n", 2),
        (f"[[{A}]] [[{B}]]\n[[{A}]] [[{NO_NOTE}]]\n", 4),
        # six forms count; the two protected links and the link to a stem no note has do not
        (FORMS.format(a=A, b=B, o=A) + f"[[{NO_NOTE}]]\n", 7),
    ],
    ids=["one-link", "three-links", "all-forms"],
)
def test_plan_counts_inbox_references_like_note_references(tmp_path: Path, links: str, expected: int) -> None:
    def count(root: Path, home: str | None) -> int:
        vault = _vault(root)
        _note(vault, A)
        _note(vault, B)
        _put(vault, "notes/r.md", f"[[{B}]]\n".encode())
        # outside notes/ and inbox/, near misses and non-.md files: no reference to rewrite
        _put(vault, "daily/x.md", f"[[{A}]] [[{B}]]\n".encode())
        _put(vault, "inboxes/y.md", f"[[{A}]]\n".encode())
        _put(vault, "inbox/near.md", f"[[{A}-meeting]] [[x|{A}]] [[{NO_NOTE}]]\n".encode())
        _put(vault, "inbox/keep.txt", f"[[{A}]]\n".encode())
        if home is not None:
            _put(vault, f"{home}/linker.md", links.encode())
        return plan_migration(vault).reference_count

    base = count(tmp_path / "base", None)
    in_inbox = count(tmp_path / "in-inbox", "inbox/sub")
    in_deep = count(tmp_path / "in-deep", "inbox/a/b/c")
    in_notes = count(tmp_path / "in-notes", "notes/sub")

    assert base == 1
    assert (in_inbox, in_deep, in_notes) == (expected, expected, expected)


@pytest.mark.parametrize(("zone", "new"), ZONES, ids=["prague", "tokyo"])
def test_undo_restores_every_inbox_file_byte_for_byte(tmp_path: Path, zone: str, new: dict[str, str]) -> None:
    vault = _vault(tmp_path)
    notes = vault / "notes"
    a, b = _note(vault, A), _note(vault, B)
    r = _put(vault, "notes/r.md", f"[[{A}]]\n".encode())
    one = _put(vault, "inbox/one.md", f"see [[{A}]]\n".encode())
    two = _put(vault, "inbox/sub/two.md", f"[[{B}]]\r\n[[{A}]]\r\n".encode())
    _put(vault, "inbox/plain.md", b"text\n")
    _put(vault, "daily/x.md", f"[[{A}]]\n".encode())
    shas = {p: _sha(p) for p in vault.rglob("*") if p.is_file()}
    original = _snapshot(vault)
    result = _mod.apply_migration(plan_migration(vault, zone), tmp_path / "state", now=NOW)
    assert (one.read_bytes(), two.read_bytes()) == (
        f"see [[{new[A]}]]\n".encode(),
        f"[[{new[B]}]]\r\n[[{new[A]}]]\r\n".encode(),
    )

    report = _fresh().undo_migration(vault, result.map_file)

    assert {p: _sha(p) for p in vault.rglob("*") if p.is_file()} == shas
    assert _snapshot(vault) == original
    pairs = {
        "a": (a, notes / f"{new[A]}.md"),
        "b": (b, notes / f"{new[B]}.md"),
        "r": (r, r),
        "one": (one, one),
        "two": (two, two),
    }
    assert _who(vault, report.restored, pairs) == sorted(pairs)
    assert (list(report.unchanged), list(report.skipped)) == ([], [])
    assert _temps(vault) == []


@pytest.mark.parametrize("linker", ["inbox/both.md", "inbox/a/b/c/d.md"])
def test_inbox_file_already_linking_a_new_id_is_refused_or_restored_byte_for_byte(tmp_path: Path, linker: str) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    _note(vault, B)
    # A2 is the id A takes when nothing else links it
    both = _put(vault, linker, f"[[{A}]] [[{A2}]]\n".encode())
    state = tmp_path / "state"
    original = _snapshot(vault)
    plan = plan_migration(vault)
    try:
        result = _mod.apply_migration(plan, state, now=NOW)
    except MigrationError as err:
        assert linker in str(err)
        assert err.map_file is None
        assert _maps(state) == []
        assert _snapshot(vault) == original
        return
    new_a = {c.path.stem: c.new_path.stem for c in plan.changes}[A]
    assert both.read_bytes() == f"[[{new_a}]] [[{A2}]]\n".encode()

    _fresh().undo_migration(vault, result.map_file)

    assert _snapshot(vault) == original
    assert _temps(vault) == []


@pytest.mark.parametrize(
    ("linker", "text", "kept", "existed"),
    [
        ("inbox/new.md", f"see [[{A2}]]\n", True, False),
        ("inbox/deep/x.md", f"see [[{A2}]]\n", True, False),
        ("inbox/a/b/c/d.md", f"see [[{A2}]]\n", True, False),
        ("inbox/alias.md", f"see [[{A2}|x]]\n", True, False),
        ("inbox/heading.md", f"see [[{A2}#h]]\n", True, False),
        ("inbox/folder.md", f"see [[notes/{A2}]]\n", True, False),
        ("inbox/plain.md", f"text [[{A2}]]\n", True, True),
        ("inbox/q/s/edited.md", f"text [[{A2}]]\n", True, True),
        ("inbox/zz/near.md", f"[[{A2}-meeting]] [[x|{A2}]] [[{A2}1]]\n", False, False),
    ],
    ids=["added", "added-deep", "added-4-deep", "alias", "heading", "folder", "edited", "edited-deep", "near-miss"],
)
def test_undo_keeps_target_linked_by_unmapped_inbox_file(
    tmp_path: Path, linker: str, text: str, kept: bool, existed: bool
) -> None:
    vault = _vault(tmp_path)
    notes = vault / "notes"
    a, d = _note(vault, A), _note(vault, D)
    r = _put(vault, "inbox/r.md", f"[[{A}]]\n".encode())
    only = _put(vault, "inbox/only.md", f"[[{D}]]\n".encode())
    _put(vault, "inbox/plain.md", b"text\n")
    if existed:
        # an unmapped inbox file from before apply, edited after apply
        _put(vault, linker, b"text\n")
    original = _snapshot(vault)
    result = _mod.apply_migration(plan_migration(vault), tmp_path / "state", now=NOW)
    # the unmapped inbox file links A by its new stem after apply
    _put(vault, linker, text.encode())

    report = _fresh().undo_migration(vault, result.map_file)

    pairs = {"a": (a, notes / f"{A2}.md"), "d": (d, notes / f"{D2}.md"), "r": (r, r), "only": (only, only)}
    skipped = ["a", "r"] if kept else []
    assert _who(vault, report.skipped, pairs) == skipped
    assert _who(vault, report.restored, pairs) == sorted(set(pairs) - set(skipped))
    assert (vault / linker).read_bytes() == text.encode()
    assert (d.read_bytes(), only.read_bytes()) == (original[d], original[only])
    a_file = f"notes/{A2}.md" if kept else f"notes/{A}.md"
    assert _files(vault) == {a_file, f"notes/{D}.md", "inbox/r.md", "inbox/only.md", "inbox/plain.md", linker}
    kept_bytes = (_migrated(A, A2), f"[[{A2}]]\n".encode())
    assert ((vault / a_file).read_bytes(), r.read_bytes()) == (kept_bytes if kept else (original[a], original[r]))
    _links_resolve(vault)
    assert _temps(vault) == []


@pytest.mark.parametrize("rel", ["inbox/one.md", "notes/r.md", f"notes/{A2}.md"], ids=["inbox", "note", "renamed"])
def test_undo_skips_a_record_whose_path_became_a_symlink_to_the_applied_bytes(tmp_path: Path, rel: str) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    _put(vault, "inbox/one.md", f"[[{A}]]\n".encode())
    _put(vault, "notes/r.md", f"[[{A}]]\n".encode())
    result = _mod.apply_migration(plan_migration(vault), tmp_path / "state", now=NOW)
    # after apply, someone swaps the file for a symlink to a copy of the bytes apply wrote
    link = vault / rel
    after = link.read_bytes()
    target = _put(vault, f"{rel.removesuffix('.md')}.txt", after)
    link.unlink()
    link.symlink_to(target.name)

    report = _fresh().undo_migration(vault, result.map_file)

    assert link.is_symlink()
    assert link.readlink() == Path(target.name)
    assert target.read_bytes() == after
    assert link in [_abs(vault, p) for p in report.skipped]
    _links_resolve(vault)
    assert _temps(vault) == []


def test_undo_through_a_folder_that_became_a_symlink_keeps_the_symlink(tmp_path: Path) -> None:
    vault = _vault(tmp_path)
    old = _put(vault, f"notes/sub/{A}.md", _fm(f"id: {A}", f"date: {_date(A)}"))
    original = old.read_bytes()
    result = _mod.apply_migration(plan_migration(vault), tmp_path / "state", now=NOW)
    # after apply, someone moves the folder and leaves a symlink in its place
    moved = old.parent.rename(vault / "notes" / "archive")
    old.parent.symlink_to("archive")

    _fresh().undo_migration(vault, result.map_file)

    # the folder symlink survives and the note is undone where it now lives: nothing is lost
    assert old.parent.is_symlink()
    assert {p.name: p.read_bytes() for p in moved.iterdir()} == {f"{A}.md": original}
    assert _temps(vault) == []


@pytest.mark.parametrize("gone", [False, True], ids=["restored", "deleted"])
def test_undo_never_reads_or_removes_an_undo_temp_path_of_an_in_place_record(tmp_path: Path, gone: bool) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    one = _put(vault, "inbox/one.md", f"[[{A}]]\n".encode())
    r = _put(vault, "notes/r.md", f"[[{A}]]\n".encode())
    result = _mod.apply_migration(plan_migration(vault), tmp_path / "state", now=NOW)
    after = {p: p.read_bytes() for p in (one, r)}
    _fresh().undo_migration(vault, result.map_file)
    # undo stages only renamed files, so a file at an in-place record's undo temp path is never the tool's
    planted = {p: p.with_name(f"{p.name}.undo-{RUN}{_mod.TEMP_SUFFIX}") for p in (one, r)}
    for p, temp in planted.items():
        temp.write_bytes(after[p])
        if gone:
            p.unlink()
    before = _snapshot(vault)

    _fresh().undo_migration(vault, result.map_file)

    assert _snapshot(vault) == before
    assert all(temp.read_bytes() == after[p] for p, temp in planted.items())


def test_outside_references_lists_only_md_files_outside_notes_and_inbox(tmp_path: Path) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    _note(vault, B)
    outside = {
        "daily/x.md": f"[[{A}]]\n",
        "inboxes/y.md": f"[[{B}]]\n",
        "archive/inbox/z.md": f"see [[{A}]]\n",
        "top.md": f"[[{B}]] [[{A}]]\n",
        "daily/alias.md": f"[[{A}|x]]\n",
        "daily/heading.md": f"[[{A}#h]]\n",
        "daily/folder.md": f"[[notes/{B}]]\n",
        "daily/ext.md": f"[[{A}.md]]\n",
    }
    quiet = {
        "daily/plain.md": "text\n",
        "daily/near.md": f"[[{A}-meeting]] [[x|{A}]]\n",
        "daily/keep.txt": f"[[{A}]]\n",
    }
    for rel, text in {**outside, **quiet}.items():
        _put(vault, rel, text.encode())
    one = _put(vault, "inbox/one.md", f"[[{A}]]\n".encode())
    two = _put(vault, "inbox/sub/two.md", f"[[{B}]]\n".encode())

    result = _mod.apply_migration(plan_migration(vault), tmp_path / "state", now=NOW)

    found = [_abs(vault, p) for p in result.outside_references]
    assert len(found) == len(outside)
    assert set(found) == {vault / rel for rel in outside}
    for rel, text in {**outside, **quiet}.items():
        assert (vault / rel).read_bytes() == text.encode(), rel
    assert (one.read_bytes(), two.read_bytes()) == (f"[[{A2}]]\n".encode(), f"[[{B2}]]\n".encode())
    doc = json.loads(result.map_file.read_text("utf-8"))
    mapped = {f"notes/{A}.md", f"notes/{B}.md", "inbox/one.md", "inbox/sub/two.md"}
    assert {e["old_path"] for e in doc["files"]} == mapped


@pytest.mark.parametrize("inbox", ["missing", "empty", "no-md"])
def test_vault_without_inbox_md_files_plans_and_applies(tmp_path: Path, inbox: str) -> None:
    vault = _vault(tmp_path)
    notes = vault / "notes"
    a, b = _note(vault, A), _note(vault, B)
    r = _put(vault, "notes/r.md", f"[[{A}]]\n".encode())
    r2 = _put(vault, "notes/r2.md", f"[[{B}]]\n".encode())
    extra: set[str] = set()
    if inbox == "empty":
        (vault / "inbox").mkdir()
    if inbox == "no-md":
        _put(vault, "inbox/keep.txt", f"[[{A}]]\n".encode())
        extra = {"inbox/keep.txt"}

    plan = plan_migration(vault)

    assert plan.reference_count == 2
    renames = {(a, notes / f"{A2}.md"), (b, notes / f"{B2}.md")}
    assert {(_abs(vault, c.path), c.new_path) for c in plan.changes} == renames

    result = _mod.apply_migration(plan, tmp_path / "state", now=NOW)

    assert _files(vault) == {f"notes/{A2}.md", f"notes/{B2}.md", "notes/r.md", "notes/r2.md"} | extra
    assert (r.read_bytes(), r2.read_bytes()) == (f"[[{A2}]]\n".encode(), f"[[{B2}]]\n".encode())
    assert (vault / "inbox").is_dir() == (inbox != "missing")
    if inbox == "no-md":
        assert (vault / "inbox/keep.txt").read_bytes() == f"[[{A}]]\n".encode()
    doc = json.loads(result.map_file.read_text("utf-8"))
    assert {e["old_path"] for e in doc["files"]} == {f"notes/{A}.md", f"notes/{B}.md", "notes/r.md", "notes/r2.md"}
    assert list(result.outside_references) == []
