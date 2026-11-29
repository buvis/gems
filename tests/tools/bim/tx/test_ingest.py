"""End-to-end tests for ``bim tx ingest``: mirror sources in, valid tiromex notes and commits out.

The vault and the state home come from ``conftest.py``; every git repository and mirror root
lives under ``tmp_path``, git never sees the host's config, and the backend is a
``RecordingBackend`` that records every prompt instead of calling a model.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.ingest import CommandTxIngest, IngestLimits
from bim.commands.tx.shared.paths import resolve_tiromex
from bim.commands.tx.shared.state import load_records, state_file
from bim.commands.tx.shared.validator import validate_tiromex
from bim.shared.git_commit import GitIdentity
from bim.shared.llm.base import BackendError, LLMRequest

from tests.tools.bim.tx.fixtures.ingest import (
    ACCEPTED_ID,
    EPISTEMICS_ID,
    REJECTED_ID,
    IngestBed,
    RecordingBackend,
    changed_files,
    citing,
    commit_file,
    draft,
    edit,
    git,
    git_env,
    head,
    journals,
    make_ingest_bed,
    subjects,
    tiromex_concept,
    write_source,
)
from tests.tools.bim.tx.test_ingest_cli import (
    backend_calls,
    configure,
    flat,
    invoke,
    settled,
    state_files,
    stub_backend,
)

if TYPE_CHECKING:
    from buvis.pybase.result import CommandResult

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

NOW = dt.datetime(2027, 5, 1, 10, 0, tzinfo=dt.UTC)
LATER = NOW + dt.timedelta(days=1)
LIMITS = IngestLimits(max_sources=5, timeout_seconds=123, max_body_lines=12, settle_minutes=10)
IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
FOLDER_REL = "notes/tiromex"
METADATA_KEYS = {"committed", "failed", "moved", "deferred", "settling", "ambiguous", "journal", "commits"}
ACCEPTED_STATEMENT = "Enough converging evidence makes a claim certain rather than merely probable."
DOUBTER_ID = "20260302100000"


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def bed(tmp_path: Path, tx_vault: TxVault) -> IngestBed:
    return make_ingest_bed(resolve_tiromex(tx_vault.zettelkasten, "tiromex"), tmp_path.resolve() / "mirror-git")


def _source(bed: IngestBed, rel: str, text: str, *, now: dt.datetime = NOW) -> str:
    """Write a settled mirror source (an hour older than ``now``); return its citation."""
    write_source(bed.mirror, rel, text, (now - dt.timedelta(hours=1)).timestamp())
    return f"mirror:git/{rel}"


def _ingest(
    bed: IngestBed,
    backend: RecordingBackend | None,
    *,
    now: dt.datetime = NOW,
    path: Path | None = None,
    limits: IngestLimits = LIMITS,
) -> CommandResult:
    command = CommandTxIngest(
        bed.paths, bed.mirrors, backend=backend, identity=IDENTITY, limits=limits, path=path, now=now
    )
    return command.execute()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _handle(bed: IngestBed, citation: str) -> str:
    (handle,) = citing(bed.paths, citation)
    return handle


def _text(bed: IngestBed, stem: str) -> str:
    return (bed.paths.folder / f"{stem}.md").read_text(encoding="utf-8")


def _title(bed: IngestBed, citation: str, handle: str) -> str:
    return citing(bed.paths, citation)[handle].note.data.metadata["title"]


def _concept_bytes(bed: IngestBed) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in bed.paths.folder.rglob("*.md") if "runs" not in path.parts}


def _seed_two(bed: IngestBed) -> tuple[str, str, str, str]:
    """Ingest a.md and b.md into one note each; return (alpha, beta, alpha handle, beta handle)."""
    alpha = _source(bed, "a.md", "Alpha v1: evidence piles up.\n")
    beta = _source(bed, "b.md", "Beta v1: frames matter.\n")
    backend = RecordingBackend(
        [
            {"notes": [draft("Alpha thesis", "Converging evidence yields certainty.")]},
            {"notes": [draft("Beta thesis", "Certainty holds only inside a frame.")]},
        ]
    )
    assert _ingest(bed, backend).success
    return alpha, beta, _handle(bed, alpha), _handle(bed, beta)


def _conflict(target: str, claim: str, *, new_claim: str = "c1", shape: str = "supersede") -> dict[str, object]:
    return {"new-note": 0, "new-claim": new_claim, "target": {"to": target, "claim": claim}, "shape": shape}


def _own_notes(prompt: str) -> str:
    """The prompt text between the own-notes heading and the source-document heading."""
    lines = prompt.splitlines()
    start = lines.index("## Your own notes from this source")
    end = lines.index("## The source document")
    assert start < end
    return "\n".join(lines[start + 1 : end])


def _doubter(citation: str, target_handle: str) -> str:
    """A concept note citing ``citation`` whose doubt targets claim ``c1`` of ``target_handle``."""
    claims = [("c1", "It overstates.")]
    text = tiromex_concept(DOUBTER_ID, "Alpha overstates it", assent="accepted", claims=claims, citation=citation)
    block = (
        'doubts:\n  - mode: disagreement\n    claim: c1\n    rationale: "Converging is not conclusive."\n'
        f'    target:\n      to: "{FOLDER_REL}/{target_handle}.md"\n      claim: c1\n'
    )
    return text.replace("---\n\n# ", block + "---\n\n# ", 1)


def _when(value: object) -> dt.datetime:
    """A front-matter date as an aware datetime, whether the parser kept it as text or not."""
    return value if isinstance(value, dt.datetime) else dt.datetime.fromisoformat(str(value))


class TestRunMetadata:
    def test_metadata_names_the_journal_the_commits_and_the_committed_sources(self, bed: IngestBed) -> None:
        alpha = _source(bed, "a.md", "Alpha source.\n")
        beta = _source(bed, "b.md", "Beta source.\n")
        base = head(bed.top)
        backend = RecordingBackend(
            [{"notes": [draft("Alpha thesis", "Alpha claim.")]}, {"notes": [draft("Beta thesis", "Beta claim.")]}]
        )

        result = _ingest(bed, backend)

        assert result.success, result.error
        (journal,) = journals(bed.paths)
        assert journal.stem == NOW.astimezone(dt.UTC).strftime("%Y%m%d%H%M%S")
        assert str(result.metadata["journal"]) == f"{FOLDER_REL}/runs/{journal.name}"
        shas = git(bed.top, "log", "--reverse", "--format=%H", f"{base}..HEAD").stdout.split()
        assert len(shas) == 2
        assert list(result.metadata["commits"]) == shas
        assert list(result.metadata["committed"]) == [alpha, beta]
        for key in ("failed", "moved", "deferred", "settling", "ambiguous"):
            assert list(result.metadata[key]) == [], key
        for citation in (alpha, beta):
            handle = _handle(bed, citation)
            assert handle.startswith(NOW.astimezone(dt.UTC).strftime("%Y%m%d%H%M"))
            created = dt.datetime.strptime(handle, "%Y%m%d%H%M%S").replace(tzinfo=dt.UTC)
            assert _when(citing(bed.paths, citation)[handle].note.data.metadata["date"]) == created

    def test_sources_over_the_cap_are_deferred_not_ingested(self, bed: IngestBed) -> None:
        alpha = _source(bed, "a.md", "Alpha source.\n")
        beta = _source(bed, "b.md", "Beta source.\n")
        backend = RecordingBackend(
            [{"notes": [draft("Alpha thesis", "Alpha claim.")]}, {"notes": [draft("Beta thesis", "Beta claim.")]}]
        )

        result = _ingest(bed, backend, limits=dataclasses.replace(LIMITS, max_sources=1))

        assert result.success, result.error
        assert len(backend.requests) == 1
        assert alpha in backend.prompts[0]
        assert set(load_records(bed.paths)) == {alpha}
        assert citing(bed.paths, beta) == {}
        assert list(result.metadata["committed"]) == [alpha]
        assert list(result.metadata["deferred"]) == [beta]

    def test_source_inside_the_settle_window_waits_in_a_normal_run(self, bed: IngestBed) -> None:
        alpha = _source(bed, "a.md", "Alpha source.\n")
        fresh = "mirror:git/fresh.md"
        write_source(bed.mirror, "fresh.md", "FRESH-TEXT.\n", (NOW - dt.timedelta(minutes=1)).timestamp())
        backend = RecordingBackend([{"notes": [draft("Alpha thesis", "Alpha claim.")]}])

        result = _ingest(bed, backend)

        assert result.success, result.error
        assert len(backend.requests) == 1
        assert all(fresh not in prompt and "FRESH-TEXT" not in prompt for prompt in backend.prompts)
        assert set(load_records(bed.paths)) == {alpha}
        assert citing(bed.paths, fresh) == {}
        assert list(result.metadata["settling"]) == [fresh]
        assert list(result.metadata["committed"]) == [alpha]


class TestNewSources:
    def test_new_sources_land_as_valid_notes_one_commit_each_with_their_records(self, bed: IngestBed) -> None:
        alpha = _source(bed, "a.md", "Alpha source: evidence piles up.\n")
        beta = _source(bed, "sub/b.md", "Beta source: frames matter.\n")
        base = head(bed.top)
        backend = RecordingBackend(
            [
                {"notes": [draft("Evidence accumulates into certainty", "Converging evidence yields certainty.")]},
                {"notes": [draft("Frames bound every certainty", "Certainty holds only inside a frame.")]},
            ]
        )

        result = _ingest(bed, backend)

        assert result.success, result.error
        assert result.error is None
        assert set(result.metadata) == METADATA_KEYS
        assert backend.timeouts == [123, 123]
        assert [("Alpha source" in p, "Beta source" in p) for p in backend.prompts] == [(True, False), (False, True)]
        assert alpha in backend.prompts[0]
        assert beta in backend.prompts[1]
        h_alpha, h_beta = _handle(bed, alpha), _handle(bed, beta)
        assert _title(bed, alpha, h_alpha) == "Evidence accumulates into certainty"
        assert _title(bed, beta, h_beta) == "Frames bound every certainty"
        assert "Converging evidence yields certainty." in _text(bed, h_alpha)
        assert validate_tiromex(bed.paths, max_body_lines=12) == []
        index = _text(bed, EPISTEMICS_ID)
        for handle, title in [(h_alpha, "Evidence accumulates"), (h_beta, "Frames bound")]:
            assert f"[[{FOLDER_REL}/{handle}|{title}" in index
        assert f"[[{FOLDER_REL}/{ACCEPTED_ID}|" in index
        assert f"[[{FOLDER_REL}/{REJECTED_ID}|" in index
        assert subjects(bed.top, base) == [f"tx ingest: {alpha}", f"tx ingest: {beta}"]
        authors = git(bed.top, "log", "--format=%an|%ae|%cn|%ce", f"{base}..HEAD").stdout.splitlines()
        assert authors == ["Tess Ingest|tess@example.org|Tess Ingest|tess@example.org"] * 2
        assert git(bed.top, "status", "--porcelain").stdout == ""
        records = load_records(bed.paths)
        assert {citation: record.sha256 for citation, record in records.items()} == {
            alpha: _sha("Alpha source: evidence piles up.\n"),
            beta: _sha("Beta source: frames matter.\n"),
        }

    def test_next_source_sees_the_claims_an_earlier_source_committed(self, bed: IngestBed) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        beta = _source(bed, "b.md", "Beta text.\n")

        def reply(request: LLMRequest) -> dict[str, object]:
            found = citing(bed.paths, alpha)
            if not found:
                return {"notes": [draft("Alpha thesis", "ALPHA-STATEMENT holds for every frame.")]}
            (handle,) = found
            target = {"to": handle, "claim": "c1"}
            return {
                "notes": [draft("Beta thesis", "Beta agrees with alpha.")],
                "corroborations": [{"new-note": 0, "target": target, "rationale": "same point"}],
            }

        backend = RecordingBackend(reply)
        result = _ingest(bed, backend)

        assert result.success, result.error
        h_alpha = _handle(bed, alpha)
        assert "ALPHA-STATEMENT" not in backend.prompts[0]
        assert "ALPHA-STATEMENT" in backend.prompts[1]
        assert h_alpha not in backend.prompts[0]
        assert h_alpha in backend.prompts[1]
        beta_text = _text(bed, _handle(bed, beta))
        supports = [line for line in beta_text.splitlines() if line.startswith("- supports::")]
        assert len(supports) == 1
        assert f"[[{FOLDER_REL}/{h_alpha}|Alpha thesis]]" in supports[0]
        assert "supports::" not in _text(bed, h_alpha)
        assert set(load_records(bed.paths)) == {alpha, beta}

    @pytest.mark.parametrize("seeded", [True, False], ids=["unchanged-rerun", "empty-mirror"])
    def test_nothing_pending_makes_no_backend_call_commit_or_journal(self, bed: IngestBed, seeded: bool) -> None:
        if seeded:
            _seed_two(bed)
        records = load_records(bed.paths)
        base = head(bed.top)
        before = _concept_bytes(bed)
        runs = journals(bed.paths)
        backend = RecordingBackend([])

        result = _ingest(bed, backend, now=LATER)

        assert result.success, result.error
        assert backend.requests == []
        assert head(bed.top) == base
        assert journals(bed.paths) == runs
        assert len(runs) == (1 if seeded else 0)
        assert _concept_bytes(bed) == before
        assert load_records(bed.paths) == records
        assert git(bed.top, "status", "--porcelain").stdout == ""


class TestChangedSources:
    def test_changed_source_edits_only_its_own_notes(self, bed: IngestBed) -> None:
        alpha, beta, h_alpha, h_beta = _seed_two(bed)
        others = {path: data for path, data in _concept_bytes(bed).items() if path.stem != h_alpha}
        base = head(bed.top)
        _source(bed, "a.md", "Alpha v2: the author changed their mind.\n", now=LATER)
        backend = RecordingBackend([{"edits": [edit(h_alpha, "Alpha thesis revised", "Evidence only nears it.")]}])

        result = _ingest(bed, backend, now=LATER)

        assert result.success, result.error
        assert len(backend.requests) == 1
        assert "Alpha v2" in backend.prompts[0]
        own = _own_notes(backend.prompts[0])
        assert h_alpha in own
        assert "Converging evidence yields certainty." in own
        assert h_beta in backend.prompts[0]  # beta is visible in the claim set, never as an own note
        assert h_beta not in own
        assert "Certainty holds only inside a frame." not in own
        assert ACCEPTED_ID not in own
        assert list(citing(bed.paths, alpha)) == [h_alpha]
        edited = citing(bed.paths, alpha)[h_alpha].note.data.metadata
        assert edited["title"] == "Alpha thesis revised"
        assert _when(edited["updated"]) == LATER
        assert "Evidence only nears it." in _text(bed, h_alpha)
        assert {path: path.read_bytes() for path in others} == others
        assert subjects(bed.top, base) == [f"tx ingest: {alpha}"]
        records = load_records(bed.paths)
        assert records[alpha].sha256 == _sha("Alpha v2: the author changed their mind.\n")
        assert records[beta].sha256 == _sha("Beta v1: frames matter.\n")

    @pytest.mark.parametrize("target", ["beta-note", "accepted-note", "near-miss"])
    def test_edit_outside_provenance_fails_only_that_source(self, bed: IngestBed, target: str) -> None:
        alpha, beta, h_alpha, h_beta = _seed_two(bed)
        handle = {"beta-note": h_beta, "accepted-note": ACCEPTED_ID, "near-miss": f"{h_alpha}9"}[target]
        alpha_before, accepted_before = _text(bed, h_alpha), _text(bed, ACCEPTED_ID)
        runs, base = journals(bed.paths), head(bed.top)
        _source(bed, "a.md", "Alpha v2.\n", now=LATER)
        _source(bed, "b.md", "Beta v2.\n", now=LATER)
        backend = RecordingBackend(
            [
                {"edits": [edit(handle, "Hijacked title", "Hijacked claim.")]},
                {"edits": [edit(h_beta, "Beta thesis revised", "Frames bound it.")]},
            ]
        )

        result = _ingest(bed, backend, now=LATER)

        assert not result.success
        assert result.error == "1 source(s) failed"
        assert alpha in str(result.metadata["failed"])
        assert alpha not in str(result.metadata["committed"])
        assert beta in str(result.metadata["committed"])
        assert (_text(bed, h_alpha), _text(bed, ACCEPTED_ID)) == (alpha_before, accepted_before)
        assert _title(bed, beta, h_beta) == "Beta thesis revised"
        assert not any("Hijacked" in data.decode() for data in _concept_bytes(bed).values())
        records = load_records(bed.paths)
        assert records[alpha].sha256 == _sha("Alpha v1: evidence piles up.\n")
        assert records[beta].sha256 == _sha("Beta v2.\n")
        (journal,) = set(journals(bed.paths)) - set(runs)
        assert subjects(bed.top, base) == [f"tx ingest: run journal {journal.stem}", f"tx ingest: {beta}"]
        assert alpha in journal.read_text(encoding="utf-8")

    @pytest.mark.parametrize("keeps_c1", [False, True], ids=["drops-c1", "keeps-c1"])
    def test_edit_dropping_a_claim_another_note_doubts_fails_the_source(self, bed: IngestBed, keeps_c1: bool) -> None:
        alpha, beta, h_alpha, _ = _seed_two(bed)
        doubter = _doubter(beta, h_alpha)
        commit_file(bed.top, f"{FOLDER_REL}/{DOUBTER_ID}.md", doubter, "owner: a beta note doubts alpha's c1")
        alpha_before = (bed.paths.folder / f"{h_alpha}.md").read_bytes()
        runs, base = journals(bed.paths), head(bed.top)
        _source(bed, "a.md", "Alpha v2: c1 withdrawn.\n", now=LATER)
        kept = {"id": "c1", "statement": "Converging evidence yields certainty."}
        claim = kept if keeps_c1 else {"id": "c2", "statement": "Evidence only nears certainty."}
        revised = {**edit(h_alpha, "Alpha thesis narrowed", "Evidence only nears certainty."), "claims": [claim]}

        result = _ingest(bed, RecordingBackend([{"edits": [revised]}]), now=LATER)

        assert _text(bed, DOUBTER_ID) == doubter
        if keeps_c1:  # control: the same edit lands while the doubted claim survives
            assert result.success, result.error
            assert _title(bed, alpha, h_alpha) == "Alpha thesis narrowed"
            return
        assert not result.success
        assert result.error == "1 source(s) failed"
        assert alpha in str(result.metadata["failed"])
        assert (bed.paths.folder / f"{h_alpha}.md").read_bytes() == alpha_before
        assert load_records(bed.paths)[alpha].sha256 == _sha("Alpha v1: evidence piles up.\n")
        (journal,) = set(journals(bed.paths)) - set(runs)
        assert subjects(bed.top, base) == [f"tx ingest: run journal {journal.stem}"]
        assert alpha in journal.read_text(encoding="utf-8")

    def test_deleted_state_file_reingests_cited_sources_as_changed_without_duplicates(self, bed: IngestBed) -> None:
        alpha, beta, h_alpha, h_beta = _seed_two(bed)
        state_file(bed.paths).unlink()
        backend = RecordingBackend(
            [
                {"edits": [edit(h_alpha, "Alpha thesis restated", "Evidence still converges.")]},
                {"edits": [edit(h_beta, "Beta thesis restated", "Frames still bound it.")]},
            ]
        )

        result = _ingest(bed, backend, now=LATER)

        assert result.success, result.error
        assert len(backend.requests) == 2
        assert h_alpha in backend.prompts[0]
        assert h_beta in backend.prompts[1]
        assert list(citing(bed.paths, alpha)) == [h_alpha]
        assert list(citing(bed.paths, beta)) == [h_beta]
        assert _title(bed, alpha, h_alpha) == "Alpha thesis restated"
        assert _title(bed, beta, h_beta) == "Beta thesis restated"
        assert {citation: record.sha256 for citation, record in load_records(bed.paths).items()} == {
            alpha: _sha("Alpha v1: evidence piles up.\n"),
            beta: _sha("Beta v1: frames matter.\n"),
        }


class TestPromptPrivacy:
    def test_private_notes_and_vault_paths_never_reach_the_backend(
        self, tmp_path: Path, tx_vault: TxVault, tx_notes: TxNoteBuilder, bed: IngestBed
    ) -> None:
        sentinel = "PRIVATE-SENTINEL-4F1C"
        private = tx_notes.concept(
            "20260101120000",
            f"{sentinel} diary",
            claims=[("c1", f"{sentinel} secret claim")],
            backmatter=["- source:: mirror:git/a.md"],
        )
        tx_notes.write(private, "private", folder=tx_vault.zettelkasten)
        tx_notes.write(private, "deeper", folder=tx_vault.zettelkasten / "journal")
        alpha = _source(bed, "a.md", "Alpha text.\n")
        beta = _source(bed, "b.md", "Beta text.\n")
        backend = RecordingBackend([{"notes": [draft("Alpha thesis", "Alpha claim.")]}, {"notes": []}])

        result = _ingest(bed, backend)

        assert result.success, result.error
        assert len(backend.prompts) == 2
        for prompt in backend.prompts:
            assert sentinel not in prompt
            assert str(tmp_path) not in prompt
            assert str(tmp_path.resolve()) not in prompt
            assert f"{FOLDER_REL}/" not in prompt
            assert ACCEPTED_ID in prompt
            assert ACCEPTED_STATEMENT in prompt
        assert alpha in backend.prompts[0]
        assert beta in backend.prompts[1]
        assert _handle(bed, alpha) in backend.prompts[1]


class TestSourceFailures:
    @pytest.mark.parametrize(
        "rows",
        [
            {"conflicts": [_conflict(ACCEPTED_ID, "c9")]},
            {"conflicts": [_conflict(ACCEPTED_ID, "c1", new_claim="c2")]},
            {"corroborations": [{"new-note": 0, "target": {"to": ACCEPTED_ID, "claim": "c9"}}]},
        ],
        ids=["conflict-target-claim", "conflict-new-claim", "corroboration-target-claim"],
    )
    def test_unknown_claim_id_fails_only_that_source(self, bed: IngestBed, rows: dict[str, object]) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        beta = _source(bed, "b.md", "Beta text.\n")
        accepted_before = _text(bed, ACCEPTED_ID)
        backend = RecordingBackend(
            [
                {"notes": [draft("Alpha overreach", "Alpha claim.")], **rows},
                {
                    "notes": [draft("Beta narrows it", "Beta claim.")],
                    "conflicts": [_conflict(ACCEPTED_ID, "c1", shape="refine")],
                },
            ]
        )

        result = _ingest(bed, backend)

        assert not result.success
        assert result.error == "1 source(s) failed"
        assert alpha in str(result.metadata["failed"])
        assert citing(bed.paths, alpha) == {}
        assert _text(bed, ACCEPTED_ID) == accepted_before
        beta_text = _text(bed, _handle(bed, beta))
        assert f"narrower-than:: [[{FOLDER_REL}/{ACCEPTED_ID}|" in beta_text
        index = _text(bed, EPISTEMICS_ID)
        assert "Beta narrows it" in index
        assert "Alpha overreach" not in index
        assert set(load_records(bed.paths)) == {beta}

    def test_failed_only_run_commits_its_journal(self, bed: IngestBed) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        base = head(bed.top)

        def fail(request: LLMRequest) -> dict[str, object]:
            raise BackendError("exit", "model crashed", backend="recording")

        result = _ingest(bed, RecordingBackend(fail))

        assert not result.success
        assert result.error == "1 source(s) failed"
        assert citing(bed.paths, alpha) == {}
        assert load_records(bed.paths) == {}
        (journal,) = journals(bed.paths)
        assert subjects(bed.top, base) == [f"tx ingest: run journal {journal.stem}"]
        assert changed_files(bed.top, head(bed.top)) == [f"{FOLDER_REL}/runs/{journal.name}"]
        text = journal.read_text(encoding="utf-8")
        assert alpha in text
        assert "backend failed (exit): model crashed" in text
        assert git(bed.top, "status", "--porcelain").stdout == ""


class TestRunJournal:
    def test_one_journal_per_run_rides_in_every_commit_of_that_run(self, bed: IngestBed) -> None:
        base = head(bed.top)
        alpha, beta, _, _ = _seed_two(bed)
        (first,) = journals(bed.paths)
        shas = git(bed.top, "log", "--format=%H", f"{base}..HEAD").stdout.split()
        journal_rel = f"{FOLDER_REL}/runs/{first.name}"

        assert len(shas) == 2
        assert all(journal_rel in changed_files(bed.top, sha) for sha in shas)
        assert alpha in first.read_text(encoding="utf-8")
        assert beta in first.read_text(encoding="utf-8")

        _source(bed, "b.md", "Beta v2.\n", now=LATER)
        result = _ingest(bed, RecordingBackend([{"notes": []}]), now=LATER)

        assert result.success, result.error
        second = [path for path in journals(bed.paths) if path != first]
        assert len(second) == 1
        assert second[0].stem > first.stem
        assert beta in second[0].read_text(encoding="utf-8")
        assert alpha not in second[0].read_text(encoding="utf-8")
        assert changed_files(bed.top, head(bed.top)) == [f"{FOLDER_REL}/runs/{second[0].name}"]


class TestPlanningEdges:
    def test_malformed_members_block_is_skipped_and_the_note_still_lands(
        self, bed: IngestBed, tx_notes: TxNoteBuilder
    ) -> None:
        index_id = "20260302080000"
        broken = tx_notes.index(index_id, "§ Ontology", members=[]).replace(
            "<!-- tx:members -->\n", "<!-- tx:members -->\n<!-- tx:members -->\n"
        )
        commit_file(bed.top, f"{FOLDER_REL}/{index_id}.md", broken, "owner: ontology index")
        alpha = _source(bed, "a.md", "Alpha text.\n")
        mocs = ["Ontology", "§ Epistemics"]
        backend = RecordingBackend([{"notes": [draft("Being precedes knowing", "Being comes first.", mocs=mocs)]}])

        result = _ingest(bed, backend)

        assert result.success, result.error
        handle = _handle(bed, alpha)
        assert _text(bed, index_id) == broken
        assert f"[[{FOLDER_REL}/{handle}|Being precedes knowing]]" in _text(bed, EPISTEMICS_ID)
        (journal,) = journals(bed.paths)
        text = journal.read_text(encoding="utf-8")
        assert f"skipped malformed members block: {FOLDER_REL}/{index_id}.md" in text
        assert f"skipped malformed members block: {FOLDER_REL}/{EPISTEMICS_ID}.md" not in text

    def test_rows_targeting_the_sources_own_note_are_dropped_and_others_land(self, bed: IngestBed) -> None:
        alpha, _, h_alpha, _ = _seed_two(bed)
        alpha_before = _text(bed, h_alpha)
        _source(bed, "a.md", "Alpha v2: a follow-up.\n", now=LATER)
        payload = {
            "notes": [draft("Alpha follow-up", "A follow-up claim.")],
            "conflicts": [_conflict(h_alpha, "c1")],
            "corroborations": [
                {"new-note": 0, "target": {"to": h_alpha, "claim": "c1"}},
                {"new-note": 0, "target": {"to": ACCEPTED_ID, "claim": "c1"}},
            ],
        }

        result = _ingest(bed, RecordingBackend([payload]), now=LATER)

        assert result.success, result.error
        assert _text(bed, h_alpha) == alpha_before
        (follow_up,) = (handle for handle in citing(bed.paths, alpha) if handle != h_alpha)
        follow_text = _text(bed, follow_up)
        assert f"[[{FOLDER_REL}/{h_alpha}|" not in follow_text
        assert "supersedes::" not in follow_text
        assert f"supports:: [[{FOLDER_REL}/{ACCEPTED_ID}|" in follow_text
        journal = journals(bed.paths)[-1].read_text(encoding="utf-8")
        assert journal.count("same-source match ignored") == 2


class TestExplicitPath:
    def test_explicit_path_ingests_only_that_file_even_inside_the_settle_window(self, bed: IngestBed) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        fresh = write_source(bed.mirror, "fresh.md", "Fresh text.\n", (NOW - dt.timedelta(seconds=30)).timestamp())
        backend = RecordingBackend([{"notes": [draft("Fresh thesis", "Fresh claim.")]}])

        result = _ingest(bed, backend, path=fresh)

        assert result.success, result.error
        assert len(backend.requests) == 1
        assert "mirror:git/fresh.md" in backend.prompts[0]
        assert set(load_records(bed.paths)) == {"mirror:git/fresh.md"}
        assert citing(bed.paths, alpha) == {}
        assert len(citing(bed.paths, "mirror:git/fresh.md")) == 1

    def test_explicit_path_with_an_unchanged_hash_warns_and_does_nothing(self, bed: IngestBed) -> None:
        alpha, _, _, _ = _seed_two(bed)
        base = head(bed.top)
        backend = RecordingBackend([])

        result = _ingest(bed, backend, now=LATER, path=bed.mirror / "a.md")

        assert result.success, result.error
        assert f"unchanged, nothing to ingest: {alpha}" in result.warnings
        assert "unchanged, nothing to ingest: mirror:git/b.md" not in result.warnings
        assert backend.requests == []
        assert head(bed.top) == base

    @pytest.mark.parametrize("where", ["missing", "outside"])
    def test_explicit_path_that_maps_to_no_source_fails_before_any_work(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed, where: str
    ) -> None:
        if where == "missing":
            path = bed.mirror / "nope.md"
        else:
            path = tmp_path.resolve() / "loose.md"
            path.write_text("Loose text.\n", encoding="utf-8")
        base = head(bed.top)
        backend = RecordingBackend([])

        result = _ingest(bed, backend, path=path)

        assert not result.success
        error = result.error or ""
        if where == "missing":
            assert f"source not found: {path}" in error
        else:
            assert f"{path} is under no mirror root on this host" in error
        assert backend.requests == []
        assert head(bed.top) == base
        assert list(tx_vault.state_home.rglob("sources-*.json")) == []


def _cli_bed(tmp_path: Path, tx_vault: TxVault, bed: IngestBed) -> str:
    """Configure a ``stub`` command backend, write one settled source, return the HEAD sha."""
    configure(tx_vault, bed, {"stub": stub_backend(tmp_path, "stub", {"notes": [draft("Stub thesis", "Stub.")]})})
    settled(bed, "a.md", "Alpha text.\n")
    return head(bed.top)


def _assert_no_work(tmp_path: Path, tx_vault: TxVault, bed: IngestBed, base: str) -> None:
    assert backend_calls(tmp_path, "stub") == []
    assert head(bed.top) == base
    assert state_files(tx_vault) == []


def _tree(root: Path) -> dict[str, bytes]:
    files = (path for path in root.rglob("*") if path.is_file() and ".git" not in path.relative_to(root).parts)
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in files}


class TestCli:
    @pytest.mark.parametrize(("name", "known"), [("stub", True), ("stubx", False), ("stu", False)])
    def test_cli_backend_option_accepts_only_a_configured_name(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed, name: str, known: bool
    ) -> None:
        base = _cli_bed(tmp_path, tx_vault, bed)

        result = invoke("tx", "ingest", "--backend", name)

        if known:
            assert result.exit_code == 0, result.output
            assert len(backend_calls(tmp_path, "stub")) == 1
            assert set(load_records(bed.paths)) == {"mirror:git/a.md"}
            return
        assert result.exit_code == 1
        assert flat(f"unknown LLM backend '{name}'") in flat(result.output)
        _assert_no_work(tmp_path, tx_vault, bed, base)

    @pytest.mark.parametrize("dry_run", [[], ["--dry-run"]], ids=["run", "dry-run"])
    @pytest.mark.parametrize(("option", "value"), [(o, v) for o in ("--max-sources", "--timeout") for v in ("0", "-1")])
    def test_cli_max_sources_and_timeout_below_one_are_rejected(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed, dry_run: list[str], option: str, value: str
    ) -> None:
        base = _cli_bed(tmp_path, tx_vault, bed)

        result = invoke("tx", "ingest", "--backend", "stub", *dry_run, option, value)

        assert result.exit_code == 1
        assert "Usage:" not in result.output
        assert option.lstrip("-") in flat(result.output)
        assert "would ingest" not in result.output
        _assert_no_work(tmp_path, tx_vault, bed, base)

    @pytest.mark.parametrize("option", ["--max-sources", "--timeout"])
    def test_cli_max_sources_and_timeout_of_one_are_accepted(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed, option: str
    ) -> None:
        _cli_bed(tmp_path, tx_vault, bed)

        result = invoke("tx", "ingest", "--backend", "stub", "--dry-run", option, "1")

        assert result.exit_code == 0, result.output
        assert flat("would ingest: mirror:git/a.md") in flat(result.output)

    @pytest.mark.parametrize("backend", [[], ["--backend", "nope"]], ids=["default", "unknown-name"])
    def test_cli_dry_run_lists_the_selection_builds_no_backend_and_writes_nothing(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed, backend: list[str]
    ) -> None:
        base = _cli_bed(tmp_path, tx_vault, bed)
        settled(bed, "b.md", "Beta text.\n")
        settled(bed, "fresh.md", "Fresh text.\n", age=60)
        before = _tree(tmp_path)

        result = invoke("tx", "ingest", "--dry-run", "--max-sources", "1", *backend)

        assert result.exit_code == 0, result.output
        output = flat(result.stdout)
        assert flat("would ingest: mirror:git/a.md") in output
        assert flat("deferred: mirror:git/b.md") in output
        assert flat("settling: mirror:git/fresh.md") in output
        assert flat("would ingest: mirror:git/b.md") not in output
        assert flat("would ingest: mirror:git/fresh.md") not in output
        assert " ".join(result.stderr.split()).count("maintenance has never run") == 1
        assert _tree(tmp_path) == before
        _assert_no_work(tmp_path, tx_vault, bed, base)

    @pytest.mark.parametrize("dry_run", [[], ["--dry-run"]], ids=["run", "dry-run"])
    @pytest.mark.parametrize("where", ["missing", "outside"])
    def test_cli_missing_or_unregistered_path_errors_before_any_work(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed, where: str, dry_run: list[str]
    ) -> None:
        base = _cli_bed(tmp_path, tx_vault, bed)
        path = bed.mirror / "nope.md" if where == "missing" else tmp_path.resolve() / "loose.md"
        if where == "outside":
            path.write_text("Loose text.\n", encoding="utf-8")

        result = invoke("tx", "ingest", "--backend", "stub", *dry_run, str(path))

        assert result.exit_code == 1
        assert "Usage:" not in result.output
        reason = f"source not found: {path}" if where == "missing" else f"{path} is under no mirror root on this host"
        assert flat(reason) in flat(result.output)
        _assert_no_work(tmp_path, tx_vault, bed, base)
