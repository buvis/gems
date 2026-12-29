use chrono_tz::Tz;
use indexmap::IndexMap;
use regex::Regex;
use serde::{Deserialize, Serialize};
use std::sync::LazyLock;

/// Mirror of Python's ZettelData value object.
/// Holds metadata, reference, and content sections parsed from a markdown file.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ZettelData {
    pub metadata: IndexMap<String, YamlValue>,
    pub reference: IndexMap<String, YamlValue>,
    pub sections: Vec<(String, String)>,
    pub file_path: Option<String>,
}

impl ZettelData {
    pub fn new() -> Self {
        Self {
            metadata: IndexMap::new(),
            reference: IndexMap::new(),
            sections: Vec::new(),
            file_path: None,
        }
    }
}

impl Default for ZettelData {
    fn default() -> Self {
        Self::new()
    }
}

/// Dynamic YAML value type that can be converted to Python objects.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum YamlValue {
    Null,
    Bool(bool),
    Int(i64),
    Float(f64),
    String(String),
    List(Vec<YamlValue>),
    Dict(IndexMap<String, YamlValue>),
    DateTime(chrono::DateTime<chrono::FixedOffset>),
    /// Local midnight read from date-only front-matter text (PRD 00232).
    CalendarDate(chrono::DateTime<chrono::FixedOffset>),
}

impl YamlValue {
    pub fn as_str(&self) -> Option<&str> {
        match self {
            YamlValue::String(s) => Some(s),
            _ => None,
        }
    }

    pub fn as_bool(&self) -> Option<bool> {
        match self {
            YamlValue::Bool(b) => Some(*b),
            _ => None,
        }
    }

    pub fn as_int(&self) -> Option<i64> {
        match self {
            YamlValue::Int(i) => Some(*i),
            _ => None,
        }
    }

    pub fn as_list(&self) -> Option<&Vec<YamlValue>> {
        match self {
            YamlValue::List(l) => Some(l),
            _ => None,
        }
    }

    pub fn as_list_mut(&mut self) -> Option<&mut Vec<YamlValue>> {
        match self {
            YamlValue::List(l) => Some(l),
            _ => None,
        }
    }

    /// Same as `From<serde_yml::Value>` except strings matching `DATE_TEXT_RE`
    /// become dates, recursively through Sequence, Mapping and Tagged. Naive forms
    /// ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", and "%Y-%m-%d" with one trailing 'T')
    /// are resolved with `localize_naive(.., tz)`. Aware forms keep their offset
    /// unchanged. Date-only forms become `CalendarDate` at local midnight.
    pub fn from_front_matter(v: serde_yml::Value, tz: Tz) -> YamlValue {
        yaml_value_from(v, Some(tz))
    }
}

/// Convert serde_yml::Value into our YamlValue
impl From<serde_yml::Value> for YamlValue {
    fn from(v: serde_yml::Value) -> Self {
        yaml_value_from(v, None)
    }
}

/// Shared conversion: front matter (`Some(tz)`) reads date text by `DATE_TEXT_RE`, naive text in `tz`.
/// `None` means back-matter semantics: strings stay strings.
fn yaml_value_from(v: serde_yml::Value, tz: Option<Tz>) -> YamlValue {
    match v {
        serde_yml::Value::Null => YamlValue::Null,
        serde_yml::Value::Bool(b) => YamlValue::Bool(b),
        serde_yml::Value::Number(n) => {
            if let Some(i) = n.as_i64() {
                YamlValue::Int(i)
            } else {
                YamlValue::Float(n.as_f64())
            }
        }
        serde_yml::Value::String(s) => string_to_yaml_value(s, tz),
        serde_yml::Value::Sequence(seq) => YamlValue::List(
            seq.into_iter()
                .map(|item| yaml_value_from(item, tz))
                .collect(),
        ),
        serde_yml::Value::Mapping(m) => {
            let map: IndexMap<String, YamlValue> = m
                .into_iter()
                .map(|(k, v)| (k, yaml_value_from(v, tz)))
                .collect();
            YamlValue::Dict(map)
        }
        serde_yml::Value::Tagged(tagged) => yaml_value_from(tagged.value().clone(), tz),
    }
}

