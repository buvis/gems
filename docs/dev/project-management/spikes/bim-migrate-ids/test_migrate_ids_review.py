from __future__ import annotations

import hashlib
import importlib.util
import itertools
import json
import re
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

# migrate_ids.py is a standalone spike script, not a package — load directly,
# reusing the module test_migrate_ids.py may already have registered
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
# (now, its run id, the run id of another run)
RUNS = [(NOW, RUN, RUN2), (NOW2, RUN2, RUN)]
# summer notes in Europe/Prague: the UTC id is two hours earlier
A, A2 = "20240715100000", "20240715080000"
B, B2 = "20240716100000", "20240716080000"
D, D2 = "20240718100000", "20240718080000"
# July naive notes: each new id is the old id of the next note
CHAIN = ("20240715120000", "20240715100000", "20240715080000", "20240715060000")
CHAIN2 = ("20240720180000", "20240720160000", "20240720140000")
CHAIN3 = ("20240722230000", "20240722210000", "20240722190000")
_FRESH = itertools.count()


def _fresh() -> object:
    """A new copy of the script, as a new process loads it: no state left by apply."""
    name = f"migrate_ids_review_fresh_{next(_FRESH)}"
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


def _entry(vault: Path, old: Path, new: Path, before: bytes, note: tuple = (None,) * 4) -> dict:
    rel_old = old.relative_to(vault).as_posix()
    return {
        "old_path": rel_old,
        "new_path": new.relative_to(vault).as_posix(),
        "temp_path": f"{rel_old}.{RUN}.migrating" if old != new else None,
        "sha256_before": hashlib.sha256(before).hexdigest(),
        "sha256_after": _sha(new),
        "old_id": note[0],
        "new_id": note[1],
        "old_date_line": note[2],
        "new_date_line": note[3],
    }


def _write_map(path: Path, vault: Path, files: list[dict]) -> Path:
    doc = {"version": 1, "vault": str(vault), "run_id": RUN, "naive_timezone": "Europe/Prague", "files": files}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, sort_keys=True))
    return path


def _who(vault: Path, paths: tuple[Path, ...], notes: dict[str, tuple[Path, Path]]) -> list[str]:
    found = [k for p in paths for k, pair in notes.items() if _abs(vault, p) in pair]
    assert len(found) == len(paths)
    return sorted(found)


def _links_resolve(notes: Path) -> None:
    for path in notes.rglob("*.md"):
        for stem in re.findall(rb"\[\[(\d{14})\]\]", path.read_bytes()):
            assert (notes / f"{stem.decode()}.md").is_file(), (path, stem)


@pytest.mark.parametrize("linker", ["notes/sub/bad.md", "notes/zz/other.md", "notes/top.md"])
@pytest.mark.parametrize("form", ["[[{a} ]]", "[[ {a}]]", "[[{a}.md ]]"])
def test_leftover_scan_runs_before_any_write(tmp_path: Path, form: str, linker: str) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    _note(vault, B)
    ok = _put(vault, "notes/ok.md", f"[[{B}]]\n".encode())
    # the linker links A only in a form the rewrite leaves, so the rewrite never touches it
    bad = _put(vault, linker, (form.format(a=A) + "\n").encode())
    state = tmp_path / "state"
    before = _snapshot(vault)

    with pytest.raises(MigrationError, match=re.escape(bad.name)) as err:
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
    assert ok.read_bytes() == f"[[{B2}]]\n".encode()
    assert _files(vault) == {f"notes/{A2}.md", f"notes/{B2}.md", "notes/ok.md", linker}


