use crate::scanner::{load_all, refresh_cache};
use crate::types::{YamlValue, TEST_LOCK};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{Duration, SystemTime};

static DIR_COUNTER: AtomicUsize = AtomicUsize::new(0);

pub(crate) fn temp_vault() -> PathBuf {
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

/// Write a note that parses, with a fixed mtime so a rewrite is always visible.
pub(crate) fn rewrite_note(dir: &Path, file: &str, title: &str, mtime_secs: u64) {
    let path = dir.join(file);
    std::fs::write(&path, format!("---\nid: 1\ntitle: {title}\n---\n\nBody.\n")).unwrap();
    set_mtime(&path, mtime_secs);
}

fn refresh_extensions(dir: &Path, extensions: &[&str]) -> Result<String, String> {
    let extensions: Vec<String> = extensions.iter().map(|e| e.to_string()).collect();
    let cache = dir.join("cache.bin");
    refresh_cache(dir.to_str().unwrap(), &extensions, cache.to_str().unwrap())
}

pub(crate) fn refresh(dir: &Path) -> String {
    refresh_extensions(dir, &["md"]).expect("refresh succeeds")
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
    let _g = TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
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
    let _g = TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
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

#[test]
fn refresh_counts_a_cached_note_that_becomes_unparseable_as_an_error_only() {
    let _g = TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    for (broken, expected) in [(1, "1 errors"), (2, "2 errors")] {
        let dir = temp_vault();
        for n in 0..3 {
            rewrite_note(&dir, &format!("note{n}.md"), "Good", 1_000_000_000);
        }
        let first = refresh(&dir);
        for n in 0..broken {
            let name = format!("note{n}.md");
            write_prose_note(&dir, &name);
            set_mtime(&dir.join(name), 1_200_000_000);
        }
        let summaries = [refresh(&dir), refresh(&dir)];
        std::fs::remove_dir_all(&dir).unwrap();

        assert_eq!(first, "3 new");
        assert_eq!(summaries, [expected, expected], "{broken} notes broken");
    }
}

#[test]
fn refresh_reports_a_deletion_once_with_or_without_a_failing_note() {
    let _g = TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    for (deleted, bad, first, second) in [
        (1, 0, "1 deleted", ""),
        (1, 1, "1 deleted, 1 errors", "1 errors"),
        (2, 3, "2 deleted, 3 errors", "3 errors"),
    ] {
        let dir = temp_vault();
        for n in 0..2 {
            write_good_note(&dir, &format!("good{n}"));
        }
        for n in 0..bad {
            write_prose_note(&dir, &format!("bad{n}.md"));
        }
        refresh(&dir);
        for n in 0..deleted {
            std::fs::remove_file(dir.join(format!("good{n}.md"))).unwrap();
        }
        let summaries = [refresh(&dir), refresh(&dir)];
        std::fs::remove_dir_all(&dir).unwrap();

        assert_eq!(
            summaries,
            [first, second],
            "{deleted} deleted beside {bad} unparseable notes"
        );
    }
}

#[test]
fn refresh_reports_a_modified_note_once_with_or_without_a_failing_note() {
    let _g = TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    for (modified, bad, first, second) in [
        (1, 0, "1 modified", ""),
        (2, 1, "2 modified, 1 errors", "1 errors"),
    ] {
        let dir = temp_vault();
        for n in 0..3 {
            rewrite_note(&dir, &format!("good{n}.md"), "Old", 1_000_000_000);
        }
        for n in 0..bad {
            write_prose_note(&dir, &format!("bad{n}.md"));
        }
        refresh(&dir);
        for n in 0..modified {
            rewrite_note(&dir, &format!("good{n}.md"), "New", 1_200_000_000);
        }
        let summaries = [refresh(&dir), refresh(&dir)];
        std::fs::remove_dir_all(&dir).unwrap();

        assert_eq!(
            summaries,
            [first, second],
            "{modified} modified beside {bad} unparseable notes"
        );
    }
}

#[test]
fn refresh_scans_only_the_requested_extensions() {
    for (extensions, expected) in [
        (vec!["mdx"], "2 new"),
        (vec!["md"], "1 new"),
        (vec!["md", "mdx"], "3 new"),
    ] {
        let dir = temp_vault();
        for file in ["a.md", "b.mdx", "c.mdx"] {
            rewrite_note(&dir, file, "Good", 1_000_000_000);
        }
        let summary = refresh_extensions(&dir, &extensions);
        std::fs::remove_dir_all(&dir).unwrap();
        assert_eq!(summary.as_deref(), Ok(expected), "{extensions:?}");
    }
}

#[test]
fn refresh_rejects_a_path_that_is_not_a_directory() {
    let dir = temp_vault();
    write_good_note(&dir, "file");
    let results = ["missing", "file.md"].map(|name| {
        let cache = dir.join("cache.bin");
        let target = dir.join(name);
        refresh_cache(
            target.to_str().unwrap(),
            &["md".to_string()],
            cache.to_str().unwrap(),
        )
    });
    std::fs::remove_dir_all(&dir).unwrap();
    for result in results {
        let message = result.expect_err("only a directory can be refreshed");
        assert!(message.starts_with("Not a directory: "), "{message:?}");
    }
}
