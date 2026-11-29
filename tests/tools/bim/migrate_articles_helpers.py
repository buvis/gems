"""Scratch trees for the migrate-articles tests: legacy archive, vault repo, mirror repo and path_archive.

Every repository is a ``git init`` under ``tmp_path``; nothing here touches the checkout or a real vault.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from bim.commands.migrate_articles import migrate_articles as command_module, plan as plan_module
from bim.shared.mirrors import build_mirror_roots

from tests.tools.bim.create_note_helpers import create_symlink, git, git_repo, isolated_env

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    import pytest
    from buvis.pybase.result import CommandResult

EXPORTER_FOLDERS = ("clippings", "pocket", "readwise", "readwise-unofficial")
MONTH_A = "2025/20251100"
MONTH_B = "2025/20251200"
NOTES_DIR = "zettelkasten"
MIRROR_STAGED = "staged.txt"
VAULT_STAGED = f"{NOTES_DIR}/staged-note.md"


@dataclass(frozen=True)
class Scratch:
    root: Path
    legacy: Path
    vault_repo: Path
    vault: Path
    mirror: Path
    archive: Path
    mirror_name: str = "git"

    def original(self, rel: str) -> Path:
        return self.legacy / rel

    def destination(self, rel: str) -> Path:
        return self.mirror / "articles" / rel

    def citation(self, rel: str) -> str:
        return f"mirror:{self.mirror_name}/articles/{rel}"

    def note(self, name: str) -> Path:
        return self.vault / name

    def services(self, **overrides: Any) -> plan_module.MigrateArticlesServices:
        values: dict[str, Any] = {
            "legacy_root": self.legacy,
            "zettelkasten": self.vault,
            "archive": self.archive,
            "mirrors": build_mirror_roots({self.mirror_name: str(self.mirror)}),
            "mirror_name": self.mirror_name,
        }
        values.update(overrides)
        return plan_module.MigrateArticlesServices(**values)


def file_url(path: Path) -> str:
    """A ``file://`` URL with the path URL-quoted, the form the old article archive wrote."""
    return "file://" + quote(str(path))


def note_text(title: str, links: Sequence[str], *, body: str = "Body text.") -> str:
    """A vault note: front matter, body, a ``---`` separator, then backmatter with one ``- article::`` per link."""
    lines = ["---", f"title: {title}", "type: note", "---", "", f"# {title}", "", body, "", "---", ""]
    lines.append("- source:: scratch")
    lines.extend(f"- article:: {link}" for link in links)
    lines.append("- reviewed:: no")
    return "\n".join(lines) + "\n"


def line_of(text: str | bytes, line: str) -> int:
    """The 1-based number of the LAST line equal to ``line``."""
    decoded = text.decode("utf-8", "surrogateescape") if isinstance(text, bytes) else text
    numbers = [index + 1 for index, value in enumerate(decoded.split("\n")) if value == line]
    assert numbers, f"fixture line not found: {line!r}"
    return numbers[-1]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(path: Path, data: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)


