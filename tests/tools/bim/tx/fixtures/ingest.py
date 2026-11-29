"""Git scratch-vault helpers for the ``bim tx`` ingest tests.

This module imports no pytest: ``tools/lib/qualify_bim_tx.py`` loads it by file path.
Every repository it makes lives under a directory the caller names (a pytest
``tmp_path`` or a runner's temp dir), never inside the checkout.
"""

from __future__ import annotations

import copy
import os
import subprocess
from pathlib import Path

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


def conflict_payload(name: str) -> dict[str, object]:
    """Return a fresh copy of one conflict case as a wire-shaped (aliased) payload dict."""
    return copy.deepcopy(_CONFLICT_CASES[name])
