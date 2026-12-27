use std::collections::HashMap;
use std::fs;
use std::path::Path;

use chrono_tz::Tz;
use indexmap::IndexMap;
use rayon::prelude::*;
use serde::{Deserialize, Serialize};
use walkdir::WalkDir;

use crate::consistency;
use crate::migration;
use crate::parser;
use crate::types::{naive_timezone, YamlValue, ZettelData};

/// Parsed notes plus `(path, error)` for each file that failed to parse.
type ScanResult = Result<(Vec<ZettelData>, Vec<(String, String)>), String>;
/// One file's cache key, cache entry and matching note, or `(path, error)`.
type ParsedEntry = Result<(String, CacheEntry, Option<ZettelData>), (String, String)>;

/// Simple filter value for metadata eq matching.
#[derive(Debug, Clone)]
pub enum MetaFilterValue {
    Str(String),
    Bool(bool),
    Int(i64),
}

fn yaml_eq_filter(yaml: &YamlValue, filter: &MetaFilterValue) -> bool {
    match (yaml, filter) {
        (YamlValue::String(a), MetaFilterValue::Str(b)) => a == b,
        (YamlValue::Bool(a), MetaFilterValue::Bool(b)) => a == b,
        (YamlValue::Int(a), MetaFilterValue::Int(b)) => a == b,
        _ => false,
    }
}

fn metadata_matches(
    meta: &IndexMap<String, YamlValue>,
    conditions: &[(String, MetaFilterValue)],
) -> bool {
    conditions.iter().all(|(key, expected)| {
        meta.get(key)
            .is_some_and(|actual| yaml_eq_filter(actual, expected))
    })
}

/// Scan a directory for markdown files, parse all in parallel with migration + consistency.
/// Returns (results, errors) where errors are (path, message) pairs.
pub fn load_all(directory: &str, extensions: &[String]) -> ScanResult {
    let tz = naive_timezone();
    let files = collect_files(directory, extensions)?;

    let results: Vec<Result<ZettelData, (String, String)>> = files
        .par_iter()
        .map(|path| {
            let mut data = parser::parse_file(path, tz)
                .map_err(|e| (path.to_string_lossy().to_string(), e.to_string()))?;
            process_zettel(&mut data);
            Ok(data)
        })
        .collect();

    let mut all_data = Vec::with_capacity(results.len());
    let mut errors = Vec::new();
    for result in results {
        match result {
            Ok(data) => all_data.push(data),
            Err(e) => errors.push(e),
        }
    }

    Ok((all_data, errors))
}

/// Like load_all but filters on metadata eq conditions after the pipeline.
/// Only returns entries where all conditions match.
pub fn load_filtered(
    directory: &str,
    extensions: &[String],
    conditions: &[(String, MetaFilterValue)],
) -> ScanResult {
    let tz = naive_timezone();
    let files = collect_files(directory, extensions)?;

    let results: Vec<Result<Option<ZettelData>, (String, String)>> = files
        .par_iter()
        .map(|path| {
            let mut data = parser::parse_file(path, tz)
                .map_err(|e| (path.to_string_lossy().to_string(), e.to_string()))?;
            process_zettel(&mut data);
            if metadata_matches(&data.metadata, conditions) {
                Ok(Some(data))
            } else {
                Ok(None)
            }
        })
        .collect();

    let mut all_data = Vec::new();
    let mut errors = Vec::new();
    for result in results {
        match result {
            Ok(Some(data)) => all_data.push(data),
            Ok(None) => {}
            Err(e) => errors.push(e),
        }
    }

    Ok((all_data, errors))
}

// ── Metadata cache ──────────────────────────────────────────────────────

const CACHE_VERSION: u8 = 6;

#[derive(Serialize, Deserialize)]
struct CacheEntry {
    mtime_secs: i64,
    mtime_nanos: u32,
    metadata: IndexMap<String, YamlValue>,
    reference: IndexMap<String, YamlValue>,
}

