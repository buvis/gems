"""The maintain sweep of ``bim tx``: ``run_maintain`` lints, promotes, syncs indexes and prunes.

Every vault is a real git work tree under ``tmp_path``. Git never sees the host's
config or a repository above ``tmp_path``. The graph, the planners, the validator and
the prune predicate are the real ones; their answers serve as the oracle here.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.moc_sync import plan_moc_sync
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex, tx_state_dir
from bim.commands.tx.shared.prune import find_candidates
from bim.commands.tx.shared.staging import ApplyError, manifest_dir
from bim.commands.tx.shared.sweep import MaintainResult, run_maintain
from bim.commands.tx.shared.validator import validate_tiromex
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import changed_files, git, git_env, head, init_git_vault, journals, subjects

if TYPE_CHECKING:
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Maintain", email="tess@example.org")
PREFIX = "notes/tiromex"
PARENT = "epistemology"
SRC_X = "mirror:books/x.md"
SRC_Y = "mirror:books/y.md"
SRC_Z = "mirror:books/z.md"
NOW = dt.datetime(2026, 4, 21, 12, 0, tzinfo=dt.UTC)
LATER = dt.datetime(2026, 4, 22, 9, 30, tzinfo=dt.UTC)
OPEN = "<!-- tx:members -->"
CLOSE = "<!-- /tx:members -->"
JOURNAL_HEADINGS = ("## Lint", "## Transitions", "## Mocs", "## Pruned", "## Skipped")
EVERGREEN = "evergreen"
ACCEPTED = "accepted"


def rel(stem: str) -> str:
    return f"{PREFIX}/{stem}.md"


def front(note_id: str, title: str, note_type: str, extra: str = "") -> str:
    date = f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"
    return (
        f'---\nid: {note_id}\ntitle: "{title}"\ndate: {date}\ntags: []\ntype: {note_type}\n'
        f"publish: false\nprocessed: false\n{extra}---\n"
    )


def concept_text(
    note_id: str,
    *,
    lifecycle: str = "fleeting",
    assent: str = "tentative",
    links: list[tuple[str, str]] | None = None,
    sources: list[str] | None = None,
    parent: str = PARENT,
    extra_lines: int = 0,
) -> str:
    """A concept note; ``lifecycle`` is written verbatim into its front matter line."""
    extra = f"concept-type: thesis\nassent: {assent}\nlifecycle: {lifecycle}\n"
    back = [f"- parent:: [[{PREFIX}/{parent}|§ {parent.capitalize()}]]"]
    if sources:
        back.append(f"- source:: {', '.join(sources)}")
    back += [f"- {relation}:: [[{PREFIX}/{target}|{target}]]" for relation, target in links or []]
    body = "".join(f"Line {n} of the claim.\n" for n in range(extra_lines))
    head_text = front(note_id, f"Concept {note_id}", "note", extra)
    return head_text + f"\n# Concept {note_id}\n\nA claim.\n{body}\n---\n\n" + "\n".join(back) + "\n"


def settled(note_id: str, parent: str = PARENT) -> str:
    """A concept no planner moves: evergreen and accepted."""
    return concept_text(note_id, lifecycle=EVERGREEN, assent=ACCEPTED, parent=parent)


def index_text(note_id: str, stem: str, members: list[str], *, block: str = "ok") -> str:
    """An index note; ``block`` is ``ok``, ``none`` (no markers) or ``broken`` (two open markers)."""
    title = f"§ {stem.capitalize()}"
    rows = "".join(f"- [[{PREFIX}/{member}|{member}]]\n" for member in members)
    blocks = {"ok": f"{OPEN}\n{rows}{CLOSE}\n", "none": rows, "broken": f"{OPEN}\n{OPEN}\n{rows}{CLOSE}\n"}
    return front(note_id, title, "index") + f"\n# {title}\n\nAn index.\n\n" + blocks[block]


def commit_all(top: Path, message: str = "seed vault") -> str:
    git(top, "add", "-A")
    git(top, "-c", "commit.gpgsign=false", "commit", "-q", "-m", message)
    return head(top)


def log_since(top: Path, base: str) -> list[tuple[str, str]]:
    """``(sha, subject)`` of every commit in ``base..HEAD``, oldest first."""
    lines = git(top, "log", "--reverse", "--format=%H %s", f"{base}..HEAD").stdout.splitlines()
    return [(line.split(" ", 1)[0], line.split(" ", 1)[1]) for line in lines]


def status(top: Path) -> str:
    return git(top, "status", "--porcelain", "--untracked-files=all").stdout


def tree_bytes(root: Path) -> dict[Path, bytes]:
    """Every file under ``root`` outside ``.git``, with its bytes."""
    return {
        path: path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(root).parts
    }


def last_maintain() -> str | None:
    target = tx_state_dir() / "state.json"
    return json.loads(target.read_text(encoding="utf-8")).get("last_maintain") if target.exists() else None


def meta(paths: TiromexPaths, stem: str) -> dict[str, object]:
    return dict(TxGraph.build(paths).concepts[rel(stem)].note.data.metadata)


def moves(result: MaintainResult) -> list[tuple[str, str, str, str]]:
    return [(t.path, t.field, t.old, t.new) for t in result.transitions]


def mentions(entries: list[str], path: str) -> bool:
    return any(path in entry for entry in entries)


def sweep(
    paths: TiromexPaths,
    top: Path,
    *,
    now: dt.datetime = NOW,
    max_body_lines: int = 60,
    prune_window_days: int = 30,
    pruning_enabled: bool = False,
    dry_run: bool = False,
) -> MaintainResult:
    return run_maintain(
        paths,
        top,
        identity=IDENTITY,
        now=now,
        max_body_lines=max_body_lines,
        prune_window_days=prune_window_days,
        pruning_enabled=pruning_enabled,
        dry_run=dry_run,
    )


ALPHA_STEPS = [
    (rel("alpha"), "lifecycle", "fleeting", "literature"),
    (rel("alpha"), "lifecycle", "literature", "evergreen"),
]


def write_converging(tx_notes: TxNoteBuilder, *, extra_lines: int = 0) -> None:
    """``alpha`` qualifies for literature, then for evergreen; ``beta`` qualifies for nothing."""
    links = [("exemplifies", "beta")]
    alpha = concept_text("20260411145301", sources=[SRC_X, SRC_Y], links=links, extra_lines=extra_lines)
    tx_notes.write(alpha, "alpha")
    tx_notes.write(concept_text("20260411145302"), "beta")


def write_uneditable(tx_notes: TxNoteBuilder) -> Path:
    """``kilo`` qualifies for literature, but its lifecycle line carries a comment, so it cannot be edited."""
    odd = concept_text("20260411145309", lifecycle="fleeting # kept by hand", sources=[SRC_X])
    return tx_notes.write(odd.replace("- source::", f"- exemplifies:: [[{PREFIX}/beta|beta]]\n- source::"), "kilo")


def section(text: str, heading: str) -> str:
    """The journal text between ``heading`` and the next ``## `` heading."""
    return text.split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


