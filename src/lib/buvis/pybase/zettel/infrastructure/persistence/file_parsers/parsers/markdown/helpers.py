from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, cast

import yaml
from buvis.pybase.formatting import StringOperator
from buvis.pybase.zettel.naive_timezone import calendar_date, localize

from .back_matter_preprocessor import (
    ZettelParserMarkdownBackMatterPreprocessor as BMPreprocessor,
)
from .front_matter_preprocessor import (
    ZettelParserMarkdownFrontMatterPreprocessor as FMPreprocessor,
)


class _ZettelSafeLoader(yaml.SafeLoader):
    """SafeLoader without YAML 1.1 sexagesimal int resolver.

    PyYAML parses ``11:30`` as int 690 (base-60). We replace the int
    resolver regex with one that drops the sexagesimal alternative,
    keeping time-like strings as strings to match Rust serde_yml.

    Timestamps are not resolved implicitly either, so date text stays a
    string like in Rust serde_yml; ``localize_front_matter`` applies the
    shared date-text rule to front matter. An explicit ``!!timestamp`` tag
    yields its text, so the shared rule decides it too.
    """


# PyYAML's int resolver uses one regex covering binary, octal, decimal, hex,
# AND sexagesimal. We rebuild without the sexagesimal alternative
# (^[1-9][0-9_]*(?::[0-5]?[0-9])+$).
_INT_NO_SEXA = re.compile(
    r"^[-+]?0b[0-1_]+$"
    r"|^[-+]?0[0-7_]+$"
    r"|^[-+]?(?:0|[1-9][0-9_]*)$"
    r"|^[-+]?0x[0-9a-fA-F_]+$",
)

# Deep-copy the parent's resolvers to avoid mutating yaml.SafeLoader,
# swap the int pattern, and drop the timestamp resolver
_ZettelSafeLoader.yaml_implicit_resolvers = {
    k: [
        (tag, _INT_NO_SEXA if tag == "tag:yaml.org,2002:int" else regexp)
        for tag, regexp in v
        if tag != "tag:yaml.org,2002:timestamp"
    ]
    for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _construct_timestamp_text(loader: yaml.SafeLoader, node: yaml.ScalarNode) -> str:
    """Read an explicit !!timestamp tag as its text, so the shared date-text rule decides it."""
    return loader.construct_scalar(node)


_ZettelSafeLoader.add_constructor("tag:yaml.org,2002:timestamp", _construct_timestamp_text)

METADATA_SECTION_REGEX = r"---\n(.*?)\n---"
REFERENCE_SEPARATOR = "\n---\n"
REFERENCE_LIST_RE = re.compile(r"\n---\n(?:---\n)?(?:[ \t]*(?:#.*)?\n)*[ \t]*- +[^\s:]+[ \t]*:(?:[: \t\n]|$)")
SECTION_RE = re.compile(r"\n\n#{1,6} [^\n]+(?:\n\n|\n?\Z)")
HEADING_REGEX = r"(#{1,6} .+?)\n"
# A heading with no newline after it counts only at the start of a line.
LAST_HEADING_RE = re.compile(r"^#{1,6} .+\Z", re.MULTILINE)
# The shared date-text rule (PRD 00229); Rust `DATE_TEXT_RE` holds the same body. Use with fullmatch only.
DATE_TEXT_REGEX = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T"
    r"|[Tt ](?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]+)?(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
    r"| (?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?: ?[+-](?:[01][0-9]|2[0-3]):?[0-5][0-9])?)?"
)


def extract_metadata(content: str) -> tuple[dict[str, Any] | None, str]:
    match = re.search(METADATA_SECTION_REGEX, content, re.DOTALL)

    if not match:
        return None, content

    front_matter = FMPreprocessor.preprocess(match.group(1))

    try:
        metadata = cast(
            dict[str, Any],
            yaml.load(front_matter, Loader=_ZettelSafeLoader) or {},  # noqa: S506
        )
    except yaml.YAMLError as e:
        msg = f"Failed to parse metadata: {e}"
        raise ValueError(msg) from e

    content_without_front_matter = content.replace(match.group(0), "", 1)

    return localize_front_matter(metadata), content_without_front_matter


def localize_front_matter(value: Any) -> Any:
    """Read naive front matter dates in the configured zone, recursing into dicts and lists."""
    if isinstance(value, dict):
        return {key: localize_front_matter(item) for key, item in value.items()}
    if isinstance(value, list):
        return [localize_front_matter(item) for item in value]
    if isinstance(value, date) and not isinstance(value, datetime):
        return calendar_date(value)
    if isinstance(value, datetime):
        return localize(value)
    if isinstance(value, str):
        return parsed if (parsed := parse_date_text(value)) is not None else value
    return value


