use super::*;
use crate::parser::front_matter;
use crate::types::DEFAULT_NAIVE_TZ;
use indexmap::IndexMap;
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};

const PREFIX: &str = "Failed to parse metadata: ";
const NOT_A_MAPPING: &str = "Failed to parse metadata: expected a mapping, got ";

static FILE_COUNTER: AtomicUsize = AtomicUsize::new(0);

fn temp_note_path(tag: &str) -> PathBuf {
    std::env::temp_dir().join(format!(
        "buvis-malformed-{tag}-{}-{}.md",
        std::process::id(),
        FILE_COUNTER.fetch_add(1, Ordering::SeqCst)
    ))
}

fn title_of(meta: &IndexMap<String, YamlValue>) -> Option<&str> {
    meta.get("title").and_then(YamlValue::as_str)
}

fn assert_front_matter_error(content: &str, prefix: &str) -> String {
    match front_matter::extract_metadata(content, DEFAULT_NAIVE_TZ) {
        Err(msg) => {
            assert!(msg.starts_with(prefix), "{content:?} gave {msg:?}");
            msg
        }
        Ok(found) => panic!("{content:?} must be an error, got {found:?}"),
    }
}

#[test]
fn rejects_unclosed_flow_sequence_front_matter() {
    for front in ["id: [1\ntitle: x", "id: 1\ntitle: {x"] {
        let content = format!("---\n{front}\n---\n\n# X\n\nBody.\n");
        let msg = assert_front_matter_error(&content, PREFIX);
        assert!(msg.len() > PREFIX.len(), "error must carry the YAML reason");
    }
}

#[test]
fn accepts_well_formed_front_matter_that_shares_the_malformed_shape() {
    for title in ["x", "y"] {
        let content = format!("---\nid: 1\ntitle: {title}\n---\n\n# X\n\nBody.\n");
        let (meta, rest) = front_matter::extract_metadata(&content, DEFAULT_NAIVE_TZ)
            .expect("well-formed front matter must parse");
        let meta = meta.expect("well-formed front matter must yield metadata");
        assert_eq!(title_of(&meta), Some(title));
        assert!(rest.contains("Body."), "{rest:?}");
        assert!(!rest.contains("title:"), "front matter must be removed: {rest:?}");
    }
}

#[test]
fn rejects_prose_between_two_rules_as_not_a_mapping() {
    for content in [
        "# Head\n\nPara\n\n---\nMiddle prose here\n---\n\nEnd.\n",
        "# Other\n\n---\nAnother loose sentence\n---\n",
    ] {
        assert_front_matter_error(content, NOT_A_MAPPING);
    }
}

#[test]
fn rejects_a_list_block_as_not_a_mapping() {
    for content in ["---\n- a\n- b\n---\n", "---\n- only\n---\n\nBody.\n"] {
        assert_front_matter_error(content, NOT_A_MAPPING);
    }
    let (meta, _) = front_matter::extract_metadata("---\na: 1\nb: 2\n---\n", DEFAULT_NAIVE_TZ)
        .expect("a mapping with the same keys must parse");
    assert_eq!(meta.expect("mapping yields metadata").len(), 2);
}

#[test]
fn empty_front_matter_blocks_stay_ok_and_keep_the_prose() {
    for (block, prose) in [
        ("---\n\n---\n", "First prose."),
        ("---\n# c\n---\n", "Second prose."),
    ] {
        let content = format!("{block}\n{prose}\n");
        let (meta, rest) = front_matter::extract_metadata(&content, DEFAULT_NAIVE_TZ)
            .unwrap_or_else(|e| panic!("{block:?} must stay Ok, got {e:?}"));
        assert!(meta.unwrap_or_default().is_empty(), "{block:?}");
        assert!(rest.contains(prose), "{rest:?}");
    }
}

#[test]
fn content_without_front_matter_is_returned_unchanged() {
    for content in ["# Just a note\n", ""] {
        let (meta, rest) = front_matter::extract_metadata(content, DEFAULT_NAIVE_TZ)
            .unwrap_or_else(|e| panic!("{content:?} must be Ok, got {e:?}"));
        assert!(meta.is_none(), "{content:?}");
        assert_eq!(rest, content);
    }
}

