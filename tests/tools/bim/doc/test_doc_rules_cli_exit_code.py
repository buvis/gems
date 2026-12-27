"""Exit-code contract for ``bim doc rules``'s terminal ``console.report_result``
calls: ``list`` (~line 43) and ``backtest`` (~line 151). ``validate`` and
``test`` call ``console.panic`` directly, never ``console.report_result``;
for them the contract is that the error text is printed literally.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from bim.cli import cli
from bim.commands.doc.shared.settings_models import DocPaths, DocSettings
from bim.settings import BimSettings
from buvis.pybase.result import CommandResult
from click.testing import CliRunner


def _bim_settings_with_doc(tmp_path: Path) -> BimSettings:
    doc_settings = DocSettings(
        paths=DocPaths.model_validate(
            {
                "business_root": str(tmp_path / "Business"),
                "vault_root": str(tmp_path / "Vault"),
                "state_dir": str(tmp_path / "state"),
                "issuers_file": str(tmp_path / "issuers.yml"),
            }
        ),
    )
    return BimSettings(
        path_zettelkasten=str(tmp_path / "zk"),
        path_archive=str(tmp_path / "archive"),
        doc=doc_settings,
    )


class TestDocRulesListExitCode:
    def test_exits_nonzero_when_result_fails(self, runner: CliRunner, tmp_path: Path) -> None:
        settings = _bim_settings_with_doc(tmp_path)
        fake_result = CommandResult(success=False, error="list failed: malformed issuers.yml")

        with (
            patch("bim.doc_rules_cli.get_settings", return_value=settings),
            patch("bim.dependencies.get_issuer_registry", return_value=MagicMock(registry=MagicMock())),
            patch(
                "bim.commands.doc.rules.list.CommandRulesList",
                return_value=SimpleNamespace(run=lambda *_a, **_k: fake_result),
            ),
        ):
            result = runner.invoke(cli, ["doc", "rules", "list"], catch_exceptions=False)

        assert result.exit_code != 0
        assert "list failed: malformed issuers.yml" in result.output

    def test_exits_zero_when_result_succeeds(self, runner: CliRunner, tmp_path: Path) -> None:
        settings = _bim_settings_with_doc(tmp_path)
        fake_result = CommandResult(success=True, output="cez-as: 2 rules\neon-cz: 1 rule")

        with (
            patch("bim.doc_rules_cli.get_settings", return_value=settings),
            patch("bim.dependencies.get_issuer_registry", return_value=MagicMock(registry=MagicMock())),
            patch(
                "bim.commands.doc.rules.list.CommandRulesList",
                return_value=SimpleNamespace(run=lambda *_a, **_k: fake_result),
            ),
        ):
            result = runner.invoke(cli, ["doc", "rules", "list"], catch_exceptions=False)

        assert result.exit_code == 0


class TestDocRulesBacktestExitCode:
    def test_exits_nonzero_when_result_fails(self, runner: CliRunner, tmp_path: Path) -> None:
        settings = _bim_settings_with_doc(tmp_path)
        fake_result = CommandResult(success=False, error="backtest failed: unreadable archive")

        with (
            patch("bim.doc_rules_cli.get_settings", return_value=settings),
            patch("bim.dependencies.get_issuer_registry", return_value=MagicMock(registry=MagicMock())),
            patch("bim.dependencies.get_ocr_runner", return_value=MagicMock()),
            patch(
                "bim.commands.doc.rules.backtest.CommandRulesBacktest",
                return_value=SimpleNamespace(run=lambda *_a, **_k: fake_result),
            ),
        ):
            result = runner.invoke(cli, ["doc", "rules", "backtest"], catch_exceptions=False)

        assert result.exit_code != 0
        assert "backtest failed: unreadable archive" in result.output

    def test_exits_zero_when_result_succeeds(self, runner: CliRunner, tmp_path: Path) -> None:
        settings = _bim_settings_with_doc(tmp_path)
        fake_result = CommandResult(success=True, output="cez-fingerprint: 3 matches")

        with (
            patch("bim.doc_rules_cli.get_settings", return_value=settings),
            patch("bim.dependencies.get_issuer_registry", return_value=MagicMock(registry=MagicMock())),
            patch("bim.dependencies.get_ocr_runner", return_value=MagicMock()),
            patch(
                "bim.commands.doc.rules.backtest.CommandRulesBacktest",
                return_value=SimpleNamespace(run=lambda *_a, **_k: fake_result),
            ),
        ):
            result = runner.invoke(cli, ["doc", "rules", "backtest"], catch_exceptions=False)

        assert result.exit_code == 0


class TestDocRulesPanicTextIsLiteral:
    """Square brackets in an error are text to show, not console markup."""

    @pytest.mark.parametrize("token", ["[unclosed", "[dangling"])
    def test_validate_shows_the_bracketed_part_of_a_yaml_error(
        self, runner: CliRunner, tmp_path: Path, token: str
    ) -> None:
        settings = _bim_settings_with_doc(tmp_path)
        (tmp_path / "issuers.yml").write_text(f"issuers: {token}")

        with patch("bim.doc_rules_cli.get_settings", return_value=settings):
            result = runner.invoke(cli, ["doc", "rules", "validate"], catch_exceptions=False)

        output = result.output.replace("\n", "")
        assert result.exit_code == 1
        assert token in output
        assert "']'" in output
        assert output.count("✘") == 1

    @pytest.mark.parametrize(
        ("error", "expected"),
        [
            ("clause [amount] did not match", "clause [amount] did not match"),
            ("[bold]iban[/bold] and [date] failed", "[bold]iban[/bold] and [date] failed"),
            ("stray [/total] tag", "stray [/total] tag"),
            (None, "rule test failed"),
            ("", "rule test failed"),
        ],
        ids=["one-bracket", "several-tags", "closing-tag", "no-error", "empty-error"],
    )
    def test_rules_test_shows_square_brackets_in_the_failure_body(
        self, runner: CliRunner, tmp_path: Path, error: str | None, expected: str
    ) -> None:
        settings = _bim_settings_with_doc(tmp_path)
        pdf = tmp_path / "input.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        fake_result = CommandResult(success=False, error=error)

        with (
            patch("bim.doc_rules_cli.get_settings", return_value=settings),
            patch("bim.dependencies.get_issuer_registry", return_value=MagicMock(registry=MagicMock())),
            patch("bim.dependencies.get_ocr_runner", return_value=MagicMock()),
            patch(
                "bim.commands.doc.rules.test.CommandRulesTest",
                return_value=SimpleNamespace(run=lambda *_a, **_k: fake_result),
            ),
        ):
            result = runner.invoke(cli, ["doc", "rules", "test", "probe", "--pdf", str(pdf)], catch_exceptions=False)

        output = result.output.replace("\n", "")
        assert result.exit_code == 1
        assert expected in output
        assert output.count("✘") == 1


class TestDocRulesMatchTextIsLiteral:
    """A matching rule's regexes are text to show, not console markup."""

    @pytest.mark.parametrize(
        "text",
        [
            r"regex \d{2}[/.-]\d{2} ref [a-z0-9]+",
            "clause [bold]iban[/bold] matched\nstray [/total] tag",
        ],
        ids=["regexes", "tags-on-two-lines"],
    )
    def test_rules_test_match_exits_zero_and_prints_the_output_in_full(
        self, runner: CliRunner, tmp_path: Path, text: str
    ) -> None:
        settings = _bim_settings_with_doc(tmp_path)
        pdf = tmp_path / "input.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        fake_result = CommandResult(success=True, output=text)

        with (
            patch("bim.doc_rules_cli.get_settings", return_value=settings),
            patch("bim.dependencies.get_issuer_registry", return_value=MagicMock(registry=MagicMock())),
            patch("bim.dependencies.get_ocr_runner", return_value=MagicMock()),
            patch(
                "bim.commands.doc.rules.test.CommandRulesTest",
                return_value=SimpleNamespace(run=lambda *_a, **_k: fake_result),
            ),
        ):
            result = runner.invoke(cli, ["doc", "rules", "test", "probe", "--pdf", str(pdf)])

        assert result.exit_code == 0, repr(result.exception)
        assert text.replace("\n", "") in result.output.replace("\n", "")


