"""CommandMigrateArticles on the design's full scratch fixture: dry run, real run and rerun."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.tools.bim.create_note_helpers import git
from tests.tools.bim.migrate_articles_helpers import (
    ALPHA,
    DELTA,
    EPSILON,
    EXPORTER_FOLDERS,
    FULL_JUNK,
    FULL_ORIGINALS,
    FULL_REMOVED,
    LINKED_DIR,
    MIRROR_STAGED,
    MONTH_A,
    NOT_REPOINTED,
    NOT_REPOINTED_REASON,
    NOTES_DIR,
    OUTSIDE_FILE,
    VAULT_STAGED,
    Full,
    build_full,
    commit_count,
    head,
    head_author,
    head_files,
    head_message,
    kept,
    moved_sources,
    removed,
    run,
    skipped,
    snapshot,
    staged,
)

if TYPE_CHECKING:
    from pathlib import Path

    from buvis.pybase.result import CommandResult

UNEDITED_SKIPS = {
    "dirty.md": "note has uncommitted changes",
    "symlink-note.md": "symbolic link; not edited",
}


@dataclass(frozen=True)
class Migrated:
    full: Full
    result: CommandResult
    mirror_count: int
    vault_count: int
    exporter_trees: dict[str, str]
    archive_before: dict[str, tuple[str, str]]


@pytest.fixture
def full(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Full:
    return build_full(monkeypatch, tmp_path)


@pytest.fixture
def migrated(full: Full) -> Migrated:
    s = full.scratch
    trees = {folder: git(s.mirror, "rev-parse", f"HEAD:{folder}").stdout.strip() for folder in EXPORTER_FOLDERS}
    counts = commit_count(s.mirror), commit_count(s.vault_repo)
    archive_before = snapshot(s.archive)
    result = run(s.services())
    return Migrated(full, result, *counts, trees, archive_before)


def expected_kept(full: Full) -> dict[str, str]:
    reasons = dict.fromkeys(NOT_REPOINTED, NOT_REPOINTED_REASON)
    reasons[DELTA] = "an unmatched link may point to it"
    reasons[EPSILON] = f"linked from an archived note: {full.archived_note}:{full.archived_line}"
    return {str(full.scratch.original(rel)): reason for rel, reason in reasons.items()}


def expected_unmatched(full: Full) -> set[tuple[str, int, str, str]]:
    return {(str(full.scratch.note(name)), line, value, reason) for name, line, value, reason in full.unmatched}


class TestDryRun:
    def test_dry_run_leaves_every_path_type_and_byte_under_tmp_path_unchanged(self, full: Full, tmp_path: Path) -> None:
        before = snapshot(tmp_path)

        result = run(full.scratch.services(), dry_run=True)

        assert result.success, result.error
        assert snapshot(tmp_path) == before

    def test_dry_run_reports_planned_counts_and_planned_lists(self, full: Full) -> None:
        s = full.scratch

        result = run(s.services(), dry_run=True)

        count = len(result.metadata["skipped"])
        assert result.output == (
            "dry-run: 10 original(s) would move, 0 already in the mirror, "
            f"4 link(s) in 3 note(s) would change, {count} skipped, 4 unmatched"
        )
        meta = result.metadata
        assert meta["dry_run"] is True
        assert meta["mirror_root"] == "git"
        assert str(meta["legacy_root"]) == str(s.legacy)
        assert meta["mirror_commit"] is None
        assert meta["vault_commit"] is None
        assert moved_sources(result) == {str(s.original(rel)) for rel in FULL_ORIGINALS}
        assert meta["already"] == []
        assert removed(result) == {str(s.original(rel)) for rel in FULL_REMOVED}
        assert kept(result) == expected_kept(full)
        assert {(str(i["note"]), i["line"], i["value"], i["reason"]) for i in meta["unmatched"]} == expected_unmatched(
            full
        )

    def test_dry_run_info_and_warnings_name_each_planned_item(self, full: Full) -> None:
        s = full.scratch
        body_line = next(line for name, line, _old, _rel in full.repoints if name == "nested/body-line.md")

        result = run(s.services(), dry_run=True)

        assert f"would copy {s.original(ALPHA)} -> {s.citation(ALPHA)}" in result.info
        assert f"would copy {s.original(DELTA)} -> {s.citation(DELTA)}" in result.info
        assert f"would repoint {s.note('nested/body-line.md')}:{body_line} -> {s.citation(ALPHA)}" in result.info
        assert f"would remove {s.original(ALPHA)}" in result.info
        assert f"would remove {s.original(DELTA)}" not in result.info
        assert not [line for line in result.info if line.startswith(("copied ", "repointed ", "removed "))]
        assert f"skipped {s.note('dirty.md')}: note has uncommitted changes" in result.warnings
        for name, line, value, reason in full.unmatched:
            assert f"unmatched article link {s.note(name)}:{line}: {value} ({reason})" in result.warnings


class TestRealRun:
    def test_copies_every_planned_original_byte_identical_including_dot_leading_and_binary(
        self, migrated: Migrated
    ) -> None:
        s = migrated.full.scratch

        assert migrated.result.success, migrated.result.error
        for rel, data in FULL_ORIGINALS.items():
            assert s.destination(rel).read_bytes() == data
        moved = {
            (str(item["source"]), str(item["destination"]), str(item["citation"]))
            for item in migrated.result.metadata["moved"]
        }
        assert moved == {(str(s.original(r)), str(s.destination(r)), s.citation(r)) for r in FULL_ORIGINALS}
        assert f"copied {s.original(FULL_REMOVED[1])} -> {s.citation(FULL_REMOVED[1])}" in migrated.result.info

    def test_junk_hidden_and_symlinked_legacy_entries_are_neither_copied_nor_removed(self, migrated: Migrated) -> None:
        s = migrated.full.scratch
        shortcut = s.original(f"{MONTH_A}/Shortcut.md")
        reasons = skipped(migrated.result)

        for rel, data in FULL_JUNK.items():
            assert s.original(rel).read_bytes() == data
            assert not s.destination(rel).exists()
        assert not (s.mirror / "articles" / ".trash").exists()
        assert shortcut.is_symlink()
        assert not s.destination(f"{MONTH_A}/Shortcut.md").is_symlink()
        assert not s.destination(f"{MONTH_A}/Shortcut.md").exists()
        assert reasons[str(shortcut)] == "symbolic link; not moved"
        assert reasons[str(s.original(".DS_Store"))] == "hidden file; not moved"
        assert reasons[str(s.original(f"{MONTH_A}/._Alpha.md"))] == "hidden file; not moved"

    def test_symlinked_legacy_directory_is_skipped_and_its_target_is_neither_copied_nor_removed(
        self, migrated: Migrated
    ) -> None:
        s = migrated.full.scratch
        linked = s.original(LINKED_DIR)
        outside = s.root / OUTSIDE_FILE
        listed = [str(item["source"]) for key in ("moved", "already") for item in migrated.result.metadata[key]]

        assert linked.is_symlink()
        assert outside.read_bytes() == b"# Outside\n"
        assert skipped(migrated.result)[str(linked)] == "symbolic link; not moved"
        assert not [source for source in listed if source.startswith(str(linked))]
        assert not [path for path in removed(migrated.result) if "Outside.md" in path]
        assert not s.destination(LINKED_DIR).exists()
        assert not s.destination(LINKED_DIR).is_symlink()
        assert f"articles/{LINKED_DIR}/Outside.md" not in head_files(s.mirror)

    def test_mirror_commit_holds_exactly_the_destinations_under_the_bim_identity(self, migrated: Migrated) -> None:
        s = migrated.full.scratch

        assert commit_count(s.mirror) == migrated.mirror_count + 1
        assert head_files(s.mirror) == {f"articles/{rel}" for rel in FULL_ORIGINALS}
        assert head_message(s.mirror) == "bim: migrate 10 article originals into mirror:git"
        assert head_author(s.mirror) == "bim <bim@localhost>"
        assert migrated.result.metadata["mirror_commit"] == head(s.mirror)

    def test_vault_commit_holds_exactly_the_repointed_notes(self, migrated: Migrated) -> None:
        s = migrated.full.scratch

        assert commit_count(s.vault_repo) == migrated.vault_count + 1
        assert head_files(s.vault_repo) == {
            f"{NOTES_DIR}/md-link.md",
            f"{NOTES_DIR}/bare-link.md",
            f"{NOTES_DIR}/nested/body-line.md",
        }
        assert head_message(s.vault_repo) == "bim: repoint article links in 3 notes to mirror:git"
        assert head_author(s.vault_repo) == "bim <bim@localhost>"
        assert migrated.result.metadata["vault_commit"] == head(s.vault_repo)

    def test_unrelated_staged_changes_stay_staged_in_both_repositories(self, migrated: Migrated) -> None:
        s = migrated.full.scratch

        assert staged(s.mirror) == {MIRROR_STAGED}
        assert staged(s.vault_repo) == {VAULT_STAGED}
        assert MIRROR_STAGED not in head_files(s.mirror)
        assert VAULT_STAGED not in head_files(s.vault_repo)

    def test_repointed_notes_change_only_their_backmatter_article_lines(self, migrated: Migrated) -> None:
        s = migrated.full.scratch
        expected: dict[str, dict[int, tuple[str, str]]] = {}
        for name, line, old, rel in migrated.full.repoints:
            expected.setdefault(name, {})[line] = (old, rel)
        reported = set()

        for name, lines in expected.items():
            before = migrated.full.note_bytes[name].decode().split("\n")
            after = s.note(name).read_text().split("\n")
            assert len(after) == len(before)
            assert {i + 1 for i, (old, new) in enumerate(zip(before, after, strict=True)) if old != new} == set(lines)
            for number, (old, rel) in lines.items():
                new = after[number - 1]
                assert before[number - 1] == old
                assert new.startswith("- article:: ")
                assert s.citation(rel) in new
                assert "file://" not in new
                assert f"repointed {s.note(name)}:{number} -> {s.citation(rel)}" in migrated.result.info
                reported.add((str(s.note(name)), number, old, new))
        assert {
            (str(i["note"]), i["line"], i["old"], i["new"]) for i in migrated.result.metadata["repointed"]
        } == reported

    def test_notes_that_are_not_repointed_keep_their_bytes_and_skip_reasons(self, migrated: Migrated) -> None:
        s = migrated.full.scratch
        repointed = {name for name, _line, _old, _rel in migrated.full.repoints}
        reasons = skipped(migrated.result)

        for name, data in migrated.full.note_bytes.items():
            if name not in repointed:
                assert s.note(name).read_bytes() == data, name
        assert s.note("symlink-note.md").is_symlink()
        assert snapshot(s.archive) == migrated.archive_before
        for name, reason in UNEDITED_SKIPS.items():
            assert reasons[str(s.note(name))] == reason
        assert reasons[str(s.note("latin.md"))].startswith("cannot read note: ")
        assert reasons[str(s.note("untracked.md"))] in {"note is not tracked", "note has uncommitted changes"}

    def test_exporter_folders_keep_their_tree_hashes_and_bytes(self, migrated: Migrated) -> None:
        s = migrated.full.scratch

        for folder in EXPORTER_FOLDERS:
            assert git(s.mirror, "rev-parse", f"HEAD:{folder}").stdout.strip() == migrated.exporter_trees[folder]
            assert (s.mirror / folder / "item.md").read_text() == f"exporter {folder}\n"
            assert sorted(path.name for path in (s.mirror / folder).iterdir()) == ["item.md"]

    def test_originals_are_removed_or_kept_with_their_pinned_reasons(self, migrated: Migrated) -> None:
        s = migrated.full.scratch
        want_kept = expected_kept(migrated.full)

        assert removed(migrated.result) == {str(s.original(rel)) for rel in FULL_REMOVED}
        for rel in FULL_REMOVED:
            assert not s.original(rel).exists()
            assert f"removed {s.original(rel)}" in migrated.result.info
        assert kept(migrated.result) == want_kept
        assert len(migrated.result.metadata["kept"]) == len(want_kept)
        for rel, data in FULL_ORIGINALS.items():
            if str(s.original(rel)) in want_kept:
                assert s.original(rel).read_bytes() == data
                assert f"kept {s.original(rel)}: {want_kept[str(s.original(rel))]}" in migrated.result.info

    def test_unmatched_links_are_reported_but_mirror_values_and_archived_links_are_not(
        self, migrated: Migrated
    ) -> None:
        s = migrated.full.scratch
        unmatched = migrated.result.metadata["unmatched"]

        assert {(str(i["note"]), i["line"], i["value"], i["reason"]) for i in unmatched} == expected_unmatched(
            migrated.full
        )
        for name, line, value, reason in migrated.full.unmatched:
            assert f"unmatched article link {s.note(name)}:{line}: {value} ({reason})" in migrated.result.warnings
        for quiet in (s.note("mirror.md"), s.note(".trash/old.md"), migrated.full.archived_note):
            assert not [w for w in migrated.result.warnings if str(quiet) in w]
        assert not [w for w in migrated.result.warnings if "example.com/archived" in w]

    def test_report_output_counts_moves_repoints_removals_skips_and_unmatched(self, migrated: Migrated) -> None:
        result = migrated.result

        count = len(result.metadata["skipped"])
        assert result.output == (
            "moved 10 original(s), 0 already in the mirror, repointed 4 link(s) in 3 note(s), "
            f"removed 4 original(s), {count} skipped, 4 unmatched"
        )
        assert result.metadata["dry_run"] is False
        assert result.metadata["already"] == []


class TestRerun:
    def test_rerun_after_success_changes_nothing_and_makes_no_commit(self, migrated: Migrated, tmp_path: Path) -> None:
        s = migrated.full.scratch
        before = snapshot(tmp_path)

        result = run(s.services())

        assert result.success, result.error
        assert snapshot(tmp_path) == before
        assert result.metadata["mirror_commit"] is None
        assert result.metadata["vault_commit"] is None
        assert result.output.startswith(
            "moved 0 original(s), 6 already in the mirror, repointed 0 link(s) in 0 note(s), removed 0 original(s), "
        )
        assert moved_sources(result, "already") == set(expected_kept(migrated.full))
        assert kept(result) == expected_kept(migrated.full)