/// The shared date-text rule (PRD 00229); Python `DATE_TEXT_REGEX` holds the same body.
static DATE_TEXT_RE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T|[Tt ](?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]+)?(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])| (?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?: ?[+-](?:[01][0-9]|2[0-3]):?[0-5][0-9])?)?$").unwrap()
});

/// Parse a front-matter scalar string as a date when it matches `DATE_TEXT_RE`
/// and names a real instant in UTC years 1 to 9999. Naive text is read in `tz`,
/// fractional seconds are dropped, and date-only text gives a `CalendarDate`.
/// Back matter (`tz` is `None`) keeps every string as text.
fn string_to_yaml_value(s: String, tz: Option<Tz>) -> YamlValue {
    use chrono::{Datelike, Timelike};
    let Some(tz) = tz else {
        return YamlValue::String(s);
    };
    if !DATE_TEXT_RE.is_match(&s) {
        return YamlValue::String(s);
    }
    let parsed = chrono::DateTime::parse_from_rfc3339(&s)
        .or_else(|_| chrono::DateTime::parse_from_str(&s, "%Y-%m-%d %H:%M:%S %z"))
        .or_else(|_| chrono::DateTime::parse_from_str(&s, "%Y-%m-%d %H:%M:%S%z"))
        .ok()
        .map(|dt| (dt, false))
        .or_else(|| {
            chrono::NaiveDateTime::parse_from_str(&s, "%Y-%m-%d %H:%M:%S")
                .ok()
                .map(|naive| (localize_naive(naive, tz), false))
        })
        .or_else(|| {
            chrono::NaiveDate::parse_from_str(s.strip_suffix('T').unwrap_or(&s), "%Y-%m-%d")
                .ok()
                .map(|date| (localize_naive(date.and_hms_opt(0, 0, 0).unwrap(), tz), true))
        });
    match parsed.map(|(dt, date_only)| (dt.with_nanosecond(0).unwrap(), date_only)) {
        Some((dt, date_only)) if (1..=9999).contains(&dt.naive_utc().year()) => {
            if date_only {
                YamlValue::CalendarDate(dt)
            } else {
                YamlValue::DateTime(dt)
            }
        }
        _ => YamlValue::String(s),
    }
}

/// Zone used to read naive (offset-less) wall-clock times.
pub const DEFAULT_NAIVE_TZ: Tz = chrono_tz::Europe::Prague;

static NAIVE_TZ: std::sync::RwLock<Tz> = std::sync::RwLock::new(DEFAULT_NAIVE_TZ);

/// Validate `name` as an IANA zone and make it the active naive zone.
/// On error the active zone is unchanged.
pub fn set_naive_timezone(name: &str) -> Result<(), String> {
    let tz: Tz = name
        .parse()
        .map_err(|_| format!("unknown timezone: {name}"))?;
    *NAIVE_TZ.write().unwrap_or_else(|e| e.into_inner()) = tz;
    Ok(())
}

pub fn naive_timezone() -> Tz {
    *NAIVE_TZ.read().unwrap_or_else(|e| e.into_inner())
}

/// Resolve a naive wall-clock time in `tz` like Python's fold=0: the first
/// occurrence of a repeated time, and the pre-gap offset for a skipped time.
pub fn localize_naive(
    naive: chrono::NaiveDateTime,
    tz: Tz,
) -> chrono::DateTime<chrono::FixedOffset> {
    use chrono::{LocalResult, Offset, TimeZone};
    match tz.from_local_datetime(&naive) {
        LocalResult::Single(dt) => dt.fixed_offset(),
        LocalResult::Ambiguous(earliest, _) => earliest.fixed_offset(),
        LocalResult::None => {
            let offset = tz
                .offset_from_utc_datetime(&(naive - chrono::TimeDelta::days(1)))
                .fix();
            chrono::DateTime::from_naive_utc_and_offset(naive - offset, offset)
        }
    }
}

