use super::*;
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};

static COUNTER: AtomicUsize = AtomicUsize::new(0);

fn temp_cache_path() -> PathBuf {
    let n = COUNTER.fetch_add(1, Ordering::SeqCst);
    std::env::temp_dir().join(format!(
        "buvis-cache-zone-test-{}-{}.bin",
        std::process::id(),
        n
    ))
}

fn entry(mtime_secs: i64, mtime_nanos: u32) -> CacheEntry {
    CacheEntry {
        mtime_secs,
        mtime_nanos,
        metadata: indexmap::IndexMap::new(),
        reference: indexmap::IndexMap::new(),
    }
}

fn string_at<'a>(map: &'a IndexMap<String, YamlValue>, key: &str) -> Option<&'a str> {
    match map.get(key) {
        Some(YamlValue::String(s)) => Some(s.as_str()),
        _ => None,
    }
}

fn two_entry_cache() -> Cache {
    // mtimes past i32 seconds, at the u32 nanos edge, and before the epoch.
    let mut a = entry(4_000_000_000, 999_999_999);
    a.metadata
        .insert("type".to_string(), YamlValue::String("note".to_string()));
    a.reference
        .insert("source".to_string(), YamlValue::String("book".to_string()));
    let mut cache = Cache::new();
    cache.insert("/vault/a.md".to_string(), a);
    cache.insert("/vault/b.md".to_string(), entry(-1_234_567, 22));
    cache
}

fn assert_two_entries(loaded: &Cache) {
    assert_eq!(loaded.len(), 2);
    let a = loaded.get("/vault/a.md").expect("entry a survives the round trip");
    assert_eq!((a.mtime_secs, a.mtime_nanos), (4_000_000_000, 999_999_999));
    assert_eq!(string_at(&a.metadata, "type"), Some("note"));
    assert_eq!(string_at(&a.reference, "source"), Some("book"));
    let b = loaded.get("/vault/b.md").expect("entry b survives the round trip");
    assert_eq!((b.mtime_secs, b.mtime_nanos), (-1_234_567, 22));
    assert!(b.metadata.is_empty());
    assert!(b.reference.is_empty());
}

#[test]
fn cache_saved_in_a_zone_loads_back_in_the_same_zone() {
    let path = temp_cache_path();
    save_cache(&path, &two_entry_cache(), chrono_tz::Europe::Prague);
    let prague = load_cache(&path, chrono_tz::Europe::Prague);
    save_cache(&path, &two_entry_cache(), chrono_tz::America::Chicago);
    let chicago = load_cache(&path, chrono_tz::America::Chicago);
    let _ = std::fs::remove_file(&path);
    assert_two_entries(&prague);
    assert_two_entries(&chicago);
}

#[test]
fn saved_cache_starts_with_version_seven_and_records_the_zone_name() {
    let path = temp_cache_path();
    save_cache(&path, &two_entry_cache(), chrono_tz::America::Chicago);
    let bytes = std::fs::read(&path).expect("cache file is written");
    let _ = std::fs::remove_file(&path);
    assert_eq!(bytes[0], 7);
    let has = |needle: &[u8]| bytes.windows(needle.len()).any(|w| w == needle);
    assert!(has(b"America/Chicago"));
    assert!(!has(b"Europe/Prague"));
}

#[test]
fn cache_saved_in_one_zone_is_empty_when_loaded_in_another_zone() {
    let path = temp_cache_path();
    save_cache(&path, &two_entry_cache(), chrono_tz::Europe::Prague);
    let chicago = load_cache(&path, chrono_tz::America::Chicago);
    // Same "Europe/" prefix: a prefix match on the zone name must not pass.
    let paris = load_cache(&path, chrono_tz::Europe::Paris);
    // Same name length as "Europe/Prague": a length check must not pass.
    let berlin = load_cache(&path, chrono_tz::Europe::Berlin);
    let prague = load_cache(&path, chrono_tz::Europe::Prague);
    let _ = std::fs::remove_file(&path);
    assert!(chicago.is_empty());
    assert!(paris.is_empty());
    assert!(berlin.is_empty());
    assert_two_entries(&prague);
}

