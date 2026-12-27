//! Extract byte ranges from one row of a verified comparison. Project only the
//! fields needed to find each range, never publisher text or query details.
use crate::datasets::is_digest;
use anyhow::{Context, Result, ensure};
use serde_json::{Value, json};

// Compare in fingerprint order, ignoring moves within the original file.
// A record can carry 63 prior versions or 32 projections. Return the first
// differing range per kind and count any others for replay with the pin.
fn secondary<'a>(row: &'a Value, other: &Value) -> Vec<(&'static str, &'a Value, usize)> {
    let mut out = Vec::new();
    for (kind, field) in [
        ("withdrawal", "citation"),
        ("withdrawal_projection", "projection"),
    ] {
        if let Some(cite) = row["withdrawal"].get(field)
            && cite["sha256"] != other["withdrawal"][field]["sha256"]
        {
            out.push((kind, cite, 0));
        }
    }
    for (kind, group, field) in [
        ("previous_version", "previous_versions", "citation"),
        ("projection", "projections", "citation"),
        ("element", "projections", "element_citation"),
    ] {
        let Some(rows) = row[group].as_array() else {
            continue;
        };
        let mut changed = rows.iter().enumerate().filter_map(|(i, entry)| {
            let cite = entry.get(field)?;
            let peer = &other[group][i];
            (cite["sha256"] != peer[field]["sha256"]
                || (kind == "projection" && entry["target_present"] != peer["target_present"]))
                .then_some(cite)
        });
        if let Some(first) = changed.next() {
            out.push((kind, first, changed.count()));
        }
    }
    out
}

