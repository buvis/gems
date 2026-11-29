from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from bim.commands.create_note.create_note import CommandCreateNote
from bim.params.create_note import CreateNoteParams
from bim.shared.mirrors import build_mirror_roots
from buvis.pybase.zettel.domain.templates import Hook, Question
from buvis.pybase.zettel.domain.templates.article import ArticleTemplate
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.infrastructure.formatting.markdown_zettel_formatter.markdown_zettel_formatter import (
    MarkdownZettelFormatter,
)
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)


class NoteTemplate:
    """Public template fixture that records answers and emits distinct content."""

    name = "note"
    body_section = "# Content"

    def __init__(self, questions: list[Question] | None = None, hooks: list[Hook] | None = None) -> None:
        self.prompts = questions or []
        self.hook_list = hooks or []
        self.answers: dict[str, Any] = {}

    def questions(self) -> list[Question]:
        return self.prompts

    def build_data(self, answers: dict[str, Any]) -> ZettelData:
        self.answers = answers.copy()
        tags = str(answers.get("tags", "")).split(",")
        return ZettelData(
            metadata={
                "type": "note",
                "title": answers["title"],
                "tags": [tag for tag in tags if tag],
            },
            sections=[("# Content", "Template default"), ("# Details", "Keep this section")],
        )

    def hooks(self) -> list[Hook]:
        return self.hook_list


class TaggedTemplate(NoteTemplate):
    """Contact-like fixture: every note of this template carries ``person``."""

    default_tags = ["person"]


class LabeledFormatter(MarkdownZettelFormatter):
    @staticmethod
    def format(zettel_data: ZettelData) -> str:
        return "Formatter dependency\n" + MarkdownZettelFormatter.format(zettel_data)


ScratchVault = tuple[Path, MarkdownZettelRepository, MarkdownZettelFormatter]


def create_symlink(path: Path, target: Path, *, target_is_directory: bool = False) -> None:
    try:
        path.symlink_to(target, target_is_directory=target_is_directory)
    except OSError as error:
        pytest.skip(f"symlink fixture unavailable: {error}")


LEAKY_AUTHOR = "Leaky Human"
# Variables that would point git at another repository (set when pytest runs
# inside a git hook); the helpers below must only ever touch tmp_path repos.
_REPO_REDIRECT_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")
# Inherited from a caller (some agent hosts export it); it would stop test-side git from refreshing the index.
_CALLER_GIT_VARS = ("GIT_OPTIONAL_LOCKS",)


def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Isolate HOME, state and git config from the real machine; return the global git config file.

    ``GIT_AUTHOR_NAME`` is set to ``LEAKY_AUTHOR`` so a test can prove an explicit identity wins.
    """
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    global_config = tmp_path / "gitconfig-global"
    global_config.write_bytes(b"")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)
    monkeypatch.setenv("GIT_AUTHOR_NAME", LEAKY_AUTHOR)
    for name in (*_REPO_REDIRECT_VARS, *_CALLER_GIT_VARS):
        monkeypatch.delenv(name, raising=False)
    return global_config


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run a test-side git command in ``root``; raise on failure."""
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True)


def git_repo(path: Path) -> Path:
    """``git init -q`` a scratch repository at ``path`` (always under tmp_path); skip when git is denied.

    Sets repo-local ``user.name``, ``user.email`` and ``commit.gpgsign false``. Returns the resolved path.
    """
    path.mkdir(parents=True, exist_ok=True)
    try:
        completed = subprocess.run(["git", "-C", str(path), "init", "-q"], capture_output=True, text=True, check=False)
    except OSError as error:
        pytest.skip(f"git is not runnable here: {error}")
    if completed.returncode != 0:
        pytest.skip(f"git init failed under tmp_path: {completed.stderr.strip()}")
    git(path, "config", "user.name", "Human Owner")
    git(path, "config", "user.email", "human@example.com")
    git(path, "config", "commit.gpgsign", "false")
    return path.resolve()


def scratch_vault(tmp_path: Path) -> ScratchVault:
    notes = tmp_path / "vault" / "notes"
    notes.mkdir(parents=True)
    (notes.parent / "inbox").mkdir()
    return notes, MarkdownZettelRepository(notes), MarkdownZettelFormatter()


def create_command(
    scratch_vault: ScratchVault,
    params: CreateNoteParams,
    template: NoteTemplate | None = None,
    hook_runner: Any = None,
    **paths: Path,
) -> CommandCreateNote:
    notes, repo, formatter = scratch_vault
    return CommandCreateNote(
        params=params,
        path_zettelkasten=notes,
        repo=repo,
        templates={"note": template or NoteTemplate()},
        hook_runner=hook_runner,
        formatter=formatter,
        **paths,
    )


def write_contact(notes: Path, slug: str, title: str) -> None:
    (notes / "contact").mkdir(exist_ok=True)
    (notes / "contact" / f"{slug}.md").write_text(f"---\ntitle: {title}\ntype: contact\n---\n\n# {title}\n")


def scratch_mirror(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str = "git") -> Path:
    """Isolate the env and ``git init`` a scratch mirror root at ``tmp_path/mirrors/<name>``; return its path."""
    isolated_env(monkeypatch, tmp_path)
    return git_repo(tmp_path / "mirrors" / name)


def article_command(
    scratch_vault: ScratchVault,
    params: CreateNoteParams,
    mirrors: dict[str, Path | None] | None,
    mirror_articles_root: str = "git",
    path_daily: Path | None = None,
) -> CommandCreateNote:
    """An article ``CommandCreateNote``; ``mirrors=None`` leaves the ``mirrors`` argument at its default."""
    notes, repo, formatter = scratch_vault
    extra: dict[str, Any] = {}
    if mirrors is not None:
        roots = {key: None if value is None else str(value) for key, value in mirrors.items()}
        extra["mirrors"] = build_mirror_roots(roots)
    if path_daily is not None:
        extra["path_daily"] = path_daily
    return CommandCreateNote(
        params=params,
        path_zettelkasten=notes,
        repo=repo,
        templates={"article": ArticleTemplate()},
        hook_runner=None,
        formatter=formatter,
        mirror_articles_root=mirror_articles_root,
        **extra,
    )
