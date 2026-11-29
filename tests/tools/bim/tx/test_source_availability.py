"""Tests for mirror source availability in ``bim tx validate`` (PRD 00152).

Every mirror root is a scratch directory under ``tmp_path``; the vault comes from
``conftest.py``. No test reads the private vault or a real mirror.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from bim.cli import cli
from bim.commands.tx.shared import format as tx_format
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.validator import source_availability, validate_tiromex
from bim.commands.tx.validate import CommandTxValidate
from bim.dependencies import get_mirror_roots
from bim.settings import BimSettings
from bim.shared import mirrors as mirrors_module
from bim.shared.mirrors import MirrorRoots, build_mirror_roots
from click.testing import CliRunner, Result

if TYPE_CHECKING:
    from collections.abc import Iterable

    from bim.commands.tx.shared.validator import Diagnostic

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

INDEX_ID = "20260411140000"
A_ID = "20260411145300"
B_ID = "20260412090000"
A_TITLE = "Knowledge is justified belief"
B_TITLE = "Belief needs grounds"
A_PATH = f"notes/tiromex/{A_ID}.md"
B_PATH = f"notes/tiromex/{B_ID}.md"
NOT_ON_HOST = "source-not-on-host"
MISSING = "source-missing"
ESCAPE = "source-escape"


def _not_on_host(value: str) -> str:
    return f"source {value} is not on this host"


def _missing(value: str, root: str) -> str:
    return f"source {value} is missing from mirror root {root!r}"


def _escape(value: str, root: str) -> str:
    return f"{value} escapes mirror root {root!r}"


def _triples(diagnostics: Iterable[Diagnostic]) -> list[tuple[str, str, str]]:
    return sorted((d.path, d.rule, d.message) for d in diagnostics)


def _row(path: str, rule: str, message: str, line: int | None = None) -> dict[str, object]:
    """One JSON row; ``line`` is ``None`` like the validator's own ``source-shape`` rows."""
    return {"path": path, "rule": rule, "message": message, "line": line}


def _write_pair(tx_notes: TxNoteBuilder, a_sources: str | None, b_sources: str | None = None) -> None:
    """Write an index and two concept notes; each ``*_sources`` is one ``source::`` value or no line."""
    tx_notes.write(tx_notes.index(members=[(A_ID, A_TITLE), (B_ID, B_TITLE)]), INDEX_ID)
    for note_id, title, value in ((A_ID, A_TITLE, a_sources), (B_ID, B_TITLE, b_sources)):
        backmatter = [] if value is None else [f"- source:: {value}"]
        tx_notes.write(tx_notes.concept(note_id, title, backmatter=backmatter), note_id)


def _invoke(*args: str) -> Result:
    return CliRunner().invoke(cli, list(args), catch_exceptions=False)


def _flat(text: str) -> str:
    return "".join(text.split())


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    global_config = tmp_path / "gitconfig"
    global_config.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def git_root(tmp_path: Path) -> Path:
    """A ``git`` mirror root with files, a directory, an inside symlink and three escaping symlinks."""
    base = tmp_path.resolve()
    outside = base / "outside"
    outside.mkdir()
    (outside / "secret.pdf").write_bytes(b"secret")
    root = base / "m-git"
    (root / "papers" / "drafts").mkdir(parents=True)
    (root / "papers" / "gettier.pdf").write_bytes(b"gettier")
    (root / "papers" / "ref.pdf").symlink_to(outside / "secret.pdf")
    (root / "out-ok.pdf").write_bytes(b"ok")
    (root / "inside.pdf").symlink_to(Path("papers") / "gettier.pdf")
    (root / "out-file.pdf").symlink_to(outside / "secret.pdf")
    (root / "out-dir").symlink_to(outside, target_is_directory=True)
    return root


@pytest.fixture
def scans_root(tmp_path: Path) -> Path:
    root = tmp_path.resolve() / "m-scans"
    (root / "2026").mkdir(parents=True)
    (root / "2026" / "receipt.pdf").write_bytes(b"receipt")
    return root


@pytest.fixture
def roots(tmp_path: Path, git_root: Path, scans_root: Path) -> MirrorRoots:
    """Two present roots, one declared without a path, one whose directory does not exist."""
    return build_mirror_roots(
        {"git": str(git_root), "scans": str(scans_root), "books": None, "gone": str(tmp_path / "nowhere")}
    )


