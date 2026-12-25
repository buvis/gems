pub mod back_matter;
pub mod enrichment;
pub mod front_matter;
pub mod key_normalizer;
pub mod sections;

#[cfg(test)]
mod malformed_tests;

use std::path::Path;

use chrono_tz::Tz;

use crate::types::{YamlValue, ZettelData};

/// Why a note could not be parsed.
#[derive(Debug)]
pub enum ParseError {
    /// "Failed to read <path>: <io error>"
    Read(String),
    /// "Failed to parse metadata: <yaml error>"
    FrontMatter(String),
    /// "Failed to parse reference: <yaml error>"
    BackMatter(String),
}

impl std::fmt::Display for ParseError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            ParseError::Read(msg) | ParseError::FrontMatter(msg) | ParseError::BackMatter(msg) => {
                f.write_str(msg)
            }
        }
    }
}

/// Parse markdown file content into ZettelData.
/// Mirrors MarkdownZettelFileParser.parse() + ZettelFileParser.from_file().
pub fn parse_content(content: &str, tz: Tz) -> Result<ZettelData, ParseError> {
    let mut data = ZettelData::new();

    let (metadata, remaining) =
        front_matter::extract_metadata(content, tz).map_err(ParseError::FrontMatter)?;
    data.metadata = metadata
        .map(key_normalizer::normalize_keys)
        .unwrap_or_default();

    let (reference, remaining) =
        back_matter::extract_reference(&remaining).map_err(ParseError::BackMatter)?;
    data.reference = reference
        .map(key_normalizer::normalize_keys)
        .unwrap_or_default();

    data.sections = sections::split_into_sections(&remaining);

    Ok(data)
}

/// Parse a file from disk into ZettelData with filename enrichment.
pub fn parse_file(path: &Path, tz: Tz) -> Result<ZettelData, ParseError> {
    let content = std::fs::read_to_string(path)
        .map_err(|e| ParseError::Read(format!("Failed to read {}: {}", path.display(), e)))?;
    // Python opens the file in text mode, which reads "\r\n" and a lone "\r" as "\n".
    let content = if content.contains('\r') {
        content.replace("\r\n", "\n").replace('\r', "\n")
    } else {
        content
    };

    let mut data = parse_content(&content, tz)?;
    data.file_path = Some(path.to_string_lossy().to_string());

    // Enrich from filename (date, title) — only set defaults, don't override
    if let Some(stem) = path.file_stem().and_then(|s| s.to_str()) {
        if !data.metadata.contains_key("date") {
            if let Some(dt) = enrichment::date_from_filename(stem) {
                data.metadata
                    .insert("date".to_string(), YamlValue::DateTime(dt));
            }
        }
        if !data.metadata.contains_key("title") {
            if let Some(title) = enrichment::title_from_filename(stem) {
                data.metadata
                    .insert("title".to_string(), YamlValue::String(title));
            }
        }
    }

    Ok(data)
}

/// Parse a file with full fallback date resolution (fs creation date).
/// Used for single-file parse_file() Python API.
pub fn parse_file_with_fallback(path: &Path, tz: Tz) -> Result<ZettelData, ParseError> {
    let mut data = parse_file(path, tz)?;

    // Fallback: if no date from filename, try filesystem creation date
    if !data.metadata.contains_key("date") {
        if let Some(dt) = enrichment::date_from_filesystem(path) {
            data.metadata
                .insert("date".to_string(), YamlValue::DateTime(dt));
        }
    }

    Ok(data)
}

#[cfg(test)]
mod naive_front_matter_tests {
    use super::*;
    use chrono::{DateTime, TimeZone, Utc};
    use chrono_tz::America::Chicago;
    use chrono_tz::Asia::Tokyo;
    use chrono_tz::Australia::Sydney;
    use chrono_tz::Europe::Prague;
    use chrono_tz::Tz;
    use std::sync::atomic::{AtomicUsize, Ordering};

    fn utc(y: i32, mo: u32, d: u32, h: u32, mi: u32, s: u32) -> DateTime<Utc> {
        Utc.with_ymd_and_hms(y, mo, d, h, mi, s).unwrap()
    }

