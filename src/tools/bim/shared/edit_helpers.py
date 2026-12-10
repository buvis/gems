from __future__ import annotations

import re
from typing import Any

_EDIT_FIELD_MAP = {"title": "title", "zettel_type": "type", "processed": "processed", "publish": "publish"}


_BACKMATTER_KEY = re.compile(r"[a-z0-9][a-z0-9-]*")


def split_pairs(items: tuple[str, ...], option: str) -> dict[str, str]:
    """Split repeated ``key=value`` options; a value without ``=`` is an error."""
    pairs: dict[str, str] = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key.strip():
            raise ValueError(f"invalid {option} '{item}': use key=value")
        pairs[key.strip()] = value
    return pairs


def check_backmatter(entries: dict[str, str]) -> dict[str, str]:
    """Return ``entries`` with stripped values; reject a bad key or an empty or multi-line value."""
    checked: dict[str, str] = {}
    for key, value in entries.items():
        if not _BACKMATTER_KEY.fullmatch(key):
            raise ValueError(f"invalid backmatter key '{key}': use lowercase letters, digits and '-'")
        text = str(value).strip()
        if not text or "\n" in text or "\r" in text:
            raise ValueError(f"backmatter '{key}' needs a value on one line")
        checked[key] = text
    return checked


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
