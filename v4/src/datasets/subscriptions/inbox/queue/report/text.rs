//! A human-readable view of an already verified selection. Keep full digests
//! and replay pins in the JSON, and escape publisher IDs for terminal output.
use anyhow::{Context, Result};
use serde_json::Value;
use std::fmt::Write;

fn field<'a>(object: &'a Value, key: &str) -> Result<&'a str> {
    object[key]
        .as_str()
        .context("missing verified report field")
}

pub(super) fn render(report: &Value, digest: &str) -> Result<Vec<u8>> {
    let record = &report["research"];
    let mut output = String::from("Verified reassessment evidence\n");
    write!(
        output,
        "{} {}",
        field(record, "target")?,
        field(record, "id")?
    )?;
    if let Some(revision) = record.get("revision") {
        write!(output, " revision {revision}")?;
    }
    writeln!(output, " in engagement {}", field(report, "engagement_id")?)?;
    writeln!(output, "Report SHA-256 {digest}")?;
    writeln!(
        output,
        "Selected pairs only. Status refers to the recorded revisions."
    )?;
    writeln!(output, "Publisher identity has not been authenticated.")?;
    for (i, reason) in report["reasons"]
        .as_array()
        .context("missing reasons")?
        .iter()
        .enumerate()
    {
        let basis = if reason["basis"] == "same_query" {
            "Same saved query"
        } else {
            "Shared snapshot record"
        };
        write!(
            output,
            "\n{}. {basis} | Overlaps {} | Earlier reviews {}",
            i + 1,
            reason["overlap_count"],
            reason["review_numbers"]
        )?;
        for (label, side) in [("Earlier", "earlier"), ("Current", "current")] {
            let item = &reason[side];
            write!(
                output,
                "\n   {label}  {}/{}  {} -> {}  ({})",
                field(item, "subscription")?,
                field(item, "search")?,
                field(&item["from"], "snapshot_id")?,
                field(&item["to"], "snapshot_id")?,
                field(item, "status")?
            )?;
        }
        for example in reason["examples"].as_array().context("missing examples")? {
            write!(
                output,
                "\n   {} \"{}\"  {} -> {}",
                field(example, "kind")?,
                field(example, "id")?.escape_default(),
                field(&example["earlier"], "change")?,
                field(&example["current"], "change")?
            )?;
            for side in ["earlier", "current"] {
                for cite in example[side]["citations"]
                    .as_array()
                    .context("missing citations")?
                {
                    write!(
                        output,
                        "\n     {side} {} {}  {}  offset {}  bytes {}",
                        field(cite, "side")?,
                        field(cite, "role")?,
                        field(cite, "snapshot_id")?,
                        cite["offset"],
                        cite["bytes"]
                    )?;
                    if cite["omitted"].as_u64().unwrap_or(0) > 0 {
                        write!(output, "  ({} more in replay)", cite["omitted"])?;
                    }
                }
            }
        }
        writeln!(output)?;
    }
    write!(output, "See the verified JSON for digests and replay pins.")?;
    Ok(output.into_bytes())
}