@pytest.mark.parametrize("order", [1, -1], ids=["forward", "reversed"])
@pytest.mark.parametrize("chain", [CHAIN[:3], CHAIN2, CHAIN3], ids=["chain-15", "chain-20", "chain-22"])
def test_undo_restores_chain_when_bytes_coincide(tmp_path: Path, chain: tuple[str, ...], order: int) -> None:
    vault = _vault(tmp_path)
    s0, s1, s2 = chain
    date = f"date: {_date(s0)}"
    a_before = _fm(f"id: {s0}", date)
    # A after apply and B before apply are the same bytes at the same path
    shared = _fm(f"id: {s1}", f"{date}+02:00")
    r_before = f"[[{s0}]] [[{s1}]]\n".encode()
    a = _put(vault, f"notes/{s0}.md", a_before)
    b = _put(vault, f"notes/{s1}.md", shared)
    r = _put(vault, "notes/r.md", r_before)
    # an undo already put back the old bytes of done.md: its entry is truly unchanged
    done = _put(vault, "notes/done.md", f"[[{s1}]]\n".encode())
    original = _snapshot(vault)
    # the vault as apply leaves it: A moved into B's old path, B moved on to s2
    a.unlink()
    c = _put(vault, f"notes/{s2}.md", _fm(f"id: {s2}", f"{date}+02:00"))
    r.write_bytes(f"[[{s1}]] [[{s2}]]\n".encode())
    done.write_bytes(f"[[{s2}]]\n".encode())
    files = [
        _entry(vault, a, b, a_before, (s0, s1, date, f"{date}+02:00")),
        _entry(vault, b, c, shared, (s1, s2, f"{date}+02:00", f"{date}+02:00")),
        _entry(vault, r, r, r_before),
        _entry(vault, done, done, original[done]),
    ][::order]
    done.write_bytes(original[done])
    map_file = _write_map(tmp_path / "state" / f"{RUN}.json", vault, files)

    report = _fresh().undo_migration(vault, map_file)

    assert _snapshot(vault) == original
    assert _temps(vault) == []
    # b's old path is a's new path, so a report path names a or b only by position
    assert len(report.restored) == 3
    assert {_abs(vault, p) for p in report.restored} <= {a, b, c, r}
    assert ([_abs(vault, p) for p in report.unchanged], report.skipped) == ([done], ())


@pytest.mark.parametrize(
    ("linker", "text", "kept", "existed"),
    [
        ("notes/new.md", f"see [[{A2}]]\n", True, False),
        ("notes/deep/x.md", f"see [[{A2}]]\n", True, False),
        ("notes/plain.md", f"text [[{A2}]]\n", True, True),
        ("notes/q/s/edited.md", f"text [[{A2}]]\n", True, True),
        ("notes/zz/near.md", f"[[{A2}-meeting]] [[x|{A2}]] [[{A2}1]]\n", False, False),
    ],
    ids=["added", "added-deep", "edited", "edited-deep", "near-miss"],
)
def test_undo_keeps_target_linked_by_unmapped_note(
    tmp_path: Path, linker: str, text: str, kept: bool, existed: bool
) -> None:
    vault = _vault(tmp_path)
    notes = vault / "notes"
    a, d = _note(vault, A), _note(vault, D)
    r = _put(vault, "notes/r.md", f"[[{A}]]\n".encode())
    only = _put(vault, "notes/only.md", f"[[{D}]]\n".encode())
    _put(vault, "notes/plain.md", b"text\n")
    if existed:
        # an unmapped note from before apply, edited after apply
        _put(vault, linker, b"text\n")
    original = _snapshot(vault)
    result = _mod.apply_migration(plan_migration(vault), tmp_path / "state", now=NOW)
    # the unmapped note links A by its new stem after apply
    _put(vault, linker, text.encode())

    report = _fresh().undo_migration(vault, result.map_file)

    pairs = {"a": (a, notes / f"{A2}.md"), "d": (d, notes / f"{D2}.md"), "r": (r, r), "only": (only, only)}
    skipped = ["a", "r"] if kept else []
    assert _who(vault, report.skipped, pairs) == skipped
    assert _who(vault, report.restored, pairs) == sorted(set(pairs) - set(skipped))
    assert (vault / linker).read_bytes() == text.encode()
    assert (d.read_bytes(), only.read_bytes()) == (original[d], original[only])
    a_file = f"notes/{A2}.md" if kept else f"notes/{A}.md"
    assert _files(vault) == {a_file, f"notes/{D}.md", "notes/r.md", "notes/only.md", "notes/plain.md", linker}
    kept_bytes = (_migrated(A, A2), f"[[{A2}]]\n".encode())
    assert ((vault / a_file).read_bytes(), r.read_bytes()) == (kept_bytes if kept else (original[a], original[r]))
    _links_resolve(notes)
    assert _temps(vault) == []