type Cache = HashMap<String, CacheEntry>;

/// Cache file body: the naive zone and IANA release the entries were parsed with, then the entries.
#[derive(Serialize, Deserialize)]
struct CacheFile {
    zone: String,
    tzdb: String,
    entries: Cache,
}

/// Borrowed form of `CacheFile`, so saving does not clone the cache.
#[derive(Serialize)]
struct CacheFileRef<'a> {
    zone: &'a str,
    tzdb: &'a str,
    entries: &'a Cache,
}

fn load_cache(path: &Path, zone: Tz) -> Cache {
    let bytes = match fs::read(path) {
        Ok(b) => b,
        Err(_) => return Cache::new(),
    };
    if bytes.is_empty() || bytes[0] != CACHE_VERSION {
        return Cache::new();
    }
    match rmp_serde::from_slice::<CacheFile>(&bytes[1..]) {
        Ok(file) if file.zone == zone.name() && file.tzdb == chrono_tz::IANA_TZDB_VERSION => {
            file.entries
        }
        _ => Cache::new(),
    }
}

fn save_cache(path: &Path, cache: &Cache, zone: Tz) {
    if let Some(parent) = path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let mut bytes = vec![CACHE_VERSION];
    let file = CacheFileRef {
        zone: zone.name(),
        tzdb: chrono_tz::IANA_TZDB_VERSION,
        entries: cache,
    };
    if let Ok(encoded) = rmp_serde::to_vec(&file) {
        bytes.extend(encoded);
        let _ = fs::write(path, bytes);
    }
}

fn get_mtime(path: &Path) -> Option<(i64, u32)> {
    fs::metadata(path).ok().and_then(|m| {
        m.modified().ok().map(|t| {
            let dur = t.duration_since(std::time::UNIX_EPOCH).unwrap_or_default();
            (dur.as_secs() as i64, dur.subsec_nanos())
        })
    })
}

/// Two-phase cached load:
/// - Warm: trust cache, filter on cached metadata, full-parse only matches
/// - Cold: local-only walk+parse, build cache
pub fn load_cached(
    directory: &str,
    extensions: &[String],
    conditions: &[(String, MetaFilterValue)],
    cache_path: &str,
) -> ScanResult {
    let tz = naive_timezone();
    let cp = Path::new(cache_path);
    let cache = load_cache(cp, tz);

    if cache.is_empty() {
        return load_cached_cold(directory, extensions, conditions, cp, tz);
    }

    // Warm path: filter on cached metadata, no stat calls
    let match_paths: Vec<std::path::PathBuf> = cache
        .iter()
        .filter(|(_, entry)| metadata_matches(&entry.metadata, conditions))
        .map(|(path_str, _)| std::path::PathBuf::from(path_str))
        .collect();

    // Full-parse only matching files for sections
    let results: Vec<Result<ZettelData, (String, String)>> = match_paths
        .par_iter()
        .map(|path| {
            let mut data = parser::parse_file(path, tz)
                .map_err(|e| (path.to_string_lossy().to_string(), e.to_string()))?;
            process_zettel(&mut data);
            Ok(data)
        })
        .collect();

    let mut all_data = Vec::new();
    let mut errors = Vec::new();
    for result in results {
        match result {
            Ok(data) => all_data.push(data),
            Err(e) => errors.push(e),
        }
    }

    Ok((all_data, errors))
}