    fn instant(value: Option<&YamlValue>) -> DateTime<Utc> {
        match value {
            Some(YamlValue::DateTime(dt) | YamlValue::CalendarDate(dt)) => dt.with_timezone(&Utc),
            _ => panic!("expected a YamlValue::DateTime or YamlValue::CalendarDate"),
        }
    }

    fn note(front: &str) -> String {
        format!("---\n{front}\n---\n\n## Body\n\nText.\n")
    }

    fn parse_ok(content: &str, tz: Tz) -> ZettelData {
        parse_content(content, tz).expect("note must parse")
    }

    fn front_date(front: &str, tz: Tz) -> DateTime<Utc> {
        instant(parse_ok(&note(front), tz).metadata.get("date"))
    }

    #[test]
    fn unquoted_naive_datetime_is_read_in_the_zone_for_winter_and_summer() {
        assert_eq!(
            front_date("date: 2026-11-17 08:37:39", Prague),
            utc(2026, 11, 17, 7, 37, 39)
        );
        assert_eq!(
            front_date("date: 2026-07-01 08:00:00", Prague),
            utc(2026, 7, 1, 6, 0, 0)
        );
    }

    #[test]
    fn quoted_naive_datetime_is_read_in_the_zone() {
        assert_eq!(
            front_date("date: \"2026-11-17 08:37:39\"", Prague),
            utc(2026, 11, 17, 7, 37, 39)
        );
        assert_eq!(
            front_date("date: '2026-07-01 08:00:00'", Prague),
            utc(2026, 7, 1, 6, 0, 0)
        );
    }

    #[test]
    fn date_only_quoted_and_truncated_forms_resolve_to_local_midnight() {
        let midnight = utc(2026, 11, 30, 23, 0, 0);
        assert_eq!(front_date("date: 2026-12-01", Prague), midnight);
        assert_eq!(front_date("date: \"2026-12-01\"", Prague), midnight);
        assert_eq!(front_date("date: 2026-12-01T", Prague), midnight);
        assert_eq!(
            front_date("date: 2026-07-02", Prague),
            utc(2026, 7, 1, 22, 0, 0)
        );
    }

    #[test]
    fn date_with_two_trailing_t_stays_a_string() {
        for raw in ["2026-12-01TT", "2026-11-30TT", "2026-12-01TTT"] {
            let data = parse_ok(&note(&format!("date: {raw}")), Prague);
            match data.metadata.get("date") {
                Some(YamlValue::String(s)) => assert_eq!(s, raw),
                _ => panic!("{raw} must stay a YamlValue::String"),
            }
        }
    }

    #[test]
    fn dst_overlap_takes_the_earlier_instant_and_gap_shifts_forward() {
        assert_eq!(
            front_date("date: 2026-10-25 02:30:00", Prague),
            utc(2026, 10, 25, 0, 30, 0)
        );
        assert_eq!(
            front_date("date: 2026-03-29 02:30:00", Prague),
            utc(2026, 3, 29, 1, 30, 0)
        );
    }

    #[test]
    fn zone_argument_decides_the_instant() {
        assert_eq!(
            front_date("date: 2026-11-17 08:37:39", Chicago),
            utc(2026, 11, 17, 14, 37, 39)
        );
        assert_eq!(
            front_date("date: 2026-12-01", Chicago),
            utc(2026, 12, 1, 6, 0, 0)
        );
        let (meta, _) =
            front_matter::extract_metadata(&note("date: 2026-11-17 08:37:39"), Chicago).unwrap();
        assert_eq!(
            instant(meta.unwrap().get("date")),
            utc(2026, 11, 17, 14, 37, 39)
        );
    }

