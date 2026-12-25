use crate::scanner::load_all;
use crate::types::YamlValue;
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};

static DIR_COUNTER: AtomicUsize = AtomicUsize::new(0);

fn temp_vault() -> PathBuf {
    let dir = std::env::temp_dir().join(format!(
        "buvis-scanner-malformed-{}-{}",
        std::process::id(),
        DIR_COUNTER.fetch_add(1, Ordering::SeqCst)
    ));
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

#[test]
fn load_all_reports_a_malformed_note_and_still_returns_the_others() {
    for (title, bad_front) in [("Alpha", "id: [1\ntitle: x"), ("Beta", "id: 2\ntitle: {x")] {
        let dir = temp_vault();
        let good = format!("---\nid: 1\ntitle: {title}\n---\n\n# {title}\n\nBody.\n");
        let bad = format!("---\n{bad_front}\n---\n\n# X\n\nBody.\n").into_bytes();
        std::fs::write(dir.join("a.md"), good).unwrap();
        std::fs::write(dir.join("b.md"), &bad).unwrap();
        // Same malformed bytes under an extension the caller did not ask for.
        std::fs::write(dir.join("c.txt"), &bad).unwrap();

        let result = load_all(dir.to_str().unwrap(), &["md".to_string()]);
        let after = std::fs::read(dir.join("b.md")).unwrap();
        std::fs::remove_dir_all(&dir).unwrap();

        let (notes, errors) = result.expect("one bad note must not fail the whole scan");
        assert_eq!(notes.len(), 1, "only a.md loads");
        assert_eq!(
            notes[0].metadata.get("title").and_then(YamlValue::as_str),
            Some(title)
        );
        assert_eq!(errors.len(), 1, "only b.md is reported: {errors:?}");
        let (path, message) = &errors[0];
        assert!(path.ends_with("b.md"), "{path:?}");
        assert!(
            message.starts_with("Failed to parse metadata: "),
            "{message:?}"
        );
        assert_eq!(after, bad, "the malformed file must not be rewritten");
    }
}
