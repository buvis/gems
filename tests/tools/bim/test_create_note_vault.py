from __future__ import annotations

import inspect
import os
import subprocess
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from bim.commands.create_note.create_note import CommandCreateNote
from bim.params.create_note import CreateNoteParams
from bim.shared.article_archive import archive_rel_path
from bim.shared.mirrors import MirrorRootError, MirrorRoots
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.naive_timezone import set_naive_timezone, to_naive_timezone

from tests.tools.bim.create_note_helpers import (
    LEAKY_AUTHOR,
    NoteTemplate,
    ScratchVault,
    article_command,
    create_command,
    create_symlink,
    git,
    scratch_mirror,
    write_contact,
)

BIM = "bim <bim@localhost>"


def _article(title: str = "T", **extra: object) -> CreateNoteParams:
    return CreateNoteParams(zettel_type="article", title=title, body="Original", summary="Facts", **extra)


def _rel(title: str, when: datetime) -> str:
    return f"articles/{when:%Y}/{when:%Y%m}00/{title}.md"


def _head(root: Path) -> str | None:
    """HEAD's sha, or ``None`` when the repository has no commit."""
    completed = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "-q", "HEAD"], capture_output=True, text=True, check=False
    )
    return completed.stdout.strip() if completed.returncode == 0 else None


def _seed(root: Path) -> str:
    (root / "README.md").write_text("mirror\n")
    git(root, "add", "README.md")
    git(root, "commit", "-q", "-m", "seed")
    return git(root, "rev-parse", "HEAD").stdout.strip()


def _commit_files(root: Path) -> list[str]:
    return [line for line in git(root, "show", "--name-only", "--format=", "HEAD").stdout.splitlines() if line]


def _unrelated_work(root: Path) -> None:
    """The user's own work in the mirror: one staged file and one untracked file."""
    (root / "unrelated.md").write_text("staged by hand\n")
    git(root, "add", "unrelated.md")
    (root / "scratch.txt").write_text("untracked by hand\n")


def _assert_unrelated_work_survives(root: Path) -> None:
    assert git(root, "diff", "--cached", "--name-only").stdout.split() == ["unrelated.md"]
    assert (root / "unrelated.md").read_text() == "staged by hand\n"
    assert (root / "scratch.txt").read_text() == "untracked by hand\n"
    assert sorted(git(root, "status", "--porcelain").stdout.splitlines()) == ["?? scratch.txt", "A  unrelated.md"]


def _refusing_hook(root: Path) -> None:
    hook = root / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho refused by hook >&2\nexit 1\n")
    hook.chmod(0o755)


DAILY = "# Today\n\n## Log\n\n- [ ] _old_ - existing\n\n## Notes\n"