    #[test]
    fn naive_dates_inside_lists_are_localized_element_by_element() {
        let block = "dates:\n  - 2026-11-17 08:37:39\n  - 2026-07-01 08:00:00";
        let flow = "dates: [2026-11-17 08:37:39, 2026-12-01]";
        let expected_block = [utc(2026, 11, 17, 7, 37, 39), utc(2026, 7, 1, 6, 0, 0)];
        let expected_flow = [utc(2026, 11, 17, 7, 37, 39), utc(2026, 11, 30, 23, 0, 0)];
        for (front, expected) in [(block, &expected_block[..]), (flow, &expected_flow[..])] {
            let data = parse_ok(&note(front), Prague);
            match data.metadata.get("dates") {
                Some(YamlValue::List(items)) => {
                    let got: Vec<DateTime<Utc>> =
                        items.iter().map(|v| instant(Some(v))).collect();
                    assert_eq!(got, expected.to_vec(), "front matter: {front}");
                }
                _ => panic!("dates must be a YamlValue::List for {front}"),
            }
        }
        match parse_ok(&note("dates: []"), Prague).metadata.get("dates") {
            Some(YamlValue::List(items)) => assert!(items.is_empty()),
            _ => panic!("empty dates must stay an empty YamlValue::List"),
        }
    }

    #[test]
    fn naive_dates_inside_a_mapping_are_localized() {
        let front =
            "meta:\n  created: 2026-11-17 08:37:39\n  modified: 2026-12-01\n  label: 2026 plans";
        let (meta, _) = front_matter::extract_metadata(&note(front), Prague).unwrap();
        let meta = meta.expect("front matter should parse");
        match meta.get("meta") {
            Some(YamlValue::Dict(inner)) => {
                assert_eq!(instant(inner.get("created")), utc(2026, 11, 17, 7, 37, 39));
                assert_eq!(instant(inner.get("modified")), utc(2026, 11, 30, 23, 0, 0));
                match inner.get("label") {
                    Some(YamlValue::String(s)) => assert_eq!(s, "2026 plans"),
                    _ => panic!("nested non-date text must stay a YamlValue::String"),
                }
            }
            _ => panic!("meta must be a YamlValue::Dict"),
        }
    }

    #[test]
    fn aware_dates_keep_their_instant_and_offset_in_any_zone() {
        for tz in [Prague, Chicago] {
            assert_eq!(
                front_date("date: 2026-11-17 08:37:39 +00:00", tz),
                utc(2026, 11, 17, 8, 37, 39)
            );
            assert_eq!(
                front_date("date: 2026-11-17T08:37:39+05:30", tz),
                utc(2026, 11, 17, 3, 7, 39)
            );
            let data = parse_ok(&note("date: 2026-11-17T08:37:39+05:30"), tz);
            match data.metadata.get("date") {
                Some(YamlValue::DateTime(dt) | YamlValue::CalendarDate(dt)) => {
                    assert_eq!(dt.offset().local_minus_utc(), 19800)
                }
                _ => panic!("expected a YamlValue::DateTime"),
            }
        }
    }

    #[test]
    fn non_date_strings_and_ints_keep_their_types() {
        let front = "id: 42\ntitle: 2026 plans\nsummary: 2026-11-17 notes";
        let data = parse_ok(&note(front), Prague);
        match data.metadata.get("id") {
            Some(YamlValue::Int(n)) => assert_eq!(*n, 42),
            _ => panic!("id must stay a YamlValue::Int"),
        }
        match data.metadata.get("title") {
            Some(YamlValue::String(s)) => assert_eq!(s, "2026 plans"),
            _ => panic!("title must stay a YamlValue::String"),
        }
        match data.metadata.get("summary") {
            Some(YamlValue::String(s)) => assert_eq!(s, "2026-11-17 notes"),
            _ => panic!("date-prefixed text must stay a YamlValue::String"),
        }
    }

    #[test]
    fn back_matter_values_keep_their_text() {
        let content = "---\ndate: 2026-11-17 08:37:39\n---\n\n## Body\n\nText.\n\n---\n- seen:: 2026-11-17 08:37:39\n- day:: 2026-11-17\n";
        for (tz, front) in [
            (Prague, utc(2026, 11, 17, 7, 37, 39)),
            (Chicago, utc(2026, 11, 17, 14, 37, 39)),
        ] {
            let data = parse_ok(content, tz);
            assert_eq!(instant(data.metadata.get("date")), front);
            for (key, text) in [("seen", "2026-11-17 08:37:39"), ("day", "2026-11-17")] {
                match data.reference.get(key) {
                    Some(YamlValue::String(s)) => assert_eq!(s, text),
                    _ => panic!("back matter {key} must stay a YamlValue::String in {tz}"),
                }
            }
        }
    }

