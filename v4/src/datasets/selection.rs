//! Shared selection, replay and verification for multi-edition reads.
use super::{feed, mapping, read_inline};
use crate::{artifacts, kev, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use serde_json::{Value, json};
use std::{collections::BTreeSet, path::Path};

pub(super) fn validate(ids: &[String]) -> Result<()> {
    ensure!((1..=8).contains(&ids.len()), "select 1 to 8 snapshots");
    let mut seen = BTreeSet::new();
    for id in ids {
        store::validate_id(id)?;
        ensure!(seen.insert(id), "duplicate snapshot ID");
    }
    Ok(())
}

pub(super) async fn receipts(client: &Client, owner: &str, ids: &[String]) -> Result<Vec<Value>> {
    let mut selected = Vec::new();
    let mut remaining = 1024_u64 * 1024 * 1024;
    for id in ids {
        let receipt = artifacts::record(client, owner, id)
            .await?
            .context("snapshot not found")?;
        remaining = remaining
            .checked_sub(receipt["bytes"].as_u64().context("missing size")?)
            .context("selected snapshots exceed 1 GiB")?;
        selected.push(receipt);
    }
    Ok(selected)
}

// Offsets are stable for a pinned query. A cursor is a consistency check,
// never a permission. Keep the original search-across.v1 token format.
pub(super) fn token(scope: &str, n: usize) -> String {
    format!(
        "{n}.{}",
        store::sha256_hex(format!("{scope}.{n}").as_bytes())
    )
}

pub(super) fn offset(scope: &str, after: Option<&str>) -> Result<usize> {
    let Some(cursor) = after else { return Ok(0) };
    let start = cursor
        .split_once('.')
        .and_then(|(n, _)| n.parse().ok())
        .context("invalid dataset cursor")?;
    ensure!(
        start > 0 && token(scope, start) == cursor,
        "cursor does not match this query"
    );
    Ok(start)
}

pub(super) struct Row<'a> {
    pub snapshot: &'a Value,
    pub id: &'a str,
    pub data: &'a Value,
    entry: Option<&'a (u64, usize, String)>,
}

impl Row<'_> {
    pub fn parser(&self) -> Result<&str> {
        self.snapshot["parser"]
            .as_str()
            .context("expected a dataset parser")
    }

    /// Construct evidence only for records on the page. Feed byte ranges come
    /// from the verified index. KEV extension fields never supply metadata.
    pub fn evidence(&self) -> Result<Value> {
        let parser = self.parser()?;
        let id = self.id;
        let citation = match self.entry {
            Some((offset, bytes, sha256)) => {
                json!({"id":id,"offset":offset,"bytes":bytes,"sha256":sha256})
            }
            None => self.data["citation"].clone(),
        };
        ensure!(
            citation["id"] == id,
            "missing or inconsistent record citation"
        );
        let mut result =
            json!({"snapshot_id":self.snapshot["snapshot_id"], "id":id, "citation":citation});
        if parser == mapping::PARSER {
            for key in [
                "source",
                "target",
                "relation",
                "basis",
                "attribution",
                "effective_from",
            ] {
                result[key] = self.data[key].clone();
            }
        }
        if parser != kev::PARSER {
            for key in [
                "kind",
                "vuln_status",
                "status",
                "revoked",
                "x_mitre_deprecated",
                "modified",
                "object_marking_refs",
                "granular_markings",
            ] {
                if let Some(value) = self.data.get(key) {
                    result[key] = value.clone();
                }
            }
        }
        Ok(result)
    }
}

/// Verify the whole original, even when only fetching selected page records.
/// Keep at most one edition open at a time and stream large feed projections.
pub(super) async fn scan(
    root: &Path,
    client: &Client,
    receipt: &Value,
    wanted: Option<&BTreeSet<&str>>,
    mut visit: impl FnMut(Row<'_>) -> Result<()>,
) -> Result<Value> {
    let include = |id: &str| wanted.is_none_or(|ids| ids.contains(id));
    if receipt.get("feed_plan").is_some() {
        let mut data = feed::open(root, client, receipt, true).await?;
        for (id, entry) in &data.entries {
            if include(id) {
                let row = data.reader.read(id, entry)?;
                visit(Row {
                    snapshot: &data.snapshot,
                    id,
                    data: &row,
                    entry: Some(entry),
                })?;
            }
        }
        Ok(data.snapshot)
    } else {
        let edition = read_inline(root, receipt, true)?;
        for (id, row) in &edition.records {
            if include(id) {
                visit(Row {
                    snapshot: &edition.snapshot,
                    id,
                    data: row,
                    entry: None,
                })?;
            }
        }
        Ok(edition.snapshot)
    }
}