/// Cold path: local-only walk (no symlink following), parse + build cache.
/// Cloud-synced dirs behind symlinks are picked up by background refresh_cache.
fn load_cached_cold(
    directory: &str,
    extensions: &[String],
    conditions: &[(String, MetaFilterValue)],
    cache_path: &Path,
    tz: Tz,
) -> ScanResult {
    let files = collect_files_opt(directory, extensions, false)?;

    let parsed: Vec<ParsedEntry> = files
        .par_iter()
        .map(|path| {
            let mut data = parser::parse_file(path, tz)
                .map_err(|e| (path.to_string_lossy().to_string(), e.to_string()))?;
            process_zettel(&mut data);
            let key = path.to_string_lossy().to_string();
            let (secs, nanos) = get_mtime(path).unwrap_or((0, 0));
            let entry = CacheEntry {
                mtime_secs: secs,
                mtime_nanos: nanos,
                metadata: data.metadata.clone(),
                reference: data.reference.clone(),
            };
            let matched = if metadata_matches(&data.metadata, conditions) {
                Some(data)
            } else {
                None
            };
            Ok((key, entry, matched))
        })
        .collect();

    let mut cache = Cache::with_capacity(parsed.len());
    let mut results = Vec::new();
    let mut errors = Vec::new();
    for item in parsed {
        match item {
            Ok((key, entry, matched)) => {
                cache.insert(key, entry);
                if let Some(data) = matched {
                    results.push(data);
                }
            }
            Err(e) => errors.push(e),
        }
    }

    save_cache(cache_path, &cache, tz);
    Ok((results, errors))
}

/// Background cache refresh: walk directory, compare with existing cache, update.
/// Returns a summary string (empty if no changes).
pub fn refresh_cache(
    directory: &str,
    extensions: &[String],
    cache_path: &str,
) -> Result<String, String> {
    let tz = naive_timezone();
    let cp = Path::new(cache_path);
    let old_cache = load_cache(cp, tz);
    let files = collect_files(directory, extensions)?;

    let old_keys: std::collections::HashSet<&str> = old_cache.keys().map(|k| k.as_str()).collect();
    let new_keys: std::collections::HashSet<String> = files
        .iter()
        .map(|p| p.to_string_lossy().to_string())
        .collect();

    // Count new and deleted files
    let n_new = new_keys
        .iter()
        .filter(|k| !old_keys.contains(k.as_str()))
        .count();
    let n_deleted = old_keys.iter().filter(|k| !new_keys.contains(**k)).count();

    // Find stale files (mtime changed)
    let stale_or_new: Vec<&std::path::PathBuf> = files
        .iter()
        .filter(|p| {
            let key = p.to_string_lossy();
            match old_cache.get(key.as_ref()) {
                Some(entry) => {
                    let mtime = get_mtime(p);
                    match mtime {
                        Some((s, n)) => s != entry.mtime_secs || n != entry.mtime_nanos,
                        None => true,
                    }
                }
                None => true, // new file
            }
        })
        .collect();

    let n_modified = stale_or_new.len().saturating_sub(n_new);

    if n_new == 0 && n_deleted == 0 && n_modified == 0 {
        return Ok(String::new());
    }

    // Parse new/stale files in parallel
    let new_entries: Vec<Result<(String, CacheEntry), (String, String)>> = stale_or_new
        .par_iter()
        .map(|path| {
            let mut data = parser::parse_file(path, tz)
                .map_err(|e| (path.to_string_lossy().to_string(), e.to_string()))?;
            process_zettel(&mut data);
            let key = path.to_string_lossy().to_string();
            let (secs, nanos) = get_mtime(path).unwrap_or((0, 0));
            Ok((
                key,
                CacheEntry {
                    mtime_secs: secs,
                    mtime_nanos: nanos,
                    metadata: data.metadata,
                    reference: data.reference,
                },
            ))
        })
        .collect();

    let mut cache = old_cache;
    let mut n_errors = 0usize;
    for item in new_entries {
        match item {
            Ok((key, entry)) => {
                cache.insert(key, entry);
            }
            Err(_) => n_errors += 1,
        }
    }
    // Remove deleted
    cache.retain(|k, _| new_keys.contains(k));
    save_cache(cp, &cache, tz);

    // Build summary
    let mut parts = Vec::new();
    if n_new > 0 {
        parts.push(format!("{} new", n_new));
    }
    if n_modified > 0 {
        parts.push(format!("{} modified", n_modified));
    }
    if n_deleted > 0 {
        parts.push(format!("{} deleted", n_deleted));
    }
    if n_errors > 0 {
        parts.push(format!("{} errors", n_errors));
    }
    let summary = parts.join(", ");

    Ok(summary)
}

