use std::path::Path;

use chrono::{DateTime, Datelike, FixedOffset, Local, NaiveDateTime, TimeZone, Utc};
use regex::Regex;
use std::sync::LazyLock;

static DATETIME_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^(\d{14}|\d{12})").unwrap());
static DECIMAL_DIGIT_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^\p{Nd}$").unwrap());

/// Value of a Unicode decimal digit (category Nd), like Python `int(c)`.
///
/// Unicode encodes Nd digits in runs of ten, 0 to 9, and adjacent runs are whole
/// runs, so the value is the count of Nd code points directly before `c`, modulo 10.
fn decimal_digit_value(c: char) -> Option<u32> {
    let is_nd = |x: char| DECIMAL_DIGIT_RE.is_match(x.encode_utf8(&mut [0u8; 4]));
    if !is_nd(c) {
        return None;
    }
    let mut run = 0u32;
    let mut cp = c as u32;
    while let Some(prev) = cp.checked_sub(1).and_then(char::from_u32) {
        if !is_nd(prev) {
            break;
        }
        run += 1;
        cp -= 1;
    }
    Some(run % 10)
}

/// Extract date from filename stem (YYYYMMDDHHMMSS or YYYYMMDDHHMM).
///
/// The digits may be any Unicode decimal digits (read by value, like Python `int(c)`).
/// The digits are read as UTC (same as the Python parser). Seconds 60-99 read as 59.
pub fn date_from_filename(stem: &str) -> Option<DateTime<FixedOffset>> {
    let caps = DATETIME_RE.captures(stem)?;
    let matched = caps.get(1)?.as_str();
    let digits: String = matched
        .chars()
        .map(|c| decimal_digit_value(c).and_then(|d| char::from_digit(d, 10)))
        .collect::<Option<String>>()?;

    let clamped;
    let input = if digits.len() == 14 && digits[12..].parse::<u32>().is_ok_and(|s| s >= 60) {
        clamped = format!("{}59", &digits[..12]);
        clamped.as_str()
    } else {
        digits.as_str()
    };

    for fmt in &["%Y%m%d%H%M%S", "%Y%m%d%H%M"] {
        if let Ok(naive) = NaiveDateTime::parse_from_str(input, fmt) {
            if (1..=9999).contains(&naive.year()) {
                return Some(Utc.from_utc_datetime(&naive).fixed_offset());
            }
        }
    }

    None
}

/// Extract title from filename stem by removing the datetime prefix.
pub fn title_from_filename(stem: &str) -> Option<String> {
    let stripped = DATETIME_RE.replace(stem, "");
    let title = stripped.replace('-', " ").trim().to_string();

    if title.is_empty() {
        None
    } else {
        let mut chars = title.chars();
        let capitalized = {
            let c = chars.next()?;
            c.to_uppercase().to_string() + chars.as_str()
        };
        Some(capitalized)
    }
}