#[test]
fn rejects_a_multi_document_front_matter_block() {
    for prose in ["Some prose", "Other trailing words"] {
        let content = format!("---\nid: 1\n...\n{prose}\n---\n");
        assert_front_matter_error(&content, PREFIX);
    }
}

#[test]
fn rejects_a_multi_document_block_whose_later_document_is_malformed() {
    let content = "---\nid: 1\n...\ntitle: [x\n---\n\nBody.\n";
    assert_front_matter_error(content, PREFIX);
}

#[test]
fn parse_content_surfaces_front_matter_errors_and_keeps_valid_notes() {
    for front in ["id: [1\ntitle: x", "id: 1\ntitle: {x"] {
        let content = format!("---\n{front}\n---\n\n# X\n\nBody.\n");
        match parse_content(&content, DEFAULT_NAIVE_TZ) {
            Err(ParseError::FrontMatter(msg)) => assert!(msg.starts_with(PREFIX), "{msg:?}"),
            other => panic!("{front:?} must be a FrontMatter error, got {other:?}"),
        }
    }
    for title in ["Alpha", "Beta"] {
        let content = format!("---\nid: 1\ntitle: {title}\n---\n\n# X\n\nBody.\n");
        let data = parse_content(&content, DEFAULT_NAIVE_TZ).expect("valid note must parse");
        assert_eq!(title_of(&data.metadata), Some(title));
    }
}

#[test]
fn parse_file_reports_malformed_front_matter_without_touching_the_file() {
    for front in ["id: [1\ntitle: x", "id: 1\ntitle: {x"] {
        let path = temp_note_path("bad");
        let bytes = format!("---\n{front}\n---\n\n# X\n\nBody.\n").into_bytes();
        std::fs::write(&path, &bytes).unwrap();
        let result = parse_file(&path, DEFAULT_NAIVE_TZ);
        let after = std::fs::read(&path).unwrap();
        std::fs::remove_file(&path).unwrap();
        let err = result.expect_err("malformed file must be an error");
        let ParseError::FrontMatter(msg) = &err else {
            panic!("malformed file must be a FrontMatter error, got {err:?}");
        };
        assert!(msg.starts_with(PREFIX), "{msg:?}");
        assert_eq!(err.to_string(), *msg);
        assert_eq!(after, bytes, "the malformed file must not be rewritten");
    }
}

#[test]
fn parse_file_reads_a_valid_file_in_the_same_shape() {
    for title in ["Gamma", "Delta"] {
        let path = temp_note_path("good");
        std::fs::write(&path, format!("---\nid: 1\ntitle: {title}\n---\n\n# X\n")).unwrap();
        let result = parse_file(&path, DEFAULT_NAIVE_TZ);
        std::fs::remove_file(&path).unwrap();
        let data = result.expect("valid file must parse");
        assert_eq!(title_of(&data.metadata), Some(title));
    }
}

#[test]
fn parse_file_reports_a_missing_file_as_a_read_error() {
    let path = temp_note_path("missing");
    let err = parse_file(&path, DEFAULT_NAIVE_TZ).expect_err("missing file must be an error");
    let ParseError::Read(msg) = &err else {
        panic!("missing file must be a Read error, got {err:?}");
    };
    assert!(msg.starts_with("Failed to read "), "{msg:?}");
    let name = path.file_name().unwrap().to_str().unwrap();
    assert!(msg.contains(name), "message must name the path: {msg:?}");
    assert_eq!(err.to_string(), *msg);
}

#[test]
fn falsy_values_give_an_empty_map() {
    for (value, prose) in [
        ("0", "Zero prose."),
        ("0.0", "Float zero prose."),
        ("false", "False prose."),
        ("\"\"", "Empty string prose."),
        ("[]", "Empty list prose."),
    ] {
        let content = format!("---\n{value}\n---\n\n{prose}\n");
        let (meta, rest) = front_matter::extract_metadata(&content, DEFAULT_NAIVE_TZ)
            .unwrap_or_else(|e| panic!("{value:?} must stay Ok, got {e:?}"));
        let meta = meta.unwrap_or_else(|| panic!("{value:?} must yield a map"));
        assert!(meta.is_empty(), "{value:?} gave {meta:?}");
        assert_eq!(rest.trim(), prose, "{value:?}");
    }
    // Near misses: values that look empty but are not stay errors.
    for value in ["\"0\"", "[0]", "0.5", "\" \""] {
        let content = format!("---\n{value}\n---\n\nBody.\n");
        assert_front_matter_error(&content, NOT_A_MAPPING);
    }
}