@pytest.mark.parametrize(("now", "run", "other_run"), RUNS, ids=["run-1", "run-2"])
@pytest.mark.parametrize("stem", [A, B])
def test_apply_refuses_existing_temp_before_map(
    tmp_path: Path, stem: str, now: datetime, run: str, other_run: str
) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    _note(vault, B)
    _put(vault, "notes/r.md", f"[[{A}]] [[{B}]]\n".encode())
    # the temp path of this run: the run id comes from now
    temp = _put(vault, f"notes/{stem}.md.{run}.migrating", b"keep me\n")
    state = tmp_path / "state"
    plan = plan_migration(vault)
    before = _snapshot(vault)

    with pytest.raises(MigrationError) as err:
        _mod.apply_migration(plan, state, now=now)

    assert err.value.map_file is None
    assert _maps(state) == []
    assert _snapshot(vault) == before
    assert temp.read_bytes() == b"keep me\n"

    # a stray temp file of another run does not block this run
    temp.unlink()
    stray = _put(vault, f"notes/{stem}.md.{other_run}.migrating", b"keep me\n")
    result = _mod.apply_migration(plan_migration(vault), state, now=now)

    assert result.map_file.resolve() == (state / f"{run}.json").resolve()
    assert stray.read_bytes() == b"keep me\n"
    stray_rel = stray.relative_to(vault).as_posix()
    assert _files(vault) == {f"notes/{A2}.md", f"notes/{B2}.md", "notes/r.md", stray_rel}


@pytest.mark.parametrize(
    "temp",
    [
        "notes/other.md",
        "notes/{s}.md.{other_run}.migrating",
        "notes/{o}.md.{run}.migrating",
        "notes/{s}.md.{run}.migrating.md",
        "notes/sub/{s}.md.{run}.migrating",
        "{s}.md.{run}.migrating",
    ],
    ids=["ordinary-note", "other-run", "other-record", "extra-suffix", "other-dir", "vault-root"],
)
@pytest.mark.parametrize("runs", RUNS, ids=["run-1", "run-2"])
@pytest.mark.parametrize("record_stems", [(A, B), (B, A)], ids=["record-a", "record-b"])
def test_undo_rejects_foreign_temp_path(
    tmp_path: Path, record_stems: tuple[str, str], runs: tuple[datetime, str, str], temp: str
) -> None:
    (stem, other_stem), (now, run, other_run) = record_stems, runs
    vault = _vault(tmp_path)
    _note(vault, A)
    _note(vault, B)
    _put(vault, "notes/r.md", f"[[{A}]] [[{B}]]\n".encode())
    other = _put(vault, "notes/other.md", b"plain note\n")
    original = _snapshot(vault)
    result = _mod.apply_migration(plan_migration(vault), tmp_path / "state", now=now)
    doc = json.loads(result.map_file.read_text("utf-8"))
    record = next(e for e in doc["files"] if e["old_path"] == f"notes/{stem}.md")
    assert record["temp_path"] == f"notes/{stem}.md.{run}.migrating"
    record["temp_path"] = temp.format(s=stem, o=other_stem, run=run, other_run=other_run)
    forged = _put(tmp_path, f"forged/{run}.json", json.dumps(doc, indent=2, sort_keys=True).encode())
    fresh = _fresh()
    before = _snapshot(tmp_path)

    with pytest.raises(fresh.MigrationError):
        fresh.undo_migration(vault, forged)

    assert _snapshot(tmp_path) == before
    assert other.read_bytes() == b"plain note\n"

    # the map apply wrote, with the exact temp path, undoes
    report = fresh.undo_migration(vault, result.map_file)

    assert len(report.restored) == 3
    assert _snapshot(vault) == original