/// Held by tests that change the naive zone, or need it to stay unchanged.
#[cfg(test)]
pub(crate) static TEST_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[cfg(test)]
mod naive_timezone_tests {
    use super::*;
    use chrono::{NaiveDate, NaiveDateTime, TimeZone, Utc};

    /// Restores the default zone when dropped, even if an assert panicked.
    struct RestorePrague;

    impl Drop for RestorePrague {
        fn drop(&mut self) {
            let restored = set_naive_timezone("Europe/Prague");
            if restored.is_err() && !std::thread::panicking() {
                panic!("could not restore Europe/Prague: {restored:?}");
            }
        }
    }

    fn wall(y: i32, mo: u32, d: u32, h: u32, mi: u32, s: u32) -> NaiveDateTime {
        NaiveDate::from_ymd_opt(y, mo, d)
            .unwrap()
            .and_hms_opt(h, mi, s)
            .unwrap()
    }

    fn utc(y: i32, mo: u32, d: u32, h: u32, mi: u32, s: u32) -> chrono::DateTime<Utc> {
        Utc.with_ymd_and_hms(y, mo, d, h, mi, s).unwrap()
    }

    #[test]
    fn naive_timezone_defaults_to_prague() {
        let _g = TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        assert_eq!(DEFAULT_NAIVE_TZ, chrono_tz::Europe::Prague);
        assert_eq!(naive_timezone(), DEFAULT_NAIVE_TZ);
        assert_eq!(naive_timezone().name(), "Europe/Prague");
    }

    #[test]
    fn naive_timezone_set_twice_keeps_last() {
        let _g = TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let _restore = RestorePrague;

        assert_eq!(set_naive_timezone("America/Chicago"), Ok(()));
        assert_eq!(naive_timezone().name(), "America/Chicago");
        assert_eq!(naive_timezone(), chrono_tz::America::Chicago);

        assert_eq!(set_naive_timezone("Asia/Tokyo"), Ok(()));
        assert_eq!(naive_timezone().name(), "Asia/Tokyo");
        assert_eq!(naive_timezone(), chrono_tz::Asia::Tokyo);
    }

    #[test]
    fn naive_timezone_rejects_unknown_name_and_keeps_previous() {
        let _g = TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let _restore = RestorePrague;

        assert_eq!(set_naive_timezone("America/Chicago"), Ok(()));

        assert_eq!(
            set_naive_timezone("Mars/Base"),
            Err("unknown timezone: Mars/Base".to_string())
        );
        assert_eq!(naive_timezone().name(), "America/Chicago");

        assert_eq!(
            set_naive_timezone(""),
            Err("unknown timezone: ".to_string())
        );
        assert_eq!(naive_timezone().name(), "America/Chicago");

        // Near miss: a prefix of a valid zone name is still not a zone.
        assert_eq!(
            set_naive_timezone("Europe/Pragu"),
            Err("unknown timezone: Europe/Pragu".to_string())
        );
        assert_eq!(naive_timezone(), chrono_tz::America::Chicago);

        // Same shape, valid name: accepted after the rejections.
        assert_eq!(set_naive_timezone("Asia/Tokyo"), Ok(()));
        assert_eq!(naive_timezone().name(), "Asia/Tokyo");
    }

    #[test]
    fn naive_timezone_overlap_takes_first_occurrence() {
        let tz = chrono_tz::Europe::Prague;

        let repeated = localize_naive(wall(2026, 10, 25, 2, 30, 0), tz);
        assert_eq!(repeated.with_timezone(&Utc), utc(2026, 10, 25, 0, 30, 0));
        assert_eq!(repeated.offset().local_minus_utc(), 2 * 3600);

        // Neighbours of the repeated hour resolve to their single instant.
        let before = localize_naive(wall(2026, 10, 25, 1, 30, 0), tz);
        assert_eq!(before.with_timezone(&Utc), utc(2026, 10, 24, 23, 30, 0));
        let after = localize_naive(wall(2026, 10, 25, 3, 30, 0), tz);
        assert_eq!(after.with_timezone(&Utc), utc(2026, 10, 25, 2, 30, 0));
    }

