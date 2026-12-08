"""The tiromex ingest prompt ships inside the package and loads via importlib.resources."""

from __future__ import annotations

import json
import re
from importlib import resources
from typing import TYPE_CHECKING

from bim.commands.tx.shared.payload import IngestPayload
from bim.shared.llm.base import wire_schema

if TYPE_CHECKING:
    from bim.commands.tx.shared.paths import TiromexPaths

__all__ = [
    "DEFAULT_VOICE",
    "MAX_PROMPT_BYTES",
    "STARTER_MARKER",
    "VOICE_FILE",
    "PromptTooLargeError",
    "assemble_prompt",
    "load_voice",
]

DEFAULT_VOICE = (
    "Write in clear, direct, declarative prose. Paraphrase the source into the "
    "vault's own voice; never copy its wording. Prefer short sentences and "
    "concrete nouns. State claims plainly without hedging. Second person is "
    "avoided; write about the idea, not the reader."
)
VOICE_FILE = "voice.md"
STARTER_MARKER = "Describe the voice every concept zettel is drafted in"
MAX_PROMPT_BYTES = 2_000_000

_TEMPLATE_RESOURCE = "ingest.md"
_FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
_H1_LINE = re.compile(r"^#[ \t]+\S.*$\n?", re.MULTILINE)


class PromptTooLargeError(ValueError):
    """The assembled prompt exceeds :data:`MAX_PROMPT_BYTES` in UTF-8."""


def load_voice(paths: TiromexPaths) -> tuple[str, str | None]:
    """Return ``(voice_text, warning)`` from ``<folder>/voice.md``.

    With front matter, the voice is the body without its H1. A missing file,
    empty text, or text holding :data:`STARTER_MARKER` gives
    :data:`DEFAULT_VOICE` and a warning the caller should surface; so does a
    symlink, which is never followed, and a file that cannot be read or is not
    UTF-8, with the cause in the warning.
    """
    voice_file = paths.folder / VOICE_FILE
    if voice_file.is_symlink():  # the target may be a private note outside the folder; never send it
        return DEFAULT_VOICE, f"{voice_file} is a symlink, not read; using the built-in default voice"
    if not voice_file.is_file():
        return DEFAULT_VOICE, f"no {VOICE_FILE} at {voice_file}; using the built-in default voice"
    try:
        text = voice_file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return DEFAULT_VOICE, f"cannot read {voice_file} ({exc}); using the built-in default voice"
    front = _FRONT_MATTER.match(text)
    if front is not None:
        text = _H1_LINE.sub("", text[front.end() :], count=1)
    text = text.strip()
    if not text or STARTER_MARKER in text:
        return DEFAULT_VOICE, f"{voice_file} is empty or still the starter text; using the built-in default voice"
    return text, None


def assemble_prompt(
    *,
    source_text: str,
    citation: str,
    claim_set: str,
    own_notes: str,
    voice: str,
    max_body_lines: int,
) -> str:
    """Fill the ingest template with everything the backend needs in one string.

    Raises:
        PromptTooLargeError: When the UTF-8 prompt exceeds :data:`MAX_PROMPT_BYTES`.
    """
    template = resources.files(__package__).joinpath(_TEMPLATE_RESOURCE).read_text(encoding="utf-8")
    prompt = template.format(
        voice=voice,
        max_body_lines=max_body_lines,
        claim_set=claim_set,
        own_notes=own_notes,
        citation=citation,
        source_text=source_text,
        response_schema=json.dumps(wire_schema(IngestPayload)),
    )
    size = len(prompt.encode("utf-8"))
    if size > MAX_PROMPT_BYTES:
        raise PromptTooLargeError(f"prompt too large: {size} bytes")
    return prompt
