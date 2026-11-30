"""Git scratch-vault helpers for the ``bim tx`` ingest tests.

This module imports no pytest: ``tools/lib/qualify_bim_tx.py`` loads it by file path.
Every repository it makes lives under a directory the caller names (a pytest
``tmp_path`` or a runner's temp dir), never inside the checkout.
"""

from __future__ import annotations

import copy
import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from bim.commands.tx.shared.conflicts import note_handle
from bim.commands.tx.shared.format import sources
from bim.commands.tx.shared.paths import TiromexPaths
from bim.commands.tx.shared.staging import NoteSnapshot, read_snapshots
from bim.shared.llm.base import LLMRequest, SchemaT, validate_payload
from bim.shared.mirrors import MirrorRoots

OWNER_NAME = "Vault Owner"
OWNER_EMAIL = "owner@example.org"
TIROMEX_REL = "notes/tiromex"

# Variables that would point git at another repository or override the commit identity.
_DROPPED = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE",
        "GIT_AUTHOR_NAME",
        "GIT_AUTHOR_EMAIL",
        "GIT_COMMITTER_NAME",
        "GIT_COMMITTER_EMAIL",
    }
)


def git_env(ceiling: Path) -> dict[str, str]:
    """Environment values that keep git off the host's config and off repos above ``ceiling``."""
    return {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CEILING_DIRECTORIES": str(ceiling.resolve()),
    }


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run ``git -C root <args>`` for test setup; raise CalledProcessError on failure."""
    env = {key: value for key, value in os.environ.items() if key not in _DROPPED}
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8", check=True, env=env
    )


def head(root: Path) -> str:
    """Return the HEAD sha of the repository holding ``root``."""
    return git(root, "rev-parse", "HEAD").stdout.strip()


def commit_file(root: Path, rel: str, text: str, message: str) -> str:
    """Write ``root/rel``, commit only that file under the owner identity, return the new sha."""
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    spec = f":(literal){rel}"  # a name like ``[x].md`` must never glob onto ``x.md``
    git(root, "add", "--", spec)
    git(root, "-c", "commit.gpgsign=false", "commit", "-q", "-m", message, "--", spec)
    return head(root)


def init_repo(root: Path) -> Path:
    """``git init`` ``root`` with a local owner identity and no commit; return the resolved root."""
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q")
    git(root, "config", "user.name", OWNER_NAME)
    git(root, "config", "user.email", OWNER_EMAIL)
    return root.resolve()


def init_git_vault(root: Path, folder_rel: str = TIROMEX_REL) -> Path:
    """Make ``root`` a git repo whose tiromex folder is committed; return the resolved root.

    The folder gets a ``.gitkeep`` so git can track it; any notes already in it are
    committed too. Nothing outside the folder is staged.
    """
    top = init_repo(root)
    folder = top / folder_rel
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".gitkeep").touch()
    git(top, "add", "--", folder_rel)
    git(top, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "seed tiromex folder")
    return top


# --------------------------------------------------------------------------- #
# The klyreon conflict vault, rebuilt as tiromex notes. Handles are the note ids
# (paths relative to the tiromex folder, without ``.md``).
# --------------------------------------------------------------------------- #

EPISTEMICS_ID = "20260301080000"
EPISTEMICS_TITLE = "§ Epistemics"
ACCEPTED_ID = "20260301090000"
ACCEPTED_TITLE = "Certainty is reachable by sufficient evidence"
REJECTED_ID = "20260301093000"
REJECTED_TITLE = "All knowledge is merely probable"


def _stamp(note_id: str) -> str:
    """Return the UTC ISO date whose 14 digits are ``note_id``."""
    return f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+00:00"


def tiromex_concept(
    note_id: str,
    title: str,
    *,
    assent: str,
    claims: list[tuple[str, str]],
    citation: str,
    folder_rel: str = TIROMEX_REL,
    processed: bool = True,
    reviewed: str | None = None,
    relations: dict[str, str] | None = None,
    doubts: list[tuple[str, str, str]] | None = None,
) -> str:
    """Return a tiromex concept note (thesis) under the epistemics index.

    ``relations`` maps a relation key to its raw backmatter value; ``doubts`` holds
    target-less ``(mode, claim, rationale)`` doubts for the front matter.
    """
    front = [
        "---",
        f"id: {note_id}",
        f'title: "{title}"',
        f"date: {_stamp(note_id)}",
        "tags: []",
        "type: note",
        "publish: false",
        f"processed: {'true' if processed else 'false'}",
        "concept-type: thesis",
        f"assent: {assent}",
        "lifecycle: evergreen",
    ]
    if reviewed is not None:
        front.append(f"reviewed: {reviewed}")
    if claims:
        front.append("claims:")
        front.extend(f'  - id: {claim_id}\n    statement: "{statement}"' for claim_id, statement in claims)
    if doubts:
        front.append("doubts:")
        front.extend(
            f'  - mode: {mode}\n    claim: {claim}\n    rationale: "{rationale}"' for mode, claim, rationale in doubts
        )
    back = [f"- parent:: [[{folder_rel}/{EPISTEMICS_ID}|{EPISTEMICS_TITLE}]]"]
    back.extend(f"- {key}:: {value}" for key, value in (relations or {}).items())
    back.append(f"- source:: {citation}")
    body = [f"# {title}", "", f"{title}, as an earlier source argued."]
    return "\n".join([*front, "---", "", *body, "", "---", "", *back, ""])


def accepted_note(
    folder_rel: str = TIROMEX_REL,
    relations: dict[str, str] | None = None,
    doubts: list[tuple[str, str, str]] | None = None,
) -> str:
    """The accepted thesis every conflict case targets (claim ``c1``, reviewed, processed)."""
    return tiromex_concept(
        ACCEPTED_ID,
        ACCEPTED_TITLE,
        assent="accepted",
        claims=[("c1", "Enough converging evidence makes a claim certain rather than merely probable.")],
        citation="mirror:articles/2026-03/article-certainty.md",
        folder_rel=folder_rel,
        reviewed="2026-03-01T10:00:00+00:00",
        relations=relations,
        doubts=doubts,
    )


def rejected_note(folder_rel: str = TIROMEX_REL) -> str:
    """The thesis the vault already refused (assent rejected, claim ``c1``)."""
    return tiromex_concept(
        REJECTED_ID,
        REJECTED_TITLE,
        assent="rejected",
        claims=[("c1", "No claim is ever certain; all knowledge stays merely probable.")],
        citation="mirror:articles/2026-03/article-probabilism.md",
        folder_rel=folder_rel,
        reviewed="2026-03-01T10:30:00+00:00",
    )


def epistemics_index(folder_rel: str = TIROMEX_REL) -> str:
    """The epistemics index note with both baseline theses as members."""
    rows = [(ACCEPTED_ID, ACCEPTED_TITLE), (REJECTED_ID, REJECTED_TITLE)]
    block = "".join(f"- [[{folder_rel}/{note_id}|{title}]]\n" for note_id, title in rows)
    return (
        f'---\nid: {EPISTEMICS_ID}\ntitle: "{EPISTEMICS_TITLE}"\ndate: {_stamp(EPISTEMICS_ID)}\n'
        "tags: []\ntype: index\npublish: false\nprocessed: false\n---\n"
        f"\n# {EPISTEMICS_TITLE}\n\nWhat evidence can and cannot settle.\n\n"
        f"<!-- tx:members -->\n{block}<!-- /tx:members -->\n"
    )


def conflict_vault_notes(folder_rel: str = TIROMEX_REL) -> dict[str, str]:
    """Return the conflict baseline as ``{note id: note text}``."""
    return {
        EPISTEMICS_ID: epistemics_index(folder_rel),
        ACCEPTED_ID: accepted_note(folder_rel),
        REJECTED_ID: rejected_note(folder_rel),
    }


def _thesis(title: str, statement: str, body: str) -> dict[str, object]:
    return {
        "title": title,
        "type": "note",
        "concept-type": "thesis",
        "claims": [{"id": "c1", "statement": statement}],
        "mocs": [EPISTEMICS_TITLE],
        "body": body,
    }


def _conflict(shape: str, target: str, rationale: str, new_note: int = 0) -> dict[str, object]:
    return {
        "new-note": new_note,
        "new-claim": "c1",
        "target": {"to": target, "claim": "c1"},
        "shape": shape,
        "rationale": rationale,
    }


_CONFLICT_CASES: dict[str, dict[str, list[dict[str, object]]]] = {
    "conflict-aporia-doubt": {
        "notes": [
            _thesis(
                "Certainty is a psychological state, not an evidential one",
                "Certainty is a feeling in the knower, not a property evidence confers.",
                "Certainty is a state of the knower, not a property of the warrant.",
            )
        ],
        "conflicts": [_conflict("aporia", ACCEPTED_ID, "Both are defensible; neither refutes the other.")],
    },
    "conflict-refine": {
        "notes": [
            _thesis(
                "Certainty holds only within a fixed frame",
                "Evidence confers certainty only relative to a fixed frame of assumptions.",
                "Certainty from evidence holds only within a fixed frame of assumptions.",
            )
        ],
        "conflicts": [_conflict("refine", ACCEPTED_ID, "Narrows the unqualified claim to a frame.")],
    },
    "conflict-supersede": {
        "notes": [
            _thesis(
                "Certainty comes from independent lines, not a count of sources",
                "Independence of evidential lines, not their count, is what makes a claim certain.",
                "It is the independence of the lines, not their number, that confers certainty.",
            )
        ],
        "conflicts": [_conflict("supersede", ACCEPTED_ID, "Replaces the earlier count-based framing.")],
    },
    "conflict-rejected-target": {
        "notes": [
            _thesis(
                "Knowledge stays merely probable",
                "No claim is ever certain; all knowledge stays probable.",
                "All knowledge remains merely probable.",
            )
        ],
        "conflicts": [_conflict("supersede", REJECTED_ID, "Agrees with the already-rejected thesis.")],
    },
    "conflict-aporia-note": {
        "notes": [
            _thesis(
                "Whether evidence confers certainty is a standing impasse",
                "The cases for and against evidential certainty are equally matched.",
                "The question has resisted resolution; the cases are equally matched.",
            ),
            {
                "title": "Aporia: can evidence confer certainty?",
                "type": "note",
                "concept-type": "aporia",
                "claims": [],
                "mocs": [EPISTEMICS_TITLE],
                "body": "A standing disagreement over whether evidence can make a claim certain.",
            },
        ],
        "conflicts": [_conflict("aporia", ACCEPTED_ID, "Recorded as a standing aporia.")],
    },
}

CONFLICT_CASE_NAMES = tuple(_CONFLICT_CASES)


def _mirror_source(source_id: str, title: str, created: str, author: str, slug: str, prose: str) -> str:
    """Return a klyreon conflict-source article: its front matter, heading and prose."""
    return (
        "---\n"
        f"id: {source_id}\n"
        f'title: "Source: {title}"\n'
        f"created: {created}\n"
        "type: article\n"
        "tags:\n"
        "- epistemics\n"
        f"article-author: {author}\n"
        "article-publication: example.net\n"
        f"article-url: https://example.net/{slug}\n"
        "---\n"
        f"\n# Source: {title}\n\n{prose}\n"
    )


# One mirror source per conflict case, rebuilt from klyreon's ``conflict-sources`` files.
# Each argues toward its case's shape against the accepted thesis (or, for the
# rejected-target case, agrees with the thesis the vault already refused).
CONFLICT_SOURCES: dict[str, str] = {
    "conflict-aporia-doubt": _mirror_source(
        "conflict-aporia-doubt",
        "certainty is a psychological state, not an evidential one",
        "2026-05-02T09:00:00+02:00",
        "C. One",
        "aporia",
        "Certainty is a feeling about a claim, not a property evidence can confer. No\n"
        "amount of evidence crosses a claim from probable to certain; the crossing\n"
        "happens in the knower, not in the warrant. This contests the thesis that\n"
        "certainty is reachable by sufficient evidence, yet both positions are\n"
        "defensible and neither refutes the other.",
    ),
    "conflict-refine": _mirror_source(
        "conflict-refine",
        "certainty holds only within a fixed frame of assumptions",
        "2026-05-02T09:05:00+02:00",
        "C. Two",
        "refine",
        "Converging evidence makes a claim certain, but only relative to a fixed frame\n"
        "of background assumptions. Change the frame and the certainty lapses. This\n"
        "narrows the thesis that certainty is reachable by sufficient evidence rather\n"
        "than denying it.",
    ),
    "conflict-supersede": _mirror_source(
        "conflict-supersede",
        "certainty is reachable, and the earlier framing was wrong",
        "2026-05-02T09:10:00+02:00",
        "C. Three",
        "supersede",
        "The thesis that enough converging evidence makes a claim certain is wrong and\n"
        "should be withdrawn. Convergence alone never confers certainty; what confers it\n"
        "is the independence of the evidential lines. This new claim replaces the old\n"
        "thesis outright: the old thesis should no longer be held.",
    ),
    "conflict-rejected-target": _mirror_source(
        "conflict-rejected-target",
        "knowledge is never certain, only ever probable",
        "2026-05-02T09:15:00+02:00",
        "C. Four",
        "rejected",
        "No claim is ever certain; all knowledge remains merely probable. This agrees\n"
        "with the thesis the vault already refused, that all knowledge is merely\n"
        "probable, so it corroborates an existing rejection rather than opening a new\n"
        "disagreement.",
    ),
    "conflict-aporia-note": _mirror_source(
        "conflict-aporia-zettel",
        "the certainty question is a standing impasse",
        "2026-05-02T09:20:00+02:00",
        "C. Five",
        "aporia-zettel",
        "Whether evidence can confer certainty is a question that has resisted\n"
        "resolution for centuries. The case for the thesis that certainty is reachable\n"
        "by sufficient evidence and the case against it are equally matched. This is\n"
        "best recorded as a standing aporia rather than decided.",
    ),
}


def conflict_payload(name: str) -> dict[str, object]:
    """Return a fresh copy of one conflict case as a wire-shaped (aliased) payload dict."""
    return copy.deepcopy(_CONFLICT_CASES[name])


# --------------------------------------------------------------------------- #
# Ingest pipeline helpers: a seeded git vault, mirror source files and a backend
# that records every request instead of calling a model.
# --------------------------------------------------------------------------- #


def init_conflict_vault(root: Path, folder_rel: str = TIROMEX_REL) -> Path:
    """Write the conflict baseline notes into the folder, commit them, return the repo top."""
    folder = root / folder_rel
    folder.mkdir(parents=True, exist_ok=True)
    for note_id, text in conflict_vault_notes(folder_rel).items():
        (folder / f"{note_id}.md").write_text(text, encoding="utf-8")
    return init_git_vault(root, folder_rel)


@dataclass(frozen=True)
class IngestBed:
    """A committed conflict vault plus one mirror root named ``git``."""

    top: Path
    paths: TiromexPaths
    mirror: Path
    mirrors: MirrorRoots


def make_ingest_bed(paths: TiromexPaths, mirror: Path) -> IngestBed:
    """Seed and commit the conflict vault at ``paths.vault_root``; register ``mirror`` as root ``git``."""
    folder_rel = paths.folder.relative_to(paths.vault_root).as_posix()
    top = init_conflict_vault(paths.vault_root, folder_rel)
    mirror.mkdir(parents=True, exist_ok=True)
    return IngestBed(top=top, paths=paths, mirror=mirror, mirrors=MirrorRoots({"git": mirror}))


def citing(paths: TiromexPaths, citation: str) -> dict[str, NoteSnapshot]:
    """Tiromex notes whose ``source::`` holds ``citation``, keyed by note handle."""
    snapshots, _ = read_snapshots(paths)
    return {note_handle(paths, rel): snap for rel, snap in snapshots.items() if citation in sources(snap.note.data)}


def journals(paths: TiromexPaths) -> list[Path]:
    """Every run journal file under the tiromex ``runs`` folder, sorted."""
    return sorted((paths.folder / "runs").glob("*.md"))


def subjects(top: Path, since: str) -> list[str]:
    """Commit subjects in ``since..HEAD``, oldest first."""
    return git(top, "log", "--reverse", "--format=%s", f"{since}..HEAD").stdout.splitlines()


def changed_files(top: Path, sha: str) -> list[str]:
    """Repo-relative paths the commit ``sha`` touched, sorted."""
    return sorted(git(top, "show", "--name-only", "--format=", sha).stdout.split())


def edit(target: str, title: str, statement: str) -> dict[str, object]:
    """Return a wire-shaped edit of the note handle ``target`` with claim ``c1``."""
    return {
        "target": target,
        "title": title,
        "concept-type": "thesis",
        "claims": [{"id": "c1", "statement": statement}],
        "body": f"{statement} Restated after the source changed.",
    }


def write_source(mirror_root: Path, rel: str, text: str, mtime: float) -> Path:
    """Write a mirror source file with the given modification time; return its path."""
    target = mirror_root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    os.utime(target, (mtime, mtime))
    return target


def draft(title: str, statement: str, *, mocs: list[str] | None = None) -> dict[str, object]:
    """Return a wire-shaped thesis draft with claim ``c1``, filed under the epistemics index by default."""
    return {
        "title": title,
        "type": "note",
        "concept-type": "thesis",
        "claims": [{"id": "c1", "statement": statement}],
        "mocs": [EPISTEMICS_TITLE] if mocs is None else mocs,
        "body": f"{statement} The source argues it at length.",
    }


Reply = dict[str, object]


class RecordingBackend:
    """A ``Backend`` that records every request and replies from a list or a callable.

    A list is consumed in order; a callable gets the ``LLMRequest`` and returns the wire
    payload or raises (``BackendError``, ``KeyboardInterrupt``, ...). Each reply is
    validated against the requested schema the way a real backend validates it.
    """

    name = "recording"
    unattended_safe = True

    def __init__(self, replies: list[Reply] | Callable[[LLMRequest], Reply]) -> None:
        self._replies = replies if callable(replies) else list(replies)
        self.requests: list[LLMRequest] = []
        self.timeouts: list[float] = []

    def complete(
        self, request: LLMRequest, schema: type[SchemaT], *, timeout: float, model: str | None = None
    ) -> SchemaT:
        self.requests.append(request)
        self.timeouts.append(timeout)
        if callable(self._replies):
            reply = self._replies(request)
        elif self._replies:
            reply = self._replies.pop(0)
        else:
            raise AssertionError(f"RecordingBackend has no reply left for request {len(self.requests)}")
        return validate_payload(schema, reply, backend=self.name)

    @property
    def prompts(self) -> list[str]:
        """Every recorded prompt, in call order."""
        return [request.as_text() for request in self.requests]
