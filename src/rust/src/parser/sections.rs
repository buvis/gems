use regex::Regex;
use std::sync::LazyLock;

static HEADING_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(#{1,6} .+?)\n").unwrap());
/// A heading with no newline after it counts only at the start of a line.
static LAST_HEADING_RE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?m)^#{1,6} .+\z").unwrap());

/// Split content into (heading, body) sections.
/// Mirrors Python's split_content_into_sections().
pub fn split_into_sections(content: &str) -> Vec<(String, String)> {
    let last = LAST_HEADING_RE.find(content);
    let head = &content[..last.map_or(content.len(), |m| m.start())];
    let parts: Vec<&str> = HEADING_RE.split(head).collect();

    // parts[0] is before first heading (skip), then alternating content
    let mut sections: Vec<(String, String)> = HEADING_RE
        .captures_iter(head)
        .enumerate()
        .map(|(i, c)| {
            let body = parts.get(i + 1).unwrap_or(&"");
            (c[1].to_string(), body.to_string())
        })
        .collect();

    if let Some(last) = last {
        // The first section takes the title, so a lone subheading must not be the first.
        if sections.is_empty() && (!head.trim().is_empty() || !last.as_str().starts_with("# ")) {
            sections.push(("".to_string(), head.to_string()));
        }
        sections.push((last.as_str().to_string(), "".to_string()));
    }

    if sections.is_empty() {
        return vec![("".to_string(), content.to_string())];
    }
    sections
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_split_no_headings() {
        let result = split_into_sections("just some text\n");
        assert_eq!(
            result,
            vec![("".to_string(), "just some text\n".to_string())]
        );
    }

    #[test]
    fn test_split_single_heading() {
        let result = split_into_sections("# Title\nsome body\n");
        assert_eq!(result.len(), 1);
        assert_eq!(result[0].0, "# Title");
        assert_eq!(result[0].1, "some body\n");
    }

    #[test]
    fn test_split_multiple_headings() {
        let input = "# Title\nbody1\n## Sub\nbody2\n";
        let result = split_into_sections(input);
        assert_eq!(result.len(), 2);
        assert_eq!(result[0].0, "# Title");
        assert_eq!(result[1].0, "## Sub");
    }

    #[test]
    fn test_split_heading_at_end_without_newline() {
        let result = split_into_sections("# Title\nbody\n## Solution");
        assert_eq!(
            result,
            vec![
                ("# Title".to_string(), "body\n".to_string()),
                ("## Solution".to_string(), "".to_string())
            ]
        );
    }

    #[test]
    fn test_split_keeps_text_before_only_last_line_heading() {
        assert_eq!(
            split_into_sections("Intro text.\n\n## Solution"),
            vec![
                ("".to_string(), "Intro text.\n\n".to_string()),
                ("## Solution".to_string(), "".to_string())
            ]
        );
    }

    #[test]
    fn test_split_lone_last_line_subheading_leaves_first_section_for_title() {
        assert_eq!(
            split_into_sections("### Only"),
            vec![
                ("".to_string(), "".to_string()),
                ("### Only".to_string(), "".to_string())
            ]
        );
        assert_eq!(
            split_into_sections("\n## Solution"),
            vec![
                ("".to_string(), "\n".to_string()),
                ("## Solution".to_string(), "".to_string())
            ]
        );
        assert_eq!(
            split_into_sections("# Only"),
            vec![("# Only".to_string(), "".to_string())]
        );
    }

    #[test]
    fn test_split_mid_line_hash_on_last_line_is_body_text() {
        assert_eq!(
            split_into_sections("I like C# very much"),
            vec![("".to_string(), "I like C# very much".to_string())]
        );
        assert_eq!(
            split_into_sections("# P\n\nI like C# very much"),
            vec![("# P".to_string(), "\nI like C# very much".to_string())]
        );
    }
}
