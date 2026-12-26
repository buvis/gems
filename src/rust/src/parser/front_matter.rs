use chrono_tz::Tz;
use indexmap::IndexMap;
use noyalib::cst::{parse_document, GreenChild, GreenNode, SyntaxKind};

use regex::Regex;
use std::sync::LazyLock;

use crate::types::YamlValue;

static METADATA_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?s)---\n(.*?)\n---").unwrap());

/// Match tag/tags lines with inline values (not YAML list form).
/// Uses `[ \t]*` instead of `\s*` to avoid matching across newlines.
static TAG_LINE_RE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?m)^(?:tag|tags):[ \t]*(\S.*)$").unwrap());

/// Extract front matter YAML from markdown content.
/// Returns (parsed metadata, content with front matter removed), or an error message when the
/// front matter does not parse or is not a mapping.
pub fn extract_metadata(
    content: &str,
    tz: Tz,
) -> Result<(Option<IndexMap<String, YamlValue>>, String), String> {
    let Some(caps) = METADATA_RE.captures(content) else {
        return Ok((None, content.to_string()));
    };

    let raw_front = caps.get(1).unwrap().as_str();
    let preprocessed = normalize_tags(raw_front);

    let yaml_val = parse_terminal(&preprocessed)
        .map_err(|err| format!("Failed to parse metadata: {err}"))?;

    let metadata = yaml_to_map(yaml_val, tz)?;
    let without = content.replacen(caps.get(0).unwrap().as_str(), "", 1);

    Ok((Some(metadata), without))
}

/// Kind, start and parent entry of the final token when it reaches the end of the input.
fn last_token(src: &str) -> Option<(SyntaxKind, usize, usize)> {
    fn walk(
        node: &GreenNode,
        mut offset: usize,
        mut entry: usize,
        last: &mut Option<(SyntaxKind, usize, usize, usize)>,
    ) {
        if matches!(
            node.kind(),
            SyntaxKind::MappingEntry | SyntaxKind::SequenceItem
        ) {
            entry = offset;
        }
        for child in node.children() {
            match child {
                GreenChild::Node(inner) => walk(inner, offset, entry, last),
                GreenChild::Token { kind, len } => {
                    *last = Some((*kind, offset, offset + *len as usize, entry))
                }
            }
            offset += child.text_len();
        }
    }
    let doc = parse_document(src).ok()?;
    let mut last = None;
    walk(doc.syntax(), 0, 0, &mut last);
    last.filter(|&(_, _, end, _)| end == src.len())
        .map(|(kind, start, _, entry)| (kind, start, entry))
}

/// True when a whitespace-only final line contributes content after literal indentation.
fn literal_ends_in_whitespace_content(tail: &str, entry_indent: usize, indicators: &str) -> bool {
    let Some((_, body)) = tail.split_once('\n') else {
        return false;
    };
    let Some((earlier, last)) = body.rsplit_once('\n') else {
        return false;
    };
    if last.is_empty() || !last.bytes().all(|byte| matches!(byte, b' ' | b'\t')) {
        return false;
    }
    let Some(first_content) = earlier.split('\n').find(|line| {
        !line
            .trim_end_matches('\r')
            .trim_start_matches(' ')
            .is_empty()
    }) else {
        return false;
    };
    let indent = indicators
        .bytes()
        .find(|byte| matches!(byte, b'1'..=b'9'))
        .map_or_else(
            || first_content.len() - first_content.trim_start_matches(' ').len(),
            |digit| entry_indent + usize::from(digit - b'0'),
        );
    last.len() > indent && last.as_bytes()[..indent].iter().all(|&byte| byte == b' ')
}

/// Use strip chomping when the parser would add a line break at EOF.
/// Keep chomping also needs this correction for a literal whitespace-only content line.
fn strip_chomp(src: &str, start: usize, indicators: &str, replace_keep: bool) -> Option<String> {
    if let Some(keep) = indicators.find('+') {
        let keep = start + keep;
        return replace_keep.then(|| format!("{}-{}", &src[..keep], &src[keep + 1..]));
    }
    (!indicators.contains('-')).then(|| format!("{}-{}", &src[..start + 1], &src[start + 1..]))
}