class TestVaultLinks:
    def test_daily_log_runs_after_save(self, scratch_vault: ScratchVault) -> None:
        notes, repo, _ = scratch_vault
        daily_dir = notes / "calendar" / "daily"
        daily_dir.mkdir(parents=True)
        daily = daily_dir / f"{to_naive_timezone(datetime.now(timezone.utc)):%Y-%m-%d}.md"
        daily.write_text("# Today\n\n## Log\n\n- [ ] _old_ - existing\n\n## Notes\n")

        result = create_command(
            scratch_vault, CreateNoteParams(zettel_type="note", title="Logged"), path_daily=daily_dir
        ).execute()

        assert result.success is True
        saved = repo.find_by_location(result.metadata["path"])
        local = to_naive_timezone(saved.date)
        assert f"{saved.date.astimezone(timezone.utc):%Y%m%d%H%M%S}" == str(saved.id)
        entry = f"- [ ] _{local:%d.%m.%Y %H:%M:%S}_ - {result.metadata['wikilink']}"
        assert result.metadata["daily_log"] == {"status": "added", "path": str(daily), "entry": entry}
        assert daily.read_text() == f"# Today\n\n## Log\n\n- [ ] _old_ - existing\n{entry}\n\n## Notes\n"
        assert "errors" not in result.metadata

    def test_daily_log_is_skipped_or_off_without_touching_the_vault(self, scratch_vault: ScratchVault) -> None:
        notes, _, _ = scratch_vault
        daily_dir = notes / "calendar" / "daily"

        skipped = create_command(
            scratch_vault, CreateNoteParams(zettel_type="note", title="One"), path_daily=daily_dir
        ).execute()
        off = create_command(
            scratch_vault, CreateNoteParams(zettel_type="note", title="Two", daily_log=False), path_daily=daily_dir
        ).execute()

        assert skipped.success is True
        assert skipped.metadata["daily_log"]["status"].startswith("skipped: ")
        assert skipped.metadata["daily_log"]["entry"].endswith(f"- {skipped.metadata['wikilink']}")
        assert not daily_dir.exists()
        assert off.success is True
        assert "daily_log" not in off.metadata

    def test_dry_run_reports_daily_log_as_not_written(self, scratch_vault: ScratchVault) -> None:
        notes, _, _ = scratch_vault

        result = create_command(
            scratch_vault, CreateNoteParams(zettel_type="note", title="Preview", dry_run=True), path_daily=notes / "d"
        ).execute()

        assert result.metadata["daily_log"]["status"] == "not written (dry run)"
        assert result.metadata["daily_log"]["entry"].endswith(f"- {result.metadata['wikilink']}")
        assert list(notes.iterdir()) == []

    def test_body_mentions_of_contacts_are_linked_once(self, scratch_vault: ScratchVault) -> None:
        notes, _, _ = scratch_vault
        write_contact(notes, "ada-lovelace", "Ada Lovelace")
        link = "[[notes/contact/ada-lovelace|Ada Lovelace]]"

        result = create_command(
            scratch_vault,
            CreateNoteParams(zettel_type="note", title="Meeting", body="Ada Lovelace spoke. Ada Lovelace again."),
        ).execute()

        assert result.success is True
        assert result.metadata["linked_contacts"] == [link]
        assert f"{link} spoke. Ada Lovelace again." in Path(result.metadata["path"]).read_text()

    def test_link_contacts_can_be_switched_off(self, scratch_vault: ScratchVault) -> None:
        notes, _, _ = scratch_vault
        write_contact(notes, "ada-lovelace", "Ada Lovelace")

        result = create_command(
            scratch_vault,
            CreateNoteParams(zettel_type="note", title="Copy", body="Ada Lovelace verbatim.", link_contacts=False),
        ).execute()

        assert "linked_contacts" not in result.metadata
        assert "Ada Lovelace verbatim." in Path(result.metadata["path"]).read_text()

    def test_contact_template_body_is_not_linked(self, scratch_vault: ScratchVault) -> None:
        notes, _, _ = scratch_vault
        write_contact(notes, "ada-lovelace", "Ada Lovelace")

        class ContactLike(NoteTemplate):
            folder = "contact"

        result = create_command(
            scratch_vault,
            CreateNoteParams(zettel_type="note", title="Alan", body="Knows Ada Lovelace."),
            ContactLike(),
        ).execute()

        assert result.success is True
        assert "linked_contacts" not in result.metadata
        content = Path(result.metadata["path"]).read_text()
        assert "Knows Ada Lovelace." in content
        assert "[[" not in content


