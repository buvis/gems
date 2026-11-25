"""Byte regexes and link helpers of migrate_ids.py (spike, PRD 00162); migrate_ids re-exports every name.

Design: docs/dev/project-management/designs/00162-bim-migrate-ids-to-utc-v1-design.md
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import Path

# Frontmatter is edited as bytes, never as YAML.
_EOL = rb"[ \t]*(?:[ \t]#[^\r\n]*)?\r?$"  # trailing blanks, optional YAML comment, CR
FRONTMATTER = re.compile(rb"\A---\r?\n(.*?\r?\n)?---[ \t]*(?:\r?\n|\Z)", re.S)
ID_LINE = re.compile(rb"^id:[ \t]*([\"']?)(\d{14}|\d{12})\1" + _EOL, re.M)
TYPE_DOCUMENT = re.compile(rb"^type:[ \t]*([\"']?)document\1" + _EOL, re.M)
DATE_LINE = re.compile(rb"^date:[ \t]*([\"']?)(.*?)\1" + _EOL, re.M)
# blockquote (captured) and list-item prefixes
_CONTAINER = rb"[ \t]*((?:>[ \t]?)+)?(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)?"
_CLOSER = rb"[ \t]*(?(%d)(?:>[ \t]?)*)"  # a blockquote prefix only when the opener (group %d) had one
FENCE = re.compile(
    rb"^" + _CONTAINER + rb"(`{3,})[^\n]*\n.*?(?:^" + _CLOSER % 1 + rb"\2`*[ \t]*\r?$|\Z)"
    rb"|^" + _CONTAINER + rb"(~{3,})[^\n]*\n.*?(?:^" + _CLOSER % 3 + rb"\4~*[ \t]*\r?$|\Z)",
    re.S | re.M,
)
# type with no value on its line, a block scalar, or a YAML anchor, tag or alias
TYPE_BLOCK = re.compile(rb"^type:[ \t]*(?:[|>&!*][^\r\n]*)?\r?$", re.M)
INLINE_CODE = re.compile(rb"(?<!`)(`+)(?!`)(?:(?!\n[ \t]*\r?\n).)*?(?<!`)\1(?!`)", re.S)
_WIKILINK_TARGET = re.compile(rb"\[\[([^\[\]|#\n]*)")


# --- protected spans and references -------------------------------------------
def protected_spans(data: bytes) -> list[tuple[int, int]]:
    """Fence spans first (a closer may outrun the opener; a fence may sit in a blockquote; an unclosed
    fence runs to EOF), then INLINE_CODE spans only between fences, so a backtick never pairs across one."""
    spans: list[tuple[int, int]] = []
    start = 0
    for fence in [*FENCE.finditer(data), None]:
        end = fence.start() if fence else len(data)
        spans.extend(m.span() for m in INLINE_CODE.finditer(data, start, end))
        if fence:
            spans.append(fence.span())
            start = fence.end()
    return spans


def _unprotected(data: bytes) -> list[tuple[int, int]]:
    gaps, pos = [], 0
    for start, end in protected_spans(data):
        gaps.append((pos, start))
        pos = end
    gaps.append((pos, len(data)))
    return gaps


def stem_pattern(stems: Iterable[str]) -> re.Pattern[bytes]:
    """[[ + optional folder path ending in / + one stem + optional .md, then | or # or ]]."""
    alts = b"|".join(re.escape(stem.encode()) for stem in sorted(stems, key=len, reverse=True))
    return re.compile(rb"(\[\[(?:[^\[\]|#\n]*/)?)(" + alts + rb")(?=(?:\.md)?(?:\\?\||#|\]\]))")


def rewrite_references(data: bytes, pattern: re.Pattern[bytes], stem_map: Mapping[str, str]) -> tuple[bytes, int]:
    """One pass over the unprotected spans; returns new bytes and the count of rewritten references."""
    parts: list[bytes] = []
    count = pos = 0
    for start, end in _unprotected(data):
        new, n = pattern.subn(lambda m: m.group(1) + stem_map[m.group(2).decode()].encode(), data[start:end])
        parts += [data[pos:start], new]
        count += n
        pos = end
    return b"".join(parts), count


def _link_targets(blobs: Iterable[bytes]) -> set[str]:
    """Casefolded last path component of every wikilink target in unprotected spans."""
    targets = set()
    for data in blobs:
        for start, end in _unprotected(data):
            for m in _WIKILINK_TARGET.finditer(data, start, end):
                target = m.group(1).removesuffix(b"\\").removesuffix(b".md").rsplit(b"/", 1)[-1]
                targets.add(target.decode(errors="replace").casefold())
    return targets


def leftover_pattern(stems: Iterable[str]) -> re.Pattern[bytes]:
    """Looser than stem_pattern: an old stem as a token in a link target, not an attachment."""
    alts = b"|".join(re.escape(stem.encode()) for stem in sorted(stems, key=len, reverse=True))
    return re.compile(
        rb"\[\[[^\]|#\n\\]*?(?<![0-9A-Za-z_-])(" + alts + rb")"
        rb"(?![0-9A-Za-z_-])(?!\.(?!md(?![0-9A-Za-z]))[0-9A-Za-z])[^\]|#\n\\]*(?:\\?\||#|\]\])"
    )


def _hits(files: Mapping[Path, bytes], pattern: re.Pattern[bytes]) -> list[Path]:
    """Files with a pattern match in an unprotected span."""
    return [p for p, data in files.items() if any(pattern.search(data, a, b) for a, b in _unprotected(data))]
