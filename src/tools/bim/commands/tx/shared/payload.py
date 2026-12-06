"""The strict ingest payload a backend returns for one source (PRD 00153).

Every model forbids extra keys, so ``require_strict_schema(IngestPayload)`` passes,
and the wire schema carries the hyphenated aliases.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .format import ConceptType, DoubtMode

__all__ = [
    "ConflictEntry",
    "ConflictShape",
    "CorroborationEntry",
    "DoubtTarget",
    "IngestPayload",
    "LinkTarget",
    "NewNoteType",
    "NoteDraft",
    "NoteEdit",
    "PayloadClaim",
    "PayloadDoubt",
]

_STRICT = ConfigDict(extra="forbid", populate_by_name=True)

# The values of ``format.NEW_NOTE_TYPES``, spelled out so the wire schema carries an enum.
NewNoteType = Literal["note", "definition", "procedure", "cheatsheet", "snippet", "course", "ai-prompt"]


class PayloadClaim(BaseModel):
    """One claim of a note: a short id and its statement."""

    model_config = _STRICT

    id: str = Field(min_length=1)
    statement: str = Field(min_length=1)


class DoubtTarget(BaseModel):
    """The note handle (and optionally its claim) a doubt points at."""

    model_config = _STRICT

    to: str = Field(min_length=1)
    claim: str | None = None


class PayloadDoubt(BaseModel):
    """One Pyrrhonian doubt on a note or one of its claims."""

    model_config = _STRICT

    mode: DoubtMode
    claim: str | None = None
    rationale: str = Field(min_length=1)
    target: DoubtTarget | None = None


class NoteDraft(BaseModel):
    """A new concept note; ``mocs`` are index-note titles, with or without ``"§ "``."""

    model_config = _STRICT

    title: str = Field(min_length=1)
    type: NewNoteType = "note"
    concept_type: ConceptType = Field(alias="concept-type")
    claims: list[PayloadClaim] = Field(default_factory=list)
    doubts: list[PayloadDoubt] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    mocs: list[str] = Field(min_length=1)
    body: str = Field(min_length=1)


class NoteEdit(BaseModel):
    """A rewrite of a note from this source's provenance, named by its handle."""

    model_config = _STRICT

    target: str = Field(min_length=1)
    title: str = Field(min_length=1)
    concept_type: ConceptType = Field(alias="concept-type")
    claims: list[PayloadClaim] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    body: str = Field(min_length=1)


# The validator's claim rule, encoded in the wire schema so a grammar-constrained
# backend cannot return what ``validator._check_claims`` rejects: a claim-bearing
# note holds 1 to 3 claims, an aporia none, a question or example up to 3.
_Bearing = Literal[ConceptType.THESIS, ConceptType.ARGUMENT, ConceptType.OBSERVATION]
_Open = Literal[ConceptType.QUESTION, ConceptType.EXAMPLE]


class BearingNoteDraft(NoteDraft):
    concept_type: _Bearing = Field(alias="concept-type")
    claims: list[PayloadClaim] = Field(min_length=1, max_length=3)


class AporiaNoteDraft(NoteDraft):
    concept_type: Literal[ConceptType.APORIA] = Field(alias="concept-type")
    claims: list[PayloadClaim] = Field(default_factory=list, max_length=0)


class OpenNoteDraft(NoteDraft):
    concept_type: _Open = Field(alias="concept-type")
    claims: list[PayloadClaim] = Field(default_factory=list, max_length=3)


class BearingNoteEdit(NoteEdit):
    concept_type: _Bearing = Field(alias="concept-type")
    claims: list[PayloadClaim] = Field(min_length=1, max_length=3)


class AporiaNoteEdit(NoteEdit):
    concept_type: Literal[ConceptType.APORIA] = Field(alias="concept-type")
    claims: list[PayloadClaim] = Field(default_factory=list, max_length=0)


class OpenNoteEdit(NoteEdit):
    concept_type: _Open = Field(alias="concept-type")
    claims: list[PayloadClaim] = Field(default_factory=list, max_length=3)


# A plain union, not a discriminated one: Pydantic writes a "discriminator" keyword for
# the latter, which the Claude CLI's strict --json-schema check rejects. Each member's
# concept-type Literal still selects exactly one member.
AnyNoteDraft = BearingNoteDraft | AporiaNoteDraft | OpenNoteDraft
AnyNoteEdit = BearingNoteEdit | AporiaNoteEdit | OpenNoteEdit


class ConflictShape(str, Enum):
    """How a new note meets an existing claim it conflicts with."""

    APORIA = "aporia"
    REFINE = "refine"
    SUPERSEDE = "supersede"


class LinkTarget(BaseModel):
    """The note handle (and optionally its claim) a conflict or corroboration points at."""

    model_config = _STRICT

    to: str = Field(min_length=1)
    claim: str | None = None


class ConflictEntry(BaseModel):
    """A conflict between a new note of this payload and an existing note."""

    model_config = _STRICT

    new_note: int = Field(ge=0, alias="new-note")
    new_claim: str | None = Field(default=None, alias="new-claim")
    target: LinkTarget
    shape: ConflictShape
    rationale: str = ""


class CorroborationEntry(BaseModel):
    """A new note of this payload that agrees with an existing note."""

    model_config = _STRICT

    new_note: int = Field(ge=0, alias="new-note")
    target: LinkTarget
    rationale: str = ""


class IngestPayload(BaseModel):
    """Everything the backend proposes for one source."""

    model_config = _STRICT

    notes: list[AnyNoteDraft] = Field(default_factory=list)
    edits: list[AnyNoteEdit] = Field(default_factory=list)
    conflicts: list[ConflictEntry] = Field(default_factory=list)
    corroborations: list[CorroborationEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_indexes_and_targets(self) -> IngestPayload:
        entries: list[ConflictEntry | CorroborationEntry] = [*self.conflicts, *self.corroborations]
        for entry in entries:
            if entry.new_note >= len(self.notes):
                msg = f"new-note {entry.new_note} does not index one of the {len(self.notes)} notes"
                raise ValueError(msg)
        targets = [edit.target for edit in self.edits]
        if len(set(targets)) != len(targets):
            raise ValueError(f"edit targets must be unique, got {targets}")
        return self