// A shared record's witness role distinguishes the start from the first
// changed edge. Both can have ordinal zero in exactly the same replay.
pub(super) fn collect(replay: &Value, row: &Value, role: &str) -> Result<Value> {
    let mut ranges = Vec::new();
    for (side, opposite) in [("before", "after"), ("after", "before")] {
        let range = |role: &str, row: &Value, cite: &Value| -> Result<Value> {
            let id = row["snapshot_id"]
                .as_str()
                .context("missing citation snapshot")?;
            let snapshot = replay[side]["snapshots"]
                .as_array()
                .context("missing replay snapshots")?
                .iter()
                .map(|s| s.get("snapshot").unwrap_or(s))
                .find(|s| s["snapshot_id"] == id)
                .context("unknown citation snapshot")?;
            let offset = cite["offset"].as_u64().context("missing citation offset")?;
            let bytes = cite["bytes"].as_u64().context("missing citation length")?;
            // A blank line is a valid zero-byte literal.
            let size = snapshot["bytes"]
                .as_u64()
                .context("missing snapshot length")?;
            ensure!(
                offset <= size
                    && bytes <= size - offset
                    && cite["sha256"].as_str().is_some_and(is_digest)
                    && snapshot["sha256"].as_str().is_some_and(is_digest),
                "invalid replay citation"
            );
            Ok(json!({"side":side, "role":role, "snapshot_id":id,
                "snapshot_sha256":snapshot["sha256"], "offset":offset, "bytes":bytes, "sha256":cite["sha256"]}))
        };
        let mut add_row = |member: &str, row: &Value, peer: &Value| -> Result<()> {
            ranges.push(range(member, row, &row["citation"])?);
            for (kind, cite, omitted) in secondary(row, peer) {
                let mut secondary = range(kind, row, cite)?;
                secondary["record_role"] = json!(member);
                secondary["omitted"] = json!(omitted);
                ranges.push(secondary);
            }
            Ok(())
        };
        let change = &row[side];
        let other = &row[opposite];
        match role {
            "start" => {
                let start = &replay[side]["start"];
                if start["present"] == true {
                    add_row("start", start, &replay[opposite]["start"])?;
                }
            }
            "record" | "edge" | "claim" | "source" | "target" if change.is_null() => continue,
            "record" => {
                add_row("record", change, other)?;
                if let Some(cite) = change.get("match_citation") {
                    ranges.push(range("match", change, cite)?);
                }
                if let Some(cite) = change.get("element_citation") {
                    ranges.push(range("match_element", change, cite)?);
                }
            }
            "edge" | "claim" | "source" | "target" => {
                let claim = &change["claim"];
                add_row("claim", claim, &other["claim"])?;
                for member in ["source", "target"] {
                    let row = &change[member];
                    if row["present"] == true {
                        add_row(member, row, &other[member])?;
                    }
                }
                if let Some(cite) = change["link"].get("citation") {
                    ranges.push(range("link", claim, cite)?);
                }
                if let Some(cite) = change["link"].get("element_citation") {
                    ranges.push(range("link_element", claim, cite)?);
                }
            }
            _ => anyhow::bail!("unknown replay role"),
        }
    }
    ensure!(!ranges.is_empty(), "replay has no cited records");
    Ok(Value::Array(ranges))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn snapshot() -> Value {
        json!({"snapshot_id":"feb", "sha256":"a".repeat(64), "bytes":42, "source":"private"})
    }

    fn row(offset: u64) -> Value {
        json!({"snapshot_id":"feb", "preview":"private", "present":true,
            "citation":{"id":"private", "offset":offset, "bytes":1, "sha256":"b".repeat(64)}})
    }

    #[test]
    fn record_uses_search_wrapper_and_projects_only_checked_ranges() -> Result<()> {
        let mut replay = json!({"before":{"snapshots":[{"snapshot":snapshot()}]},
            "changes":[{"before":row(41), "after":null}]});
        assert_eq!(
            collect(&replay, &replay["changes"][0], "record")?,
            json!([{"role":"record","side":"before",
            "snapshot_id":"feb","snapshot_sha256":"a".repeat(64),"offset":41,
            "bytes":1,"sha256":"b".repeat(64)}])
        );
        let citation = &mut replay["changes"][0]["before"]["citation"];
        citation["offset"] = json!(42);
        assert!(collect(&replay, &replay["changes"][0], "record").is_err());
        replay["changes"][0]["before"]["citation"]["bytes"] = json!(0);
        assert!(collect(&replay, &replay["changes"][0], "record").is_ok());
        Ok(())
    }

    #[test]
    fn unchanged_primary_cites_first_changed_prior_version_after_a_moved_prefix() -> Result<()> {
        let version = |offset, hash: &str| {
            json!({"citation":{
            "offset":offset, "bytes":1, "sha256":hash.repeat(64)}})
        };
        let mut before = row(35);
        let mut after = before.clone();
        before["previous_versions"] = json!([version(1, "a"), version(5, "b"), version(8, "c")]);
        after["previous_versions"] = json!([version(3, "a"), version(6, "d"), version(9, "e")]);
        let replay = json!({"before":{"snapshots":[snapshot()]}, "after":{"snapshots":[snapshot()]},
            "changes":[{"before":before, "after":after}]});
        let ranges = collect(&replay, &replay["changes"][0], "record")?;
        assert_eq!(ranges.as_array().unwrap().len(), 4);
        assert_eq!(ranges[0]["sha256"], ranges[2]["sha256"]);
        for (i, offset) in [(1, 5), (3, 6)] {
            assert_eq!(ranges[i]["role"], "previous_version");
            assert_eq!(ranges[i]["offset"], offset);
            assert_eq!(ranges[i]["omitted"], 1);
        }
        Ok(())
    }

    #[test]
    fn withdrawal_and_projection_evidence_is_bound_to_the_correct_endpoint() -> Result<()> {
        let mut target = row(8);
        target["withdrawal"] =
            json!({"citation":row(3)["citation"], "projection":row(4)["citation"]});
        target["projections"] =
            json!([{"citation":row(5)["citation"], "element_citation":row(6)["citation"]}]);
        let replay = json!({"after":{"snapshots":[snapshot()]}, "changes":[{"before":null,
            "after":{"claim":row(7), "target":target, "source":{"present":false}}}]});
        let ranges = collect(&replay, &replay["changes"][0], "edge")?;
        for (i, role) in [
            "withdrawal",
            "withdrawal_projection",
            "projection",
            "element",
        ]
        .into_iter()
        .enumerate()
        {
            let cite = &ranges[i + 2];
            assert_eq!(cite["role"], role);
            assert_eq!(cite["record_role"], "target");
            assert_eq!(cite["offset"], i + 3);
        }
        Ok(())
    }

    #[test]
    fn witness_selects_start_or_edge_on_the_same_page() -> Result<()> {
        let replay = json!({"before":{"start":{"present":false}},
            "after":{"snapshots":[snapshot()], "start":row(8)},
            "changes":[{"before":null, "after":{"claim":row(5),"source":row(8),
                "target":{"present":false}, "link":{"citation":row(6)["citation"],
                    "element_citation": row(9)["citation"]}}}]});
        let start = collect(&replay, &replay["changes"][0], "start")?;
        assert_eq!(start.as_array().unwrap().len(), 1);
        assert_eq!(start[0]["offset"], 8);
        let edge = collect(&replay, &replay["changes"][0], "source")?;
        assert_eq!(edge, collect(&replay, &replay["changes"][0], "edge")?);
        assert_eq!(edge.as_array().unwrap().len(), 4);
        assert_eq!(edge[0]["role"], "claim");
        assert_eq!(edge[1]["role"], "source");
        assert_eq!(edge[2]["role"], "link");
        assert_eq!(edge[3]["role"], "link_element");
        assert!(collect(&replay, &replay["changes"][0], "shared_record").is_err());
        assert!(collect(&json!({"changes":[]}), &Value::Null, "record").is_err());
        Ok(())
    }
}
