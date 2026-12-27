use crate::scanner::{load_all, refresh_cache};
use crate::types::YamlValue;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{Duration, SystemTime};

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

fn write_good_note(dir: &Path, name: &str) {
    let note = format!("---\nid: 1\ntitle: {name}\n---\n\n# {name}\n\nBody.\n");
    std::fs::write(dir.join(format!("{name}.md")), note).unwrap();
}

fn write_prose_note(dir: &Path, name: &str) {
    let note = "---\nJust a line of prose, not metadata.\n---\n\n# X\n\nBody.\n";
    std::fs::write(dir.join(name), note).unwrap();
}

fn refresh(dir: &Path) -> String {
    let cache = dir.join("cache.bin");
    refresh_cache(
        dir.to_str().unwrap(),
        &["md".to_string()],
        cache.to_str().unwrap(),
    )
    .expect("refresh succeeds")
}

fn set_mtime(path: &Path, secs: u64) -> SystemTime {
    let time = SystemTime::UNIX_EPOCH + Duration::from_secs(secs);
    let file = std::fs::File::options().write(true).open(path).unwrap();
    file.set_modified(time).unwrap();
    time
}

fn mtime(path: &Path) -> SystemTime {
    std::fs::metadata(path).unwrap().modified().unwrap()
}

#[test]
fn refresh_counts_an_unparseable_note_once() {
    for (good, bad, first, second) in [
        (1, 1, "1 new, 1 errors", "1 errors"),
        (2, 3, "2 new, 3 errors", "3 errors"),
        (0, 2, "2 errors", "2 errors"),
        (2, 0, "2 new", ""),
        (0, 0, "", ""),
    ] {
        let dir = temp_vault();
        for n in 0..good {
            write_good_note(&dir, &format!("good{n}"));
        }
        for n in 0..bad {
            write_prose_note(&dir, &format!("bad{n}.md"));
        }
        // Unparseable too, but under an extension the caller did not ask for.
        write_prose_note(&dir, "other.mdx");

        let summaries = [refresh(&dir), refresh(&dir), refresh(&dir)];
        std::fs::remove_dir_all(&dir).unwrap();

        assert_eq!(
            summaries,
            [first, second, second],
            "{good} good and {bad} unparseable notes"
        );
    }
}

#[test]
fn refresh_leaves_the_cache_file_alone_when_only_a_note_fails() {
    for (bad, past_secs) in [(1, 1_000_000_000), (2, 1_200_000_000)] {
        let dir = temp_vault();
        let cache = dir.join("cache.bin");
        write_good_note(&dir, "good");
        for n in 0..bad {
            write_prose_note(&dir, &format!("bad{n}.md"));
        }
        refresh(&dir);
        let past = set_mtime(&cache, past_secs);

        let only_errors = refresh(&dir);
        let after_errors = mtime(&cache);
        // Control: a note that parses must still reach the cache file.
        write_good_note(&dir, "added");
        let with_new_note = refresh(&dir);
        let after_new_note = mtime(&cache);
        std::fs::remove_dir_all(&dir).unwrap();

        assert_eq!(after_errors, past, "the cache file must not be rewritten");
        assert_eq!(only_errors, format!("{bad} errors"));
        assert_eq!(with_new_note, format!("1 new, {bad} errors"));
        assert_ne!(after_new_note, past, "a new note must be saved");
    }
}
