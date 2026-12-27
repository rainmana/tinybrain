//! A human-readable view of the same verified payload returned over MCP.
use serde_json::Value;
use std::fmt::Write;

// A note can contain Markdown, raw HTML or control characters. Preserve
// visible text without letting it split the table or create active content.
fn cell(value: &Value) -> String {
    match value {
        Value::Null => "—".into(),
        Value::String(text) => {
            let mut escaped = String::new();
            for c in text.chars() {
                if c.is_ascii_punctuation() && !matches!(c, '-' | ',' | '?' | '(' | ')') {
                    write!(escaped, "&#{};", c as u32).unwrap();
                } else {
                    escaped.extend(c.escape_debug());
                }
            }
            escaped
        }
        _ => value.to_string(),
    }
}

pub(crate) fn markdown(data: &Value) -> String {
    let (a, b) = (&data["before"], &data["after"]);
    let mut out = format!(
        "## {} · {}\n\nEngagement {}\n\n",
        cell(&data["target"]),
        cell(&data["id"]),
        cell(&data["engagement_id"])
    );
    if let Some(claim) = data.get("claim") {
        writeln!(out, "**Claim** {}\n", cell(claim)).unwrap();
        let relation = match data["stance_relation"].as_str() {
            Some("opposed") => "One review supports the claim and the other contradicts it.",
            Some("uncertainty_changed") => "One reviewer recorded uncertainty.",
            _ => "The overall stance stayed the same.",
        };
        writeln!(out, "{relation}\n").unwrap();
    }
    writeln!(
        out,
        "| Decision | Earlier · {} | Later · {} |\n| --- | --- | --- |",
        a["research"]["revision"], b["research"]["revision"]
    )
    .unwrap();
    for (key, label) in super::FIELDS.into_iter().chain([
        ("supersedes", "Supersedes"),
        ("recorded_unix_ms", "Recorded (Unix ms)"),
    ]) {
        let (left, right) = (&a["decision"][key], &b["decision"][key]);
        if !left.is_null() || !right.is_null() {
            let bold = if left != right && !matches!(key, "recorded_unix_ms" | "supersedes") {
                "**"
            } else {
                ""
            };
            writeln!(
                out,
                "| {bold}{label}{bold} | {} | {} |",
                cell(left),
                cell(right)
            )
            .unwrap();
        }
    }
    writeln!(
        out,
        "| Research SHA-256 | {} | {} |",
        cell(&a["research"]["sha256"]),
        cell(&b["research"]["sha256"])
    )
    .unwrap();
    if let Some(rows) = data["citations"].as_array() {
        out.push_str("\n| Finding revision | Earlier | Later | Change | Evidence |\n| --- | --- | --- | --- | --- |\n");
        for row in rows {
            writeln!(
                out,
                "| {}@{} | {} | {} | {} | {} |",
                cell(&row["finding_id"]),
                row["revision"],
                cell(&row["before"]),
                cell(&row["after"]),
                cell(&row["change"]),
                cell(&row["evidence_id"])
            )
            .unwrap();
        }
    }
    out.push_str("\nAuthor and role are self-reported. Verification checks the records and their cited originals.\n");
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn notes_cannot_insert_a_link_or_table_row() {
        let text = cell(&json!(
            "Résumé | [click](https://example.invalid)\r\n<img>\u{1b}[0m\u{202e}"
        ));
        assert!(text.starts_with("Résumé &#124; "));
        assert!(!text.contains([
            '|', '[', ']', '<', '>', '\n', '\r', '\u{1b}', '\u{202e}', ':'
        ]));
        assert_eq!(cell(&Value::Null), "—");
    }
}
