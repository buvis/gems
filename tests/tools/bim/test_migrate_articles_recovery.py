"""Execution-time recovery: collisions, existing destinations, commit failures, copy failures and premise drift."""

from __future__ import annotations

import errno
import os
import shlex
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from tests.tools.bim.create_note_helpers import git
from tests.tools.bim.migrate_articles_helpers import (
    MIRROR_STAGED,
    MONTH_A,
    MONTH_B,
    NOT_REPOINTED_REASON,
    NOTES_DIR,
    VAULT_STAGED,
    Scratch,
    commit_count,
    commit_only,
    head,
    head_files,
    head_message,
    install_failing_hook,
    kept,
    make_scratch,
    make_simple,
    moved_sources,
    removed,
    run,
    simple_note_name,
    skipped,
    snapshot,
    staged,
    wrap_build_plan,
    write_file,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from bim.commands.migrate_articles.plan import MigrationPlan
    from buvis.pybase.result import CommandResult

ALPHA = f"{MONTH_A}/Alpha.md"
BETA = f"{MONTH_A}/Beta.md"
GAMMA = f"{MONTH_B}/Gamma.md"
THREE = (ALPHA, BETA, GAMMA)


def note_path(rel: str) -> str:
    return f"{NOTES_DIR}/{simple_note_name(rel)}"


def note_bytes(s: Scratch, rels: tuple[str, ...]) -> dict[str, bytes]:
    return {rel: s.note(simple_note_name(rel)).read_bytes() for rel in rels}


def patch_link(monkeypatch: pytest.MonkeyPatch, fail: Callable[[Path, int], BaseException | None]) -> list[Path]:
    """Wrap ``os.link`` (the hard link that publishes each copy); ``fail(target, call_number)`` may return an error."""
    real_link = os.link
    targets: list[Path] = []

    def link(src: Any, dst: Any, *args: Any, **kwargs: Any) -> None:
        targets.append(Path(dst))
        error = fail(Path(dst), len(targets))
        if error is not None:
            raise error
        real_link(src, dst, *args, **kwargs)

    monkeypatch.setattr(os, "link", link)
    return targets


def worktree(repo: Path) -> dict[str, tuple[str, str]]:
    """``snapshot(repo)`` without the ``.git`` directory."""
    return {rel: entry for rel, entry in snapshot(repo).items() if rel != ".git" and not rel.startswith(".git/")}


def install_post_commit_copy(repo: Path, src: Path, dst: Path) -> None:
    """A post-commit hook that overwrites ``dst`` with ``src`` right after the commit lands."""
    hook = repo / ".git" / "hooks" / "post-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(f"#!/bin/sh\ncp {shlex.quote(str(src))} {shlex.quote(str(dst))}\n")
    hook.chmod(0o755)


def same_length_edit(data: bytes) -> bytes:
    """Different bytes of the same length, so only a content hash tells them apart."""
    edited = data.replace(b"original", b"ORIGINAL")
    assert edited != data
    assert len(edited) == len(data)
    return edited


class TestExistingDestinations:
    def test_collision_keeps_the_original_its_links_and_the_existing_destination(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s = make_simple(monkeypatch, tmp_path, (ALPHA, BETA))
        commit_only(s.mirror, write_file(s.destination(ALPHA), b"someone else's article\n"))
        notes_before = note_bytes(s, (ALPHA, BETA))
        alpha_before = s.original(ALPHA).read_bytes()

        result = run(s.services())

        assert result.success, result.error
        reason = f"destination exists with different content: {s.destination(ALPHA)}"
        assert skipped(result)[str(s.original(ALPHA))] == reason
        assert f"skipped {s.original(ALPHA)}: {reason}" in result.warnings
        assert s.original(ALPHA).read_bytes() == alpha_before
        assert s.destination(ALPHA).read_bytes() == b"someone else's article\n"
        assert s.note(simple_note_name(ALPHA)).read_bytes() == notes_before[ALPHA]
        assert result.metadata["unmatched"] == []
        assert removed(result) == {str(s.original(BETA))}
        assert s.note(simple_note_name(BETA)).read_bytes() != notes_before[BETA]

    def test_present_destination_is_not_recopied_and_makes_no_mirror_commit(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s = make_simple(monkeypatch, tmp_path, (ALPHA,))
        commit_only(s.mirror, write_file(s.destination(ALPHA), s.original(ALPHA).read_bytes()))
        mirror_head = head(s.mirror)

        result = run(s.services())

        assert result.success, result.error
        assert result.output == (
            "moved 0 original(s), 1 already in the mirror, repointed 1 link(s) in 1 note(s), "
            "removed 1 original(s), 0 skipped, 0 unmatched"
        )
        assert head(s.mirror) == mirror_head
        assert result.metadata["mirror_commit"] is None
        assert result.metadata["vault_commit"] == head(s.vault_repo)
        assert moved_sources(result, "already") == {str(s.original(ALPHA))}
        assert not s.original(ALPHA).exists()

    def test_untracked_and_index_only_identical_destinations_are_adopted_into_the_one_commit(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s = make_simple(monkeypatch, tmp_path, THREE)
        write_file(s.destination(BETA), s.original(BETA).read_bytes())
        write_file(s.destination(GAMMA), s.original(GAMMA).read_bytes())
        git(s.mirror, "add", "--", f"articles/{GAMMA}")

        result = run(s.services())

        assert result.success, result.error
        assert head_files(s.mirror) == {f"articles/{rel}" for rel in THREE}
        assert head_message(s.mirror) == "bim: migrate 3 article originals into mirror:git"
        assert result.output.startswith(
            "moved 1 original(s), 2 already in the mirror, repointed 3 link(s) in 3 note(s), removed 3 original(s), "
        )
        assert moved_sources(result) == {str(s.original(ALPHA))}
        assert moved_sources(result, "already") == {str(s.original(BETA)), str(s.original(GAMMA))}
        assert staged(s.mirror) == {MIRROR_STAGED}

    def test_original_without_links_commits_the_mirror_only(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s = make_scratch(monkeypatch, tmp_path, {ALPHA: b"# Alpha\n"}, {})
        vault_head = head(s.vault_repo)

        result = run(s.services())

        assert result.success, result.error
        assert result.output == (
            "moved 1 original(s), 0 already in the mirror, repointed 0 link(s) in 0 note(s), "
            "removed 1 original(s), 0 skipped, 0 unmatched"
        )
        assert result.metadata["vault_commit"] is None
        assert head(s.vault_repo) == vault_head
        assert result.metadata["mirror_commit"] == head(s.mirror)
        assert s.destination(ALPHA).read_bytes() == b"# Alpha\n"


class TestCommitFailures:
    def test_mirror_hook_failure_removes_copies_and_leaves_originals_and_vault_untouched(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s = make_simple(monkeypatch, tmp_path, THREE)
        adopted = write_file(s.destination(BETA), s.original(BETA).read_bytes())
        install_failing_hook(s.mirror)
        originals = {rel: s.original(rel).read_bytes() for rel in THREE}
        vault_before = snapshot(s.vault_repo)
        mirror_count = commit_count(s.mirror)

        result = run(s.services())

        assert result.success is False
        assert (result.error or "").startswith("mirror commit failed: ")
        assert (result.error or "").endswith("; the copies were removed and every original is untouched")
        for rel, data in originals.items():
            assert s.original(rel).read_bytes() == data
        assert not s.destination(ALPHA).exists()
        assert not s.destination(GAMMA).exists()
        assert adopted.read_bytes() == originals[BETA]
        assert git(s.mirror, "ls-files", "--", f"articles/{BETA}").stdout == ""
        assert snapshot(s.vault_repo) == vault_before
        assert commit_count(s.mirror) == mirror_count
        assert staged(s.mirror) == {MIRROR_STAGED}

    def test_vault_hook_failure_restores_notes_and_keeps_the_mirror_commit_and_originals(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s = make_simple(monkeypatch, tmp_path, THREE)
        notes_before = note_bytes(s, THREE)
        counts = commit_count(s.mirror), commit_count(s.vault_repo)
        install_failing_hook(s.vault_repo)

        result = run(s.services())

        assert result.success is False
        sha = head(s.mirror)
        assert (result.error or "").startswith("vault commit failed: ")
        assert (result.error or "").endswith(
            f"; the notes were restored, mirror commit {sha} stays and every original is kept; run again to finish"
        )
        assert commit_count(s.mirror) == counts[0] + 1
        assert head_files(s.mirror) == {f"articles/{rel}" for rel in THREE}
        assert commit_count(s.vault_repo) == counts[1]
        assert note_bytes(s, THREE) == notes_before
        assert staged(s.vault_repo) == {VAULT_STAGED}
        for rel in THREE:
            assert s.original(rel).is_file()

    def test_rerun_after_removing_the_vault_hook_converges_without_a_second_mirror_commit(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s = make_simple(monkeypatch, tmp_path, THREE)
        hook = install_failing_hook(s.vault_repo)
        failed = run(s.services())
        hook.unlink()
        mirror_head, vault_count = head(s.mirror), commit_count(s.vault_repo)

        result = run(s.services())

        assert failed.success is False
        assert result.success, result.error
        assert head(s.mirror) == mirror_head
        assert result.metadata["mirror_commit"] is None
        assert commit_count(s.vault_repo) == vault_count + 1
        assert head_files(s.vault_repo) == {note_path(rel) for rel in THREE}
        assert result.metadata["vault_commit"] == head(s.vault_repo)
        assert moved_sources(result) == set()
        assert moved_sources(result, "already") == {str(s.original(rel)) for rel in THREE}
        assert removed(result) == {str(s.original(rel)) for rel in THREE}
        for rel in THREE:
            assert not s.original(rel).exists()
            assert s.citation(rel) in s.note(simple_note_name(rel)).read_text()


class TestCopyFailures:
    def test_enospc_on_one_source_skips_only_that_source(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        s = make_simple(monkeypatch, tmp_path, THREE)
        beta_note = s.note(simple_note_name(BETA)).read_bytes()
        full_disk = OSError(errno.ENOSPC, "No space left on device")
        patch_link(monkeypatch, lambda target, _n: full_disk if target.name == "Beta.md" else None)

        result = run(s.services())

        assert result.success, result.error
        reason = skipped(result)[str(s.original(BETA))]
        assert reason.startswith("copy failed: ")
        assert "No space left on device" in reason
        assert not s.destination(BETA).exists()
        assert s.original(BETA).is_file()
        assert s.note(simple_note_name(BETA)).read_bytes() == beta_note
        assert head_files(s.mirror) == {f"articles/{ALPHA}", f"articles/{GAMMA}"}
        assert head_files(s.vault_repo) == {note_path(ALPHA), note_path(GAMMA)}
        assert removed(result) == {str(s.original(ALPHA)), str(s.original(GAMMA))}

    def test_keyboard_interrupt_mid_copy_removes_copies_and_reraises(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s = make_simple(monkeypatch, tmp_path, THREE)
        unrelated = [
            write_file(s.destination(f"{month}/Unrelated.md"), f"kept in {month}\n") for month in (MONTH_A, MONTH_B)
        ]
        commit_only(s.mirror, *unrelated)
        originals = {rel: s.original(rel).read_bytes() for rel in THREE}
        vault_before = snapshot(s.vault_repo)
        mirror_before = worktree(s.mirror)
        mirror_head = head(s.mirror)
        targets = patch_link(monkeypatch, lambda _target, n: KeyboardInterrupt() if n == 2 else None)

        with pytest.raises(KeyboardInterrupt):
            run(s.services())

        assert len(targets) == 2
        for rel, data in originals.items():
            assert not s.destination(rel).exists()
            assert s.original(rel).read_bytes() == data
        assert head(s.mirror) == mirror_head
        assert staged(s.mirror) == {MIRROR_STAGED}
        assert snapshot(s.vault_repo) == vault_before
        assert worktree(s.mirror) == mirror_before
        for path in unrelated:
            assert path.read_text() == f"kept in {path.parent.relative_to(s.mirror / 'articles').as_posix()}\n"


ALPHA_EDITED = same_length_edit(f"# Alpha\n\noriginal of {ALPHA}\n".encode())


def _edit_source(s: Scratch) -> None:
    write_file(s.original(ALPHA), same_length_edit(s.original(ALPHA).read_bytes()))


def _create_destination(s: Scratch) -> None:
    write_file(s.destination(ALPHA), b"appeared after the plan\n")


def _commit_owner_edit(s: Scratch) -> None:
    note = s.note(simple_note_name(ALPHA))
    commit_only(s.vault_repo, write_file(note, note.read_bytes().replace(b"Body text.", b"Owner edit.")))


def _commit_same_length_owner_edit(s: Scratch) -> None:
    note = s.note(simple_note_name(ALPHA))
    commit_only(s.vault_repo, write_file(note, note.read_bytes().replace(b"Body text.", b"Body TEXT.")))


def _dirty_with_planned_bytes(s: Scratch) -> None:
    note = s.note(simple_note_name(ALPHA))
    planned = note.read_bytes()
    _commit_owner_edit(s)
    note.write_bytes(planned)


class TestPremiseDrift:
    def _drift(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, change: Callable[[Scratch], None]
    ) -> tuple[Scratch, CommandResult]:
        s = make_simple(monkeypatch, tmp_path, (ALPHA, BETA))

        def after(_plan: MigrationPlan) -> None:
            change(s)

        wrap_build_plan(monkeypatch, after)
        return s, run(s.services())

    def test_source_edited_after_planning_is_skipped_and_kept(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s, result = self._drift(monkeypatch, tmp_path, _edit_source)

        assert result.success, result.error
        assert skipped(result)[str(s.original(ALPHA))] == "source changed since the plan"
        assert s.original(ALPHA).read_bytes() == ALPHA_EDITED
        assert not s.destination(ALPHA).exists()
        assert head_files(s.mirror) == {f"articles/{BETA}"}
        assert head_files(s.vault_repo) == {note_path(BETA)}
        assert removed(result) == {str(s.original(BETA))}

    def test_destination_created_after_planning_is_skipped_and_never_overwritten(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s, result = self._drift(monkeypatch, tmp_path, _create_destination)

        assert result.success, result.error
        reason = f"destination appeared since the plan: {s.destination(ALPHA)}"
        assert skipped(result)[str(s.original(ALPHA))] == reason
        assert s.destination(ALPHA).read_bytes() == b"appeared after the plan\n"
        assert s.original(ALPHA).is_file()
        assert head_files(s.mirror) == {f"articles/{BETA}"}
        assert head_files(s.vault_repo) == {note_path(BETA)}

    def test_note_edited_and_committed_after_planning_is_skipped_and_its_original_kept(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s, result = self._drift(monkeypatch, tmp_path, _commit_same_length_owner_edit)

        note = s.note(simple_note_name(ALPHA))
        assert result.success, result.error
        assert skipped(result)[str(note)] == "note changed since the plan"
        assert "Body TEXT." in note.read_text()
        assert s.citation(ALPHA) not in note.read_text()
        assert kept(result) == {str(s.original(ALPHA)): NOT_REPOINTED_REASON}
        assert head_files(s.mirror) == {f"articles/{ALPHA}", f"articles/{BETA}"}
        assert head_files(s.vault_repo) == {note_path(BETA)}

    def test_note_dirty_with_its_planned_bytes_is_skipped_as_uncommitted(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s, result = self._drift(monkeypatch, tmp_path, _dirty_with_planned_bytes)

        note = s.note(simple_note_name(ALPHA))
        assert result.success, result.error
        assert skipped(result)[str(note)] == "note has uncommitted changes"
        assert "Owner edit." not in note.read_text()
        assert s.citation(ALPHA) not in note.read_text()
        assert kept(result) == {str(s.original(ALPHA)): NOT_REPOINTED_REASON}
        assert s.original(ALPHA).is_file()

    def test_original_edited_after_both_commits_is_kept_with_its_new_bytes(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        s = make_simple(monkeypatch, tmp_path, (ALPHA, BETA))
        planned = s.original(ALPHA).read_bytes()
        edited = write_file(tmp_path / "edited-alpha", same_length_edit(planned))
        install_post_commit_copy(s.vault_repo, edited, s.original(ALPHA))

        result = run(s.services())

        assert result.success, result.error
        assert result.metadata["vault_commit"] == head(s.vault_repo)
        assert head_files(s.vault_repo) == {note_path(ALPHA), note_path(BETA)}
        assert kept(result) == {str(s.original(ALPHA)): "source changed since the plan"}
        assert s.original(ALPHA).read_bytes() == edited.read_bytes()
        assert s.destination(ALPHA).read_bytes() == planned
        assert removed(result) == {str(s.original(BETA))}
        assert not s.original(BETA).exists()


def test_205_originals_and_205_linking_notes_make_one_commit_per_repository(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rels = tuple(f"{MONTH_A}/Article {index:03}.md" for index in range(205))
    s = make_simple(monkeypatch, tmp_path, rels)
    counts = commit_count(s.mirror), commit_count(s.vault_repo)

    result = run(s.services())

    assert result.success, result.error
    assert commit_count(s.mirror) == counts[0] + 1
    assert commit_count(s.vault_repo) == counts[1] + 1
    assert head_files(s.mirror) == {f"articles/{rel}" for rel in rels}
    assert head_files(s.vault_repo) == {note_path(rel) for rel in rels}
    assert result.output.startswith(
        "moved 205 original(s), 0 already in the mirror, repointed 205 link(s) in 205 note(s), "
        "removed 205 original(s), "
    )
    assert not [rel for rel in rels if s.original(rel).exists()]