    #[test]
    fn naive_timezone_gap_uses_offset_before_gap() {
        let tz = chrono_tz::Europe::Prague;

        let skipped = localize_naive(wall(2026, 3, 29, 2, 30, 0), tz);
        assert_eq!(skipped.with_timezone(&Utc), utc(2026, 3, 29, 1, 30, 0));
        // The pre-gap offset is applied, so the result reads 02:30+01:00.
        assert_eq!(skipped.offset().local_minus_utc(), 3600);

        // Neighbours of the skipped hour resolve to their single instant.
        let before = localize_naive(wall(2026, 3, 29, 1, 30, 0), tz);
        assert_eq!(before.with_timezone(&Utc), utc(2026, 3, 29, 0, 30, 0));
        let after = localize_naive(wall(2026, 3, 29, 3, 30, 0), tz);
        assert_eq!(after.with_timezone(&Utc), utc(2026, 3, 29, 1, 30, 0));
    }

    #[test]
    fn naive_timezone_localizes_ordinary_winter_and_summer_times() {
        let tz = chrono_tz::Europe::Prague;

        let winter = localize_naive(wall(2026, 11, 17, 8, 37, 39), tz);
        assert_eq!(winter.with_timezone(&Utc), utc(2026, 11, 17, 7, 37, 39));
        assert_eq!(winter.offset().local_minus_utc(), 3600);

        let summer = localize_naive(wall(2026, 7, 1, 8, 0, 0), tz);
        assert_eq!(summer.with_timezone(&Utc), utc(2026, 7, 1, 6, 0, 0));
        assert_eq!(summer.offset().local_minus_utc(), 2 * 3600);
    }

    #[test]
    fn naive_timezone_localize_uses_the_passed_zone() {
        let naive = wall(2026, 11, 17, 8, 37, 39);

        let chicago = localize_naive(naive, chrono_tz::America::Chicago);
        assert_eq!(chicago.with_timezone(&Utc), utc(2026, 11, 17, 14, 37, 39));
        assert_eq!(chicago.offset().local_minus_utc(), -6 * 3600);

        let prague = localize_naive(naive, chrono_tz::Europe::Prague);
        assert_eq!(prague.with_timezone(&Utc), utc(2026, 11, 17, 7, 37, 39));
    }

    #[test]
    fn naive_timezone_set_is_visible_from_other_threads() {
        let _g = TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let _restore = RestorePrague;

        assert_eq!(set_naive_timezone("America/Chicago"), Ok(()));
        let seen = std::thread::spawn(naive_timezone).join().unwrap();
        assert_eq!(seen, chrono_tz::America::Chicago);

        // A zone set on another thread is the zone this thread reads.
        let set_elsewhere = std::thread::spawn(|| set_naive_timezone("Asia/Tokyo"))
            .join()
            .unwrap();
        assert_eq!(set_elsewhere, Ok(()));
        assert_eq!(naive_timezone(), chrono_tz::Asia::Tokyo);
    }

    #[test]
    fn naive_timezone_accepts_any_iana_zone() {
        let _g = TEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let _restore = RestorePrague;

        assert_eq!(set_naive_timezone("Europe/London"), Ok(()));
        assert_eq!(naive_timezone(), chrono_tz::Europe::London);
        assert_eq!(naive_timezone().name(), "Europe/London");

        assert_eq!(set_naive_timezone("Australia/Sydney"), Ok(()));
        assert_eq!(naive_timezone(), chrono_tz::Australia::Sydney);
        assert_eq!(naive_timezone().name(), "Australia/Sydney");
    }