class TestArticleWorkflow:
    def test_article_without_summary_fails(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        mirror = scratch_mirror(monkeypatch, tmp_path)
        result = article_command(
            scratch_vault, CreateNoteParams(zettel_type="article", title="T", body="Original"), {"git": mirror}
        ).execute()

        assert result.success is False
        assert result.error == "article needs --summary-file with the core facts"
        assert list(scratch_vault[0].iterdir()) == []
        assert not (mirror / "articles").exists()

    def test_article_without_original_fails(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        mirror = scratch_mirror(monkeypatch, tmp_path)
        result = article_command(
            scratch_vault,
            CreateNoteParams(zettel_type="article", title="T", summary="Facts", body=" \n"),
            {"git": mirror},
        ).execute()

        assert result.success is False
        assert result.error == "article needs the original text: pass --body-file or --source"
        assert not (mirror / "articles").exists()

    def test_article_stores_original_in_mirror_and_cites_it(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        notes, repo, _ = scratch_vault
        mirror = scratch_mirror(monkeypatch, tmp_path)
        write_contact(notes, "ada-lovelace", "Ada Lovelace")
        source = notes.parent / "inbox" / "Big News.md"
        source.write_text("---\ntitle: ignored\n---\nOriginal text by Ada Lovelace.\n")
        params = CreateNoteParams(
            zettel_type="article",
            source=source,
            summary="\n\nCore facts from Ada Lovelace.\n",
            extra_answers={"web": "https://example.com/news"},
        )

        result = article_command(scratch_vault, params, {"git": mirror}).execute()

        assert result.success is True
        saved = repo.find_by_location(result.metadata["path"])
        rel = _rel("Big News", saved.date)
        archive = Path(result.metadata["archive"]["path"])
        assert archive == mirror / rel
        assert result.metadata["archive"] == {
            "path": str(mirror / rel),
            "citation": f"mirror:git/{rel}",
            "commit": _head(mirror),
        }
        assert archive.read_text() == (
            "# Big News\n\nOriginal text by Ada Lovelace.\n\n\n---\n\nSource: https://example.com/news\n"
        )
        content = Path(result.metadata["path"]).read_text()
        assert result.metadata["type"] == "note"
        assert result.metadata["title"] == "Big News"
        assert f"- article:: mirror:git/{rel}" in content.splitlines()
        assert "file://" not in content
        assert "- web:: [Big News](https://example.com/news)" in content
        assert "Core facts from [[notes/contact/ada-lovelace|Ada Lovelace]]." in content
        assert "Original text" not in content
        assert result.metadata["linked_contacts"] == ["[[notes/contact/ada-lovelace|Ada Lovelace]]"]
        assert not source.exists()
        assert result.metadata["trashed_source"] == str(notes.parent / ".trash" / "Big News.md")

    def test_article_commit_holds_only_the_original_under_bim_identity(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        mirror = scratch_mirror(monkeypatch, tmp_path)
        (mirror / "unrelated.md").write_text("staged by hand\n")
        git(mirror, "add", "unrelated.md")

        result = article_command(scratch_vault, _article(), {"git": mirror}).execute()

        assert result.success is True
        assert os.environ["GIT_AUTHOR_NAME"] == LEAKY_AUTHOR
        rel = _rel("T", scratch_vault[1].find_by_location(result.metadata["path"]).date)
        assert _commit_files(mirror) == [rel]
        assert git(mirror, "log", "-1", "--format=%an <%ae>|%cn <%ce>").stdout.strip() == f"{BIM}|{BIM}"
        assert git(mirror, "log", "-1", "--format=%s").stdout.strip() == f"bim: add article original {rel}"
        assert git(mirror, "rev-list", "--count", "HEAD").stdout.strip() == "1"
        assert git(mirror, "diff", "--cached", "--name-only").stdout.split() == ["unrelated.md"]
        assert result.metadata["archive"]["commit"] == _head(mirror)

    def test_article_goes_to_the_configured_mirror_root(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        git_root = scratch_mirror(monkeypatch, tmp_path, "git")
        lab_root = scratch_mirror(monkeypatch, tmp_path, "lab")

        result = article_command(
            scratch_vault, _article("Lab Notes"), {"git": git_root, "lab": lab_root}, "lab"
        ).execute()

        assert result.success is True
        rel = _rel("Lab Notes", scratch_vault[1].find_by_location(result.metadata["path"]).date)
        assert result.metadata["archive"]["path"] == str(lab_root / rel)
        assert result.metadata["archive"]["citation"] == f"mirror:lab/{rel}"
        assert f"- article:: mirror:lab/{rel}" in Path(result.metadata["path"]).read_text().splitlines()
        assert _commit_files(lab_root) == [rel]
        assert _head(git_root) is None
        assert not (git_root / "articles").exists()

    def test_article_dry_run_writes_nothing(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        notes, _, _ = scratch_vault
        mirror = scratch_mirror(monkeypatch, tmp_path)

        result = article_command(scratch_vault, _article(dry_run=True), {"git": mirror}).execute()

        assert result.success is True
        rel = _rel("T", to_naive_timezone(datetime.now(timezone.utc)))
        assert result.metadata["archive"] == {
            "path": str(mirror / rel),
            "citation": f"mirror:git/{rel}",
            "content": "# T\n\nOriginal\n",
        }
        assert "Facts" in result.metadata["content"]
        assert f"- article:: mirror:git/{rel}" in result.metadata["content"].splitlines()
        assert not (mirror / "articles").exists()
        assert list(notes.iterdir()) == []
        assert _head(mirror) is None

    def test_article_archive_is_removed_when_note_fails(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        notes, repo, _ = scratch_vault
        mirror = scratch_mirror(monkeypatch, tmp_path)
        head = _seed(mirror)
        _unrelated_work(mirror)
        source = notes.parent / "inbox" / "Big News.md"
        source.write_text("Original")
        params = CreateNoteParams(zettel_type="article", source=source, summary="Facts")

        with patch.object(repo, "save", autospec=True, side_effect=OSError("disk full")):
            result = article_command(scratch_vault, params, {"git": mirror}).execute()

        assert result.success is False
        assert "disk full" in (result.error or "")
        assert list((mirror / "articles").rglob("*.md")) == []
        assert list(notes.iterdir()) == []
        assert source.read_text() == "Original"
        assert not (notes.parent / ".trash").exists()
        assert _head(mirror) == head
        _assert_unrelated_work_survives(mirror)

    @pytest.mark.parametrize("seeded", [True, False], ids=["with-head", "empty-repo"])
    def test_article_commit_failure_removes_note_and_original(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, seeded: bool
    ) -> None:
        notes = scratch_vault[0]
        mirror = scratch_mirror(monkeypatch, tmp_path)
        head = _seed(mirror) if seeded else None
        _unrelated_work(mirror)
        _refusing_hook(mirror)
        daily = notes / "calendar" / "daily" / f"{to_naive_timezone(datetime.now(timezone.utc)):%Y-%m-%d}.md"
        daily.parent.mkdir(parents=True)
        daily.write_text(DAILY)
        source = notes.parent / "inbox" / "T.md"
        source.write_text("Original")
        params = CreateNoteParams(zettel_type="article", source=source, summary="Facts")

        result = article_command(scratch_vault, params, {"git": mirror}, path_daily=daily.parent).execute()

        assert result.success is False
        error = result.error or ""
        assert error.startswith("cannot commit the article original in mirror root 'git': ")
        assert error.endswith("; the note and the original were removed")
        assert "git commit failed" in error
        assert list(notes.rglob("*.md")) == [daily]
        assert daily.read_text() == DAILY
        assert source.read_text() == "Original"
        assert not (notes.parent / ".trash").exists()
        assert list(mirror.rglob("T.md")) == []
        assert _head(mirror) == head
        _assert_unrelated_work_survives(mirror)

    def test_failed_unstage_still_removes_note_and_original(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        from bim.shared.git_commit import GitCommitError

        mirror = scratch_mirror(monkeypatch, tmp_path)
        _seed(mirror)
        _refusing_hook(mirror)

        def broken_unstage(_root: Path, _paths: object) -> None:
            raise GitCommitError("git reset failed: index locked")

        cmd = article_command(scratch_vault, _article(), {"git": mirror})
        with patch("bim.commands.create_note.create_note.unstage_paths", broken_unstage):
            result = cmd.execute()

        assert result.success is False
        assert (result.error or "").endswith("; cleanup failed: git reset failed: index locked")
        assert list(scratch_vault[0].rglob("*.md")) == []
        assert list(mirror.rglob("T.md")) == []

    def test_article_interrupted_commit_removes_note_and_original(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        mirror = scratch_mirror(monkeypatch, tmp_path)
        head = _seed(mirror)
        _unrelated_work(mirror)
        real_run = subprocess.run

        def interrupt_commit(argv: list[str], *args: object, **kwargs: object) -> object:
            if "commit" in argv:
                raise KeyboardInterrupt
            return real_run(argv, *args, **kwargs)

        cmd = article_command(scratch_vault, _article(), {"git": mirror})
        with patch("subprocess.run", side_effect=interrupt_commit), pytest.raises(KeyboardInterrupt):
            cmd.execute()

        assert list(scratch_vault[0].rglob("*.md")) == []
        assert list(mirror.rglob("T.md")) == []
        assert _head(mirror) == head
        _assert_unrelated_work_survives(mirror)


class TestReviewVaultRegressions:
    @pytest.mark.parametrize("invalid_utf8", [True, False])
    def test_daily_log_failure_keeps_success_and_cleans_source(
        self, scratch_vault: ScratchVault, invalid_utf8: bool
    ) -> None:
        notes = scratch_vault[0]
        daily_dir = notes.parent / "daily"
        daily_dir.mkdir()
        (daily_dir / f"{to_naive_timezone(datetime.now(timezone.utc)):%Y-%m-%d}.md").write_bytes(b"\xff")
        source = notes.parent / "inbox" / "Original.md"
        source.write_text("Body")
        cmd = create_command(scratch_vault, CreateNoteParams(zettel_type="note", source=source), path_daily=daily_dir)
        if invalid_utf8:
            result = cmd.execute()
        else:
            with patch("bim.commands.create_note.create_note.append_daily_log", side_effect=OSError("denied")):
                result = cmd.execute()
        assert result.success
        assert result.metadata["errors"]
        assert Path(result.metadata["path"]).is_file()
        assert not source.exists()

    def test_interruption_removes_article_archive(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        mirror = scratch_mirror(monkeypatch, tmp_path)
        cmd = article_command(scratch_vault, _article(), {"git": mirror})
        with patch.object(scratch_vault[1], "save", side_effect=KeyboardInterrupt):
            with pytest.raises(KeyboardInterrupt):
                cmd.execute()
        assert list(mirror.rglob("*.md")) == []
        assert _head(mirror) is None

    def test_article_body_strips_frontmatter_and_preserves_whitespace(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        mirror = scratch_mirror(monkeypatch, tmp_path)
        cmd = article_command(
            scratch_vault,
            CreateNoteParams(
                zettel_type="article", title="T", body="---\ntitle: ignored\n---\n\n Original  \n", summary="Facts"
            ),
            {"git": mirror},
        )
        result = cmd.execute()
        assert result.success
        assert Path(result.metadata["archive"]["path"]).read_text() == "# T\n\n\n Original  \n\n"

    @pytest.mark.parametrize("tracked", [True, False], ids=["committed", "untracked"])
    def test_article_collision_keeps_the_existing_original(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tracked: bool
    ) -> None:
        mirror = scratch_mirror(monkeypatch, tmp_path)
        target = mirror / archive_rel_path("T", to_naive_timezone(datetime.now(timezone.utc)))
        target.parent.mkdir(parents=True)
        target.write_text("Keep")
        if tracked:
            git(mirror, "add", "articles")
            git(mirror, "commit", "-q", "-m", "existing original")
        head = _head(mirror)

        result = article_command(scratch_vault, _article(), {"git": mirror}).execute()

        assert result.success is False
        assert result.error
        assert list(scratch_vault[0].iterdir()) == []
        assert target.read_text() == "Keep"
        assert _head(mirror) == head
        assert git(mirror, "status", "--porcelain").stdout == ("" if tracked else "?? articles/\n")

    @pytest.mark.parametrize(
        "mirrors",
        [None, {"git": None}, {"lab": "lab"}, {"git": "absent"}],
        ids=["default-mirrors", "null-root", "other-root-only", "missing-directory"],
    )
    def test_article_root_not_on_this_host_fails_before_writing(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mirrors: dict | None
    ) -> None:
        lab = scratch_mirror(monkeypatch, tmp_path, "lab")
        paths = {"lab": lab, "absent": tmp_path / "absent", None: None}
        roots = None if mirrors is None else {name: paths[value] for name, value in mirrors.items()}
        with pytest.raises(MirrorRootError) as expected:
            MirrorRoots({}).require_root("git")

        result = article_command(scratch_vault, _article(), roots).execute()

        assert result.success is False
        assert result.error == str(expected.value)
        assert (result.error or "").startswith("mirror root 'git' is not on this host")
        assert list(scratch_vault[0].iterdir()) == []
        assert list(tmp_path.rglob("T.md")) == []
        assert _head(lab) is None

    @pytest.mark.parametrize("lab_configured", [False, True], ids=["unconfigured", "missing-directory"])
    def test_configured_articles_root_not_on_this_host_fails_before_writing(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, lab_configured: bool
    ) -> None:
        git_root = scratch_mirror(monkeypatch, tmp_path)
        roots: dict[str, Path | None] = {"git": git_root}
        if lab_configured:
            roots["lab"] = tmp_path / "absent-lab"
        with pytest.raises(MirrorRootError) as expected:
            MirrorRoots({}).require_root("lab")

        result = article_command(scratch_vault, _article(), roots, "lab").execute()

        assert result.success is False
        assert result.error == str(expected.value)
        assert list(scratch_vault[0].iterdir()) == []
        assert list(tmp_path.rglob("T.md")) == []
        assert _head(git_root) is None
        assert not (tmp_path / "absent-lab").exists()

    @pytest.mark.parametrize("dry_run", [False, True])
    @pytest.mark.parametrize("empty_dot_git", [False, True], ids=["plain-dir", "empty-dot-git"])
    def test_article_root_outside_a_git_work_tree_fails_before_writing(
        self,
        scratch_vault: ScratchVault,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        dry_run: bool,
        empty_dot_git: bool,
    ) -> None:
        scratch_mirror(monkeypatch, tmp_path)
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
        plain = tmp_path / "plain"
        plain.mkdir()
        if empty_dot_git:
            (plain / ".git").mkdir()

        result = article_command(scratch_vault, _article(dry_run=dry_run), {"git": plain}).execute()

        assert result.success is False
        assert result.error == f"mirror root 'git' is not a git work tree: {plain}"
        assert list(scratch_vault[0].iterdir()) == []
        assert list(plain.rglob("*")) == ([plain / ".git"] if empty_dot_git else [])

    def test_article_root_may_be_a_linked_worktree(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        main = scratch_mirror(monkeypatch, tmp_path, "main")
        main_head = _seed(main)
        git(main, "worktree", "add", "-q", "-b", "linked", str(tmp_path / "linked"))
        linked = (tmp_path / "linked").resolve()
        assert (linked / ".git").is_file()

        result = article_command(scratch_vault, _article(), {"git": linked}).execute()

        assert result.success is True
        rel = _rel("T", scratch_vault[1].find_by_location(result.metadata["path"]).date)
        assert result.metadata["archive"]["path"] == str(linked / rel)
        assert (linked / rel).read_text() == "# T\n\nOriginal\n"
        assert _commit_files(linked) == [rel]
        assert result.metadata["archive"]["commit"] == _head(linked)
        assert _head(main) == main_head
        assert not (main / "articles").exists()

    @pytest.mark.parametrize("points_to", ["outside", "readwise"])
    def test_article_symlinked_articles_folder_is_refused(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, points_to: str
    ) -> None:
        mirror = scratch_mirror(monkeypatch, tmp_path)
        elsewhere = tmp_path / "outside" if points_to == "outside" else mirror / "readwise"
        elsewhere.mkdir()
        create_symlink(mirror / "articles", elsewhere, target_is_directory=True)
        with pytest.raises(MirrorRootError) as expected:
            MirrorRoots({"git": mirror}).write_target(
                "git", archive_rel_path("T", to_naive_timezone(datetime.now(timezone.utc)))
            )

        result = article_command(scratch_vault, _article(), {"git": mirror}).execute()

        assert result.success is False
        assert result.error == str(expected.value)
        assert list(elsewhere.rglob("*")) == []
        assert list(scratch_vault[0].iterdir()) == []
        assert _head(mirror) is None

    def test_create_note_takes_mirrors_not_path_articles(self) -> None:
        parameters = inspect.signature(CommandCreateNote).parameters
        assert "path_articles" not in parameters
        assert parameters["mirrors"].default is None
        assert parameters["mirror_articles_root"].default == "git"
        assert parameters["mirrors"].kind is inspect.Parameter.KEYWORD_ONLY

    def test_article_source_strips_only_one_frontmatter_block(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        mirror = scratch_mirror(monkeypatch, tmp_path)
        source = scratch_vault[0].parent / "inbox" / "T.md"
        source.write_text("---\ntitle: ignored\n---\n---\nkeep: body\n---\nOriginal\n")
        cmd = article_command(
            scratch_vault, CreateNoteParams(zettel_type="article", source=source, summary="Facts"), {"git": mirror}
        )
        result = cmd.execute()
        assert result.success
        assert Path(result.metadata["archive"]["path"]).read_text() == "# T\n\n---\nkeep: body\n---\nOriginal\n\n"


class LateNightTemplate(NoteTemplate):
    """A note dated 2026-12-01 23:30 UTC: 2026-12-02 00:30 in Prague, 2026-12-01 17:30 in Chicago."""

    def build_data(self, answers: dict[str, Any]) -> ZettelData:
        data = super().build_data(answers)
        data.metadata["date"] = datetime(2026, 12, 1, 23, 30, tzinfo=timezone.utc)
        return data


class _FrozenClock(datetime):
    """``datetime`` whose ``now`` is 2026-11-30 23:30 UTC (2026-12-01 00:30 in Prague)."""

    @classmethod
    def now(cls, tz: Any = None) -> datetime:
        instant = datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc)
        return instant.astimezone().replace(tzinfo=None) if tz is None else instant.astimezone(tz)


@pytest.fixture
def utc_host() -> Iterator[None]:
    """Run with the host zone set to UTC, so the host date differs from the configured zone's date."""
    if not hasattr(time, "tzset"):
        pytest.skip("Controlled system timezone requires time.tzset")
    original = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"
    time.tzset()
    try:
        yield
    finally:
        if original is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = original
        time.tzset()


@pytest.mark.usefixtures("utc_host")
class TestDailyLogZone:
    @pytest.mark.parametrize(
        ("zone", "day", "stamp"),
        [
            ("Europe/Prague", "2026-12-02", "02.12.2026 00:30:00"),
            ("America/Chicago", "2026-12-01", "01.12.2026 17:30:00"),
        ],
    )
    def test_daily_log_uses_configured_zone_not_host_zone(
        self, scratch_vault: ScratchVault, zone: str, day: str, stamp: str
    ) -> None:
        set_naive_timezone(zone)
        notes, _, _ = scratch_vault
        daily_dir = notes / "calendar" / "daily"
        daily_dir.mkdir(parents=True)
        daily = daily_dir / f"{day}.md"
        daily.write_text("# Today\n\n## Log\n\n## Notes\n")

        result = create_command(
            scratch_vault, CreateNoteParams(zettel_type="note", title="Late"), LateNightTemplate(), path_daily=daily_dir
        ).execute()

        assert result.success is True
        entry = f"- [ ] _{stamp}_ - {result.metadata['wikilink']}"
        assert result.metadata["daily_log"] == {"status": "added", "path": str(daily), "entry": entry}

    def test_dry_run_entry_uses_configured_zone(self, scratch_vault: ScratchVault) -> None:
        notes, _, _ = scratch_vault

        result = create_command(
            scratch_vault,
            CreateNoteParams(zettel_type="note", title="Late", dry_run=True),
            LateNightTemplate(),
            path_daily=notes / "d",
        ).execute()

        assert result.metadata["daily_log"]["entry"] == f"- [ ] _02.12.2026 00:30:00_ - {result.metadata['wikilink']}"

    def test_article_archive_month_uses_configured_zone(
        self, scratch_vault: ScratchVault, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        mirror = scratch_mirror(monkeypatch, tmp_path)
        params = CreateNoteParams(zettel_type="article", title="T", body="Original", summary="Facts", dry_run=True)

        with patch("bim.commands.create_note.create_note.datetime", _FrozenClock):
            result = article_command(scratch_vault, params, {"git": mirror}).execute()

        assert result.success is True, result.error
        archive = Path(result.metadata["archive"]["path"])
        assert archive.parent == mirror / "articles" / "2026" / "20261200"