class TestUnusableIssuersFile:
    """A missing, malformed or empty issuers.yml is a console error, never a traceback."""

    @pytest.mark.parametrize(
        "command",
        [
            ["rules", "list"],
            ["rules", "backtest"],
            ["ingest", "input.pdf"],
            ["promote", "input.pdf"],
            ["triage", "--approve", "input.pdf"],
            ["rules", "test", "probe", "--pdf", "input.pdf"],
        ],
    )
    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            (None, "issuers file not found"),
            ("issuers: [unclosed", "cannot load issuers file"),
            ("", "cannot load issuers file"),
            ("version: 1\nissuers: {acme: 5}\n", "cannot load issuers file"),
            ("issuers: {}\n", "cannot load issuers file"),
        ],
        ids=["missing", "malformed", "empty", "wrong-shape", "no-version"],
    )
    def test_rules_command_reports_it_through_the_console(
        self,
        runner: CliRunner,
        tmp_path: Path,
        command: list[str],
        content: str | None,
        expected: str,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        settings = _bim_settings_with_doc(tmp_path)
        monkeypatch.chdir(tmp_path)
        (tmp_path / "input.pdf").write_bytes(b"%PDF-1.4")
        if content is not None:
            (tmp_path / "issuers.yml").write_text(content)

        with (
            patch("bim.doc_rules_cli.get_settings", return_value=settings),
            patch("bim.doc_cli.get_settings", return_value=settings),
            patch("bim.dependencies.get_health_checker", return_value=lambda _s: None),
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
            patch("bim.dependencies.get_state_db", return_value=MagicMock()),
            patch("bim.dependencies.get_classifier", return_value=MagicMock()),
            patch("bim.dependencies.get_extractor", return_value=MagicMock()),
            patch("bim.dependencies.get_ocr_runner", return_value=MagicMock()),
        ):
            result = runner.invoke(cli, ["doc", *command], catch_exceptions=False)

        assert result.exit_code == 1
        assert isinstance(result.exception, SystemExit)
        assert result.output.count(expected) == 1
        assert result.output.count("✘") == 1
        assert "Traceback" not in result.output
        assert "issuers.yml" in result.output.replace("\n", "")

    def test_missing_doc_section_message_names_the_section(self, runner: CliRunner, tmp_path: Path) -> None:
        settings = BimSettings(path_zettelkasten=str(tmp_path / "zk"), path_archive=str(tmp_path / "archive"))

        with patch("bim.doc_rules_cli.get_settings", return_value=settings):
            result = runner.invoke(cli, ["doc", "rules", "list"])

        assert result.exit_code == 1
        assert "`doc` section missing in bim config" in result.output