def make_scratch(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    originals: Mapping[str, bytes],
    notes: Mapping[str, str | bytes],
    *,
    archived: Mapping[str, str] | None = None,
    note_links: Mapping[str, Path] | None = None,
    legacy: Path | None = None,
    mirror_name: str = "git",
) -> Scratch:
    """Build the four trees, commit the vault notes and exporter folders, then stage one unrelated change per repo."""
    isolated_env(monkeypatch, tmp_path)
    mirror = git_repo(tmp_path / "mirrors" / mirror_name)
    for folder in EXPORTER_FOLDERS:
        _write(mirror / folder / "item.md", f"exporter {folder}\n")
    git(mirror, "add", "-A")
    git(mirror, "commit", "-q", "-m", "exporter fixture")
    vault_repo = git_repo(tmp_path / "vault-repo")
    vault = vault_repo / NOTES_DIR
    _write(vault / "unrelated.md", "# Unrelated\n\nNo link here.\n")
    for name, data in notes.items():
        _write(vault / name, data)
    for name, target in (note_links or {}).items():
        create_symlink(vault / name, target)
    git(vault_repo, "add", "-A")
    git(vault_repo, "commit", "-q", "-m", "vault fixture")
    legacy_root = legacy or tmp_path / "legacy"
    legacy_root.mkdir(parents=True, exist_ok=True)
    for rel, data in originals.items():
        _write(legacy_root / rel, data)
    archive = tmp_path / "archive"
    archive.mkdir(exist_ok=True)
    for rel, text in (archived or {}).items():
        _write(archive / rel, text)
    _write(mirror / MIRROR_STAGED, "unrelated staged mirror change\n")
    git(mirror, "add", MIRROR_STAGED)
    _write(vault_repo / VAULT_STAGED, "# Staged\n\nunrelated staged vault change\n")
    git(vault_repo, "add", VAULT_STAGED)
    return Scratch(tmp_path, legacy_root, vault_repo, vault, mirror, archive.resolve(), mirror_name)


def simple_note_name(rel: str) -> str:
    return f"{Path(rel).stem.lower().replace(' ', '-')}-note.md"


def make_simple(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    rels: Sequence[str] = (f"{MONTH_A}/Alpha.md", f"{MONTH_A}/Beta.md", f"{MONTH_B}/Gamma.md"),
) -> Scratch:
    """One original per rel, each linked from its own clean, committed vault note."""
    legacy = tmp_path / "legacy"
    originals = {rel: f"# {Path(rel).stem}\n\noriginal of {rel}\n".encode() for rel in rels}
    notes = {simple_note_name(rel): note_text(Path(rel).stem, [file_url(legacy / rel)]) for rel in rels}
    return make_scratch(monkeypatch, tmp_path, originals, notes, legacy=legacy)


ALPHA = f"{MONTH_A}/Alpha.md"
DOTNET = f"{MONTH_A}/.NET internals.md"
DATA = f"{MONTH_A}/data.pdf"
BETA = f"{MONTH_B}/Beta [bracket].md"
GAMMA = f"{MONTH_B}/Gamma.md"  # linked from a dirty note
DELTA = f"{MONTH_B}/Delta.md"  # an unmatched link from another host ends in its suffix (NB10)
EPSILON = f"{MONTH_B}/Epsilon.md"  # linked from an archived note
ZETA = f"{MONTH_B}/Zeta.md"  # linked from a symlinked note
ETA = f"{MONTH_B}/Eta.md"  # linked from an undecodable note
THETA = f"{MONTH_B}/Theta.md"  # linked from an untracked note
FULL_ORIGINALS = {
    ALPHA: b"# Alpha\n\nfirst original\n",
    DOTNET: b"# .NET internals\n\ndot-leading title\n",
    DATA: b"%PDF-1.4\n\x00\xff\xfe binary original\n",
    BETA: b"# Beta [bracket]\n\nbracket title\n",
    GAMMA: b"# Gamma\n",
    DELTA: b"# Delta\n",
    EPSILON: b"# Epsilon\n",
    ZETA: b"# Zeta\n",
    ETA: b"# Eta\n",
    THETA: b"# Theta\n",
}
FULL_JUNK = {
    ".DS_Store": b"\x00\x01finder junk",
    f"{MONTH_A}/._Alpha.md": b"resource fork junk",
    f".trash/{MONTH_A}/Trashed.md": b"# Trashed\n",
}
LINKED_DIR = "2025/linked"  # a symlink to a directory outside the legacy archive
OUTSIDE_FILE = "outside-dir/Outside.md"  # under tmp_path; the file LINKED_DIR exposes
FULL_REMOVED = (ALPHA, DOTNET, DATA, BETA)
NOT_REPOINTED = (GAMMA, ZETA, ETA, THETA)
NOT_REPOINTED_REASON = "a note that links to it was not repointed"
OTHER_HOST_URL = "file:///Users/someone/Documents/articles/" + quote(DELTA)