@pytest.mark.parametrize("target", ["elsewhere/notes", "backup/copy", "vault/store/notes"])
def test_apply_refuses_symlinked_notes_root(tmp_path: Path, target: str) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    _note(vault, B)
    _put(vault, "notes/r.md", f"[[{A}]] [[{B}]]\n".encode())
    plan = plan_migration(vault)
    copy = shutil.copytree(vault / "notes", tmp_path / target)
    shutil.rmtree(vault / "notes")
    (vault / "notes").symlink_to(copy, target_is_directory=True)
    state = tmp_path / "state"
    before = _snapshot(tmp_path)

    with pytest.raises(MigrationError) as err:
        _mod.apply_migration(plan, state, now=NOW)

    assert err.value.map_file is None
    assert _maps(state) == []
    assert _snapshot(tmp_path) == before
    assert (vault / "notes").is_symlink()
    assert {p.name for p in copy.iterdir()} == {f"{A}.md", f"{B}.md", "r.md"}

    # the same notes as a real directory apply
    (vault / "notes").unlink()
    shutil.move(copy, vault / "notes")
    result = _mod.apply_migration(plan_migration(vault), state, now=NOW)

    assert result.map_file.is_file()
    assert _files(vault) == {f"notes/{A2}.md", f"notes/{B2}.md", "notes/r.md"}


def test_fence_not_closed_by_blockquote_line(tmp_path: Path) -> None:
    vault = _vault(tmp_path)
    _note(vault, A)
    # {a} sits inside a fence and must stay, {x} sits outside and must move
    nested = "```\n> ```\n[[{a}]]\n```\n[[{x}]]\n"
    nested_crlf = "```\r\n> ```\r\n[[{a}]]\r\n```\r\n[[{x}]]\r\n"
    longer = "````\n> ````\n[[{a}]]\n````\n[[{x}]]\n"
    quoted = "> ```\n> [[{a}]]\n> ```\n[[{x}]]\n"
    intro_nested = "intro\n```\n> ```\n[[{a}]]\n```\n[[{x}]]\n"
    intro_quoted = "intro\n> ```\n> [[{a}]]\n> ```\n[[{x}]]\n"
    plain_then_quoted = "```\n[[{a}]]\n```\n> ```\n> [[{a}]]\n> ```\n[[{x}]]\n"
    templates = {
        "nested": nested,
        "crlf": nested_crlf,
        "longer": longer,
        "quoted": quoted,
        "intro-nested": intro_nested,
        "intro-quoted": intro_quoted,
        "plain-then-quoted": plain_then_quoted,
    }
    refs = {
        _put(vault, f"notes/{name}.md", tpl.format(a=A, x=A).encode()): tpl.format(a=A, x=A2).encode()
        for name, tpl in templates.items()
    }

    _mod.apply_migration(plan_migration(vault), tmp_path / "state", now=NOW)

    assert {p: p.read_bytes() for p in refs} == refs
    assert (vault / "notes" / f"{A2}.md").read_bytes() == _migrated(A, A2)


@pytest.mark.parametrize(
    "line",
    [
        "type: &kind document",
        "type: !tag document",
        "type: *alias",
        "type: &x note",
        "type: !!str document",
        "type: *y",
        "type: !tag",
    ],
)
def test_yaml_tagged_type_is_skipped(tmp_path: Path, line: str) -> None:
    vault = _vault(tmp_path)
    notes = vault / "notes"
    tagged = {_put(vault, f"notes/{A}.md", _fm(f"id: {A}", line, f"date: {_date(A)}"))}
    plain = _put(vault, f"notes/{D}.md", _fm(f"id: {D}", "type: note", f"date: {_date(D)}"))

    plan = plan_migration(vault)

    assert _mod.REASON_TYPE_UNKNOWN == "type is a block scalar or empty"
    unknown = {_abs(vault, s.path) for s in plan.skips if s.reason == _mod.REASON_TYPE_UNKNOWN}
    assert unknown == tagged
    assert [(_abs(vault, c.path), c.new_path, c.new_id) for c in plan.changes] == [(plain, notes / f"{D2}.md", D2)]

    # a vault of plain typed notes has no such skip and migrates them all
    other = _vault(tmp_path / "plain")
    for s in (A, D):
        _put(other, f"notes/{s}.md", _fm(f"id: {s}", "type: note", f"date: {_date(s)}"))

    plan = plan_migration(other)

    assert [s for s in plan.skips if s.reason == _mod.REASON_TYPE_UNKNOWN] == []
    assert sorted(c.new_id for c in plan.changes) == [A2, D2]