    #[test]
    fn zone_argument_decides_the_instant_for_zones_beyond_prague_and_chicago() {
        assert_eq!(
            front_date("date: 2026-11-17 08:37:39", Tokyo),
            utc(2026, 11, 16, 23, 37, 39)
        );
        assert_eq!(
            front_date("date: 2026-01-15 08:00:00", Sydney),
            utc(2026, 1, 14, 21, 0, 0)
        );
    }

    #[test]
    fn naive_dates_just_past_a_dst_change_use_the_new_offset() {
        assert_eq!(
            front_date("date: 2026-03-30 08:00:00", Prague),
            utc(2026, 3, 30, 6, 0, 0)
        );
        assert_eq!(
            front_date("date: 2026-10-25 04:00:00", Prague),
            utc(2026, 10, 25, 3, 0, 0)
        );
        assert_eq!(
            front_date("date: 2026-10-26 08:00:00", Prague),
            utc(2026, 10, 26, 7, 0, 0)
        );
        assert_eq!(
            front_date("date: 2026-03-15 08:00:00", Chicago),
            utc(2026, 3, 15, 13, 0, 0)
        );
    }

    #[test]
    fn naive_dates_two_levels_deep_are_localized() {
        let front = "meta:\n  history:\n    - 2026-11-17 08:37:39\nitems:\n  - when: 2026-12-01";
        let data = parse_ok(&note(front), Prague);
        match data.metadata.get("meta") {
            Some(YamlValue::Dict(inner)) => match inner.get("history") {
                Some(YamlValue::List(items)) => {
                    assert_eq!(items.len(), 1);
                    assert_eq!(instant(items.first()), utc(2026, 11, 17, 7, 37, 39));
                }
                _ => panic!("meta.history must be a YamlValue::List"),
            },
            _ => panic!("meta must be a YamlValue::Dict"),
        }
        match data.metadata.get("items") {
            Some(YamlValue::List(items)) => match items.first() {
                Some(YamlValue::Dict(entry)) => {
                    assert_eq!(instant(entry.get("when")), utc(2026, 11, 30, 23, 0, 0))
                }
                _ => panic!("items[0] must be a YamlValue::Dict"),
            },
            _ => panic!("items must be a YamlValue::List"),
        }
    }

    #[test]
    fn aware_dates_keep_their_written_offset() {
        let cases = [
            ("date: 2026-11-17 08:37:39 +01:00", 3600, utc(2026, 11, 17, 7, 37, 39)),
            ("date: 2026-11-17T08:37:39-05:00", -18000, utc(2026, 11, 17, 13, 37, 39)),
            ("date: 2026-11-17 08:37:39 +00:00", 0, utc(2026, 11, 17, 8, 37, 39)),
        ];
        for tz in [Prague, Chicago] {
            for (front, offset, expected) in cases {
                let data = parse_ok(&note(front), tz);
                match data.metadata.get("date") {
                    Some(YamlValue::DateTime(dt) | YamlValue::CalendarDate(dt)) => {
                        assert_eq!(dt.offset().local_minus_utc(), offset, "{front}");
                        assert_eq!(dt.with_timezone(&Utc), expected, "{front}");
                    }
                    _ => panic!("{front} must give a YamlValue::DateTime"),
                }
            }
        }
    }

    static NOTE_FILE_COUNTER: AtomicUsize = AtomicUsize::new(0);