    #[test]
    fn naive_timezone_gap_in_chicago_uses_offset_before_gap() {
        // US clocks skip 02:00-03:00 on 2026-03-08; CST (-6h) is in effect before.
        let skipped = localize_naive(wall(2026, 3, 8, 2, 30, 0), chrono_tz::America::Chicago);
        assert_eq!(skipped.with_timezone(&Utc), utc(2026, 3, 8, 8, 30, 0));
        assert_eq!(skipped.offset().local_minus_utc(), -6 * 3600);
    }

    #[test]
    fn naive_timezone_overlap_in_chicago_takes_first_occurrence() {
        // US clocks repeat 01:00-02:00 on 2026-11-01; the first pass is CDT (-5h).
        let repeated = localize_naive(wall(2026, 11, 1, 1, 30, 0), chrono_tz::America::Chicago);
        assert_eq!(repeated.with_timezone(&Utc), utc(2026, 11, 1, 6, 30, 0));
        assert_eq!(repeated.offset().local_minus_utc(), -5 * 3600);
    }

    #[test]
    fn naive_timezone_localize_follows_each_zones_own_dst_rules() {
        let chicago = chrono_tz::America::Chicago;

        let chicago_summer = localize_naive(wall(2026, 7, 1, 8, 0, 0), chicago);
        assert_eq!(chicago_summer.with_timezone(&Utc), utc(2026, 7, 1, 13, 0, 0));
        assert_eq!(chicago_summer.offset().local_minus_utc(), -5 * 3600);

        // US DST started 2026-03-08, EU DST only starts 2026-03-29.
        let chicago_mid_march = localize_naive(wall(2026, 3, 15, 8, 0, 0), chicago);
        assert_eq!(chicago_mid_march.with_timezone(&Utc), utc(2026, 3, 15, 13, 0, 0));
        assert_eq!(chicago_mid_march.offset().local_minus_utc(), -5 * 3600);

        // Tokyo has no DST: +9h all year.
        let tokyo_summer = localize_naive(wall(2026, 7, 1, 8, 0, 0), chrono_tz::Asia::Tokyo);
        assert_eq!(tokyo_summer.with_timezone(&Utc), utc(2026, 6, 30, 23, 0, 0));
        assert_eq!(tokyo_summer.offset().local_minus_utc(), 9 * 3600);

        // Southern hemisphere: Sydney is on summer time (AEDT, +11h) in January.
        let sydney_january =
            localize_naive(wall(2026, 1, 15, 8, 0, 0), chrono_tz::Australia::Sydney);
        assert_eq!(sydney_january.with_timezone(&Utc), utc(2026, 1, 14, 21, 0, 0));
        assert_eq!(sydney_january.offset().local_minus_utc(), 11 * 3600);
    }
}

#[cfg(test)]
mod date_text_tests {
    use super::*;
    use chrono::{DateTime, FixedOffset, TimeZone, Timelike, Utc};
    use chrono_tz::Tz;

    const PRAGUE: Tz = chrono_tz::Europe::Prague;
    const HOUR: i32 = 3600;
    const IST: i32 = 5 * HOUR + 30 * 60;

    /// `Ok(date)` when the scalar became a date, `Err(text)` when it stayed text.
    fn read(s: &str, tz: Option<Tz>) -> Result<DateTime<FixedOffset>, String> {
        match string_to_yaml_value(s.to_string(), tz) {
            YamlValue::DateTime(dt) | YamlValue::CalendarDate(dt) => Ok(dt),
            YamlValue::String(text) => Err(text),
            other => panic!("{s:?} gave neither a date nor text: {other:?}"),
        }
    }

    fn utc(y: i32, mo: u32, d: u32, h: u32, mi: u32, s: u32) -> DateTime<Utc> {
        Utc.with_ymd_and_hms(y, mo, d, h, mi, s).unwrap()
    }