@dataclass(frozen=True)
class Full:
    """The design's full fixture plus what the tests need to know about it."""

    scratch: Scratch
    note_bytes: dict[str, bytes]  # every vault note by name, as left on disk before the run
    repoints: tuple[tuple[str, int, str, str], ...]  # (note name, 1-based line, old line, source rel)
    unmatched: tuple[tuple[str, int, str, str], ...]  # (note name, line, value, reason)
    archived_note: Path
    archived_line: int


def _full_notes(legacy: Path) -> dict[str, str | bytes]:
    def url(rel: str) -> str:
        return file_url(legacy / rel)

    latin = note_text("Latin", [url(ETA)], body="Body text.").encode().replace(b"Body text.", b"caf\xe9 au lait")
    return {
        "md-link.md": note_text("Md link", [f"[Beta]({url(BETA)})", f"[Data]({url(DATA)})"]),
        "bare-link.md": note_text("Bare link", [url(DOTNET)]),
        "nested/body-line.md": note_text("Body line", [url(ALPHA)], body=f"- article:: {url(ALPHA)}"),
        "dirty.md": note_text("Dirty", [url(GAMMA)]),
        "latin.md": latin,
        "missing.md": note_text("Missing", [url(f"{MONTH_B}/Alpha.md"), url(f"{ALPHA}.old")]),
        "other-host.md": note_text("Other host", [OTHER_HOST_URL]),
        "web-link.md": note_text("Web", ["https://example.com/post"]),
        "mirror.md": note_text("Mirror", ["mirror:git/articles/2024/20240100/Old.md"]),
        ".trash/old.md": note_text("Trashed", [url(ALPHA)]),
    }