/// Parse front matter the way PyYAML reads it, correcting what serde_yml gets wrong at the
/// end of the input (the regex drops the block's final newline):
/// - a terminal literal/folded scalar whose last line has no line break is clipped by serde_yml
///   to one trailing newline; PyYAML keeps none, so the header gains a strip indicator.
/// - a terminal bare key (`empty:`) fails to parse, or parses as the string `"child:"`, so it is
///   retried with the final newline.
///
/// Syntax is inspected only when the text can end in either form.
fn parse_terminal(text: &str) -> Result<serde_yml::Value, serde_yml::Error> {
    let last = (text.contains(['|', '>']) || text.ends_with(':'))
        .then(|| last_token(text))
        .flatten();
    let mut text = text.to_string();
    let mut bare_key = false;
    if let Some((kind, start, entry)) = last {
        let tail = &text[start..];
        match kind {
            SyntaxKind::LiteralScalar | SyntaxKind::FoldedScalar => {
                let indicators = tail
                    .split([' ', '\t', '\r', '\n', '#'])
                    .next()
                    .unwrap_or("");
                let entry_indent = text[..entry].rsplit('\n').next().unwrap_or("").len();
                let whitespace_content = kind == SyntaxKind::LiteralScalar
                    && literal_ends_in_whitespace_content(tail, entry_indent, indicators);
                let unterminated = tail
                    .rsplit('\n')
                    .next()
                    .is_some_and(|line| !line.trim().is_empty());
                if let Some(fixed) = (unterminated || whitespace_content)
                    .then(|| strip_chomp(&text, start, indicators, whitespace_content))
                    .flatten()
                {
                    text = fixed;
                }
            }
            SyntaxKind::PlainScalar => bare_key = tail.ends_with(':'),
            _ => {}
        }
    }
    let with_newline = format!("{text}\n");
    let (first, second) = if bare_key {
        (&with_newline, &text)
    } else {
        (&text, &with_newline)
    };
    from_single_document(first).or_else(|err| from_single_document(second).map_err(|_| err))
}

/// Parse one YAML document; a stream of more than one is an error, because serde_yml would
/// silently keep only the first. A front matter block can hold a '---' line only on its first line
/// (the block regex ends at the first "\n---"), back matter can hold one on any line, and a '...'
/// line can appear anywhere in both; the marker check covers all of them.
pub(super) fn from_single_document(src: &str) -> Result<serde_yml::Value, serde_yml::Error> {
    let may_have_markers = src
        .lines()
        .any(|line| line.starts_with("...") || line.starts_with("---"));
    if may_have_markers {
        let docs = noyalib::load_all(src).map_err(|e| serde_yml::Error::Parse(e.to_string()))?;
        if docs.len() > 1 {
            return Err(serde_yml::Error::Parse(
                "the block holds more than one YAML document".to_string(),
            ));
        }
    }
    serde_yml::from_str(src)
}

/// Preprocess tag/tags lines: normalize brackets, commas, hashes into YAML list.
fn normalize_tags(text: &str) -> String {
    TAG_LINE_RE
        .replace_all(text, |caps: &regex::Captures| {
            let key_line = caps.get(0).unwrap().as_str();
            let key = key_line.split(':').next().unwrap();
            let tags_part = caps.get(1).unwrap().as_str();

            // Remove unsafe chars
            let cleaned = tags_part
                .replace(['[', ']'], "")
                .replace(", ", " ")
                .replace(',', " ");

            // Remove hashes and split
            let tags: Vec<&str> = cleaned
                .split_whitespace()
                .map(|t| t.trim_start_matches('#'))
                .collect();

            format!("{}: [{}]", key, tags.join(", "))
        })
        .to_string()
}