def write_prunable(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> None:
    """``old-a`` and ``old-b`` idle as fleeting notes; a daily note links ``kept``; ``anchor`` is evergreen."""
    tx_notes.write(concept_text("20260411145311"), "old-a")
    tx_notes.write(concept_text("20260411145312"), "old-b")
    tx_notes.write(concept_text("20260411145313"), "kept")
    tx_notes.write(concept_text("20260411145314", lifecycle=EVERGREEN), "anchor")
    daily = tx_vault.root / "journal" / "daily.md"
    daily.parent.mkdir(parents=True, exist_ok=True)
    daily.write_text(f"# Day\n\nSee [[{PREFIX}/kept|Kept]].\n", encoding="utf-8")


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def converging(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    write_converging(tx_notes)
    return init_git_vault(tx_vault.root)


class TestSweepConvergence:
    def test_sweep_promotes_fleeting_to_evergreen_in_one_run_with_two_commits(
        self, paths: TiromexPaths, converging: Path
    ) -> None:
        base = head(converging)

        result = sweep(paths, converging)

        assert result.dry_run is False
        assert moves(result) == ALPHA_STEPS
        assert meta(paths, "alpha")["lifecycle"] == "evergreen"
        assert meta(paths, "beta")["lifecycle"] == "fleeting"
        log = log_since(converging, base)
        assert [subject for _, subject in log[:2]] == [
            f"tx maintain: {rel('alpha')} lifecycle fleeting to literature",
            f"tx maintain: {rel('alpha')} lifecycle literature to evergreen",
        ]
        shas = [sha for sha, _ in log[:2]]
        assert len(set(shas)) == 2
        assert set(shas) <= set(result.commits)
        assert all(changed_files(converging, sha) == [rel("alpha")] for sha in shas)

    def test_sweep_second_run_is_a_no_op_that_still_writes_last_maintain(
        self, paths: TiromexPaths, converging: Path
    ) -> None:
        sweep(paths, converging)
        assert last_maintain() == NOW.isoformat()
        middle = head(converging)
        written = journals(paths)

        second = sweep(paths, converging, now=LATER)

        assert second.transitions == []
        assert second.commits == []
        assert second.journal is None
        assert head(converging) == middle
        assert journals(paths) == written
        assert last_maintain() == LATER.isoformat()

    def test_sweep_writes_the_journal_with_its_own_commit_under_runs(
        self, paths: TiromexPaths, converging: Path, tx_vault: TxVault
    ) -> None:
        result = sweep(paths, converging)

        files = journals(paths)
        assert len(files) == 1
        assert result.journal is not None
        assert result.journal.endswith(f"runs/{files[0].name}")
        text = files[0].read_text(encoding="utf-8")
        assert "run: maintain" in text
        assert all(heading in text for heading in JOURNAL_HEADINGS)
        assert rel("alpha") in text
        assert subjects(converging, f"{head(converging)}~1") == [f"tx maintain: run journal {files[0].stem}"]
        assert changed_files(converging, head(converging)) == [files[0].relative_to(tx_vault.root).as_posix()]
        assert status(converging) == ""

    def test_sweep_of_an_empty_folder_commits_nothing_and_writes_no_journal(
        self, paths: TiromexPaths, tx_vault: TxVault
    ) -> None:
        top = init_git_vault(tx_vault.root)
        base = head(top)

        result = sweep(paths, top)

        assert (result.transitions, result.commits, result.moc_reconciled, result.pruned) == ([], [], [], [])
        assert result.prune_candidates == []
        assert result.journal is None
        assert journals(paths) == []
        assert head(top) == base
        assert last_maintain() == NOW.isoformat()


def write_parity(tx_notes: TxNoteBuilder) -> None:
    """Corroboration cases: two distinct sources promote, a repeated own source does not."""
    lit = "literature"
    tx_notes.write(concept_text("20260411145301", lifecycle=EVERGREEN, sources=[SRC_X]), "acc")
    tx_notes.write(concept_text("20260411145302", lifecycle=EVERGREEN, sources=[SRC_X]), "same")
    tx_notes.write(concept_text("20260411145303", lifecycle=lit, sources=[SRC_X]), "lit-two")
    tx_notes.write(concept_text("20260411145304", lifecycle=lit, sources=[SRC_X]), "lit-same")
    sy = [("supports", "acc"), ("supports", "same"), ("supports", "lit-two")]
    tx_notes.write(concept_text("20260411145305", lifecycle=EVERGREEN, sources=[SRC_Y], links=sy), "sy")
    sz = [("supports", "acc")]
    tx_notes.write(concept_text("20260411145306", lifecycle=EVERGREEN, sources=[SRC_Z], links=sz), "sz")
    sx = [("supports", "same"), ("supports", "lit-same")]
    tx_notes.write(concept_text("20260411145307", lifecycle=EVERGREEN, sources=[SRC_X], links=sx), "sx")


class TestSweepRules:
    def test_sweep_applies_the_planner_rules_with_same_source_exclusions(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_parity(tx_notes)
        top = init_git_vault(tx_vault.root)
        base = head(top)

        result = sweep(paths, top)

        assert moves(result) == [
            (rel("lit-two"), "lifecycle", "literature", "evergreen"),
            (rel("acc"), "assent", "tentative", "accepted"),
        ]
        assert meta(paths, "lit-same")["lifecycle"] == "literature"
        assert meta(paths, "same")["assent"] == "tentative"
        assert meta(paths, "acc")["assent"] == "accepted"
        assert [subject for _, subject in log_since(top, base)[:2]] == [
            f"tx maintain: {rel('lit-two')} lifecycle literature to evergreen",
            f"tx maintain: {rel('acc')} assent tentative to accepted",
        ]

    def test_sweep_never_changes_plain_and_run_notes(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes)
        plain = tx_notes.write(tx_notes.plain(), "shopping")
        run_text = tx_notes.run().replace("processed: false\n", "processed: false\nlifecycle: fleeting\n")
        run = tx_notes.write(run_text, "run-a")
        before = {plain: plain.read_bytes(), run: run.read_bytes()}
        top = init_git_vault(tx_vault.root)
        base = head(top)

        result = sweep(paths, top)

        assert moves(result) == ALPHA_STEPS
        assert {path: path.read_bytes() for path in before} == before
        touched = {name for sha, _ in log_since(top, base) for name in changed_files(top, sha)}
        assert rel("shopping") not in touched
        assert rel("run-a") not in touched
        assert rel("alpha") in touched

    def test_sweep_lint_findings_do_not_block_transitions(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes, extra_lines=5)
        top = init_git_vault(tx_vault.root)
        expected = validate_tiromex(paths, max_body_lines=2)
        assert any(d.path == rel("alpha") and d.rule == "oversized-body" for d in expected)

        result = sweep(paths, top, max_body_lines=2)

        assert result.lint == expected
        assert moves(result) == ALPHA_STEPS
        assert meta(paths, "alpha")["lifecycle"] == "evergreen"

    def test_sweep_lint_follows_the_max_body_lines_it_is_given(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes, extra_lines=5)
        top = init_git_vault(tx_vault.root)
        tight, loose = validate_tiromex(paths, max_body_lines=2), validate_tiromex(paths, max_body_lines=60)
        assert tight != loose

        assert sweep(paths, top, max_body_lines=2, dry_run=True).lint == tight
        assert sweep(paths, top, max_body_lines=60, dry_run=True).lint == loose

    def test_sweep_warns_once_and_skips_a_note_whose_lifecycle_line_cannot_be_edited(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes)
        kilo = write_uneditable(tx_notes)
        original = kilo.read_bytes()
        top = init_git_vault(tx_vault.root)
        assert meta(paths, "kilo")["lifecycle"] == "fleeting"

        result = sweep(paths, top)

        assert moves(result) == ALPHA_STEPS
        assert kilo.read_bytes() == original
        assert sum(rel("kilo") in warning for warning in result.warnings) == 1
        assert meta(paths, "alpha")["lifecycle"] == "evergreen"


@pytest.fixture
def moc_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    """``epistemology`` misses ``bravo``, ``ontology`` lists ``delta`` for ``charlie``, ``logic`` is in sync."""
    tx_notes.write(settled("20260411145301"), "alpha")
    tx_notes.write(settled("20260411145302"), "bravo")
    tx_notes.write(settled("20260411145303", parent="ontology"), "charlie")
    tx_notes.write(settled("20260411145304", parent="logic"), "delta")
    tx_notes.write(index_text("20260411140000", "epistemology", ["alpha"]), "epistemology")
    tx_notes.write(index_text("20260411140100", "ontology", ["delta"]), "ontology")
    tx_notes.write(index_text("20260411140200", "logic", ["delta"]), "logic")
    return init_git_vault(tx_vault.root)


class TestSweepMoc:
    def test_sweep_reconciles_each_drifted_index_with_its_own_commit(
        self, paths: TiromexPaths, moc_vault: Path, tx_vault: TxVault
    ) -> None:
        logic = (tx_vault.folder / "logic.md").read_bytes()
        base = head(moc_vault)

        result = sweep(paths, moc_vault)

        assert result.moc_reconciled == [rel("epistemology"), rel("ontology")]
        assert not mentions(result.moc_skipped, rel("logic"))
        log = log_since(moc_vault, base)
        assert [subject for _, subject in log[:2]] == [
            "tx maintain: reconcile index epistemology",
            "tx maintain: reconcile index ontology",
        ]
        assert changed_files(moc_vault, log[0][0]) == [rel("epistemology")]
        assert changed_files(moc_vault, log[1][0]) == [rel("ontology")]
        assert {log[0][0], log[1][0]} <= set(result.commits)
        epistemology = (tx_vault.folder / "epistemology.md").read_text(encoding="utf-8")
        ontology = (tx_vault.folder / "ontology.md").read_text(encoding="utf-8")
        assert f"[[{PREFIX}/bravo|" in epistemology
        assert f"[[{PREFIX}/alpha|" in epistemology
        assert f"[[{PREFIX}/charlie|" in ontology
        assert f"[[{PREFIX}/delta|" not in ontology
        assert (tx_vault.folder / "logic.md").read_bytes() == logic
        assert plan_moc_sync(TxGraph.build(paths)) == []

    def test_sweep_skips_malformed_and_markerless_indexes(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        tx_notes.write(settled("20260411145301"), "alpha")
        tx_notes.write(settled("20260411145302", parent="broken"), "bravo")
        tx_notes.write(settled("20260411145303", parent="bare"), "charlie")
        tx_notes.write(index_text("20260411140000", "epistemology", []), "epistemology")
        broken = tx_notes.write(index_text("20260411140100", "broken", [], block="broken"), "broken")
        bare = tx_notes.write(index_text("20260411140200", "bare", [], block="none"), "bare")
        originals = {broken: broken.read_bytes(), bare: bare.read_bytes()}
        top = init_git_vault(tx_vault.root)

        result = sweep(paths, top)

        assert result.moc_reconciled == [rel("epistemology")]
        assert mentions(result.moc_skipped, rel("broken"))
        assert mentions(result.moc_skipped, rel("bare"))
        assert not mentions(result.moc_skipped, rel("epistemology"))
        assert {path: path.read_bytes() for path in originals} == originals

    def test_sweep_skips_a_dirty_index_and_keeps_its_edit(
        self, paths: TiromexPaths, moc_vault: Path, tx_vault: TxVault
    ) -> None:
        index = tx_vault.folder / "epistemology.md"
        dirty = index.read_text(encoding="utf-8").replace("An index.", "An index, edited by hand.")
        index.write_text(dirty, encoding="utf-8")

        result = sweep(paths, moc_vault)

        assert mentions(result.moc_skipped, rel("epistemology"))
        assert not mentions(result.moc_skipped, rel("ontology"))
        assert result.moc_reconciled == [rel("ontology")]
        assert index.read_text(encoding="utf-8") == dirty
        assert status(moc_vault).strip() == f"M {rel('epistemology')}"


@pytest.fixture
def prune_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> Path:
    write_prunable(tx_vault, tx_notes)
    top = init_git_vault(tx_vault.root)
    commit_all(top, "add daily note")
    return top


def expected_candidates(paths: TiromexPaths, window: int) -> list[tuple[str, str]]:
    found = find_candidates(TxGraph.build(paths), window_days=window, now=NOW)
    return [(c.path, c.reason) for c in found if c.path != rel("kept")]


class TestSweepPrune:
    def test_sweep_reports_candidates_without_pruning_when_disabled(
        self, paths: TiromexPaths, prune_vault: Path, tx_vault: TxVault
    ) -> None:
        expected = expected_candidates(paths, 5)
        assert [path for path, _ in expected] == [rel("old-a"), rel("old-b")]
        base = head(prune_vault)

        result = sweep(paths, prune_vault, prune_window_days=5)

        assert [(c.path, c.reason) for c in result.prune_candidates] == expected
        assert (result.pruned, result.prune_skipped, result.commits) == ([], [], [])
        assert result.journal is None
        assert (tx_vault.folder / "old-a.md").exists()
        assert head(prune_vault) == base

    @pytest.mark.parametrize(("window", "stems"), [(5, ["old-a", "old-b"]), (30, [])])
    def test_sweep_candidates_follow_the_prune_window(
        self, paths: TiromexPaths, prune_vault: Path, window: int, stems: list[str]
    ) -> None:
        result = sweep(paths, prune_vault, prune_window_days=window, dry_run=True)

        assert [c.path for c in result.prune_candidates] == [rel(stem) for stem in stems]

    def test_sweep_prunes_each_candidate_in_its_own_commit(
        self, paths: TiromexPaths, prune_vault: Path, tx_vault: TxVault
    ) -> None:
        base = head(prune_vault)

        result = sweep(paths, prune_vault, prune_window_days=5, pruning_enabled=True)

        assert result.pruned == [rel("old-a"), rel("old-b")]
        assert result.prune_skipped == []
        assert not (tx_vault.folder / "old-a.md").exists()
        assert not (tx_vault.folder / "old-b.md").exists()
        assert (tx_vault.folder / "kept.md").exists()
        assert (tx_vault.folder / "anchor.md").exists()
        log = log_since(prune_vault, base)
        assert [subject for _, subject in log[:2]] == [f"tx: prune {rel('old-a')}", f"tx: prune {rel('old-b')}"]
        assert changed_files(prune_vault, log[0][0]) == [rel("old-a")]
        assert changed_files(prune_vault, log[1][0]) == [rel("old-b")]
        assert {log[0][0], log[1][0]} <= set(result.commits)
        assert result.journal is not None
        assert rel("old-b") in journals(paths)[0].read_text(encoding="utf-8")

    def test_sweep_dry_run_reports_candidates_but_prunes_nothing(
        self, paths: TiromexPaths, prune_vault: Path, tx_vault: TxVault
    ) -> None:
        base = head(prune_vault)

        result = sweep(paths, prune_vault, prune_window_days=5, pruning_enabled=True, dry_run=True)

        assert [c.path for c in result.prune_candidates] == [rel("old-a"), rel("old-b")]
        assert (result.pruned, result.commits) == ([], [])
        assert (tx_vault.folder / "old-a.md").exists()
        assert head(prune_vault) == base

    def test_sweep_records_a_skipped_prune_outcome(
        self, paths: TiromexPaths, prune_vault: Path, tx_vault: TxVault
    ) -> None:
        old = tx_vault.folder / "old-a.md"
        old.write_text(old.read_text(encoding="utf-8").replace("A claim.", "A claim, edited."), encoding="utf-8")

        result = sweep(paths, prune_vault, prune_window_days=5, pruning_enabled=True)

        assert result.pruned == [rel("old-b")]
        assert len(result.prune_skipped) == 1
        assert "uncommitted changes" in result.prune_skipped[0]
        assert rel("old-a") in result.prune_skipped[0]
        assert old.exists()


class TestSweepDryRun:
    def test_sweep_dry_run_shows_convergence_and_writes_nothing(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes)
        tx_notes.write(index_text("20260411140000", "epistemology", ["alpha"]), "epistemology")
        top = init_git_vault(tx_vault.root)
        base = head(top)
        files = tree_bytes(tx_vault.root)
        state_before = sorted(tx_vault.state_home.rglob("*"))

        result = sweep(paths, top, dry_run=True)

        assert result.dry_run is True
        assert moves(result) == ALPHA_STEPS
        assert result.commits == []
        assert result.journal is None
        assert tree_bytes(tx_vault.root) == files
        assert head(top) == base
        assert status(top) == ""
        assert last_maintain() is None
        assert sorted(manifest_dir(paths).glob("*")) == []
        assert sorted(tx_vault.state_home.rglob("*")) == state_before

    def test_sweep_dry_run_plans_assent_without_writing(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_parity(tx_notes)
        top = init_git_vault(tx_vault.root)
        base = head(top)
        files = tree_bytes(tx_vault.root)

        result = sweep(paths, top, dry_run=True)

        assert moves(result) == [
            (rel("lit-two"), "lifecycle", "literature", "evergreen"),
            (rel("acc"), "assent", "tentative", "accepted"),
        ]
        assert result.commits == []
        assert tree_bytes(tx_vault.root) == files
        assert head(top) == base
        assert last_maintain() is None

    def test_sweep_dry_run_plans_index_sync_without_writing(
        self, paths: TiromexPaths, moc_vault: Path, tx_vault: TxVault
    ) -> None:
        base = head(moc_vault)
        files = tree_bytes(tx_vault.root)

        result = sweep(paths, moc_vault, dry_run=True)

        assert result.moc_reconciled == [rel("epistemology"), rel("ontology")]
        assert result.commits == []
        assert tree_bytes(tx_vault.root) == files
        assert head(moc_vault) == base
        assert status(moc_vault) == ""


class TestSweepJournalAndFailure:
    def test_sweep_journal_lists_lint_mocs_and_skipped_items_under_their_headings(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes, extra_lines=5)
        tx_notes.write(concept_text("20260411145311"), "old-a")
        tx_notes.write(index_text("20260411140000", "epistemology", ["alpha"]), "epistemology")
        top = init_git_vault(tx_vault.root)
        old = tx_vault.folder / "old-a.md"
        old.write_text(old.read_text(encoding="utf-8").replace("A claim.", "A claim, edited."), encoding="utf-8")

        result = sweep(paths, top, max_body_lines=2, prune_window_days=5, pruning_enabled=True)

        assert any(d.path == rel("alpha") and d.rule == "oversized-body" for d in result.lint)
        assert result.moc_reconciled == [rel("epistemology")]
        assert len(result.prune_skipped) == 1
        text = journals(paths)[0].read_text(encoding="utf-8")
        assert rel("alpha") in section(text, "## Lint")
        mocs = section(text, "## Mocs")
        assert rel("epistemology") in mocs or "§ Epistemology" in mocs
        skipped = section(text, "## Skipped")
        assert "uncommitted changes" in skipped
        assert rel("old-a") in skipped
        assert section(text, "## Pruned").strip() == "_none_"
        assert rel("alpha") in section(text, "## Transitions")

    def test_sweep_that_fails_after_committing_does_not_stamp_last_maintain(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        write_converging(tx_notes)
        (tx_vault.folder / "runs").write_text("a file where the runs folder belongs\n", encoding="utf-8")
        top = init_git_vault(tx_vault.root)
        base = head(top)

        with pytest.raises((ApplyError, OSError)):
            sweep(paths, top)

        assert len(log_since(top, base)) == 2  # both transitions landed before the journal failed
        assert meta(paths, "alpha")["lifecycle"] == "evergreen"
        assert last_maintain() is None
