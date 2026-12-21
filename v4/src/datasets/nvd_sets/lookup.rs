//! Exact lookup across one annual feed and the set's ordered updates.
use super::{cve_year, open_member, resolve};
use crate::migration::files::is_digest;
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{cmp::Reverse, path::Path};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Lookup {
    /// Exact uppercase CVE identifier.
    cve: String,
    /// Pin a set by its lowercase SHA-256. Omit to use the current revision.
    #[arg(long)]
    set_id: Option<String>,
}

impl Lookup {
    fn year(&self) -> Result<u16> {
        ensure!(
            self.set_id.as_deref().is_none_or(is_digest),
            "expected a lowercase NVD set SHA-256"
        );
        cve_year(&self.cve)
    }

    pub(crate) fn validate(&self) -> Result<()> {
        self.year().map(|_| ())
    }

    pub(crate) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        Self::optional(root, client, owner, &self.cve, self.set_id.as_deref())
            .await?
            .context("NVD set not found")
    }

    // An unconfigured notebook is different from a missing explicit pin.
    // Resolve and read the selection once for either lookup.
    pub(crate) async fn optional(
        root: &Path,
        client: &Client,
        owner: &str,
        cve: &str,
        selected: Option<&str>,
    ) -> Result<Option<Value>> {
        let year = cve_year(cve)?;
        let Some((set_id, manifest)) = resolve(client, owner, selected).await? else {
            return Ok(None);
        };
        let annual = manifest.annual.iter().find(|m| m.year == Some(year));
        let covered = annual.is_some();

        // Read one index at a time. Modified feeds run newest first, then the
        // annual file. The stable sort below preserves this priority on ties.
        let mut hits = Vec::new();
        for member in manifest.modified.iter().rev().chain(annual) {
            let mut data = open_member(root, client, owner, member, false).await?;
            let Some(entry @ (offset, bytes, sha256)) = data.entries.get(cve) else {
                continue;
            };
            let record = data.reader.read(cve, entry)?;
            let modified = timestamp(
                record["last_modified"]
                    .as_str()
                    .context("missing NVD last_modified")?,
            )?;
            let mut hit = data.snapshot;
            hit["feed"] = json!(if member.year.is_some() {
                "annual"
            } else {
                "modified"
            });
            hit["year"] = json!(member.year);
            hit["feed_last_modified"] = json!(member.last_modified);
            hit["citation"] = json!({"id":cve, "offset":offset, "bytes":bytes, "sha256":sha256});
            hit["record"] = record;
            hits.push((modified, hit));
        }

        let (outcome, matches) = rank(hits, covered);
        Ok(Some(json!({
            "cve":cve, "set_id":set_id, "revision":manifest.revision,
            "year":year, "year_covered":covered, "outcome":outcome, "matches":matches,
            "initial_window_overlap_verified": false
        })))
    }
}

// NVD often omits the zone. Use UTC only for comparisons and return the
// publisher's original timestamp unchanged in each record.
pub(super) fn timestamp(text: &str) -> Result<OffsetDateTime> {
    OffsetDateTime::parse(text, &Rfc3339)
        .or_else(|_| OffsetDateTime::parse(&format!("{text}Z"), &Rfc3339))
        .context("invalid NVD last_modified")
}

fn rank(mut hits: Vec<(OffsetDateTime, Value)>, covered: bool) -> (&'static str, Vec<Value>) {
    hits.sort_by_key(|(modified, _)| Reverse(*modified));
    let Some((latest, first)) = hits.first() else {
        return (
            if covered {
                "not_found"
            } else {
                "year_not_covered"
            },
            Vec::new(),
        );
    };
    let latest = *latest;
    let conflict = hits
        .iter()
        .take_while(|(time, _)| *time == latest)
        .any(|(_, hit)| hit["citation"]["sha256"] != first["citation"]["sha256"]);
    let matches = hits
        .into_iter()
        .map(|(modified, mut hit)| {
            hit["latest"] = json!(modified == latest);
            hit
        })
        .collect();
    (if conflict { "conflict" } else { "found" }, matches)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn hit(id: &str, date: &str, hash: &str) -> (OffsetDateTime, Value) {
        (
            timestamp(date).unwrap(),
            json!({
                "snapshot_id": id, "record":{"last_modified":date}, "citation":{"sha256":hash}
            }),
        )
    }

    #[test]
    fn latest_uses_instants_then_feed_priority_and_raw_hashes() {
        let stale = hit("update-3", "2025-03-10T02:00:00+03:00", "old");
        let newest = hit("update-2", "2025-03-10T00:00:00.020", "a");
        let tie = hit("update-1", "2025-03-09T19:00:00.02-05:00", "a");
        let annual = hit("annual", "2025-03-10T00:00:00.020Z", "b");
        let (outcome, rows) = rank(vec![stale.clone(), newest.clone(), tie.clone()], false);
        assert_eq!(outcome, "found");
        assert_eq!(rows[0]["snapshot_id"], "update-2");
        assert_eq!(rows[1]["snapshot_id"], "update-1");
        assert_eq!(
            rows[1]["record"]["last_modified"],
            "2025-03-09T19:00:00.02-05:00"
        );
        assert_eq!(rows[2]["latest"], false);
        let (outcome, rows) = rank(vec![stale, newest, tie, annual], true);
        assert_eq!(outcome, "conflict");
        assert_eq!(rows[2]["snapshot_id"], "annual");
        assert!(rows[..3].iter().all(|row| row["latest"] == true));
        assert_eq!(rows[3]["latest"], false);
    }

    #[test]
    fn distinguishes_absent_year_and_absent_record() {
        for (covered, expected) in [(false, "year_not_covered"), (true, "not_found")] {
            let (outcome, rows) = rank(Vec::new(), covered);
            assert_eq!(outcome, expected);
            assert!(rows.is_empty());
        }
        let row = hit("update", "2025-03-10T00:00:00Z", "only");
        let (outcome, rows) = rank(vec![row], false);
        assert_eq!(outcome, "found");
        assert_eq!(rows[0]["latest"], true);
    }
}