/// True for a value that is empty in Python's sense (`yaml.load(...) or ...`).
pub(super) fn is_empty_value(val: &serde_yml::Value) -> bool {
    use serde_yml::Value;

    match val {
        Value::Null => true,
        Value::Bool(b) => !b,
        Value::String(s) => s.is_empty(),
        Value::Sequence(seq) => seq.is_empty(),
        Value::Mapping(mapping) => mapping.is_empty(),
        Value::Number(n) => n.as_f64() == 0.0,
        Value::Tagged(_) => false,
    }
}

/// Python's type name for a value, as its parser reports a wrong shape.
pub(super) fn kind_name(val: &serde_yml::Value) -> &'static str {
    use serde_yml::Value;

    match val {
        Value::Null => "NoneType",
        Value::Bool(_) => "bool",
        Value::String(_) => "str",
        Value::Sequence(_) => "list",
        Value::Mapping(_) => "dict",
        Value::Number(n) if n.is_i64() => "int",
        Value::Number(_) => "float",
        Value::Tagged(_) => "tagged",
    }
}

/// Convert a serde_yml::Value into our IndexMap<String, YamlValue>.
/// An empty value gives an empty map; any other non-mapping is an error.
fn yaml_to_map(val: serde_yml::Value, tz: Tz) -> Result<IndexMap<String, YamlValue>, String> {
    match val {
        serde_yml::Value::Mapping(mapping) => Ok(mapping
            .into_iter()
            .map(|(k, v)| (k, YamlValue::from_front_matter(v, tz)))
            .collect()),
        val if is_empty_value(&val) => Ok(IndexMap::new()),
        val => Err(format!(
            "Failed to parse metadata: expected a mapping, got {}",
            kind_name(&val)
        )),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_extract_simple_front_matter() {
        let content = "---\nid: 42\ntitle: Simple test note\ndate: 2024-01-15 10:30:00 +00:00\ntype: note\ntags:\n  - testing\n  - parity\npublish: true\nprocessed: false\n---\n\n## Content\n\nThis is a simple test note.\n";
        let (meta, remaining) = extract_metadata(content, crate::types::DEFAULT_NAIVE_TZ).unwrap();
        assert!(meta.is_some(), "Front matter should be parsed");
        let meta = meta.unwrap();
        assert_eq!(meta.get("id").and_then(|v| v.as_int()), Some(42));
        assert_eq!(
            meta.get("title").and_then(|v| v.as_str()),
            Some("Simple test note")
        );
        assert!(remaining.contains("## Content"));
    }

    #[test]
    fn trailing_bare_key_parses_as_null() {
        let (meta, _) =
            extract_metadata("---\nid: 1\nempty:\n---\n", crate::types::DEFAULT_NAIVE_TZ).unwrap();
        let meta = meta.expect("front matter ending in a bare key must parse");
        assert_eq!(meta.get("id").and_then(|v| v.as_int()), Some(1));
        assert!(matches!(meta.get("empty"), Some(YamlValue::Null)));
    }

    #[test]
    fn trailing_nested_bare_key_parses_as_null() {
        let (meta, _) = extract_metadata(
            "---\nid: 1\nparent:\n  child:\n---\n",
            crate::types::DEFAULT_NAIVE_TZ,
        )
        .unwrap();
        let meta = meta.expect("front matter ending in a nested bare key must parse");
        match meta.get("parent") {
            Some(YamlValue::Dict(d)) => assert!(matches!(d.get("child"), Some(YamlValue::Null))),
            other => panic!("parent should be a dict, got {other:?}"),
        }
    }

    #[test]
    fn trailing_block_scalar_gains_no_newline() {
        for style in ["|", ">"] {
            let content = format!("---\nid: 1\nnote: {style}\n  ends with:\n---\n");
            let (meta, _) = extract_metadata(&content, crate::types::DEFAULT_NAIVE_TZ).unwrap();
            let meta = meta.expect("block scalar front matter must parse");
            assert_eq!(
                meta.get("note").and_then(|v| v.as_str()),
                Some("ends with:"),
                "style {style}"
            );
        }
    }

    fn last_str(front: &str, key: &str) -> Option<String> {
        let content = format!("---\nid: 1\n{front}\n---\n");
        let (meta, _) = extract_metadata(&content, crate::types::DEFAULT_NAIVE_TZ).unwrap();
        meta?.get(key).and_then(|v| v.as_str()).map(String::from)
    }

    #[test]
    fn trailing_quoted_colon_string_is_kept() {
        assert_eq!(last_str("note: 'ends:'", "note").as_deref(), Some("ends:"));
        assert_eq!(
            last_str("note: \"ends:\"", "note").as_deref(),
            Some("ends:")
        );
    }

    #[test]
    fn trailing_block_scalar_keeps_intentional_breaks() {
        assert_eq!(
            last_str("note: |\n  two\n  lines", "note").as_deref(),
            Some("two\nlines")
        );
        assert_eq!(last_str("note: |\n  a\n", "note").as_deref(), Some("a\n"));
        assert_eq!(last_str("note: |+\n  a\n", "note").as_deref(), Some("a\n"));
        assert_eq!(
            last_str("note: >\n  folded\n  line", "note").as_deref(),
            Some("folded line")
        );
        assert_eq!(
            last_str("note: >\n  folded\n", "note").as_deref(),
            Some("folded\n")
        );
        assert_eq!(
            last_str("note: |2 # c\n  ends with:", "note").as_deref(),
            Some("ends with:")
        );
    }

    #[test]
    fn trailing_literal_preserves_spaces_without_inventing_a_line_break() {
        for (front, expected) in [
            ("note: |\n  a\n   ", "a\n "),
            ("note: |+\n  a\n   ", "a\n "),
            ("note: |-\n  a\n   ", "a\n "),
            ("note: |2 # indent\n    a\n   ", "  a\n "),
            ("note: |\n  a\n  \t", "a\n\t"),
            ("note: |\n  a\n  ", "a\n"),
            ("note: |+\n  a\n   \n", "a\n \n"),
        ] {
            assert_eq!(
                last_str(front, "note").as_deref(),
                Some(expected),
                "{front:?}"
            );
        }
    }

    #[test]
    fn trailing_nested_literal_uses_the_mapping_indent() {
        let content = "---\nid: 1\nparent:\n  - note: |2+\n      a\n       \n---\n";
        let (meta, _) = extract_metadata(content, crate::types::DEFAULT_NAIVE_TZ).unwrap();
        let meta = meta.expect("front matter must parse");
        let Some(YamlValue::List(items)) = meta.get("parent") else {
            panic!("parent must be a sequence");
        };
        let YamlValue::Dict(item) = &items[0] else {
            panic!("sequence item must be a mapping");
        };
        assert_eq!(item.get("note").and_then(YamlValue::as_str), Some("a\n "));
    }

    #[test]
    fn trailing_malformed_yaml_is_an_error() {
        // The contract changed: malformed front matter is an error, not missing metadata.
        let content = "---\nid: 1\nbad: [unclosed\n---\n";
        let err = extract_metadata(content, crate::types::DEFAULT_NAIVE_TZ)
            .expect_err("malformed YAML must be an error");
        assert!(err.starts_with("Failed to parse metadata: "), "{err:?}");
    }

    #[test]
    fn test_normalize_inline_tags() {
        let content = "---\nid: 1\ntag: [foo, bar, #baz]\n---\n";
        let (meta, _) = extract_metadata(content, crate::types::DEFAULT_NAIVE_TZ).unwrap();
        assert!(meta.is_some());
        // tag should be normalized to a YAML list
        let tags = meta.unwrap();
        assert!(tags.contains_key("tag"));
    }
}