    #[test]
    fn parse_file_and_fallback_read_front_matter_in_the_given_zone() {
        let path = std::env::temp_dir().join(format!(
            "naive_front_matter_{}_{}.md",
            std::process::id(),
            NOTE_FILE_COUNTER.fetch_add(1, Ordering::SeqCst)
        ));
        std::fs::write(&path, note("date: 2026-11-17 08:37:39")).unwrap();
        let cases = [
            (Chicago, utc(2026, 11, 17, 14, 37, 39)),
            (Prague, utc(2026, 11, 17, 7, 37, 39)),
        ];
        for (tz, expected) in cases {
            let plain = parse_file(&path, tz).unwrap();
            assert_eq!(instant(plain.metadata.get("date")), expected, "parse_file {tz:?}");
            let fallback = parse_file_with_fallback(&path, tz).unwrap();
            assert_eq!(
                instant(fallback.metadata.get("date")),
                expected,
                "parse_file_with_fallback {tz:?}"
            );
        }
        std::fs::remove_file(&path).unwrap();
    }

    #[test]
    fn bools_floats_and_nulls_keep_their_types_at_top_level_and_nested() {
        let front = "publish: true\nscore: 1.5\nempty:\nmeta:\n  publish: true\n  empty:\n  score: 1.5";
        let data = parse_ok(&note(front), Prague);
        let top = &data.metadata;
        let nested = match top.get("meta") {
            Some(YamlValue::Dict(inner)) => inner,
            _ => panic!("meta must be a YamlValue::Dict"),
        };
        for (level, map) in [("top", top), ("nested", nested)] {
            match map.get("publish") {
                Some(YamlValue::Bool(b)) => assert!(*b, "{level} publish"),
                _ => panic!("{level} publish must stay a YamlValue::Bool"),
            }
            match map.get("score") {
                Some(YamlValue::Float(f)) => assert_eq!(*f, 1.5, "{level} score"),
                _ => panic!("{level} score must stay a YamlValue::Float"),
            }
            match map.get("empty") {
                Some(YamlValue::Null) => {}
                _ => panic!("{level} empty must stay a YamlValue::Null"),
            }
        }
    }

    #[test]
    fn naive_date_under_any_top_level_key_is_localized() {
        let (meta, _) =
            front_matter::extract_metadata(&note("created: 2026-11-17 08:37:39"), Prague).unwrap();
        assert_eq!(
            instant(meta.expect("front matter should parse").get("created")),
            utc(2026, 11, 17, 7, 37, 39)
        );
        let data = parse_ok(&note("reviewed: 2026-07-01 08:00:00"), Prague);
        assert_eq!(instant(data.metadata.get("reviewed")), utc(2026, 7, 1, 6, 0, 0));
    }

    #[test]
    fn empty_content_yields_no_metadata_and_malformed_front_matter_is_an_error() {
        assert!(parse_ok("", Prague).metadata.is_empty());
        let (meta, _) = front_matter::extract_metadata("", Prague).unwrap();
        assert!(meta.is_none());
        // The contract changed: malformed YAML is an error, not missing metadata.
        let err = front_matter::extract_metadata(&note("date: [2026-11-17 08:37:39"), Prague)
            .expect_err("malformed YAML must be an error");
        assert!(err.starts_with("Failed to parse metadata: "), "{err:?}");
    }

    fn calendar_value(value: Option<&YamlValue>, what: &str) -> DateTime<chrono::FixedOffset> {
        match value {
            Some(YamlValue::CalendarDate(dt)) => *dt,
            other => panic!("{what} must give a YamlValue::CalendarDate, got {other:?}"),
        }
    }

    fn calendar(front: &str, tz: Tz) -> DateTime<chrono::FixedOffset> {
        let data = parse_ok(&note(front), tz);
        calendar_value(data.metadata.get("date"), &format!("{front} in {tz}"))
    }

