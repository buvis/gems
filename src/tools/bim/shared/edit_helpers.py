from __future__ import annotations

import re
from typing import Any

_EDIT_FIELD_MAP = {"title": "title", "zettel_type": "type", "processed": "processed", "publish": "publish"}


def split_pairs(items: tuple[str, ...], flag: str) -> dict[str, str]:
    """Split key=value items, stripping the key and keeping the value verbatim."""
    result: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"invalid {flag} '{item}': use key=value")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"invalid {flag} '{item}': use key=value")
        result[key] = value
    return result


def check_backmatter(entries: dict[str, str]) -> dict[str, str]:
    """Validate backmatter entries and return a new dict with stripped values."""
    result: dict[str, str] = {}
    for key, value in entries.items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", key):
            raise ValueError(f"invalid backmatter key '{key}': use lowercase letters, digits and '-'")
        stripped = value.strip()
        if not stripped or "\n" in stripped or "\r" in stripped:
            raise ValueError(f"backmatter '{key}' needs a value on one line")
        result[key] = stripped
    return result


def build_edit_changes(kwargs: dict[str, Any], extra_sets: tuple[str, ...]) -> dict[str, Any]:
    """Extract edit changes from kwargs and --set flags."""
    changes: dict[str, Any] = {}
    for kwarg_key, change_key in _EDIT_FIELD_MAP.items():
        value = kwargs.get(kwarg_key)
        if value is not None:
            changes[change_key] = value
    tags = kwargs.get("tags")
    if tags is not None:
        changes["tags"] = [t.strip() for t in tags.split(",") if t.strip()]
    changes.update(split_pairs(extra_sets, "--set"))
    return changes
