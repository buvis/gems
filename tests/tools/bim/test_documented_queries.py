"""Every inline query that bim's docs and agent skill show must parse."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from bim.dependencies import parse_query_string

ROOT = Path(__file__).resolve().parents[3]
DOCS = ["src/tools/bim/SKILL.md", "docs/source/tools/bim.rst", "docs/source/bim-query-examples.md"]
INLINE_QUERY = re.compile(r"bim \w+ (?:[^'\n]* )?-q '([^']+)'")


@pytest.mark.parametrize("doc", DOCS)
def test_documented_inline_queries_parse(doc: str) -> None:
    queries = INLINE_QUERY.findall((ROOT / doc).read_text(encoding="utf-8"))
    assert queries, f"{doc} shows no inline query"

    rejected = []
    for query in queries:
        try:
            parse_query_string(query)
        except (ValueError, TypeError, AttributeError) as exc:
            rejected.append(f"{query}: {exc}")

    assert not rejected, "\n".join(rejected)
