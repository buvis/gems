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
/// Returns (parsed metadata, content with front matter removed).
pub fn extract_metadata(content: &str, tz: Tz) -> (Option<IndexMap<String, YamlValue>>, String) {
    let Some(caps) = METADATA_RE.captures(content) else {
        return (None, content.to_string());
    };

    let raw_front = caps.get(1).unwrap().as_str();
    let preprocessed = normalize_tags(raw_front);

    let yaml_val = match parse_terminal(&preprocessed) {
        Some(v) => v,
        None => return (None, content.to_string()),
    };

    let metadata = yaml_to_map(yaml_val, tz);
    let without = content.replacen(caps.get(0).unwrap().as_str(), "", 1);

    (Some(metadata), without)
}

/// Kind and start offset of the final token of `src`, when it reaches the end of the input.
fn last_token(src: &str) -> Option<(SyntaxKind, usize)> {
    fn walk(node: &GreenNode, mut offset: usize, last: &mut Option<(SyntaxKind, usize, usize)>) {
        for child in node.children() {
            match child {
                GreenChild::Node(inner) => walk(inner, offset, last),
                GreenChild::Token { kind, len } => {
                    *last = Some((*kind, offset, offset + *len as usize))
                }
            }
            offset += child.text_len();
        }
    }
    let doc = parse_document(src).ok()?;
    let mut last = None;
    walk(doc.syntax(), 0, &mut last);
    last.filter(|&(_, _, end)| end == src.len())
        .map(|(kind, start, _)| (kind, start))
}

/// Insert a strip-chomp `-` into a block scalar header unless it already has a chomp indicator.
fn strip_chomp(src: &str, start: usize) -> Option<String> {
    let header_end = src[start..].find('\n').map_or(src.len(), |i| start + i);
    let header = &src[start..header_end];
    let indicators = header.split([' ', '\t', '#']).next().unwrap_or("");
    if indicators.contains(['+', '-']) {
        return None;
    }
    Some(format!("{}-{}", &src[..start + 1], &src[start + 1..]))
}

/// Parse front matter the way PyYAML reads it, correcting what serde_yml gets wrong at the
/// end of the input (the regex drops the block's final newline):
/// - a terminal literal/folded scalar whose last line has no line break is clipped by serde_yml
///   to one trailing newline; PyYAML keeps none, so the header gains a strip indicator.
/// - a terminal bare key (`empty:`) fails to parse, or parses as the string `"child:"`, so it is
///   retried with the final newline.
///
/// Syntax is inspected only when the text can end in either form.
fn parse_terminal(text: &str) -> Option<serde_yml::Value> {
    let last = (text.contains(['|', '>']) || text.ends_with(':'))
        .then(|| last_token(text))
        .flatten();
    let mut text = text.to_string();
    let mut bare_key = false;
    if let Some((kind, start)) = last {
        let tail = &text[start..];
        let unterminated = tail
            .rsplit('\n')
            .next()
            .is_some_and(|l| !l.trim().is_empty());
        match kind {
            SyntaxKind::LiteralScalar | SyntaxKind::FoldedScalar if unterminated => {
                if let Some(fixed) = strip_chomp(&text, start) {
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
    serde_yml::from_str(first)
        .or_else(|_| serde_yml::from_str(second))
        .ok()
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

/// Convert a serde_yml::Value (expected Mapping) into our IndexMap<String, YamlValue>.
fn yaml_to_map(val: serde_yml::Value, tz: Tz) -> IndexMap<String, YamlValue> {
    let mut map = IndexMap::new();

    if let serde_yml::Value::Mapping(mapping) = val {
        for (k, v) in mapping {
            map.insert(k, YamlValue::from_front_matter(v, tz));
        }
    }

    map
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_extract_simple_front_matter() {
        let content = "---\nid: 42\ntitle: Simple test note\ndate: 2024-01-15 10:30:00 +00:00\ntype: note\ntags:\n  - testing\n  - parity\npublish: true\nprocessed: false\n---\n\n## Content\n\nThis is a simple test note.\n";
        let (meta, remaining) = extract_metadata(content, crate::types::DEFAULT_NAIVE_TZ);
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
            extract_metadata("---\nid: 1\nempty:\n---\n", crate::types::DEFAULT_NAIVE_TZ);
        let meta = meta.expect("front matter ending in a bare key must parse");
        assert_eq!(meta.get("id").and_then(|v| v.as_int()), Some(1));
        assert!(matches!(meta.get("empty"), Some(YamlValue::Null)));
    }

    #[test]
    fn trailing_nested_bare_key_parses_as_null() {
        let (meta, _) = extract_metadata(
            "---\nid: 1\nparent:\n  child:\n---\n",
            crate::types::DEFAULT_NAIVE_TZ,
        );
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
            let (meta, _) = extract_metadata(&content, crate::types::DEFAULT_NAIVE_TZ);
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
        let (meta, _) = extract_metadata(&content, crate::types::DEFAULT_NAIVE_TZ);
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
    fn trailing_malformed_yaml_returns_no_metadata() {
        let content = "---\nid: 1\nbad: [unclosed\n---\n";
        let (meta, rest) = extract_metadata(content, crate::types::DEFAULT_NAIVE_TZ);
        assert!(meta.is_none());
        assert_eq!(rest, content);
    }

    #[test]
    fn test_normalize_inline_tags() {
        let content = "---\nid: 1\ntag: [foo, bar, #baz]\n---\n";
        let (meta, _) = extract_metadata(content, crate::types::DEFAULT_NAIVE_TZ);
        assert!(meta.is_some());
        // tag should be normalized to a YAML list
        let tags = meta.unwrap();
        assert!(tags.contains_key("tag"));
    }
}
