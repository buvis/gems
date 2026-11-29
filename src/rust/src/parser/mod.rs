pub mod back_matter;
pub mod enrichment;
pub mod front_matter;
pub mod key_normalizer;
pub mod sections;

use std::path::Path;

use crate::types::{YamlValue, ZettelData};

/// Parse markdown file content into ZettelData.
/// Mirrors MarkdownZettelFileParser.parse() + ZettelFileParser.from_file().
pub fn parse_content(content: &str) -> ZettelData {
    let mut data = ZettelData::new();

    let (metadata, remaining) = front_matter::extract_metadata(content);
    data.metadata = metadata
        .map(key_normalizer::normalize_keys)
        .unwrap_or_default();

    let (reference, remaining) = back_matter::extract_reference(&remaining);
    data.reference = reference
        .map(key_normalizer::normalize_keys)
        .unwrap_or_default();

    data.sections = sections::split_into_sections(&remaining);

    data
}

/// Parse a file from disk into ZettelData with filename enrichment.
pub fn parse_file(path: &Path) -> Result<ZettelData, String> {
    let content = std::fs::read_to_string(path)
        .map_err(|e| format!("Failed to read {}: {}", path.display(), e))?;

    let mut data = parse_content(&content);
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
pub fn parse_file_with_fallback(path: &Path) -> Result<ZettelData, String> {
    let mut data = parse_file(path)?;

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
    use chrono_tz::Europe::Prague;
    use chrono_tz::Tz;

    fn utc(y: i32, mo: u32, d: u32, h: u32, mi: u32, s: u32) -> DateTime<Utc> {
        Utc.with_ymd_and_hms(y, mo, d, h, mi, s).unwrap()
    }

    fn instant(value: Option<&YamlValue>) -> DateTime<Utc> {
        match value {
            Some(YamlValue::DateTime(dt)) => dt.with_timezone(&Utc),
            _ => panic!("expected a YamlValue::DateTime"),
        }
    }

    fn note(front: &str) -> String {
        format!("---\n{front}\n---\n\n## Body\n\nText.\n")
    }

    fn front_date(front: &str, tz: Tz) -> DateTime<Utc> {
        instant(parse_content(&note(front), tz).metadata.get("date"))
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
        let data = parse_content(&note("date: 2026-12-01TT"), Prague);
        match data.metadata.get("date") {
            Some(YamlValue::String(s)) => assert_eq!(s, "2026-12-01TT"),
            _ => panic!("2026-12-01TT must stay a YamlValue::String"),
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
            front_matter::extract_metadata(&note("date: 2026-11-17 08:37:39"), Chicago);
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
            let data = parse_content(&note(front), Prague);
            match data.metadata.get("dates") {
                Some(YamlValue::List(items)) => {
                    let got: Vec<DateTime<Utc>> =
                        items.iter().map(|v| instant(Some(v))).collect();
                    assert_eq!(got, expected.to_vec(), "front matter: {front}");
                }
                _ => panic!("dates must be a YamlValue::List for {front}"),
            }
        }
        match parse_content(&note("dates: []"), Prague).metadata.get("dates") {
            Some(YamlValue::List(items)) => assert!(items.is_empty()),
            _ => panic!("empty dates must stay an empty YamlValue::List"),
        }
    }

    #[test]
    fn naive_dates_inside_a_mapping_are_localized() {
        let front =
            "meta:\n  created: 2026-11-17 08:37:39\n  modified: 2026-12-01\n  label: 2026 plans";
        let (meta, _) = front_matter::extract_metadata(&note(front), Prague);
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
            let data = parse_content(&note("date: 2026-11-17T08:37:39+05:30"), tz);
            match data.metadata.get("date") {
                Some(YamlValue::DateTime(dt)) => {
                    assert_eq!(dt.offset().local_minus_utc(), 19800)
                }
                _ => panic!("expected a YamlValue::DateTime"),
            }
        }
    }

    #[test]
    fn non_date_strings_and_ints_keep_their_types() {
        let front = "id: 42\ntitle: 2026 plans\nsummary: 2026-11-17 notes";
        let data = parse_content(&note(front), Prague);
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
    fn back_matter_naive_dates_stay_utc_while_front_matter_is_localized() {
        let content = "---\ndate: 2026-11-17 08:37:39\n---\n\n## Body\n\nText.\n\n---\n- seen:: 2026-11-17 08:37:39\n";
        let prague = parse_content(content, Prague);
        assert_eq!(instant(prague.metadata.get("date")), utc(2026, 11, 17, 7, 37, 39));
        assert_eq!(instant(prague.reference.get("seen")), utc(2026, 11, 17, 8, 37, 39));
        let chicago = parse_content(content, Chicago);
        assert_eq!(instant(chicago.metadata.get("date")), utc(2026, 11, 17, 14, 37, 39));
        assert_eq!(instant(chicago.reference.get("seen")), utc(2026, 11, 17, 8, 37, 39));
    }

    #[test]
    fn empty_and_malformed_front_matter_yield_no_metadata() {
        assert!(parse_content("", Prague).metadata.is_empty());
        let (meta, _) = front_matter::extract_metadata("", Prague);
        assert!(meta.is_none());
        let (meta, _) =
            front_matter::extract_metadata(&note("date: [2026-11-17 08:37:39"), Prague);
        assert!(meta.is_none(), "malformed YAML must not yield metadata");
    }
}