class TestSourceAvailability:
    def test_empty_folder_and_notes_without_sources_give_nothing(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots
    ) -> None:
        assert source_availability(paths, roots) == ([], [])

        _write_pair(tx_notes, None, None)

        assert validate_tiromex(paths) == []
        assert source_availability(paths, roots) == ([], [])

    def test_found_sources_in_each_root_give_nothing(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots
    ) -> None:
        _write_pair(
            tx_notes,
            "mirror:git/papers/gettier.pdf, mirror:git/inside.pdf, mirror:git/out-ok.pdf",
            "mirror:scans/2026/receipt.pdf",
        )

        assert validate_tiromex(paths) == []
        assert source_availability(paths, roots) == ([], [])

    @pytest.mark.parametrize("root", ["books", "gone", "gitx", "scan", "papers", "GIT"])
    def test_root_not_on_this_host_is_a_not_on_host_notice(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots, root: str
    ) -> None:
        value = f"mirror:{root}/papers/gettier.pdf"
        _write_pair(tx_notes, value)

        errors, notices = source_availability(paths, roots)

        assert errors == []
        assert _triples(notices) == [(A_PATH, NOT_ON_HOST, _not_on_host(value))]

    @pytest.mark.parametrize(
        ("root", "rel"),
        [
            ("git", "papers/gettier.pdf.bak"),
            ("git", "papers/gettier"),
            ("git", "papers/drafts"),
            ("git", "gettier.pdf"),
            ("scans", "papers/gettier.pdf"),
            ("scans", "2026/receipt.pd"),
        ],
    )
    def test_absent_file_in_a_present_root_is_a_missing_notice(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots, root: str, rel: str
    ) -> None:
        value = f"mirror:{root}/{rel}"
        _write_pair(tx_notes, None, value)

        errors, notices = source_availability(paths, roots)

        assert errors == []
        assert _triples(notices) == [(B_PATH, MISSING, _missing(value, root))]

    @pytest.mark.parametrize(
        "value", ["mirror:git/out-file.pdf", "mirror:git/out-dir/secret.pdf", "mirror:git/papers/ref.pdf"]
    )
    def test_symlink_that_leaves_the_root_is_an_escape_error(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots, value: str
    ) -> None:
        _write_pair(tx_notes, value)

        errors, notices = source_availability(paths, roots)

        assert _triples(errors) == [(A_PATH, ESCAPE, _escape(value, "git"))]
        assert notices == []

    def test_every_source_of_every_note_is_reported(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots
    ) -> None:
        _write_pair(
            tx_notes,
            "mirror:git/lost.pdf, mirror:books/plato.pdf, mirror:git/papers/gettier.pdf, mirror:git/out-file.pdf",
            "mirror:scans/2026/receipt.pdf, mirror:scans/lost.pdf, mirror:gone/x.pdf, mirror:git/out-file.pdf, "
            "mirror:git/lost.pdf, mirror:books/plato.pdf",
        )

        errors, notices = source_availability(paths, roots)

        assert _triples(errors) == [
            (A_PATH, ESCAPE, _escape("mirror:git/out-file.pdf", "git")),
            (B_PATH, ESCAPE, _escape("mirror:git/out-file.pdf", "git")),
        ]
        assert _triples(notices) == sorted(
            [
                (A_PATH, MISSING, _missing("mirror:git/lost.pdf", "git")),
                (A_PATH, NOT_ON_HOST, _not_on_host("mirror:books/plato.pdf")),
                (B_PATH, MISSING, _missing("mirror:scans/lost.pdf", "scans")),
                (B_PATH, NOT_ON_HOST, _not_on_host("mirror:gone/x.pdf")),
                (B_PATH, MISSING, _missing("mirror:git/lost.pdf", "git")),
                (B_PATH, NOT_ON_HOST, _not_on_host("mirror:books/plato.pdf")),
            ]
        )

    def test_skips_bad_shapes_index_notes_and_unparseable_notes_but_checks_good_sources_beside_them(
        self, tx_vault: TxVault, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots
    ) -> None:
        _write_pair(
            tx_notes,
            "mirror:books/../plato.pdf, mirror:/gone/x.pdf, mirror:git/lost.pdf",
            "mirror:git, mirror:git/., mirror:books/plato.pdf",
        )
        index = tx_vault.folder / f"{INDEX_ID}.md"
        index.write_text(index.read_text(encoding="utf-8") + "\n---\n\n- source:: mirror:books/plato.pdf\n")
        (tx_vault.folder / "broken.md").write_text("no front matter here\n", encoding="utf-8")

        rules = {(d.path, d.rule) for d in validate_tiromex(paths)}
        errors, notices = source_availability(paths, roots)

        assert {(A_PATH, "source-shape"), (B_PATH, "source-shape")} <= rules
        assert errors == []
        assert _triples(notices) == [
            (A_PATH, MISSING, _missing("mirror:git/lost.pdf", "git")),
            (B_PATH, NOT_ON_HOST, _not_on_host("mirror:books/plato.pdf")),
        ]

    def test_result_follows_the_given_mirror_roots(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, git_root: Path
    ) -> None:
        value = "mirror:git/lost.pdf"
        _write_pair(tx_notes, value)

        present = source_availability(paths, build_mirror_roots({"git": str(git_root)}))
        absent = source_availability(paths, build_mirror_roots({"git": None}))

        assert _triples(present[1]) == [(A_PATH, MISSING, _missing(value, "git"))]
        assert _triples(absent[1]) == [(A_PATH, NOT_ON_HOST, _not_on_host(value))]
        assert present[0] == absent[0] == []