def build_full(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Full:
    legacy = tmp_path / "legacy"
    outside = tmp_path / "outside" / "zeta-note.md"
    _write(outside, note_text("Zeta", [file_url(legacy / ZETA)]))
    archived_text = note_text("Archived", [file_url(legacy / EPSILON), "https://example.com/archived"])
    archived = {"old/archived.md": archived_text, ".hidden/skip.md": note_text("Hidden", [file_url(legacy / ALPHA)])}
    notes = _full_notes(legacy)
    scratch = make_scratch(
        monkeypatch,
        tmp_path,
        {**FULL_ORIGINALS, **FULL_JUNK},
        notes,
        archived=archived,
        note_links={"symlink-note.md": outside},
        legacy=legacy,
    )
    create_symlink(legacy / MONTH_A / "Shortcut.md", Path("Alpha.md"))
    _write(tmp_path / OUTSIDE_FILE, b"# Outside\n")
    create_symlink(legacy / LINKED_DIR, (tmp_path / OUTSIDE_FILE).parent)
    dirty = scratch.note("dirty.md")
    dirty.write_text(dirty.read_text().replace("Body text.", "Body text, edited locally."))
    scratch.note("untracked.md").write_text(note_text("Untracked", [file_url(legacy / THETA)]))
    names = [*notes, "untracked.md", "symlink-note.md", "unrelated.md"]
    note_bytes = {name: scratch.note(name).read_bytes() for name in names}

    def at(name: str, rel: str, wrapper: str = "{}") -> tuple[str, int, str, str]:
        line = "- article:: " + wrapper.format(file_url(legacy / rel))
        return (name, line_of(note_bytes[name], line), line, rel)

    repoints = (
        at("md-link.md", BETA, "[Beta]({})"),
        at("md-link.md", DATA, "[Data]({})"),
        at("bare-link.md", DOTNET),
        at("nested/body-line.md", ALPHA),
    )

    def unmatched_at(name: str, value: str, reason: str) -> tuple[str, int, str, str]:
        return (name, line_of(note_bytes[name], f"- article:: {value}"), value, reason)

    no_original = "no original at this path in the legacy archive"
    unmatched = (
        unmatched_at("missing.md", file_url(legacy / MONTH_B / "Alpha.md"), no_original),
        unmatched_at("missing.md", file_url(legacy / f"{ALPHA}.old"), no_original),
        unmatched_at("other-host.md", OTHER_HOST_URL, no_original),
        unmatched_at("web-link.md", "https://example.com/post", "not a file:// link"),
    )
    archived_line = line_of(archived_text, f"- article:: {file_url(legacy / EPSILON)}")
    return Full(scratch, note_bytes, repoints, unmatched, scratch.archive / "old" / "archived.md", archived_line)


def run(services: plan_module.MigrateArticlesServices, *, dry_run: bool = False) -> CommandResult:
    return command_module.CommandMigrateArticles(services, dry_run=dry_run).execute()


def snapshot(root: Path) -> dict[str, tuple[str, str]]:
    """Every path under ``root`` (``.git`` included) with its type and content hash or link target."""
    entries: dict[str, tuple[str, str]] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            entries[rel] = ("link", os.readlink(path))
        elif path.is_dir():
            entries[rel] = ("dir", "")
        elif path.is_file():
            entries[rel] = ("file", sha256(path.read_bytes()))
        else:
            entries[rel] = ("other", "")
    return entries


def commit_count(repo: Path) -> int:
    return int(git(repo, "rev-list", "--count", "HEAD").stdout.strip())


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def head_files(repo: Path) -> set[str]:
    """Top-relative paths the HEAD commit touched."""
    out = git(repo, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-z", "HEAD").stdout
    return {name for name in out.split("\0") if name}


def staged(repo: Path) -> set[str]:
    out = git(repo, "diff", "--cached", "--name-only", "-z").stdout
    return {name for name in out.split("\0") if name}


def head_author(repo: Path) -> str:
    return git(repo, "log", "-1", "--format=%an <%ae>").stdout.strip()


def head_message(repo: Path) -> str:
    return git(repo, "log", "-1", "--format=%B").stdout.strip()


def write_file(path: Path, data: str | bytes) -> Path:
    _write(path, data)
    return path


def commit_only(repo: Path, *paths: Path) -> None:
    """Add and commit exactly ``paths``; any other staged change stays staged."""
    specs = [f":(literal){path.relative_to(repo)}" for path in paths]
    git(repo, "add", "--", *specs)
    git(repo, "commit", "-q", "-m", "owner change", "--", *specs)


def install_failing_hook(repo: Path) -> Path:
    """A pre-commit hook that always refuses; return its path so a test can remove it."""
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text("#!/bin/sh\necho 'hook refused the commit' >&2\nexit 1\n")
    hook.chmod(0o755)
    return hook


def wrap_build_plan(monkeypatch: pytest.MonkeyPatch, after: Callable[[plan_module.MigrationPlan], None]) -> None:
    """Run ``after(plan)`` between planning and execution, to drift a premise the plan already checked."""
    real = plan_module.build_plan

    def wrapped(services: plan_module.MigrateArticlesServices) -> plan_module.MigrationPlan:
        result = real(services)
        after(result)
        return result

    monkeypatch.setattr(plan_module, "build_plan", wrapped)
    monkeypatch.setattr(command_module, "build_plan", wrapped, raising=False)


def kept(result: CommandResult) -> dict[str, str]:
    return {str(item["source"]): item["reason"] for item in result.metadata["kept"]}


def skipped(result: CommandResult) -> dict[str, str]:
    return {str(item["path"]): item["reason"] for item in result.metadata["skipped"]}


def removed(result: CommandResult) -> set[str]:
    return {str(path) for path in result.metadata["removed"]}


def moved_sources(result: CommandResult, key: str = "moved") -> set[str]:
    return {str(item["source"]) for item in result.metadata[key]}