#[test]
fn non_mapping_kinds_are_named() {
    for (value, kind) in [
        ("5", "int"),
        ("1.5", "float"),
        ("true", "bool"),
        ("\"text\"", "str"),
        ("[1]", "list"),
        ("!x 1", "tagged"),
    ] {
        let content = format!("---\n{value}\n---\n\nBody.\n");
        let msg = assert_front_matter_error(&content, NOT_A_MAPPING);
        assert_eq!(msg, format!("{NOT_A_MAPPING}{kind}"), "{value:?}");
    }
}

const REFERENCE_PREFIX: &str = "Failed to parse reference: ";

fn note_with_tail(tail: &str) -> String {
    format!("---\ntitle: Note\n---\n\n## Body\n\nText.\n\n---\n{tail}")
}

fn assert_back_matter_error(tail: &str) -> String {
    match parse_content(&note_with_tail(tail), DEFAULT_NAIVE_TZ) {
        Err(err) => {
            let ParseError::BackMatter(msg) = &err else {
                panic!("{tail:?} must be a BackMatter error, got {err:?}");
            };
            assert!(msg.starts_with(REFERENCE_PREFIX), "{tail:?} gave {msg:?}");
            assert_eq!(err.to_string(), *msg);
            msg.clone()
        }
        Ok(data) => panic!("{tail:?} must be an error, got {:?}", data.reference),
    }
}

#[test]
fn parse_content_surfaces_malformed_back_matter() {
    for tail in ["- source: {x\n", "- link: ok\n- source: {y\n"] {
        let msg = assert_back_matter_error(tail);
        assert!(msg.len() > REFERENCE_PREFIX.len(), "error must carry the YAML reason");
    }
}

#[test]
fn rejects_back_matter_with_more_than_one_document() {
    for tail in [
        "- source: x\n\n---\n\nTail prose.\n",
        "Middle prose.\n\n---\n- source: x\n",
        "- source: x\n...\n- link: y\n",
    ] {
        assert_back_matter_error(tail);
    }
}

#[test]
fn rejects_back_matter_that_is_not_a_list_of_mappings() {
    for (tail, reason) in [
        ("Some prose after a rule\n", "expected a list, got str"),
        ("key: value\n", "expected a list, got dict"),
        ("- a\n- b\n", "expected a mapping, got str"),
        ("- link: ok\n- just a loose item\n", "expected a mapping, got str"),
        ("- link: ok\n-\n", "expected a mapping, got NoneType"),
    ] {
        let msg = assert_back_matter_error(tail);
        assert_eq!(msg, format!("{REFERENCE_PREFIX}{reason}"), "{tail:?}");
    }
}

#[test]
fn empty_back_matter_values_keep_an_empty_reference() {
    for tail in ["", "null\n", "0\n", "0.0\n", "false\n", "\"\"\n", "[]\n", "{}\n"] {
        let data = parse_content(&note_with_tail(tail), DEFAULT_NAIVE_TZ)
            .unwrap_or_else(|e| panic!("{tail:?} must stay Ok, got {e:?}"));
        assert!(data.reference.is_empty(), "{tail:?} gave {:?}", data.reference);
    }
}

#[test]
fn parse_file_reads_crlf_and_lone_cr_as_line_ends() {
    for newline in ["\r\n", "\r"] {
        let parse = |tail: &str| {
            let path = temp_note_path("newline");
            std::fs::write(&path, note_with_tail(tail).replace('\n', newline)).unwrap();
            let result = parse_file(&path, DEFAULT_NAIVE_TZ);
            std::fs::remove_file(&path).unwrap();
            result
        };
        let data = parse("- source: x\n").expect("valid note must parse");
        assert_eq!(title_of(&data.metadata), Some("Note"), "{newline:?}");
        let source = data.reference.get("source").and_then(YamlValue::as_str);
        assert_eq!(source, Some("x"), "{newline:?}");
        match parse("- source: {x\n") {
            Err(ParseError::BackMatter(msg)) => assert!(msg.starts_with(REFERENCE_PREFIX)),
            other => panic!("{newline:?} must give a BackMatter error, got {other:?}"),
        }
    }
}