/// Collect file paths matching extensions from a directory tree.
fn collect_files(
    directory: &str,
    extensions: &[String],
) -> Result<Vec<std::path::PathBuf>, String> {
    collect_files_opt(directory, extensions, true)
}

fn collect_files_opt(
    directory: &str,
    extensions: &[String],
    follow_links: bool,
) -> Result<Vec<std::path::PathBuf>, String> {
    let dir = Path::new(directory);
    if !dir.is_dir() {
        return Err(format!("Not a directory: {}", directory));
    }

    Ok(WalkDir::new(dir)
        .follow_links(follow_links)
        .into_iter()
        .filter_map(|e| e.ok())
        .filter(|e| e.file_type().is_file())
        .filter(|e| {
            e.path()
                .extension()
                .and_then(|ext| ext.to_str())
                .map(|ext| extensions.iter().any(|x| x == ext))
                .unwrap_or(false)
        })
        .map(|e| e.into_path())
        .collect())
}

/// Check if ZettelData matches a query (case-insensitive).
/// Searches sections, title, and tags.
fn matches_query(data: &ZettelData, query_lower: &str) -> bool {
    // Search sections (heading + content)
    for (heading, content) in &data.sections {
        if heading.to_lowercase().contains(query_lower)
            || content.to_lowercase().contains(query_lower)
        {
            return true;
        }
    }

    // Search title
    if let Some(YamlValue::String(title)) = data.metadata.get("title") {
        if title.to_lowercase().contains(query_lower) {
            return true;
        }
    }

    // Search tags
    if let Some(YamlValue::List(tags)) = data.metadata.get("tags") {
        for tag in tags {
            if let YamlValue::String(t) = tag {
                if t.to_lowercase().contains(query_lower) {
                    return true;
                }
            }
        }
    }

    false
}

/// Full-text search: scan directory, parse in parallel, return matches.
/// Searches raw content first, only runs migration+consistency on matches.
pub fn search(directory: &str, query: &str, extensions: &[String]) -> ScanResult {
    let tz = naive_timezone();
    let files = collect_files(directory, extensions)?;
    let query_lower = query.to_lowercase();

    let results: Vec<Result<Option<ZettelData>, (String, String)>> = files
        .par_iter()
        .map(|path| {
            let mut data = parser::parse_file(path, tz)
                .map_err(|e| (path.to_string_lossy().to_string(), e.to_string()))?;

            // Search on raw parsed data (before expensive pipeline)
            if !matches_query(&data, &query_lower) {
                return Ok(None);
            }

            // Only process matches
            process_zettel(&mut data);
            Ok(Some(data))
        })
        .collect();

    let mut all_data = Vec::new();
    let mut errors = Vec::new();
    for result in results {
        match result {
            Ok(Some(data)) => all_data.push(data),
            Ok(None) => {}
            Err(e) => errors.push(e),
        }
    }

    Ok((all_data, errors))
}

/// Apply migration + consistency pipeline to parsed ZettelData.
/// Mirrors Zettel.replace_data() flow: consistency -> migrate -> consistency.
fn process_zettel(data: &mut ZettelData) {
    let is_project = data
        .metadata
        .get("type")
        .and_then(|v| v.as_str())
        .map(|t| t == "project" || t == "loop")
        .unwrap_or(false);

    // First pass: consistency + migration + consistency (matches Python flow)
    consistency::ensure_consistency(data);
    if is_project {
        consistency::ensure_project_consistency(data);
    }

    if is_project {
        migration::migrate_project(data);
    } else {
        migration::migrate(data);
    }

    consistency::ensure_consistency(data);
    if is_project {
        consistency::ensure_project_consistency(data);
    }
}

#[cfg(test)]
mod cache_zone_tests {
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
}