class TestCommandTxValidateMirrors:
    def test_text_notices_go_to_info_and_warnings_and_do_not_fail(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots
    ) -> None:
        _write_pair(tx_notes, "mirror:books/plato.pdf, mirror:git/lost.pdf", "mirror:gone/x.pdf, mirror:scans/lost.pdf")

        result = CommandTxValidate(paths, mirrors=roots).execute()

        assert result.success is True
        assert result.error is None
        assert result.output == f"tiromex is clean: {paths.folder}"
        assert sorted(result.info) == [
            f"{A_PATH}: {_not_on_host('mirror:books/plato.pdf')}",
            f"{B_PATH}: {_not_on_host('mirror:gone/x.pdf')}",
        ]
        assert sorted(result.warnings) == [
            f"{A_PATH}: {_missing('mirror:git/lost.pdf', 'git')}",
            f"{B_PATH}: {_missing('mirror:scans/lost.pdf', 'scans')}",
        ]

    def test_text_escape_joins_the_errors_and_fails_and_keeps_the_notices(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots
    ) -> None:
        _write_pair(
            tx_notes,
            "mirror:git/out-dir/secret.pdf, mirror:git/lost.pdf",
            "mirror:books/../plato.pdf, mirror:books/plato.pdf",
        )
        shape = [f"{d.path}: [{d.rule}] {d.message}" for d in validate_tiromex(paths)]
        escape = f"{A_PATH}: [{ESCAPE}] {_escape('mirror:git/out-dir/secret.pdf', 'git')}"

        result = CommandTxValidate(paths, mirrors=roots).execute()

        assert len(shape) == 1
        assert result.success is False
        assert result.error is not None
        header, *lines = result.error.splitlines()
        assert header == "2 validation error(s):"
        assert sorted(lines) == sorted([*shape, escape])
        assert result.metadata == {"error_count": 2}
        assert result.info == [f"{B_PATH}: {_not_on_host('mirror:books/plato.pdf')}"]
        assert result.warnings == [f"{A_PATH}: {_missing('mirror:git/lost.pdf', 'git')}"]

    def test_json_notices_stay_in_the_payload_and_keep_it_clean(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots
    ) -> None:
        _write_pair(tx_notes, "mirror:books/plato.pdf, mirror:git/lost.pdf", "mirror:scans/2026/receipt.pdf")

        result = CommandTxValidate(paths, as_json=True, mirrors=roots).execute()

        payload = json.loads(result.output or "")
        assert result.success is True
        assert (payload["clean"], payload["error_count"], payload["errors"]) == (True, 0, [])
        assert sorted(payload["notices"], key=lambda n: (n["path"], n["rule"])) == [
            _row(A_PATH, MISSING, _missing("mirror:git/lost.pdf", "git")),
            _row(A_PATH, NOT_ON_HOST, _not_on_host("mirror:books/plato.pdf")),
        ]
        assert result.info == []
        assert result.warnings == []

    def test_json_escape_is_an_error_beside_the_validator_errors_and_the_notices(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, roots: MirrorRoots
    ) -> None:
        _write_pair(tx_notes, "mirror:git/out-file.pdf", "mirror:gone/x.pdf, mirror:books/../plato.pdf")
        (shape,) = validate_tiromex(paths)

        result = CommandTxValidate(paths, as_json=True, mirrors=roots).execute()

        payload = json.loads(result.output or "")
        assert result.success is False
        assert payload["clean"] is False
        assert payload["error_count"] == 2
        assert sorted(payload["errors"], key=lambda e: (e["path"], e["rule"])) == [
            _row(A_PATH, ESCAPE, _escape("mirror:git/out-file.pdf", "git")),
            _row(B_PATH, "source-shape", shape.message, shape.line),
        ]
        assert payload["notices"] == [_row(B_PATH, NOT_ON_HOST, _not_on_host("mirror:gone/x.pdf"))]
        assert result.metadata == {"error_count": 2}

    @pytest.mark.parametrize("as_json", [False, True])
    def test_no_mirrors_keeps_todays_output(self, paths: TiromexPaths, tx_notes: TxNoteBuilder, as_json: bool) -> None:
        _write_pair(tx_notes, "mirror:git/out-file.pdf, mirror:books/plato.pdf", "mirror:git/lost.pdf")
        today = (
            json.dumps({"clean": True, "error_count": 0, "errors": []}, indent=2, sort_keys=True)
            if as_json
            else f"tiromex is clean: {paths.folder}"
        )

        explicit = CommandTxValidate(paths, as_json=as_json, mirrors=None).execute()

        assert explicit == CommandTxValidate(paths, as_json=as_json).execute()
        assert (explicit.success, explicit.output, explicit.error) == (True, today, None)
        assert (explicit.info, explicit.warnings) == ([], [])


