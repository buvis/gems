"""The read-only migration plan: backmatter parsing, link decoding, line rewrites and build_plan."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
from bim.commands.migrate_articles.plan import (
    LinkEdit,
    SourceState,
    article_lines,
    build_plan,
    link_target,
    rewrite_lines,
)

from tests.tools.bim.create_note_helpers import git
from tests.tools.bim.migrate_articles_helpers import (
    ALPHA,
    DELTA,
    EPSILON,
    FULL_ORIGINALS,
    MONTH_A,
    NOT_REPOINTED,
    NOT_REPOINTED_REASON,
    Full,
    build_full,
    commit_only,
    file_url,
    kept,
    make_scratch,
    make_simple,
    note_text,
    removed,
    run,
    sha256,
    snapshot,
    write_file,
)

READ_ONLY_GIT = {"rev-parse", "ls-files", "status", "check-ignore", "cat-file"}


@pytest.fixture
def full(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Full:
    return build_full(monkeypatch, tmp_path)


def _subcommand(argv: list[str]) -> str:
    index = 1
    while argv[index].startswith("-"):
        index += 2 if argv[index] in {"-C", "-c"} else 1
    return argv[index]


class TestArticleLines:
    def test_returns_only_backmatter_article_lines_with_trimmed_values(self) -> None:
        text = (
            "---\ntitle: t\n---\n\n# t\n\n- article:: body-value\n\n---\n\n"
            "- source:: x\n- article:: first\n- article::second\t \n- articles:: near\n"
            "  - article:: indented\n- article: single\n- article:: [T](file:///a%20b.md)\n"
        )

        assert article_lines(text) == [(12, "first"), (13, "second"), (17, "[T](file:///a%20b.md)")]

    @pytest.mark.parametrize(
        "text",
        [
            "",
            "---\ntitle: t\n---\n\n# t\n",
            "---\ntitle: t\n---\n\n# t\n\n- article:: file:///body.md\n",
        ],
        ids=["empty", "front-matter-only", "body-line-without-backmatter"],
    )
    def test_returns_nothing_without_backmatter(self, text: str) -> None:
        assert article_lines(text) == []

    def test_last_separator_starts_the_backmatter(self) -> None:
        text = "---\ntitle: t\n---\n\n- article:: early\n---\n- article:: middle\n---\n- article:: late\n"

        assert article_lines(text) == [(9, "late")]

    def test_crlf_note_has_backmatter_and_values_without_carriage_returns(self) -> None:
        assert article_lines("---\r\nt: x\r\n---\r\n\r\n---\r\n- article:: v\r\n") == [(6, "v")]


class TestLinkTarget:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("[Big News](file:///a%20b/Big%20News.md)", Path("/a b/Big News.md")),
            ("file:///x/What%20is%20%5Bx%5D%3F.md", Path("/x/What is [x]?.md")),
            ("Title [t](file:///y/z.pdf)", Path("/y/z.pdf")),
            ("file://~/Documents/a%20b.md", Path("~/Documents/a b.md")),
        ],
        ids=["markdown", "bare", "markdown-at-end", "tilde"],
    )
    def test_decodes_markdown_and_bare_file_links(self, value: str, expected: Path) -> None:
        assert link_target(value) == expected

    @pytest.mark.parametrize(
        "value",
        [
            "https://example.com/a.md",
            "[t](https://example.com/a.md)",
            "mirror:git/articles/2025/20251100/a.md",
            "/abs/path/a.md",
            "[t](file:///a.md) trailing",
            "",
        ],
        ids=["https", "markdown-https", "mirror", "bare-path", "markdown-not-at-end", "empty"],
    )
    def test_returns_none_for_values_that_are_not_file_links(self, value: str) -> None:
        assert link_target(value) is None


class TestRewriteLines:
    def test_replaces_only_the_edited_lines_and_keeps_every_other_byte(self) -> None:
        data = "café\n- article:: old one\nthree\n- article:: old two".encode()
        edits = [
            LinkEdit(line=4, old="- article:: old two", new="- article:: mirror:git/b.md", source=Path("/l/b.md")),
            LinkEdit(line=2, old="- article:: old one", new="- article:: mirror:git/a.md", source=Path("/l/a.md")),
        ]

        result = rewrite_lines(data, edits)

        assert result == "café\n- article:: mirror:git/a.md\nthree\n- article:: mirror:git/b.md".encode()

    def test_keeps_crlf_line_endings(self) -> None:
        data = b"a\r\n- article:: x\r\nb\r\n"
        edit = LinkEdit(line=2, old="- article:: x", new="- article:: mirror:git/y.md", source=Path("/l/y.md"))

        assert rewrite_lines(data, [edit]) == b"a\r\n- article:: mirror:git/y.md\r\nb\r\n"

    def test_no_edits_returns_the_same_bytes(self) -> None:
        data = b"one\n- article:: file:///a.md\n"

        assert rewrite_lines(data, []) == data

    def test_raises_when_an_edit_does_not_match_the_line_it_names(self) -> None:
        data = b"one\n- article:: file:///a.md\n"
        edit = LinkEdit(
            line=2, old="- article:: file:///b.md", new="- article:: mirror:git/b.md", source=Path("/l/b.md")
        )

        with pytest.raises(ValueError):
            rewrite_lines(data, [edit])


class TestBuildPlanOnFullFixture:
    def test_plans_every_regular_original_as_copy_with_destination_citation_and_hash(self, full: Full) -> None:
        s = full.scratch

        plan = build_plan(s.services())

        assert plan.legacy_in_git is False
        assert plan.mirror_root == s.mirror
        assert {(p.source, p.destination, str(p.citation), p.sha256, p.state) for p in plan.sources} == {
            (s.original(rel), s.destination(rel), s.citation(rel), sha256(data), SourceState.COPY)
            for rel, data in FULL_ORIGINALS.items()
        }

    def test_plans_link_edits_only_for_backmatter_file_links_of_clean_tracked_notes(self, full: Full) -> None:
        s = full.scratch
        names = {name for name, _line, _old, _rel in full.repoints}

        plan = build_plan(s.services())

        notes = {n.note: n for n in plan.notes}
        assert set(notes) == {s.note(name) for name in names}
        for name in names:
            assert notes[s.note(name)].sha256 == sha256(full.note_bytes[name])
        edits = {(n.note, e.line, e.old, e.source) for n in plan.notes for e in n.edits}
        assert edits == {(s.note(name), line, old, s.original(rel)) for name, line, old, rel in full.repoints}
        for edit in (e for n in plan.notes for e in n.edits):
            rel = edit.source.relative_to(s.legacy).as_posix()
            assert edit.new.startswith("- article:: ")
            assert s.citation(rel) in edit.new

    def test_skips_hidden_junk_symlinked_sources_and_unreadable_or_dirty_notes(self, full: Full) -> None:
        s = full.scratch

        plan = build_plan(s.services())

        reasons = {str(skip.path): skip.reason for skip in plan.skipped}
        assert reasons[str(s.original(".DS_Store"))] == "hidden file; not moved"
        assert reasons[str(s.original(f"{MONTH_A}/._Alpha.md"))] == "hidden file; not moved"
        assert reasons[str(s.original(f"{MONTH_A}/Shortcut.md"))] == "symbolic link; not moved"
        assert reasons[str(s.note("dirty.md"))] == "note has uncommitted changes"
        assert reasons[str(s.note("symlink-note.md"))] == "symbolic link; not edited"
        assert reasons[str(s.note("latin.md"))].startswith("cannot read note: ")
        assert s.original(f".trash/{MONTH_A}/Trashed.md") not in {p.source for p in plan.sources}
        assert str(s.note("md-link.md")) not in reasons
        assert str(s.original(f"{MONTH_A}/.NET internals.md")) not in reasons

    def test_lists_unmatched_links_but_not_mirror_values_or_hidden_notes(self, full: Full) -> None:
        s = full.scratch

        plan = build_plan(s.services())

        assert {(u.note, u.line, u.value, u.reason) for u in plan.unmatched} == {
            (s.note(name), line, value, reason) for name, line, value, reason in full.unmatched
        }

    def test_collects_kept_links_from_skipped_vault_notes_and_archived_notes(self, full: Full) -> None:
        s = full.scratch
        archived_reason = f"linked from an archived note: {full.archived_note}:{full.archived_line}"

        plan = build_plan(s.services())

        found = {(k.source, k.reason) for k in plan.kept_links if k.source != s.original(DELTA)}
        assert found == {(s.original(rel), NOT_REPOINTED_REASON) for rel in NOT_REPOINTED} | {
            (s.original(EPSILON), archived_reason)
        }
        by_source = {k.source: k for k in plan.kept_links}
        epsilon = by_source[s.original(EPSILON)]
        assert (epsilon.note, epsilon.line) == (full.archived_note, full.archived_line)
        gamma = by_source[s.original(NOT_REPOINTED[0])]
        assert (gamma.note, gamma.line) == (s.note("dirty.md"), 13)
        assert s.original(ALPHA) not in by_source

    def test_build_plan_runs_only_read_only_git_with_optional_locks_off_and_writes_nothing(
        self, full: Full, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        calls: list[tuple[list[str], Any]] = []
        real_run = subprocess.run

        def spy(args: Any, *rest: Any, **kwargs: Any) -> Any:
            if isinstance(args, list) and args and Path(str(args[0])).name == "git":
                calls.append(([str(arg) for arg in args], kwargs.get("env")))
            return real_run(args, *rest, **kwargs)

        before = snapshot(tmp_path)
        monkeypatch.setattr(subprocess, "run", spy)

        build_plan(full.scratch.services())

        assert snapshot(tmp_path) == before
        subs = [(_subcommand(argv), env) for argv, env in calls]
        assert {sub for sub, _env in subs} <= READ_ONLY_GIT
        assert "status" in {sub for sub, _env in subs}
        assert all((env or os.environ).get("GIT_OPTIONAL_LOCKS") == "0" for sub, env in subs if sub == "status")
        roots = {Path(argv[argv.index("-C") + 1]).resolve() for argv, _env in calls if "-C" in argv}
        assert any(root.is_relative_to(full.scratch.vault_repo) for root in roots)
        assert any(root.is_relative_to(full.scratch.mirror) for root in roots)


class TestDestinationStates:
    def test_classifies_absent_untracked_staged_and_committed_destinations(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        rels = {name: f"{MONTH_A}/{name}.md" for name in ("A", "B", "C", "D", "E", "F", "G")}
        s = make_simple(monkeypatch, tmp_path, tuple(rels.values()))
        data = {name: s.original(rel).read_bytes() for name, rel in rels.items()}
        dest = {name: s.destination(rel) for name, rel in rels.items()}
        write_file(dest["D"], data["D"])
        write_file(dest["E"], b"different bytes\n")
        write_file(dest["F"], b"older committed bytes\n")
        ignore = write_file(s.mirror / ".gitignore", f"articles/{rels['G']}\n")
        commit_only(s.mirror, dest["D"], dest["E"], dest["F"], ignore)
        write_file(dest["F"], data["F"])
        write_file(dest["C"], data["C"])
        git(s.mirror, "add", "--", str(dest["C"].relative_to(s.mirror)))
        write_file(dest["B"], data["B"])

        plan = build_plan(s.services())

        states = {p.source: p.state for p in plan.sources}
        assert states == {
            s.original(rels["A"]): SourceState.COPY,
            s.original(rels["B"]): SourceState.ADOPT,
            s.original(rels["C"]): SourceState.ADOPT,
            s.original(rels["D"]): SourceState.PRESENT,
        }
        reasons = {skip.path: skip.reason for skip in plan.skipped}
        assert reasons[s.original(rels["E"])] == f"destination exists with different content: {dest['E']}"
        assert reasons[s.original(rels["F"])] == f"destination has uncommitted changes: {dest['F']}"
        assert reasons[s.original(rels["G"])] == "destination is ignored by git"


class TestHiddenDirectories:
    def test_hidden_directory_is_one_skip_and_nothing_inside_it_is_listed_or_planned(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        trash = f".trash/{MONTH_A}"
        originals = {
            ALPHA: b"# Alpha\n",
            f"{trash}/Trashed.md": b"# Trashed\n",
            f"{trash}/Second.md": b"# Second\n",
            ".trash/deep/er/Third.md": b"# Third\n",
            ".trashcan.md": b"# near miss, a regular dot-leading file\n",
            f"{MONTH_A}/._Alpha.md": b"fork",
            ".DS_Store": b"junk",
        }
        s = make_scratch(monkeypatch, tmp_path, originals, {})

        plan = build_plan(s.services())

        reasons = {str(skip.path): skip.reason for skip in plan.skipped}
        hidden = s.original(".trash")
        assert reasons[str(hidden)] == "hidden directory; not moved"
        assert [skip.path for skip in plan.skipped if skip.reason == "hidden directory; not moved"] == [hidden]
        assert not [skip for skip in plan.skipped if hidden in skip.path.parents]
        assert not [p for p in plan.sources if hidden in p.source.parents]
        assert reasons[str(s.original(".DS_Store"))] == "hidden file; not moved"
        assert reasons[str(s.original(f"{MONTH_A}/._Alpha.md"))] == "hidden file; not moved"
        assert str(s.original(".trashcan.md")) not in reasons
        assert {p.source for p in plan.sources} == {s.original(ALPHA), s.original(".trashcan.md")}

    def test_full_fixture_hidden_directory_skips_once_while_dot_file_still_migrates(self, full: Full) -> None:
        s = full.scratch

        plan = build_plan(s.services())

        hidden = s.original(".trash")
        assert [skip.reason for skip in plan.skipped if skip.path == hidden] == ["hidden directory; not moved"]
        assert not [skip for skip in plan.skipped if hidden in skip.path.parents]
        assert s.original(f"{MONTH_A}/.NET internals.md") in {p.source for p in plan.sources}


class TestLinkScope:
    def test_archive_scan_skips_hidden_parts_and_the_legacy_subtree(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        docs = tmp_path / "docs"
        legacy = docs / "articles"
        rels = {name: f"{MONTH_A}/{name}.md" for name in ("Alpha", "Beta", "Gamma", "Delta")}
        originals = {rel: f"# {name}\n".encode() for name, rel in rels.items()}
        originals[rels["Alpha"]] = note_text("Alpha", [file_url(legacy / rels["Beta"])]).encode()
        s = make_scratch(monkeypatch, tmp_path, originals, {}, legacy=legacy)
        note = write_file(docs / "notes" / "a.md", note_text("A", [file_url(legacy / rels["Gamma"])]))
        write_file(docs / ".trash" / "b.md", note_text("B", [file_url(legacy / rels["Delta"])]))

        with_archive = build_plan(s.services(archive=docs.resolve()))
        without_archive = build_plan(s.services(archive=None))

        assert [(k.source, k.note, k.line, k.reason) for k in with_archive.kept_links] == [
            (s.original(rels["Gamma"]), note, 13, f"linked from an archived note: {note}:13")
        ]
        assert without_archive.kept_links == ()

    def test_matches_a_tilde_link_through_the_current_home(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        legacy = tmp_path / "home" / "Documents" / "articles"
        tilde = f"[Alpha](file://~/Documents/articles/{MONTH_A}/Alpha.md)"
        notes = {"tilde.md": note_text("Tilde", [tilde])}
        s = make_scratch(monkeypatch, tmp_path, {ALPHA: b"# Alpha\n"}, notes, legacy=legacy)

        at_home = build_plan(s.services())
        monkeypatch.setenv("HOME", str(tmp_path / "elsewhere"))
        elsewhere = build_plan(s.services())

        assert [(e.line, e.old, e.source) for n in at_home.notes for e in n.edits] == [
            (13, f"- article:: {tilde}", s.original(ALPHA))
        ]
        assert at_home.unmatched == ()
        assert elsewhere.notes == ()
        assert [(u.note, u.line, u.value, u.reason) for u in elsewhere.unmatched] == [
            (s.note("tilde.md"), 13, tilde, "no original at this path in the legacy archive")
        ]

    def test_crlf_note_is_repointed_and_keeps_crlf_line_endings(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        legacy = tmp_path / "legacy"
        old = f"- article:: {file_url(legacy / ALPHA)}"
        data = note_text("Crlf", [file_url(legacy / ALPHA)]).replace("\n", "\r\n").encode()
        s = make_scratch(monkeypatch, tmp_path, {ALPHA: b"# Alpha\n"}, {"crlf.md": data}, legacy=legacy)

        result = run(s.services())

        after = s.note("crlf.md").read_bytes()
        before_lines, after_lines = data.split(b"\r\n"), after.split(b"\r\n")
        assert result.success, result.error
        assert after.count(b"\n") == after.count(b"\r\n") == data.count(b"\r\n")
        assert len(after_lines) == len(before_lines)
        changed = [i + 1 for i, (a, b) in enumerate(zip(before_lines, after_lines, strict=True)) if a != b]
        assert changed == [13]
        assert after_lines[12].startswith(b"- article:: ")
        assert s.citation(ALPHA).encode() in after_lines[12]
        assert [(str(i["note"]), i["line"], i["old"]) for i in result.metadata["repointed"]] == [
            (str(s.note("crlf.md")), 13, old)
        ]
        assert removed(result) == {str(s.original(ALPHA))}

    def test_gitignored_untracked_note_is_skipped_and_keeps_its_original(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        alpha, beta = f"{MONTH_A}/Alpha.md", f"{MONTH_A}/Beta.md"
        s = make_simple(monkeypatch, tmp_path, (alpha, beta))
        commit_only(s.vault_repo, write_file(s.vault_repo / ".gitignore", "zettelkasten/ignored/\n"))
        ignored = write_file(s.note("ignored/i-note.md"), note_text("Ignored", [file_url(s.original(alpha))]))
        ignored_bytes = ignored.read_bytes()

        plan = build_plan(s.services())
        result = run(s.services())

        assert {skip.path: skip.reason for skip in plan.skipped}[ignored] == "note is not tracked"
        assert {(k.source, k.note, k.line, k.reason) for k in plan.kept_links} == {
            (s.original(alpha), ignored, 13, NOT_REPOINTED_REASON)
        }
        assert result.success, result.error
        assert kept(result) == {str(s.original(alpha)): NOT_REPOINTED_REASON}
        assert removed(result) == {str(s.original(beta))}
        assert ignored.read_bytes() == ignored_bytes
