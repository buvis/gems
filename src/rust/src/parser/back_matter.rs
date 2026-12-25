use indexmap::IndexMap;

use regex::Regex;
use std::sync::LazyLock;

use super::front_matter::{from_single_document, is_empty_value, kind_name};
use crate::types::YamlValue;

const REFERENCE_SEPARATOR: &str = "\n---\n";
static FIRST_HEADING_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^#{1,6} .+").unwrap());
static REFERENCE_LIST_RE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"\n---\n(?:---\n)?(?:[ \t]*(?:#.*)?\n)*[ \t]*- +[^\s:]+[ \t]*:(?:[: \t\n]|$)").unwrap()
});
static SECTION_RE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\n\n#{1,6} [^\n]+(?:\n\n|\n?\z)").unwrap());

static DATAVIEW_KEY_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^(\S+)::").unwrap());

/// Extract back matter (reference section) from content.
/// Returns (parsed reference dict, content with back matter removed), or an error message when
/// the back matter does not parse or is not a list of mappings.
pub fn extract_reference(
    content: &str,
) -> Result<(Option<IndexMap<String, YamlValue>>, String), String> {
    let Some(first) = content.find(REFERENCE_SEPARATOR) else {
        return Ok((None, content.to_string()));
    };

    // A blank-separated heading starts a new section until a reference list begins.
    // After that point a heading-like line is a YAML comment.
    let mut start = first;
    if FIRST_HEADING_RE.is_match(content[..first].trim_start()) {
        let tail = &content[first..];
        let end = REFERENCE_LIST_RE.find(tail).map_or(tail.len(), |m| m.start());
        if let Some(heading) = SECTION_RE.find_iter(&tail[..end]).last() {
            let section = first + heading.start();
            let Some(offset) = content[section..].find(REFERENCE_SEPARATOR) else {
                return Ok((None, content.to_string()));
            };
            start = section + offset;
        }
    }

    let raw = content[start + REFERENCE_SEPARATOR.len()..].trim_end();
    if !raw.is_empty()
        && raw.lines().all(|line| line.trim().is_empty() || line.trim_start().starts_with('#'))
    {
        return Err("Failed to parse reference: only comments after the rule".to_string());
    }
    let preprocessed = quote_unsafe_strings(&fix_dataview_keys(raw));

    // Back matter is parsed as list of single-key dicts, then merged
    let reference = from_single_document(&preprocessed)
        .map_err(|err| err.to_string())
        .and_then(merge_reference_list)
        .map_err(|err| format!("Failed to parse reference: {err}"))?;

    Ok((Some(reference), content[..start].trim_end().to_string()))
}

/// Fix Obsidian dataview keys: `key::` -> `key:`
fn fix_dataview_keys(text: &str) -> String {
    text.lines()
        .map(|line| {
            DATAVIEW_KEY_RE
                .replace(line, |caps: &regex::Captures| {
                    format!("{}:", caps.get(1).unwrap().as_str())
                })
                .to_string()
        })
        .collect::<Vec<_>>()
        .join("\n")
}

/// Quote values containing unsafe YAML chars (`:`, `[`, `]`) if not already quoted.
fn quote_unsafe_strings(text: &str) -> String {
    text.lines()
        .map(|line| {
            let (key, value) = if let Some((k, v)) = line.split_once(": ") {
                (k, v.to_string())
            } else if line.ends_with(':') {
                (line.trim_end_matches(':'), String::new())
            } else {
                return line.to_string();
            };

            let needs_quoting = (value.contains(':') || value.contains('[') || value.contains(']'))
                && !value.starts_with('"')
                && !value.ends_with('"');

            if needs_quoting {
                format!("{}: \"{}\"", key, value)
            } else {
                format!("{}: {}", key, value)
            }
        })
        .collect::<Vec<_>>()
        .join("\n")
}

/// Merge YAML list-of-dicts into a single dict.
/// Duplicate keys become lists. An empty value gives an empty dict; any other shape is an error.
fn merge_reference_list(val: serde_yml::Value) -> Result<IndexMap<String, YamlValue>, String> {
    let mut map: IndexMap<String, YamlValue> = IndexMap::new();

    let items = match val {
        serde_yml::Value::Sequence(seq) => seq,
        val if is_empty_value(&val) => return Ok(map),
        val => return Err(format!("expected a list, got {}", kind_name(&val))),
    };

    for item in items {
        let serde_yml::Value::Mapping(mapping) = item else {
            return Err(format!("expected a mapping, got {}", kind_name(&item)));
        };
        for (k, v) in mapping {
            let key = k.trim_end_matches(':').to_string();
            let value = YamlValue::from(v);

            if let Some(existing) = map.get_mut(&key) {
                // Convert to list on collision
                match existing {
                    YamlValue::List(list) => list.push(value),
                    _ => {
                        let prev = std::mem::replace(existing, YamlValue::Null);
                        *existing = YamlValue::List(vec![prev, value]);
                    }
                }
            } else {
                map.insert(key, value);
            }
        }
    }

    Ok(map)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_extract_reference_preserves_key_order() {
        let content = "\
## Content

Body text.

---
- zebra: last animal
- alpha: first letter
- middle: center
- beta: second letter
";
        let (reference, _) = extract_reference(content).unwrap();
        let reference = reference.expect("should parse reference");
        let keys: Vec<&str> = reference.keys().map(|k| k.as_str()).collect();
        assert_eq!(keys, vec!["zebra", "alpha", "middle", "beta"]);
    }

    #[test]
    fn test_extract_reference_preserves_order_with_many_keys() {
        // Enough keys that HashMap would almost certainly shuffle them
        let content = "\
## Content

Body.

---
- key-z: z
- key-a: a
- key-m: m
- key-f: f
- key-r: r
- key-c: c
- key-x: x
- key-e: e
- key-p: p
- key-b: b
";
        let (reference, _) = extract_reference(content).unwrap();
        let reference = reference.expect("should parse reference");
        let keys: Vec<&str> = reference.keys().map(|k| k.as_str()).collect();
        assert_eq!(
            keys,
            vec![
                "key-z", "key-a", "key-m", "key-f", "key-r", "key-c", "key-x", "key-e", "key-p",
                "key-b"
            ]
        );
    }
}