class TestTxValidateCliMirrors:
    @pytest.mark.parametrize("configured", [True, False])
    def test_text_reports_notices_from_the_config_file_roots_and_exits_0(
        self, tx_vault: TxVault, tx_notes: TxNoteBuilder, git_root: Path, scans_root: Path, configured: bool
    ) -> None:
        if configured:
            (tx_vault.config_dir / "buvis-bim.yaml").write_text(
                f"mirrors:\n  git: {git_root}\n  scans: {scans_root}\n", encoding="utf-8"
            )
        _write_pair(tx_notes, "mirror:git/lost.pdf", "mirror:scans/2026/receipt.pdf, mirror:scans/lost.pdf")

        result = _invoke("tx", "validate")

        output = _flat(result.output)
        assert result.exit_code == 0
        if configured:
            assert _flat(f"{A_PATH}: {_missing('mirror:git/lost.pdf', 'git')}") in output
            assert _flat(f"{B_PATH}: {_missing('mirror:scans/lost.pdf', 'scans')}") in output
            assert "isnotonthishost" not in output
            assert "receipt.pdf" not in output
        else:
            for path, value in (
                (A_PATH, "mirror:git/lost.pdf"),
                (B_PATH, "mirror:scans/2026/receipt.pdf"),
                (B_PATH, "mirror:scans/lost.pdf"),
            ):
                assert _flat(f"{path}: {_not_on_host(value)}") in output
            assert "ismissingfrommirrorroot" not in output

    def test_json_puts_notices_only_in_the_payload(
        self, tx_notes: TxNoteBuilder, git_root: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BUVIS_BIM_MIRRORS__GIT", str(git_root))
        _write_pair(tx_notes, "mirror:git/lost.pdf", "mirror:books/plato.pdf")

        result = _invoke("tx", "validate", "--json")

        payload = json.loads(result.stdout)
        assert result.exit_code == 0
        assert payload["clean"] is True
        assert sorted((n["path"], n["rule"], n["message"]) for n in payload["notices"]) == [
            (A_PATH, MISSING, _missing("mirror:git/lost.pdf", "git")),
            (B_PATH, NOT_ON_HOST, _not_on_host("mirror:books/plato.pdf")),
        ]
        stderr = _flat(result.stderr)
        assert "ismissingfrommirrorroot" not in stderr
        assert "isnotonthishost" not in stderr

    def test_escape_exits_1_with_its_rule(
        self, tx_notes: TxNoteBuilder, git_root: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BUVIS_BIM_MIRRORS__GIT", str(git_root))
        _write_pair(tx_notes, None, "mirror:git/out-dir/secret.pdf")

        result = _invoke("tx", "validate")

        assert result.exit_code == 1
        expected = f"{B_PATH}: [{ESCAPE}] {_escape('mirror:git/out-dir/secret.pdf', 'git')}"
        assert _flat(expected) in _flat(result.output)


class TestGetMirrorRoots:
    def test_builds_roots_from_the_settings(self, tx_vault: TxVault, git_root: Path, scans_root: Path) -> None:
        (tx_vault.home / "shelf").mkdir()
        mirrors = {"git": str(git_root), "scans": str(scans_root), "books": None, "home": "~/shelf"}

        roots = get_mirror_roots(BimSettings(mirrors=mirrors))

        assert roots.names() == ("books", "git", "home", "scans")
        assert roots.root_path("git") == git_root
        assert roots.root_path("scans") == scans_root
        assert roots.root_path("home") == tx_vault.home / "shelf"
        assert roots.root_path("books") is None
        assert roots.root_path("gi") is None

    def test_no_configured_mirrors_give_no_roots(self) -> None:
        assert get_mirror_roots(BimSettings(mirrors={})).names() == ()


def test_tx_format_reexports_the_one_mirror_prefix() -> None:
    assert tx_format.MIRROR_PREFIX is mirrors_module.MIRROR_PREFIX