    /// `s` read in `tz` is the instant `expected`, with the given UTC offset in seconds.
    fn assert_date_in(s: &str, tz: Tz, expected: DateTime<Utc>, offset: i32) {
        let dt = read(s, Some(tz)).unwrap_or_else(|text| panic!("{s:?} stayed text {text:?}"));
        assert_eq!(dt.with_timezone(&Utc), expected, "input {s:?}");
        assert_eq!(dt.offset().local_minus_utc(), offset, "offset of {s:?}");
        assert_eq!(dt.nanosecond(), 0, "fraction of {s:?}");
    }

    fn assert_date(s: &str, expected: DateTime<Utc>, offset: i32) {
        assert_date_in(s, PRAGUE, expected, offset);
    }

    /// `s` stays the exact input string.
    fn assert_text(s: &str, tz: Option<Tz>) {
        assert_eq!(
            read(s, tz).map(|dt| dt.to_rfc3339()),
            Err(s.to_string()),
            "input {s:?} in {tz:?}"
        );
    }

    #[test]
    fn date_text_keeps_padded_forms() {
        assert_date("2026-12-01", utc(2026, 11, 30, 23, 0, 0), HOUR);
        assert_date("2026-12-01T", utc(2026, 11, 30, 23, 0, 0), HOUR);
        assert_date("2026-11-17 08:37:39", utc(2026, 11, 17, 7, 37, 39), HOUR);
        assert_date("2026-11-17T08:37:39+05:30", utc(2026, 11, 17, 3, 7, 39), IST);
        assert_date("2026-11-17t08:37:39z", utc(2026, 11, 17, 8, 37, 39), 0);
        assert_date("2026-11-17 08:37:39+05:30", utc(2026, 11, 17, 3, 7, 39), IST);
        assert_date("2026-11-17 08:37:39 +0530", utc(2026, 11, 17, 3, 7, 39), IST);
        // Naive text takes the zone's offset on that date, summer time included.
        assert_date("2026-07-01 08:00:00", utc(2026, 7, 1, 6, 0, 0), 2 * HOUR);
        assert_date("2026-07-01", utc(2026, 6, 30, 22, 0, 0), 2 * HOUR);
        // A real leap day is a date.
        assert_date("2024-02-29", utc(2024, 2, 28, 23, 0, 0), HOUR);
    }

    #[test]
    fn date_text_accepts_every_offset_spelling() {
        assert_date("2026-11-17 08:37:39Z", utc(2026, 11, 17, 8, 37, 39), 0);
        assert_date("2026-11-17 08:37:39+0530", utc(2026, 11, 17, 3, 7, 39), IST);
        assert_date("2026-11-17 08:37:39 +05:30", utc(2026, 11, 17, 3, 7, 39), IST);
        assert_date("2026-11-17T08:37:39-05:00", utc(2026, 11, 17, 13, 37, 39), -5 * HOUR);
        let minus_zero = read("2026-11-17T08:37:39-00:00", Some(PRAGUE)).unwrap();
        assert_eq!(minus_zero.with_timezone(&Utc), utc(2026, 11, 17, 8, 37, 39));
        assert_eq!(minus_zero.offset().local_minus_utc(), 0);
    }

    #[test]
    fn date_text_drops_fraction() {
        for s in [
            "2026-11-17T08:37:39.750+01:00",
            "2026-11-17 08:37:39.5+01:00",
            "2026-11-17T08:37:39.1234567890123+01:00",
        ] {
            assert_date(s, utc(2026, 11, 17, 7, 37, 39), HOUR);
            let dt = read(s, Some(PRAGUE)).unwrap();
            assert_eq!(dt.timestamp_subsec_micros(), 0, "input {s:?}");
        }
    }