    #[test]
    fn front_matter_date_only_text_is_a_calendar_date() {
        let winter = utc(2026, 11, 30, 23, 0, 0);
        for front in ["date: 2026-12-01", "date: \"2026-12-01\"", "date: 2026-12-01T"] {
            let dt = calendar(front, Prague);
            assert_eq!(dt.with_timezone(&Utc), winter, "{front}");
            assert_eq!(dt.offset().local_minus_utc(), 3600, "{front}");
        }
        let summer = calendar("date: 2026-07-02", Prague);
        assert_eq!(summer.with_timezone(&Utc), utc(2026, 7, 1, 22, 0, 0));
        assert_eq!(summer.offset().local_minus_utc(), 7200);
        // Any year, including a leap day.
        let old = calendar("date: 1999-03-04", Prague);
        assert_eq!(old.with_timezone(&Utc), utc(1999, 3, 3, 23, 0, 0));
        let leap = calendar("date: 2024-02-29", Prague);
        assert_eq!(leap.with_timezone(&Utc), utc(2024, 2, 28, 23, 0, 0));
        assert_eq!(leap.offset().local_minus_utc(), 3600);
        // Local midnight follows the zone passed to the parser.
        let chicago = calendar("date: 2026-12-01", Chicago);
        assert_eq!(chicago.with_timezone(&Utc), utc(2026, 12, 1, 6, 0, 0));
        assert_eq!(chicago.offset().local_minus_utc(), -21600);
        let kolkata = calendar("date: 2026-12-01", chrono_tz::Asia::Kolkata);
        assert_eq!(kolkata.with_timezone(&Utc), utc(2026, 11, 30, 18, 30, 0));
        assert_eq!(kolkata.offset().local_minus_utc(), 19800);
    }

    #[test]
    fn calendar_date_marker_holds_under_any_key_in_lists_and_nested_maps() {
        let front = "created: 2026-12-01\ndates: [2026-12-01]\nmeta: {modified: 2026-12-01}";
        let data = parse_ok(&note(front), Prague);
        let midnight = utc(2026, 11, 30, 23, 0, 0);
        let created = calendar_value(data.metadata.get("created"), "created");
        assert_eq!(created.with_timezone(&Utc), midnight);
        match data.metadata.get("dates") {
            Some(YamlValue::List(items)) => {
                assert_eq!(items.len(), 1);
                let item = calendar_value(items.first(), "dates[0]");
                assert_eq!(item.with_timezone(&Utc), midnight);
            }
            other => panic!("dates must be a YamlValue::List, got {other:?}"),
        }
        match data.metadata.get("meta") {
            Some(YamlValue::Dict(inner)) => {
                let modified = calendar_value(inner.get("modified"), "meta.modified");
                assert_eq!(modified.with_timezone(&Utc), midnight);
            }
            other => panic!("meta must be a YamlValue::Dict, got {other:?}"),
        }
    }

    #[test]
    fn front_matter_time_of_day_text_is_not_a_calendar_date() {
        // Aware or naive, even at midnight, a time of day keeps it a DateTime.
        let cases = [
            ("date: 2026-12-01T00:00:00+01:00", utc(2026, 11, 30, 23, 0, 0)),
            ("date: 2026-12-01 00:00:00", utc(2026, 11, 30, 23, 0, 0)),
            ("date: 2026-12-01T00:00:00Z", utc(2026, 12, 1, 0, 0, 0)),
            ("date: 2026-12-01T00:00:00-06:00", utc(2026, 12, 1, 6, 0, 0)),
        ];
        for (front, expected) in cases {
            match parse_ok(&note(front), Prague).metadata.get("date") {
                Some(YamlValue::DateTime(dt)) => {
                    assert_eq!(dt.with_timezone(&Utc), expected, "{front}")
                }
                other => panic!("{front} must give a YamlValue::DateTime, got {other:?}"),
            }
        }
    }

    #[test]
    fn back_matter_date_only_text_is_not_a_calendar_date() {
        let content = "---\ndate: 2026-12-01\n---\n\n## Body\n\nText.\n\n---\n- day:: 2026-12-01\n";
        let data = parse_ok(content, Prague);
        assert!(matches!(data.metadata.get("date"), Some(YamlValue::CalendarDate(_))));
        match data.reference.get("day") {
            Some(YamlValue::String(s)) => assert_eq!(s, "2026-12-01"),
            other => panic!("back matter day must stay a YamlValue::String, got {other:?}"),
        }
    }
}
