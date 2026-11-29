"""Migration premises and settings: refused layouts, kept-everything modes, planning failures and plumbing."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest
from bim.commands.migrate_articles.plan import PremiseError, build_plan
from bim.shared.git_commit import GitIdentity
from bim.shared.mirrors import build_mirror_roots

from tests.tools.bim.create_note_helpers import create_symlink, git, git_repo, isolated_env
from tests.tools.bim.migrate_articles_helpers import (
    MONTH_A,
    MONTH_B,
    Scratch,
    commit_count,
    file_url,
    head_author,
    head_message,
    kept,
    make_scratch,
    make_simple,
    note_text,
    removed,
    run,
    simple_note_name,
    skipped,
    snapshot,
    write_file,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from bim.commands.migrate_articles.plan import MigrateArticlesServices
    from pytest_mock import MockerFixture

SIMPLE = (f"{MONTH_A}/Alpha.md", f"{MONTH_A}/Beta.md", f"{MONTH_B}/Gamma.md")
IN_GIT_REASON = "legacy archive is inside a git work tree; remove the originals with git rm"

Layout = tuple["MigrateArticlesServices", str]


def _legacy_missing(s: Scratch) -> Layout:
    gone = s.root / "gone"
    return s.services(legacy_root=gone), f"legacy article archive not found: {gone}"


def _mirror_not_on_host(s: Scratch) -> Layout:
    message = "mirror root 'git' is not on this host; set mirrors.git in ~/.local/.config/buvis/buvis-bim.yaml"
    return s.services(mirrors=build_mirror_roots({"git": None})), message


def _mirror_not_git(s: Scratch) -> Layout:
    plain = s.root / "plain-mirror"
    plain.mkdir()
    message = f"mirror root 'git' is not a git work tree: {plain}"
    return s.services(mirrors=build_mirror_roots({"git": str(plain)})), message


def _vault_not_git(s: Scratch) -> Layout:
    loose = s.root / "loose-vault"
    write_file(loose / "n.md", note_text("N", [file_url(s.original(SIMPLE[0]))]))
    return s.services(zettelkasten=loose), f"vault is not a git work tree: {loose}"


def _shared_repository(s: Scratch) -> Layout:
    notes = s.mirror / "notes"
    write_file(notes / "n.md", note_text("N", [file_url(s.original(SIMPLE[0]))]))
    return s.services(zettelkasten=notes), "mirror root 'git' and the vault share one git repository; not supported"


def _legacy_inside_mirror(s: Scratch) -> Layout:
    inside = s.mirror / "old-articles"
    write_file(inside / SIMPLE[0], b"# Alpha\n")
    return s.services(legacy_root=inside), f"legacy article archive {inside} is inside mirror root 'git'"


def _mirror_inside_legacy(s: Scratch) -> Layout:
    inner = git_repo(s.legacy / "inner-mirror")
    mirrors = build_mirror_roots({"git": str(inner)})
    return s.services(mirrors=mirrors), f"mirror root 'git' is inside legacy article archive {s.legacy}"


def _vault_inside_legacy(s: Scratch) -> Layout:
    inner = git_repo(s.legacy / "inner-vault")
    return s.services(zettelkasten=inner), f"vault {inner} is inside legacy article archive {s.legacy}"


@pytest.mark.parametrize(
    "layout",
    [
        _legacy_missing,
        _mirror_not_on_host,
        _mirror_not_git,
        _vault_not_git,
        _shared_repository,
        _legacy_inside_mirror,
        _mirror_inside_legacy,
        _vault_inside_legacy,
    ],
    ids=lambda layout: layout.__name__.strip("_"),
)
def test_refused_layout_stops_the_whole_run_with_its_pinned_message_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, layout: Callable[[Scratch], Layout]
) -> None:
    services, message = layout(make_simple(monkeypatch, tmp_path, SIMPLE))
    before = snapshot(tmp_path)

    with pytest.raises(PremiseError) as caught:
        build_plan(services)
    result = run(services)

    assert str(caught.value) == message
    assert result.success is False
    assert result.error == message
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("target", ["exporter-folder", "outside-the-root"])
def test_articles_folder_linked_out_of_the_mirror_gets_no_write_and_keeps_every_original(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, target: str
) -> None:
    s = make_simple(monkeypatch, tmp_path, SIMPLE)
    outside = write_file(tmp_path / "elsewhere" / "keep.md", b"keep\n").parent
    linked = s.mirror / "readwise" if target == "exporter-folder" else outside
    create_symlink(s.mirror / "articles", linked)
    linked_before = snapshot(linked)
    originals = {rel: s.original(rel).read_bytes() for rel in SIMPLE}
    notes = {rel: s.note(simple_note_name(rel)).read_bytes() for rel in SIMPLE}
    mirror_count = commit_count(s.mirror)

    result = run(s.services())

    assert snapshot(linked) == linked_before
    assert commit_count(s.mirror) == mirror_count
    for rel, data in originals.items():
        assert s.original(rel).read_bytes() == data
        assert s.note(simple_note_name(rel)).read_bytes() == notes[rel]
    if result.success:
        assert removed(result) == set()
        assert set(skipped(result)) >= {str(s.original(rel)) for rel in SIMPLE}


def test_legacy_root_inside_git_copies_and_repoints_but_keeps_every_original(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    isolated_env(monkeypatch, tmp_path)
    outer = git_repo(tmp_path / "outer")
    legacy = outer / "legacy"
    originals = {rel: f"# {rel}\n".encode() for rel in SIMPLE}
    notes = {simple_note_name(rel): note_text(rel, [file_url(legacy / rel)]) for rel in SIMPLE}
    s = make_scratch(monkeypatch, tmp_path, originals, notes, legacy=legacy)
    git(outer, "add", "-A")
    git(outer, "commit", "-q", "-m", "legacy archive")

    plan = build_plan(s.services())
    result = run(s.services())

    assert plan.legacy_in_git is True
    assert result.success, result.error
    assert kept(result) == {str(s.original(rel)): IN_GIT_REASON for rel in SIMPLE}
    assert removed(result) == set()
    for rel, data in originals.items():
        assert s.original(rel).read_bytes() == data
        assert s.destination(rel).read_bytes() == data
    assert result.metadata["mirror_commit"] is not None
    assert result.metadata["vault_commit"] is not None
    assert git(outer, "status", "--porcelain").stdout == ""


def test_unreadable_archive_warns_and_keeps_every_original(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    s = make_simple(monkeypatch, tmp_path, SIMPLE)
    readable = run(s.services(archive=None), dry_run=True)

    result = run(s.services(archive=None, archive_unreadable=True))

    assert readable.success, readable.error
    assert removed(readable) == {str(s.original(rel)) for rel in SIMPLE}
    assert "archive is not readable; every original is kept" not in readable.warnings
    assert result.success, result.error
    assert "archive is not readable; every original is kept" in result.warnings
    assert kept(result) == {str(s.original(rel)): "archive is not readable" for rel in SIMPLE}
    assert removed(result) == set()
    for rel in SIMPLE:
        assert s.original(rel).is_file()
        assert s.destination(rel).read_bytes() == s.original(rel).read_bytes()
        assert s.citation(rel) in s.note(simple_note_name(rel)).read_text()


def test_planning_time_git_failure_returns_failure_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    s = make_simple(monkeypatch, tmp_path, SIMPLE)
    (s.vault_repo / ".git" / "index").write_bytes(b"not an index")
    before = snapshot(tmp_path)

    result = run(s.services())

    assert result.success is False
    assert "index file" in (result.error or "")
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("where", ["vault", "archive"])
def test_unreadable_note_keeps_originals_and_migrates_readable_notes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, where: str
) -> None:
    s = make_simple(monkeypatch, tmp_path, SIMPLE)
    root = s.vault if where == "vault" else s.archive
    unreadable = write_file(root / "unreadable.md", b"unknown links\n")
    _deny_read(monkeypatch, unreadable)

    preview = run(s.services(), dry_run=True)
    result = run(s.services())

    for outcome in (preview, result):
        assert outcome.success, outcome.error
        assert "note scan is incomplete; every original is kept" in outcome.warnings
        assert skipped(outcome)[str(unreadable)].startswith("cannot read note:")
        assert removed(outcome) == set()
        assert set(kept(outcome)) == {str(s.original(rel)) for rel in SIMPLE}
    for rel in SIMPLE:
        assert s.original(rel).is_file()
        assert s.destination(rel).read_bytes() == s.original(rel).read_bytes()
        assert s.citation(rel) in s.note(simple_note_name(rel)).read_text()


def test_unreadable_destination_skips_only_its_article(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    s = make_simple(monkeypatch, tmp_path, SIMPLE)
    blocked, *others = SIMPLE
    destination = write_file(s.destination(blocked), s.original(blocked).read_bytes())
    _deny_read(monkeypatch, destination)

    result = run(s.services())

    assert result.success, result.error
    assert skipped(result)[str(s.original(blocked))].startswith("cannot read destination:")
    assert s.original(blocked).is_file()
    assert file_url(s.original(blocked)) in s.note(simple_note_name(blocked)).read_text()
    assert removed(result) == {str(s.original(rel)) for rel in others}


def test_unreadable_archive_directory_keeps_originals(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mocker: MockerFixture
) -> None:
    s = make_simple(monkeypatch, tmp_path, SIMPLE)
    directory = s.archive / "private"
    directory.mkdir()
    scandir = os.scandir

    def scan(path: str) -> os.ScandirIterator[str]:
        if path == str(directory):
            raise PermissionError(13, "permission denied", path)
        return scandir(path)

    mocker.patch("os.scandir", side_effect=scan)
    result = run(s.services(), dry_run=True)

    assert result.success, result.error
    assert skipped(result)[str(directory)].startswith("cannot scan notes:")
    assert removed(result) == set()
    assert set(kept(result)) == {str(s.original(rel)) for rel in SIMPLE}


def _deny_read(monkeypatch: pytest.MonkeyPatch, unreadable: Path) -> None:
    read_bytes = type(unreadable).read_bytes

    def read(path: Path) -> bytes:
        if path == unreadable:
            raise PermissionError("permission denied")
        return read_bytes(path)

    monkeypatch.setattr(type(unreadable), "read_bytes", read)


def test_identity_and_mirror_name_reach_both_commits_and_the_citations(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rels = SIMPLE[:2]
    legacy = tmp_path / "legacy"
    originals = {rel: f"# {rel}\n".encode() for rel in rels}
    notes = {simple_note_name(rel): note_text(rel, [file_url(legacy / rel)]) for rel in rels}
    s = make_scratch(monkeypatch, tmp_path, originals, notes, legacy=legacy, mirror_name="papers")
    counts = commit_count(s.mirror), commit_count(s.vault_repo)

    result = run(s.services(identity=GitIdentity(name="Migrator", email="migrator@example.com")))

    assert result.success, result.error
    assert (commit_count(s.mirror), commit_count(s.vault_repo)) == (counts[0] + 1, counts[1] + 1)
    assert head_author(s.mirror) == "Migrator <migrator@example.com>"
    assert head_author(s.vault_repo) == "Migrator <migrator@example.com>"
    assert head_message(s.mirror) == "bim: migrate 2 article originals into mirror:papers"
    assert head_message(s.vault_repo) == "bim: repoint article links in 2 notes to mirror:papers"
    assert result.metadata["mirror_root"] == "papers"
    for rel in rels:
        assert f"mirror:papers/articles/{rel}" in s.note(simple_note_name(rel)).read_text()
        assert s.destination(rel).read_bytes() == originals[rel]