/// Fallback: get date from filesystem creation time.
/// Used only for single-file parse (not bulk load).
///
/// Local time, like the Python parser (`FileMetadataReader.get_creation_datetime`):
/// the default id is cut from this date's wall clock, so a UTC date here gave an
/// imported note a UTC id beside a local-time date.
pub fn date_from_filesystem(path: &Path) -> Option<DateTime<FixedOffset>> {
    let metadata = std::fs::metadata(path).ok()?;
    let systime = metadata.created().or_else(|_| metadata.modified()).ok()?;
    let duration = systime.duration_since(std::time::UNIX_EPOCH).ok()?;
    let secs = duration.as_secs() as i64;

    let dt = DateTime::from_timestamp(secs, 0)?;
    Some(dt.with_timezone(&Local).fixed_offset())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_date_from_14digit_filename() {
        let dt = date_from_filename("20240115143022").unwrap();
        assert_eq!(dt.format("%Y%m%d%H%M%S").to_string(), "20240115143022");
    }

    #[test]
    fn test_filename_digits_are_utc() {
        let dt = date_from_filename("20240115143022").unwrap();
        assert_eq!(dt.offset().local_minus_utc(), 0);
        assert_eq!(dt.naive_utc().format("%Y%m%d%H%M%S").to_string(), "20240115143022");

        let dt = date_from_filename("202407311759").unwrap();
        assert_eq!(dt.offset().local_minus_utc(), 0);
        assert_eq!(dt.naive_utc().format("%Y%m%d%H%M%S").to_string(), "20240731175900");

        // Another year, and a day of 12 or less (March 5, not May 3).
        for stem in ["19991231235958", "20240305101112"] {
            let dt = date_from_filename(stem).unwrap();
            assert_eq!(dt.offset().local_minus_utc(), 0, "stem {stem}");
            assert_eq!(dt.naive_utc().format("%Y%m%d%H%M%S").to_string(), stem);
        }
    }

    #[test]
    fn test_suffix_seconds_read_as_59() {
        let utc_digits = |stem: &str| {
            let dt = date_from_filename(stem).unwrap();
            assert_eq!(dt.offset().local_minus_utc(), 0, "stem {stem}");
            dt.naive_utc().format("%Y%m%d%H%M%S").to_string()
        };

        assert_eq!(utc_digits("20240115143060"), "20240115143059");
        assert_eq!(utc_digits("20240115143075 Note"), "20240115143059");
        assert_eq!(utc_digits("20240115143099"), "20240115143059");
        assert_eq!(utc_digits("20240115143059"), "20240115143059");
        for second in 0..=59 {
            let stem = format!("202401151430{second:02}");
            assert_eq!(utc_digits(&stem), stem);
        }
    }

    #[test]
    fn test_unicode_digit_stems_read_like_ascii() {
        let utc_digits = |stem: &str| {
            let dt = date_from_filename(stem)
                .unwrap_or_else(|| panic!("no date for stem {stem:?}"));
            assert_eq!(dt.offset().local_minus_utc(), 0, "stem {stem:?}");
            dt.naive_utc().format("%Y%m%d%H%M%S").to_string()
        };

        // All fullwidth 20240115143022.
        assert_eq!(
            utc_digits(
                "\u{FF12}\u{FF10}\u{FF12}\u{FF14}\u{FF10}\u{FF11}\u{FF11}\u{FF15}\u{FF11}\u{FF14}\u{FF13}\u{FF10}\u{FF12}\u{FF12}"
            ),
            "20240115143022"
        );
        // ASCII 202401151430 + Arabic-Indic 22.
        assert_eq!(utc_digits("202401151430\u{0662}\u{0662}"), "20240115143022");
        // ASCII 2024011514306 + fullwidth 0: seconds 60 read as 59.
        assert_eq!(utc_digits("2024011514306\u{FF10}"), "20240115143059");
        // ASCII 202401151430 + mathematical double-struck 22.
        assert_eq!(utc_digits("202401151430\u{1D7DA}\u{1D7DA}"), "20240115143022");
        // All fullwidth 12-digit 202401151430.
        assert_eq!(
            utc_digits(
                "\u{FF12}\u{FF10}\u{FF12}\u{FF14}\u{FF10}\u{FF11}\u{FF11}\u{FF15}\u{FF11}\u{FF14}\u{FF13}\u{FF10}"
            ),
            "20240115143000"
        );
        // Fullwidth 19991231235958 followed by a title.
        assert_eq!(
            utc_digits(
                "\u{FF11}\u{FF19}\u{FF19}\u{FF19}\u{FF11}\u{FF12}\u{FF13}\u{FF11}\u{FF12}\u{FF13}\u{FF15}\u{FF19}\u{FF15}\u{FF18}-note"
            ),
            "19991231235958"
        );
        // Superscript two (U+00B2) is not a decimal digit, so only the 12 ASCII digits count.
        assert_eq!(utc_digits("202401151430\u{00B2}\u{00B2}"), "20240115143000");

        assert_edge_stems_read_like_ascii();
        assert_generated_stems_read_like_ascii();
    }

    /// Edge stems in every digit script read like ASCII: all ten digits, a leap day,
    /// seconds 75 and 99 read as 59, a 13-digit run reads its first 12 digits,
    /// and a 15-digit run reads its first 14.
    fn assert_edge_stems_read_like_ascii() {
        for (ascii, expected) in [
            ("19870623145918", "19870623145918"),
            ("20240229235959", "20240229235959"),
            ("20240115143075", "20240115143059"),
            ("20240115143099-note", "20240115143059"),
            ("2024011514302", "20240115143000"),
            ("202401151430221", "20240115143022"),
        ] {
            assert_eq!(reading(ascii), Some((0, expected.to_string())), "ascii {ascii}");
            assert_scripts_read_like(ascii);
        }
    }

    /// Zero code points of digit scripts (Unicode category Nd); each block runs 0-9.
    const DIGIT_ZEROS: [u32; 10] = [
        0x0660,  // Arabic-Indic
        0x06F0,  // Extended Arabic-Indic
        0x0966,  // Devanagari
        0x09E6,  // Bengali
        0x0E50,  // Thai
        0xFF10,  // Fullwidth
        0x1D7CE, // Mathematical bold
        0x1D7D8, // Mathematical double-struck
        0x1D7E2, // Mathematical sans-serif
        0x1D7F6, // Mathematical monospace
    ];

    /// Char spans to rewrite: all digits, all after an ASCII year, only the year,
    /// only the minutes, only the seconds.
    const SPANS: [(usize, usize); 5] =
        [(0, usize::MAX), (4, usize::MAX), (0, 4), (10, 12), (12, 14)];

    /// Rewrite the ASCII digits of `stem` inside `span` in the script whose zero is `zero`.
    fn in_script(stem: &str, zero: u32, (start, end): (usize, usize)) -> String {
        stem.chars()
            .enumerate()
            .map(|(i, c)| match c.to_digit(10) {
                Some(d) if (start..end).contains(&i) => char::from_u32(zero + d).unwrap(),
                _ => c,
            })
            .collect()
    }

    /// UTC offset and UTC digits of the date read from `stem`.
    fn reading(stem: &str) -> Option<(i32, String)> {
        date_from_filename(stem).map(|dt| {
            (dt.offset().local_minus_utc(), dt.naive_utc().format("%Y%m%d%H%M%S").to_string())
        })
    }

    /// Every script rewrite of `ascii` (whole, partial, or two scripts mixed) reads like `ascii`.
    fn assert_scripts_read_like(ascii: &str) {
        let expected = reading(ascii);
        for zero in DIGIT_ZEROS {
            for span in SPANS {
                let stem = in_script(ascii, zero, span);
                assert_eq!(reading(&stem), expected, "stem {stem:?} vs {ascii:?}");
            }
            let mixed = in_script(&in_script(ascii, zero, (0, 4)), 0xFF10, (4, usize::MAX));
            assert_eq!(reading(&mixed), expected, "stem {mixed:?} vs {ascii:?}");
        }
    }

    /// Many valid 14- and 12-digit timestamps between 1970 and 2100 read like ASCII.
    fn assert_generated_stems_read_like_ascii() {
        for i in 0..40i64 {
            let secs = i * 104_729_123 % 4_102_444_800;
            let ascii = DateTime::from_timestamp(secs, 0)
                .unwrap()
                .format("%Y%m%d%H%M%S")
                .to_string();
            assert_eq!(reading(&ascii), Some((0, ascii.clone())));
            assert_scripts_read_like(&ascii);
            assert_scripts_read_like(&ascii[..12]);
        }
    }

    #[test]
    fn test_invalid_unicode_digit_date_returns_none() {
        // Hour 25, minute 61, Feb 29 in 2023, April 31, January 32, and 12-digit hour/minute overflow.
        for ascii in [
            "20240115253022",
            "20240115146122",
            "20230229143022",
            "20240431143022",
            "20240132143022",
            "202401152500",
            "202401151461",
        ] {
            assert_eq!(reading(ascii), None, "ascii {ascii}");
            assert_scripts_read_like(ascii);
        }
        // Fullwidth 20241315143022: month 13.
        assert!(date_from_filename(
            "\u{FF12}\u{FF10}\u{FF12}\u{FF14}\u{FF11}\u{FF13}\u{FF11}\u{FF15}\u{FF11}\u{FF14}\u{FF13}\u{FF10}\u{FF12}\u{FF12}"
        )
        .is_none());
        // Fullwidth 20240230143022: February 30.
        assert!(date_from_filename(
            "\u{FF12}\u{FF10}\u{FF12}\u{FF14}\u{FF10}\u{FF12}\u{FF13}\u{FF10}\u{FF11}\u{FF14}\u{FF13}\u{FF10}\u{FF12}\u{FF12}"
        )
        .is_none());
    }

    #[test]
    fn test_filename_year_is_representable_in_python() {
        for stem in ["00000101000000", "000001010000"] {
            assert!(date_from_filename(stem).is_none(), "stem {stem}");
            assert_scripts_read_like(stem);
        }
        for stem in ["00010101000000", "99991231235959"] {
            assert!(date_from_filename(stem).is_some(), "stem {stem}");
            assert_scripts_read_like(stem);
        }
    }

    #[test]
    fn test_filesystem_date_is_local_time() {
        let file =
            std::env::temp_dir().join(format!("buvis-enrichment-{}.md", std::process::id()));
        std::fs::write(&file, "x").unwrap();
        let dt = date_from_filesystem(&file).unwrap();
        std::fs::remove_file(&file).unwrap();
        assert_eq!(
            dt.offset(),
            &Local.offset_from_utc_datetime(&dt.naive_utc())
        );
    }

    #[test]
    fn test_date_from_12digit_filename() {
        let dt = date_from_filename("202401151430").unwrap();
        assert_eq!(dt.format("%Y%m%d%H%M").to_string(), "202401151430");
    }

    #[test]
    fn test_no_date_in_filename() {
        assert!(date_from_filename("my-note").is_none());
        // Impossible calendar values give no date; they do not roll over.
        assert!(date_from_filename("20240230120000").is_none());
        assert!(date_from_filename("20241301120000").is_none());
        assert!(date_from_filename("20240115250000").is_none());
    }

    #[test]
    fn test_title_from_filename_with_date() {
        let title = title_from_filename("20240115143022-my-note").unwrap();
        assert_eq!(title, "My note");
    }

    #[test]
    fn test_title_from_filename_date_only() {
        assert!(title_from_filename("20240115143022").is_none());
    }

    #[test]
    fn test_title_from_filename_no_date() {
        let title = title_from_filename("my-note").unwrap();
        assert_eq!(title, "My note");
    }
}