def parse_date_text(text: str) -> datetime | None:
    """Read text by the shared date-text rule; naive text resolves in the configured zone.

    Returns None when the text does not match the rule, names an invalid
    calendar date, or falls outside the representable UTC range.
    """
    if DATE_TEXT_REGEX.fullmatch(text) is None:
        return None
    year, month, day = int(text[0:4]), int(text[5:7]), int(text[8:10])
    try:
        if len(text) in (10, 11):
            result: datetime = calendar_date(date(year, month, day))
        else:
            hour, minute, second = int(text[11:13]), int(text[14:16]), int(text[17:19])
            rest = text[19:]
            fraction = re.match(r"\.[0-9]+", rest)
            if fraction:
                rest = rest[fraction.end() :]
            rest = rest.removeprefix(" ")
            if rest == "":
                result = localize(datetime(year, month, day, hour, minute, second))
            else:
                if rest in ("Z", "z"):
                    tz = timezone.utc
                else:
                    sign = 1 if rest[0] == "+" else -1
                    tz = timezone(sign * timedelta(hours=int(rest[1:3]), minutes=int(rest[-2:])))
                result = datetime(year, month, day, hour, minute, second, tzinfo=tz)
        result.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None
    return result


def _merge_reference_items(reference_raw: object) -> dict[str, Any]:
    if not isinstance(reference_raw, list):
        msg = f"Failed to parse reference: expected a list, got {type(reference_raw).__name__}"
        raise ValueError(msg)
    reference: dict[str, Any] = {}

    for item in reference_raw:
        if not isinstance(item, dict):
            msg = f"Failed to parse reference: expected a mapping, got {type(item).__name__}"
            raise ValueError(msg)
        for key, value in item.items():
            if not isinstance(key, str):
                msg = f"Failed to parse reference: expected a string key, got {type(key).__name__}"
                raise ValueError(msg)
            key = key.rstrip(":")

            if key not in reference:
                reference[key] = value
            else:
                existing = reference[key]

                if isinstance(existing, list):
                    existing.append(value)
                else:
                    reference[key] = [existing, value]

    return reference


def extract_reference(content: str) -> tuple[dict[str, Any] | None, str]:
    start = content.find(REFERENCE_SEPARATOR)
    if start == -1:
        return None, content

    # Ignore rules in earlier sections. A heading inside a reference list is a YAML comment.
    if re.match(r"#{1,6} .+", content[:start].lstrip()):
        fields = REFERENCE_LIST_RE.search(content, start)
        end = fields.start() if fields else len(content)
        for heading in SECTION_RE.finditer(content, start, end):
            start = heading.start()
        start = content.find(REFERENCE_SEPARATOR, start)
        if start == -1:
            return None, content

    raw_reference_content = content[start + len(REFERENCE_SEPARATOR) :].rstrip()
    if raw_reference_content and all(
        not line.strip() or line.lstrip().startswith("#") for line in raw_reference_content.splitlines()
    ):
        msg = "Failed to parse reference: only comments after the rule"
        raise ValueError(msg)
    preprocessed_reference_content = BMPreprocessor.preprocess(raw_reference_content)

    try:
        reference_raw = (
            yaml.load(
                preprocessed_reference_content,
                Loader=_ZettelSafeLoader,  # noqa: S506
            )
            or []
        )
        reference = _merge_reference_items(reference_raw)
    except yaml.YAMLError as e:
        msg = f"Failed to parse reference: {e}"
        raise ValueError(msg) from e

    return reference, content[:start].rstrip()


def normalize_dict_keys(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        msg = f"Failed to parse metadata: expected a mapping, got {type(data).__name__}"
        raise ValueError(msg)
    return {StringOperator.as_note_field_name(key): value for key, value in data.items()}


def split_content_into_sections(content: str) -> list[tuple[str, str]]:
    last = LAST_HEADING_RE.search(content)
    head = content[: last.start()] if last else content
    parts = re.split(HEADING_REGEX, head)
    # parts[0] is the text before the first heading (skip)
    sections = [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]

    if last:
        # The first section takes the title, so a lone subheading must not be the first.
        if not sections and (head.strip() or not last.group().startswith("# ")):
            sections.append(("", head))
        sections.append((last.group(), ""))

    return sections or [("", content)]
