from __future__ import annotations

import re
from typing import Any

_EDIT_FIELD_MAP = {"title": "title", "zettel_type": "type", "processed": "processed", "publish": "publish"}


_BACKMATTER_KEY = re.compile(r"[a-z0-9][a-z0-9-]*")


def _split_pair(item: str, option: str) -> tuple[str, str]:
    key, sep, value = item.partition("=")
    if not sep or not key.strip():
        raise ValueError(f"invalid {option} '{item}': use key=value")
    return key.strip(), value


def split_pairs(items: tuple[str, ...], option: str) -> dict[str, str]:
    """Split repeated ``key=value`` options; a value without ``=`` is an error, a repeated key keeps its last value."""
    return dict(_split_pair(item, option) for item in items)


def collect_pairs(items: tuple[str, ...], option: str) -> dict[str, str | list[str]]:
    """Split repeated ``key=value`` options; a repeated key collects its values in order."""
    collected: dict[str, list[str]] = {}
    for item in items:
        key, value = _split_pair(item, option)
        collected.setdefault(key, []).append(value)
    return {key: values[0] if len(values) == 1 else values for key, values in collected.items()}


def _check_key(key: str) -> str:
    if not _BACKMATTER_KEY.fullmatch(key):
        raise ValueError(f"invalid backmatter key '{key}': use lowercase letters, digits and '-'")
    return key


def check_backmatter(entries: dict[str, str | list[str]]) -> dict[str, str | list[str]]:
    """Return ``entries`` with stripped values, each kept once; one value stays a string.

    A bad key, or an empty or multi-line value, is an error.
    """
    checked: dict[str, str | list[str]] = {}
    for key, value in entries.items():
        _check_key(key)
        values: list[str] = []
        for item in value if isinstance(value, list) else [value]:
            text = str(item).strip()
            if not text or "\n" in text or "\r" in text:
                raise ValueError(f"backmatter '{key}' needs a value on one line")
            if text not in values:
                values.append(text)
        if not values:
            raise ValueError(f"backmatter '{key}' needs a value on one line")
        checked[key] = values[0] if len(values) == 1 else values
    return checked


def build_backmatter_edits(
    backmatter: tuple[str, ...], backmatter_add: tuple[str, ...], backmatter_del: tuple[str, ...]
) -> list[tuple[str, dict[str, Any]]]:
    """Return ``(target, changes)`` for each backmatter option in use, as ``UpdateZettelUseCase`` takes them."""
    edits: list[tuple[str, dict[str, Any]]] = [
        ("reference", check_backmatter(collect_pairs(backmatter, "--backmatter"))),
        ("reference_extend", check_backmatter(collect_pairs(backmatter_add, "--backmatter-add"))),
        ("reference_delete", dict.fromkeys(_check_key(key) for key in backmatter_del)),
    ]
    return [(target, changes) for target, changes in edits if changes]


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
