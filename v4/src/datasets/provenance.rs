//! Replay exactly the records cited by a decision. The same scanner and
//! fingerprints drive cross-edition searches and subscription checks.
use super::{catalog, selection, subscriptions};
use crate::store;
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use serde::Serialize;
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    path::Path,
};

struct Record {
    evidence: Value,
    fingerprint: [u8; 32],
}

pub(crate) struct Edition {
    snapshot: Value,
    records: BTreeMap<String, Record>,
}

pub(crate) fn validate_record(id: &str) -> Result<()> {
    ensure!(catalog::valid_id(id), "invalid source record ID");
    Ok(())
}

/// Verify each distinct original once per page, including the 1 GiB aggregate
/// budget. A failed or unfinished import must never look like an absent row.
pub(crate) async fn read<'a>(
    root: &Path,
    client: &Client,
    owner: &str,
    wanted: impl IntoIterator<Item = (&'a str, &'a str)>,
) -> Result<BTreeMap<String, Edition>> {
    let mut grouped = BTreeMap::<&str, BTreeSet<&str>>::new();
    for (snapshot, record) in wanted {
        grouped.entry(snapshot).or_default().insert(record);
    }
    read_selected(root, client, owner, grouped).await
}

/// Even a baseline with zero citations must verify both snapshots and
/// establish that the selected editions describe the same source.
pub(crate) async fn pair(
    root: &Path,
    client: &Client,
    owner: &str,
    baseline: &str,
    candidate: &str,
    ids: BTreeSet<&str>,
) -> Result<(Edition, Edition)> {
    ensure!(baseline != candidate, "select two distinct snapshots");
    let grouped = BTreeMap::from([(baseline, ids.clone()), (candidate, ids)]);
    let mut editions = read_selected(root, client, owner, grouped).await?;
    let old = editions.remove(baseline).context("missing cited edition")?;
    let new = editions
        .remove(candidate)
        .context("missing comparison edition")?;
    old.ensure_compatible(&new)?;
    Ok((old, new))
}

async fn read_selected(
    root: &Path,
    client: &Client,
    owner: &str,
    grouped: BTreeMap<&str, BTreeSet<&str>>,
) -> Result<BTreeMap<String, Edition>> {
    let ids: Vec<_> = grouped.keys().map(|s| s.to_string()).collect();
    let receipts = selection::receipts(client, owner, &ids).await?;
    let mut editions = BTreeMap::new();
    for ((id, keys), receipt) in grouped.into_iter().zip(receipts) {
        let mut records = BTreeMap::new();
        let mut snapshot = selection::scan(root, client, &receipt, Some(&keys), |row| {
            let mut evidence = row.evidence()?;
            row.comparison_details(&mut evidence)?;
            records.insert(
                row.id.to_owned(),
                Record {
                    evidence,
                    fingerprint: row.fingerprint()?,
                },
            );
            Ok(())
        })
        .await?;
        ensure!(
            snapshot["snapshot_id"] == id && snapshot["engagement_id"] == owner,
            "source snapshot identity mismatch"
        );
        // Restrict the v1 pin to reproducible acquisition and edition metadata.
        snapshot
            .as_object_mut()
            .context("missing snapshot metadata")?
            .retain(|key, _| {
                matches!(
                    key.as_str(),
                    "snapshot_id"
                        | "parser"
                        | "sha256"
                        | "bytes"
                        | "source"
                        | "acquired_unix_ms"
                        | "namespace"
                        | "edition"
                        | "license"
                        | "license_scope"
                        | "filters"
                        | "kind"
                        | "catalog_version"
                        | "date_released"
                        | "publisher_authenticated"
                        | "mapping"
                )
            });
        editions.insert(id.to_owned(), Edition { snapshot, records });
    }
    Ok(editions)
}

#[derive(Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub(crate) enum Status {
    Changed,
    Absent,
    Unchanged,
}

impl Edition {
    pub(crate) fn snapshot(&self) -> &Value {
        &self.snapshot
    }

    pub(crate) fn record_evidence(&self, id: &str) -> Option<&Value> {
        self.records.get(id).map(|r| &r.evidence)
    }

    pub(crate) fn expect(&self, digest: Option<&str>) -> Result<()> {
        ensure!(
            digest.is_none_or(|d| self.snapshot["sha256"] == d),
            "snapshot digest mismatch"
        );
        Ok(())
    }

    fn record(&self, id: &str) -> Result<&Record> {
        self.records.get(id).context("source record not found")
    }

    pub(crate) fn pin(&self, id: &str) -> Result<String> {
        let record = self.record(id)?;
        let mut data = json!([
            &self.snapshot,
            &record.evidence["citation"],
            record.fingerprint
        ]);
        data.sort_all_objects();
        Ok(store::sha256_hex(&serde_json::to_vec(&data)?))
    }

    pub(crate) fn evidence(&self, id: &str) -> Result<Value> {
        Ok(json!({"snapshot":self.snapshot, "record":self.record(id)?.evidence}))
    }

    fn ensure_compatible(&self, candidate: &Self) -> Result<()> {
        ensure!(
            subscriptions::same_origin(&self.snapshot, &candidate.snapshot)?,
            "incompatible source"
        );
        Ok(())
    }

    pub(crate) fn status(&self, candidate: &Self, id: &str) -> Result<Status> {
        self.ensure_compatible(candidate)?;
        let old = self.record(id)?;
        Ok(match candidate.records.get(id) {
            None => Status::Absent,
            Some(r) if r.fingerprint == old.fingerprint => Status::Unchanged,
            Some(_) => Status::Changed,
        })
    }

    pub(crate) fn compare(&self, candidate: &Self, id: &str) -> Result<Value> {
        let status = self.status(candidate, id)?;
        Ok(
            json!({"status":status, "snapshot":candidate.snapshot, "record":candidate.record_evidence(id)}),
        )
    }
}