    #[test]
    fn date_text_rejects_malformed_text() {
        for s in [
            "2026-1-5",
            "2026-1-5 08:37:39",
            "2026-11-17 8:37:39",
            "2026-1-5 8:7:9 +05:30",
            "2026-11-17T08:37:39",
            "2026-11-17 08:37:39.750",
            "2026-11-17  08:37:39",
            "2026-12-01TT",
            "2026-02-30",
            "0000-01-01",
            "2026-11-17T08:37:60Z",
            "2026-11-17T24:00:00Z",
            "2026-11-17T08:37:39+24:00",
            "2026-11-17T08:37:39+0530",
            "2026-11-17 08:37:39 CET",
            "x2026-12-01",
            "",
            "2026-02-29",
            "2026-11-17 08:37:39abc",
            "2026-12-01x",
            "2026-11-17T08:37:39+05:60",
            "2026-11-17 08:37:39+0560",
            "2026/12/01",
            "2026.11.17 08:37:39",
        ] {
            assert_text(s, Some(PRAGUE));
        }
    }

    #[test]
    fn date_text_keeps_only_utc_years_1_to_9999() {
        assert_date("0001-01-01T00:00:00Z", utc(1, 1, 1, 0, 0, 0), 0);
        assert_date("9999-12-31T23:59:59Z", utc(9999, 12, 31, 23, 59, 59), 0);
        assert_date("9999-12-31", utc(9999, 12, 30, 23, 0, 0), HOUR);
        // Prague local mean time puts 0001-01-01 00:00 in UTC year 0.
        assert_text("0001-01-01", Some(PRAGUE));
        assert_text("0001-01-01T00:00:00+05:00", Some(PRAGUE));
        assert_text("9999-12-31T23:00:00-05:00", Some(PRAGUE));
        // The UTC year decides, not the written year or the offset sign.
        assert_date("0001-06-01T12:00:00+05:00", utc(1, 6, 1, 7, 0, 0), 5 * HOUR);
        assert_date("9999-01-01T00:00:00-05:00", utc(9999, 1, 1, 5, 0, 0), -5 * HOUR);
        // Chicago local mean time (-5:50:36) keeps 0001-01-01 in UTC year 1.
        let chicago_lmt = -(5 * HOUR + 50 * 60 + 36);
        assert_date_in(
            "0001-01-01",
            chrono_tz::America::Chicago,
            utc(1, 1, 1, 5, 50, 36),
            chicago_lmt,
        );
    }

    #[test]
    fn date_text_back_matter_keeps_every_string_as_text() {
        assert_text("2026-11-17 08:37:39", None);
        assert_text("2026-12-01", None);
        assert_text("2026-11-17T08:37:39+05:30", None);
        assert_text("2026-1-5", None);
        // The same strings in front matter are dates.
        assert_date("2026-11-17 08:37:39", utc(2026, 11, 17, 7, 37, 39), HOUR);
        assert_date("2026-12-01", utc(2026, 11, 30, 23, 0, 0), HOUR);
    }

    #[test]
    fn date_text_reads_naive_text_in_the_passed_zone() {
        let chicago = chrono_tz::America::Chicago;
        assert_date_in("2026-11-17 08:37:39", chicago, utc(2026, 11, 17, 14, 37, 39), -6 * HOUR);
        assert_date_in("2026-12-01", chicago, utc(2026, 12, 1, 6, 0, 0), -6 * HOUR);
        assert_date_in("2026-12-01T", chicago, utc(2026, 12, 1, 6, 0, 0), -6 * HOUR);
        assert_date_in("2026-07-01 08:00:00", chicago, utc(2026, 7, 1, 13, 0, 0), -5 * HOUR);
        let kolkata = chrono_tz::Asia::Kolkata;
        assert_date_in("2026-12-01", kolkata, utc(2026, 11, 30, 18, 30, 0), IST);
        // Written offsets win over the passed zone.
        assert_date_in("2026-11-17T08:37:39+05:30", chicago, utc(2026, 11, 17, 3, 7, 39), IST);
        // Malformed text stays text in every zone.
        assert_text("2026-11-17T08:37:39", Some(chicago));
        assert_text("2026-11-17 8:37:39", Some(chicago));
    }
}