#[test]
fn zone_is_read_from_the_recorded_zone_not_from_entry_keys() {
    let path = temp_cache_path();
    let mut cache = Cache::new();
    cache.insert("/vault/America/Chicago/x.md".to_string(), entry(1, 2));
    save_cache(&path, &cache, chrono_tz::Europe::Prague);
    let chicago = load_cache(&path, chrono_tz::America::Chicago);
    let prague = load_cache(&path, chrono_tz::Europe::Prague);
    let _ = std::fs::remove_file(&path);
    assert!(chicago.is_empty());
    let x = prague
        .get("/vault/America/Chicago/x.md")
        .expect("entry loads back in the saving zone");
    assert_eq!((x.mtime_secs, x.mtime_nanos), (1, 2));
}

#[test]
fn zone_names_must_match_exactly_not_by_prefix() {
    let path = temp_cache_path();
    save_cache(&path, &two_entry_cache(), chrono_tz::Etc::GMTPlus1);
    let plus10_from_plus1 = load_cache(&path, chrono_tz::Etc::GMTPlus10);
    let plus1 = load_cache(&path, chrono_tz::Etc::GMTPlus1);
    save_cache(&path, &two_entry_cache(), chrono_tz::Etc::GMTPlus10);
    let plus1_from_plus10 = load_cache(&path, chrono_tz::Etc::GMTPlus1);
    let plus10 = load_cache(&path, chrono_tz::Etc::GMTPlus10);
    let _ = std::fs::remove_file(&path);
    assert!(plus10_from_plus1.is_empty());
    assert!(plus1_from_plus10.is_empty());
    assert_two_entries(&plus1);
    assert_two_entries(&plus10);
}

#[test]
fn save_creates_a_missing_parent_directory() {
    let n = COUNTER.fetch_add(1, Ordering::SeqCst);
    let dir = std::env::temp_dir().join(format!(
        "buvis-cache-zone-test-dir-{}-{}",
        std::process::id(),
        n
    ));
    let _ = std::fs::remove_dir_all(&dir);
    let path = dir.join("cache.bin");
    save_cache(&path, &two_entry_cache(), chrono_tz::Europe::Prague);
    let exists = path.is_file();
    let loaded = load_cache(&path, chrono_tz::Europe::Prague);
    let _ = std::fs::remove_dir_all(&dir);
    assert!(exists);
    assert_two_entries(&loaded);
}

#[test]
fn empty_cache_round_trips_as_empty() {
    let path = temp_cache_path();
    save_cache(&path, &Cache::new(), chrono_tz::Europe::Prague);
    let loaded = load_cache(&path, chrono_tz::Europe::Prague);
    let bytes = std::fs::read(&path).expect("cache file is written");
    let _ = std::fs::remove_file(&path);
    assert!(loaded.is_empty());
    assert_eq!(bytes[0], 7);
}

#[test]
fn cache_file_with_a_header_other_than_seven_is_empty() {
    let path = temp_cache_path();
    save_cache(&path, &two_entry_cache(), chrono_tz::Europe::Prague);
    let valid = std::fs::read(&path).expect("cache file is written");
    for header in [0u8, 4, 5, 6, 255] {
        let mut bytes = valid.clone();
        bytes[0] = header;
        std::fs::write(&path, &bytes).expect("rewrite header");
        let loaded = load_cache(&path, chrono_tz::Europe::Prague);
        assert!(loaded.is_empty(), "header {header} must load as empty");
    }
    std::fs::write(&path, &valid).expect("restore header");
    let restored = load_cache(&path, chrono_tz::Europe::Prague);
    let _ = std::fs::remove_file(&path);
    assert_two_entries(&restored);
}

#[test]
fn empty_file_and_missing_file_load_as_empty() {
    let empty = temp_cache_path();
    std::fs::write(&empty, b"").expect("write empty file");
    let from_empty = load_cache(&empty, chrono_tz::Europe::Prague);
    let _ = std::fs::remove_file(&empty);
    let missing = temp_cache_path();
    let _ = std::fs::remove_file(&missing);
    let from_missing = load_cache(&missing, chrono_tz::Europe::Prague);
    assert!(from_empty.is_empty());
    assert!(from_missing.is_empty());
}

