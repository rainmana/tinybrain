//! Render only the public history fields. Never print untrusted source labels.
use super::Summary;
use anyhow::{Context, Result};
use serde_json::Value;
use std::fmt::Write;
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

fn field<'a>(row: &'a Value, key: &str) -> Result<&'a str> {
    row[key].as_str().context("missing history field")
}

fn timestamp(ms: &Value) -> Result<String> {
    let ms = ms.as_i64().context("missing history timestamp")?;
    Ok(OffsetDateTime::from_unix_timestamp_nanos(i128::from(ms) * 1_000_000)?.format(&Rfc3339)?)
}

pub(super) fn render(
    owner: &str,
    summary: &Summary,
    items: &[Value],
    scanned: usize,
    next: Option<&str>,
) -> Result<Vec<u8>> {
    let mut text = format!("Inbox history for {owner}\n");
    writeln!(
        text,
        "This page | {scanned} scanned | {} items | {} open | {} unreviewed | {} reviews",
        summary.items, summary.open, summary.unreviewed, summary.reviews
    )?;
    let counts = &summary.outcomes;
    writeln!(
        text,
        "Outcomes | {} unchanged | {} revise | {} inconclusive",
        counts.unchanged, counts.revise, counts.inconclusive
    )?;
    writeln!(
        text,
        "Local evidence checked. Publisher identity and external reports are unverified."
    )?;
    // Print validated IDs only. Source labels and private notes may contain arbitrary text.
    for item in items {
        writeln!(
            text,
            "\n{}  {}/{}  {} -> {}  ({})",
            timestamp(&item["checked_unix_ms"])?,
            field(item, "subscription")?,
            field(item, "search")?,
            field(&item["from"], "snapshot_id")?,
            field(&item["to"], "snapshot_id")?,
            field(item, "status")?
        )?;
        writeln!(text, "  Item {}", field(item, "item_id")?)?;
        let counts = &item["counts"];
        writeln!(
            text,
            "  {} added | {} changed | {} removed",
            counts["added"], counts["changed"], counts["removed"]
        )?;
        if let Some(change) = item["start_change"].as_str() {
            writeln!(text, "  Trace start {}", change.escape_default())?;
        }
        for review in item["reviews"].as_array().context("missing reviews")? {
            write!(
                text,
                "  #{}  {}  {} ({})  {}",
                review["review_number"],
                timestamp(&review["reviewed_unix_ms"])?,
                field(review, "author")?,
                field(review, "role")?,
                field(review, "status")?
            )?;
            if let Some(pin) = review.get("research") {
                write!(text, " | {} {}", field(pin, "target")?, field(pin, "id")?)?;
                if let Some(revision) = pin.get("revision") {
                    write!(text, "@{revision}")?;
                }
            }
            if let Some(id) = review["observation"]["observation_id"].as_str() {
                write!(text, " | observation {id}")?;
            }
            if let Some(pin) = review.get("reassessment") {
                write!(
                    text,
                    " | {}\n      Report SHA-256 {}",
                    field(pin, "outcome")?,
                    field(pin, "report_sha256")?
                )?;
            }
            writeln!(text)?;
        }
    }
    if let Some(cursor) = next {
        writeln!(
            text,
            "\nContinue with the same filters and --after {cursor}"
        )?;
    }
    Ok(text.trim_end().as_bytes().to_vec())
}
