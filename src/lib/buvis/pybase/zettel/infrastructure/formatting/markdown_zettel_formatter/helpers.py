"""Module for processing and formatting metadata.

This module provides functions to process metadata dictionaries, convert datetime objects to strings,
format metadata into YAML, and handle string formatting in YAML outputs.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from itertools import count
from typing import Any

import yaml
from buvis.pybase.zettel.naive_timezone import CalendarDate, calendar_date, to_naive_timezone


def process_metadata(
    metadata: dict[str, Any],
    first_keys: tuple[str, ...],
) -> dict[str, Any]:
    """Process and return the full metadata with required keys first, followed by others.

    Args:
        metadata: The original metadata dictionary.
        first_keys: Tuple of keys which should appear first in the returned dictionary.

    Returns:
        Processed metadata dictionary with specified keys ordered first and the
        rest in their written order, as the vault's templates lay them out.
    """

    return {
        **{key: metadata[key] for key in first_keys if key in metadata},
        **{k: v for k, v in metadata.items() if k not in first_keys},
    }


def convert_datetimes(full_metadata: dict[str, Any]) -> list[str]:
    """Convert datetime objects to formatted strings and return keys that were converted.

    Args:
        full_metadata: Metadata dictionary potentially containing datetime objects.

    Returns:
        List of keys for which the datetime values were converted.
    """
    datetime_keys: list[str] = []
    memo: dict[int, Any] = {}

    for key, value in full_metadata.items():
        if isinstance(value, datetime):
            datetime_keys.append(key)
            full_metadata[key] = _datetime_text(value)
        else:
            full_metadata[key] = _convert_nested(value, memo)

    return datetime_keys


def _datetime_text(value: datetime) -> str:
    local = to_naive_timezone(value)
    # Only a value read from date-only text goes back as a date (PRD 00232).
    # Compare in UTC: == on two values of one zone's gap is False for different tzinfo objects.
    if isinstance(value, CalendarDate) and local.astimezone(timezone.utc) == calendar_date(local.date()).astimezone(
        timezone.utc
    ):
        return local.date().isoformat()
    result = local.replace(microsecond=0)
    # PyYAML and the Rust core read no offset with seconds (LMT), so write those in UTC.
    offset = result.utcoffset()
    if offset and offset % timedelta(minutes=1):
        result = result.astimezone(timezone.utc)
    return result.isoformat()


class _PlainDatetime(str):
    """Datetime text that the YAML dumper writes unquoted."""


def _convert_nested(value: Any, memo: dict[int, Any]) -> Any:
    """Return a copy of ``value`` with nested datetimes as plain datetime text.

    Shared lists and mappings stay shared in the copy, so YAML aliases survive.
    """
    if isinstance(value, datetime):
        return _PlainDatetime(_datetime_text(value))
    if id(value) in memo:
        return memo[id(value)]
    if isinstance(value, list):
        converted_list: list[Any] = []
        memo[id(value)] = converted_list
        converted_list.extend(_convert_nested(item, memo) for item in value)
        return converted_list
    if isinstance(value, dict):
        converted_dict: dict[Any, Any] = {}
        memo[id(value)] = converted_dict
        converted_dict.update({k: _convert_nested(v, memo) for k, v in value.items()})
        return converted_dict
    return value


def _represent_plain_datetime(dumper: yaml.Dumper, data: _PlainDatetime) -> yaml.Node:
    return dumper.represent_scalar("tag:yaml.org,2002:timestamp", str(data))


def metadata_to_yaml(
    full_metadata: dict[str, Any],
    datetime_keys: list[str],
) -> str:
    """Convert metadata dictionary to a YAML-formatted string without quotes on datetime keys.

    Args:
        full_metadata: Metadata dictionary with datetime objects converted to strings.
        datetime_keys: List of keys that have datetime values converted to strings.

    Returns:
        YAML formatted string with unquoted datetime values. ``tags`` is a flow
        list on one line (``tags: [a, b]``), as the vault's notes write it.
    """
    anchors = count(1)

    class MetadataDumper(yaml.Dumper):
        def generate_anchor(self, _node: yaml.Node) -> str:
            # Separate key dumps still share one YAML document's anchor namespace.
            return f"id{next(anchors):03d}"

    MetadataDumper.add_representer(_PlainDatetime, _represent_plain_datetime)

    metadata_str = "\n".join(
        yaml.dump(
            {key: value},
            Dumper=MetadataDumper,
            default_flow_style=None if key == "tags" else False,
            width=float("inf") if key == "tags" else 80,
            sort_keys=False,
            allow_unicode=True,
        ).strip()
        for key, value in full_metadata.items()
    )
    if not full_metadata:
        metadata_str = "{}"
    datetime_regex = re.compile(rf"^({'|'.join(datetime_keys)}): '([^']*)'(.*)$", flags=re.MULTILINE)

    return datetime_regex.sub(r"\1: \2\3", metadata_str)


def format_metadata(metadata: dict[str, Any], first_keys: tuple[str, ...]) -> str:
    """Format the metadata into a YAML string with specified keys ordered first and datetimes unquoted.

    Args:
        metadata: The original metadata dictionary.
        first_keys: Tuple of keys which should appear first in the formatted output.

    Returns:
        Formatted YAML string.
    """
    full_metadata = process_metadata(metadata, first_keys)
    datetime_keys = convert_datetimes(full_metadata)
    metadata_str = metadata_to_yaml(full_metadata, datetime_keys)

    return metadata_str


def format_reference(reference: dict[str, Any]) -> str:
    """Format reference dictionary into a string with key-value pairs.

    A list value is written as one line per item, the form both parsers read back as a list.

    Args:
        reference: Dictionary containing reference data.

    Returns:
        Formatted reference string.
    """
    formatted_reference = "\n"

    for key, value in reference.items():
        for item in value if isinstance(value, list) and value else [value]:
            if not item and not isinstance(item, (int, float)):
                formatted_reference += f"- {key}::\n"
            else:
                formatted_reference += f"- {key}:: {str(item).lstrip()}\n"

    return formatted_reference.rstrip()


def convert_markdown_to_preserve_line_breaks(text: str) -> str:
    r"""
    Convert multiline markdown text to preserve line breaks.

    This function adds two spaces at the end of each non-empty line in the
    input text to force line breaks in markdown, while preserving empty lines.

    Args:
        text: The input markdown text to be converted

    Returns:
        The converted markdown text with preserved line breaks

    Examples:
        >>> text = "Line one.\\nLine two.\\n\\nLine three."
        >>> print(convert_markdown_to_preserve_line_breaks(text))
        Line one.
        Line two.

        Line three.
    """
    lines = text.split("\n")  # Split the text into lines
    converted_lines = []

    for line in lines:
        if line.strip():  # Check if the line is not empty
            converted_lines.append(line + "  ")
        else:
            converted_lines.append(line)  # Preserve empty lines

    return "\n".join(converted_lines)  # Join the lines back into a single string


def format_sections(sections: list[tuple[str, str]]) -> str:
    """Format sections list into a string with headings and content.

    Args:
        sections: List of tuples containing section headings and content.

    Returns:
        Formatted sections string.
    """

    formatted = []
    for heading, content in sections:
        body = content.strip("\n")
        formatted.append(f"\n{heading}\n\n{body}" if body.strip() else f"\n{heading}")
    return "\n".join(formatted)
