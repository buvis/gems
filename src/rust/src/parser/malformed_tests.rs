//! Public file parser regressions for malformed front matter.

use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};

static NEXT_FIXTURE: AtomicU64 = AtomicU64::new(0);

struct NoteFixture {
    path: PathBuf,
    bytes: Vec<u8>,
}

impl NoteFixture {
    fn new(content: &str) -> Self {
        let directory = std::env::temp_dir().join(format!(
            "bim-malformed-{}-{}",
            std::process::id(),
            NEXT_FIXTURE.fetch_add(1, Ordering::Relaxed)
        ));
        std::fs::create_dir(&directory).unwrap();
        let path = directory.join("note.md");
        let bytes = content.as_bytes().to_vec();
        std::fs::write(&path, &bytes).unwrap();
        Self { path, bytes }
    }

    fn assert_unchanged(&self) {
        assert_eq!(std::fs::read(&self.path).unwrap(), self.bytes);
    }
}

impl Drop for NoteFixture {
    fn drop(&mut self) {
        std::fs::remove_file(&self.path).unwrap();
        std::fs::remove_dir(self.path.parent().unwrap()).unwrap();
    }
}

#[test]
fn rejects_malformed_front_matter_without_changing_note() {
    let cases = [
        "values: [alpha, beta",
        "nested: [one, [two, three]",
        "options: {first: one, second: two",
        "options: {outer: {inner: value}",
        "title: First\n...\ntags: [broken",
        "title: Second\n...\noptions: {broken",
        "[alpha, beta]",
        "- first\n- second",
        "\"plain scalar\"",
        "42",
    ];
    for front in cases {
        let note = NoteFixture::new(&format!(
            "---\n{front}\n---\n\nKeep this body ž.\n\nKeep this second paragraph.\n"
        ));

        let result = super::parse_file(&note.path, crate::types::DEFAULT_NAIVE_TZ);

        note.assert_unchanged();
        assert!(
            result.is_err(),
            "accepted malformed front matter: {front:?}"
        );
    }
}

#[test]
fn accepts_valid_front_matter_without_changing_note() {
    let cases = [
        "values: [alpha, beta]",
        "nested: [one, [two, three]]",
        "options: {first: one, second: two}",
        "options: {outer: {inner: value}}",
        "",
        "\n",
        "# Only a comment",
        "# First comment\n# Second comment",
    ];
    for front in cases {
        let note = NoteFixture::new(&format!(
            "---\n{front}\n---\n\nFirst body ž.\n\nSecond unchanged paragraph.\n"
        ));

        let result = super::parse_file(&note.path, crate::types::DEFAULT_NAIVE_TZ);

        note.assert_unchanged();
        let parsed = result.expect(&format!("rejected valid front matter: {front:?}"));
        let body = parsed
            .sections
            .iter()
            .map(|(_, text)| text.as_str())
            .collect::<Vec<_>>()
            .join("\n");
        assert_eq!(body.trim(), "First body ž.\n\nSecond unchanged paragraph.");
        assert_eq!(parsed.file_path.as_deref(), note.path.to_str());
    }
}

#[test]
fn accepts_notes_without_front_matter_without_changing_note() {
    for body in [
        "First plain body.\n\nAnother paragraph.\n",
        "Second plain body ů.\n",
        "",
    ] {
        let note = NoteFixture::new(body);

        let result = super::parse_file(&note.path, crate::types::DEFAULT_NAIVE_TZ);

        note.assert_unchanged();
        let parsed = result.expect(&format!("rejected note without front matter: {body:?}"));
        let actual_body = parsed
            .sections
            .iter()
            .map(|(_, text)| text.as_str())
            .collect::<Vec<_>>()
            .join("\n");
        assert_eq!(actual_body.trim(), body.trim());
        assert_eq!(parsed.file_path.as_deref(), note.path.to_str());
    }
}