#[test]
fn current_header_with_garbage_body_is_empty() {
    let path = temp_cache_path();
    std::fs::write(&path, [CACHE_VERSION, 0xc1, 0xff, 0x00, 0x13, 0x37])
        .expect("write garbage");
    let garbage = load_cache(&path, chrono_tz::Europe::Prague);
    std::fs::write(&path, [CACHE_VERSION]).expect("write header only");
    let header_only = load_cache(&path, chrono_tz::Europe::Prague);
    let _ = std::fs::remove_file(&path);
    assert!(garbage.is_empty());
    assert!(header_only.is_empty());
}

#[test]
fn cache_with_old_version_is_discarded() {
    let path = temp_cache_path();
    let cache = two_entry_cache();
    let body = rmp_serde::to_vec(&CacheFileRef {
        zone: "Europe/Prague",
        tzdb: chrono_tz::IANA_TZDB_VERSION,
        entries: &cache,
    })
    .expect("encode cache body");
    let load_with_version = |version: u8| {
        let mut bytes = vec![version];
        bytes.extend(&body);
        std::fs::write(&path, bytes).expect("write cache file");
        load_cache(&path, chrono_tz::Europe::Prague)
    };
    let old = load_with_version(6);
    let current = load_with_version(CACHE_VERSION);
    let _ = std::fs::remove_file(&path);
    // The same body loads under the current version, so only the 6 rejects it.
    assert_two_entries(&current);
    assert!(old.is_empty(), "a version 6 cache must load as empty");
}

#[test]
fn refresh_saves_parsed_titles_for_readers_in_the_naive_zone() {
    use crate::scanner_tests::{refresh, rewrite_note, temp_vault};
    let _g = crate::types::TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let dir = temp_vault();
    rewrite_note(&dir, "a.md", "Alpha", 1_000_000_000);
    let titles = [("Beta", 1_000_000_000), ("Gamma", 1_200_000_000)].map(|(title, secs)| {
        rewrite_note(&dir, "b.md", title, secs);
        refresh(&dir);
        let cache = load_cache(&dir.join("cache.bin"), naive_timezone());
        let title_of = |e: &CacheEntry| string_at(&e.metadata, "title").map(str::to_string);
        let mut found: Vec<_> = cache.values().filter_map(title_of).collect();
        found.sort();
        found
    });
    let _ = std::fs::remove_dir_all(&dir);
    assert_eq!(titles, [["Alpha", "Beta"], ["Alpha", "Gamma"]]);
}

#[test]
fn cache_saved_with_another_tzdb_release_is_empty() {
    let path = temp_cache_path();
    let cache = two_entry_cache();
    let old = CacheFileRef {
        zone: "Europe/Prague",
        tzdb: "1970a",
        entries: &cache,
    };
    let mut bytes = vec![CACHE_VERSION];
    bytes.extend(rmp_serde::to_vec(&old).expect("encode old release cache"));
    std::fs::write(&path, bytes).expect("write old release cache");
    let stale = load_cache(&path, chrono_tz::Europe::Prague);
    save_cache(&path, &cache, chrono_tz::Europe::Prague);
    let fresh = load_cache(&path, chrono_tz::Europe::Prague);
    let saved = std::fs::read(&path).expect("cache file is written");
    let _ = std::fs::remove_file(&path);
    assert!(stale.is_empty());
    assert_two_entries(&fresh);
    let release = chrono_tz::IANA_TZDB_VERSION.as_bytes();
    assert!(saved.windows(release.len()).any(|w| w == release));
}

#[test]
fn cache_file_without_a_tzdb_release_is_empty() {
    let path = temp_cache_path();
    let cache = two_entry_cache();
    let mut bytes = vec![CACHE_VERSION];
    bytes.extend(rmp_serde::to_vec(&("Europe/Prague", &cache)).expect("encode two-field cache"));
    std::fs::write(&path, bytes).expect("write two-field cache");
    let loaded = load_cache(&path, chrono_tz::Europe::Prague);
    let _ = std::fs::remove_file(&path);
    assert!(loaded.is_empty());
}
