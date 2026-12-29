from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from bim.commands.create_note.create_note import CommandCreateNote
from bim.params.create_note import CreateNoteParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.template_loader import discover_templates
from buvis.pybase.zettel.infrastructure.query.expression_engine import python_eval

from tests.tools.bim.create_note_helpers import ScratchVault

JS_BODY = "Purge site data.\n\n```javascript\nlocalStorage.clear()\n```\n"


def create(scratch_vault: ScratchVault, template: str, body: str, **answers: str) -> CommandResult:
    notes, repo, formatter = scratch_vault
    return CommandCreateNote(
        params=CreateNoteParams(
            zettel_type=template, title="Probe", daily_log=False, body=body, extra_answers=answers or None
        ),
        path_zettelkasten=notes,
        repo=repo,
        templates=discover_templates(python_eval),
        hook_runner=None,
        formatter=formatter,
    ).execute()


def frontmatter_language(result: CommandResult) -> str:
    assert result.success is True, result.error
    text = Path(result.metadata["path"]).read_text()
    return next(line for line in text.splitlines() if line.startswith("language:")).partition(":")[2].strip()


class TestSnippetLanguage:
    def test_empty_language_takes_the_one_fence_language(self, scratch_vault: ScratchVault) -> None:
        result = create(scratch_vault, "snippet", JS_BODY)
        assert frontmatter_language(result) == "javascript"
        assert result.warnings == []

    def test_same_language_in_other_case_counts_once(self, scratch_vault: ScratchVault) -> None:
        result = create(scratch_vault, "snippet", "```JS\na\n```\n\n```js\nb\n```\n")
        assert frontmatter_language(result) == "JS"
        assert result.warnings == []

    def test_language_from_fence_in_list_item(self, scratch_vault: ScratchVault) -> None:
        result = create(scratch_vault, "snippet", "1. Run it:\n\n    ```bash\n    ls\n    ```\n")
        assert frontmatter_language(result) == "bash"

    def test_given_language_wins_over_fence(self, scratch_vault: ScratchVault) -> None:
        result = create(scratch_vault, "snippet", JS_BODY, language="typescript")
        assert frontmatter_language(result) == "typescript"

    @pytest.mark.parametrize(
        ("body", "found"),
        [
            ("No code here.", "none"),
            ("```bash\nls\n```\n\n```python\nprint()\n```\n", "bash, python"),
            ("```bash\nls\n```\n\n```JS\nx\n```\n", "bash, JS"),
        ],
    )
    def test_warns_when_language_cannot_be_derived(self, scratch_vault: ScratchVault, body: str, found: str) -> None:
        result = create(scratch_vault, "snippet", body)
        assert frontmatter_language(result) in {"", "''", '""'}
        assert result.warnings == [f"language is empty: pass -a language=<lang> (code block languages: {found})"]


class TestBareFences:
    @pytest.mark.parametrize(
        ("body", "bare"),
        [
            ("```\nplain\n```\n", 1),
            ("~~~\nplain\n~~~\n\n```text\nok\n```\n\n```\nagain\n```\n", 2),
            ("````markdown\n```\nnested\n```\n````\n", 0),
            ("Inline ```code``` only.\n", 0),
            ("1. Step\n\n   ```\n   ls\n   ```\n", 1),
            ("> ```\n> quoted\n> ```\n", 1),
            ("```\nnever closed\n", 1),
            ("~~~\n```python\n~~~\n", 1),
        ],
    )
    def test_counts_code_blocks_without_language(self, scratch_vault: ScratchVault, body: str, bare: int) -> None:
        result = create(scratch_vault, "note", body)
        assert result.success is True, result.error
        expected: list[Any] = [f"{bare} code block(s) have no language after the opening fence"] if bare else []
        assert result.warnings == expected

    def test_dry_run_reports_bare_fence(self, scratch_vault: ScratchVault) -> None:
        notes, repo, formatter = scratch_vault
        result = CommandCreateNote(
            params=CreateNoteParams(
                zettel_type="note", title="Probe", daily_log=False, body="```\nx\n```", dry_run=True
            ),
            path_zettelkasten=notes,
            repo=repo,
            templates=discover_templates(python_eval),
            hook_runner=None,
            formatter=formatter,
        ).execute()
        assert result.warnings == ["1 code block(s) have no language after the opening fence"]
