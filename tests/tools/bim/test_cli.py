from __future__ import annotations

from bim.cli import SKILL_PATH, cli


class TestBimSkill:
    def test_skill_prints_bundled_skill_file_verbatim(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        assert result.output == SKILL_PATH.read_text(encoding="utf-8")
        assert result.output.startswith("---\nname: bim\n")

    def test_skill_forbids_reading_notes_without_approval(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert "must not reach your session without\nthe user's explicit approval" in result.output
        assert "Read freely" not in result.output

    def test_help_points_agents_at_skill_flag(self, runner) -> None:
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "bim --skill" in result.output

    def test_skill_requires_source_link_in_backmatter(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "Every note made from source material links its original in the backmatter" in text
        assert "`web::` for a web page, `teams::` for a Teams message, `article::` for an archived article" in text
        assert "ask the user for it before you create the note" in text
        assert "`resources/<category>/` folder and link it from the backmatter" in text

    def test_skill_forbids_sources_section_in_body(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "Never add a `Sources`, `References` or `Links` section to the body" in text
        assert 'use an inline Markdown link when the reader should go there now ("go to")' in text
        assert 'a footnote (`[^1]`) when it is further reading ("see more")' in text
        assert "not only in the body" not in text

    def test_skill_teaches_backmatter_option(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "`--backmatter key=value` (repeatable) writes `- key:: value` after a `---` rule on any template" in text
        assert "`--backmatter web=https://...` for a web page" in text
        assert "`--backmatter teams=https://...` for a Teams message" in text
        assert "The value is written as given." in text
        assert "Never hand-write the rule into `--body-file`" in text
        assert "A key the template does not ask for fails with `template '<name>' has no question '<key>'`." in text
        assert "bim edit PATH --backmatter web=https://example.com/post" in text
        assert (
            "`--backmatter` adds or replaces backmatter lines; `-s` writes frontmatter. Run them as separate calls."
            in text
        )
        assert "Backmatter: on `note`, end the `--body-file` with a line `---`" not in text
        assert "other templates have no `web` answer" not in text

    def test_skill_says_format_without_output_changes_nothing(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "`bim format PATH -o PATH`" in text
        assert "`bim format PATH` alone only prints the formatted note and changes nothing" in text
        assert (
            "With two or more notes (several paths, or a query that matches more than one) "
            "`bim format` rewrites every note in place and ignores `-o`"
        ) in text
        assert "run `bim format PATH` to normalise" not in text


class TestBimCliHelp:
    def test_help(self, runner) -> None:
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "CLI to BUVIS InfoMesh" in result.output

    def test_import_help(self, runner) -> None:
        result = runner.invoke(cli, ["import", "--help"])
        assert result.exit_code == 0
        assert "Import a note" in result.output

    def test_format_help(self, runner) -> None:
        result = runner.invoke(cli, ["format", "--help"])
        assert result.exit_code == 0
        assert "Format a note" in result.output

    def test_sync_help(self, runner) -> None:
        result = runner.invoke(cli, ["sync", "--help"])
        assert result.exit_code == 0
        assert "Synchronize note" in result.output

    def test_create_help(self, runner) -> None:
        result = runner.invoke(cli, ["create", "--help"])
        assert result.exit_code == 0
        assert "Create a new zettel" in result.output

    def test_query_help(self, runner) -> None:
        result = runner.invoke(cli, ["query", "--help"])
        assert result.exit_code == 0
        assert "Query zettels" in result.output

    def test_edit_help(self, runner) -> None:
        result = runner.invoke(cli, ["edit", "--help"])
        assert result.exit_code == 0
        assert "Edit zettel metadata" in result.output

    def test_archive_help(self, runner) -> None:
        result = runner.invoke(cli, ["archive", "--help"])
        assert result.exit_code == 0
        assert "Archive zettel" in result.output

    def test_show_help(self, runner) -> None:
        result = runner.invoke(cli, ["show", "--help"])
        assert result.exit_code == 0
        assert "Display zettel content" in result.output

    def test_delete_help(self, runner) -> None:
        result = runner.invoke(cli, ["delete", "--help"])
        assert result.exit_code == 0
        assert "Permanently delete" in result.output

    def test_serve_help(self, runner) -> None:
        result = runner.invoke(cli, ["serve", "--help"])
        assert result.exit_code == 0
        assert "Start web dashboard" in result.output

    def test_help_lists_all_subcommands(self, runner) -> None:
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        for cmd in ("import", "format", "sync", "create", "query", "edit", "archive", "show", "delete", "serve"):
            assert cmd in result.output
