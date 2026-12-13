"""Per-vault tx source records: the hash of every mirror file ingested last."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

from buvis.pybase.filesystem import atomic_write_text

from bim.commands.tx.shared.paths import tx_state_dir

if TYPE_CHECKING:
    import datetime as dt
    from pathlib import Path

    from bim.commands.tx.shared.paths import TiromexPaths

STATE_VERSION = 1


class StateError(RuntimeError):
    """The source state file exists but cannot be read or parsed."""


@dataclass(frozen=True, slots=True)
class SourceRecord:
    """The last ingest of one source."""

    sha256: str  # lowercase hex sha256 of the file bytes
    ingested_at: str  # ISO 8601 aware timestamp of the successful commit


def vault_digest(paths: TiromexPaths) -> str:
    """Return the first 12 hex digits of the sha256 of the resolved vault root."""
    return hashlib.sha256(str(paths.vault_root.resolve()).encode()).hexdigest()[:12]


def state_file(paths: TiromexPaths) -> Path:
    """Return the state file of the vault (not created)."""
    return tx_state_dir() / f"sources-{vault_digest(paths)}.json"


def load_records(paths: TiromexPaths) -> dict[str, SourceRecord]:
    """Return the records keyed by citation string ``mirror:<root>/<rel>``.

    A missing file gives ``{}``. Creates nothing.

    Raises:
        StateError: The file is unreadable, not UTF-8 JSON, or not
            ``{"version": 1, "sources": {<citation>: {"sha256": str, "ingested_at": str}}}``.
    """
    target = state_file(paths)
    try:
        data = json.loads(target.read_bytes().decode("utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        msg = f"cannot read {target}: {exc}"
        raise StateError(msg) from exc
    sources = data.get("sources") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("version") != STATE_VERSION or not isinstance(sources, dict):
        msg = f"{target} is not a version {STATE_VERSION} source state file"
        raise StateError(msg)
    records: dict[str, SourceRecord] = {}
    for citation, entry in sources.items():
        if not (
            isinstance(entry, dict)
            and isinstance(entry.get("sha256"), str)
            and isinstance(entry.get("ingested_at"), str)
        ):
            msg = f"{target} has a bad record for {citation}"
            raise StateError(msg)
        records[citation] = SourceRecord(sha256=entry["sha256"], ingested_at=entry["ingested_at"])
    return records


def _write(paths: TiromexPaths, records: dict[str, SourceRecord]) -> None:
    target = state_file(paths)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": STATE_VERSION, "sources": {key: asdict(value) for key, value in sorted(records.items())}}
    atomic_write_text(target, json.dumps(payload, indent=2) + "\n")


def save_record(paths: TiromexPaths, citation: str, record: SourceRecord) -> None:
    """Store ``record`` under ``citation``; run under the caller's run lock.

    Raises:
        StateError: The existing file cannot be read; it is left as it is.
    """
    _write(paths, {**load_records(paths), citation: record})


def move_record(paths: TiromexPaths, old: str, new: str, record: SourceRecord) -> None:
    """Drop ``old`` and store ``record`` under ``new`` in one atomic write.

    Raises:
        StateError: The existing file cannot be read; it is left as it is.
    """
    records = {key: value for key, value in load_records(paths).items() if key != old}
    _write(paths, {**records, new: record})


def write_last_maintain(now: dt.datetime) -> None:
    """Set ``last_maintain`` to ``now.isoformat()`` in ``state.json``, keeping every other key.

    A missing or non-object file starts from ``{}``.

    Raises:
        StateError: The existing file cannot be read or is not UTF-8 JSON; it is left as it is.
    """
    target = tx_state_dir() / "state.json"
    try:
        data = json.loads(target.read_bytes().decode("utf-8"))
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError) as exc:  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        msg = f"cannot read {target}: {exc}"
        raise StateError(msg) from exc
    if not isinstance(data, dict):
        data = {}
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(target, json.dumps({**data, "last_maintain": now.isoformat()}, indent=2) + "\n")
