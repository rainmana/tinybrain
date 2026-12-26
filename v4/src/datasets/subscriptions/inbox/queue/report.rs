//! A portable selection of verified review pairs. A live queue cursor cannot
//! reproduce history after triage, so replay each pinned review prefix instead.
mod citations;
mod text;

use super::{Item, QueuePage, ReassessmentQueue, Request, storage};
use crate::{
    datasets::{is_digest, json_error, unique::Unique},
    platform, store,
};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, btree_map::Entry},
    io::Read,
    path::{Path, PathBuf},
};

const FORMAT: &str = "tinybrain.reassessment-report.v1";

impl ReassessmentQueue {
    pub(in crate::datasets) fn validate_report(&self) -> Result<()> {
        self.validate()?;
        self.research
            .request()?
            .context("specify one exact research target")?;
        Ok(())
    }

    pub(in crate::datasets) async fn report(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Value> {
        let (page, next) = self
            .scan(root, client, owner, QueuePage::for_report())
            .await?;
        let report = page.document(owner)?;
        let digest = report.as_ref().map(report_digest).transpose()?;
        let export = json!({"report":report, "sha256":digest, "next_after":next});
        // Leave room for the CLI newline so every exported file can be verified.
        ensure!(
            serde_json::to_vec(&export)?.len() < store::MAX_INLINE,
            "report exceeds 1 MiB, use a smaller scan limit"
        );
        Ok(export)
    }
}

impl QueuePage {
    fn for_report() -> Self {
        Self {
            evidence: Some(Evidence::default()),
            ..Self::default()
        }
    }

    fn document(self, owner: &str) -> Result<Option<Value>> {
        ensure!(self.groups.len() <= 1, "inconsistent research digests");
        Ok(self.into_items().pop().map(|mut item| {
            item["format"] = json!(FORMAT);
            item["scope"] = json!("selected_pairs");
            item["engagement_id"] = json!(owner);
            item["publisher_authenticated"] = json!(false);
            item.sort_all_objects();
            item
        }))
    }
}

fn report_digest(report: &Value) -> Result<String> {
    Ok(store::sha256_hex(&serde_json::to_vec(report)?))
}

// Repeated pairs can cite the same current row. Keep only the projected
// ranges for this request, never the full replay or private publisher text.
#[derive(Default)]
pub(super) struct Evidence {
    ranges: BTreeMap<(String, Option<String>, String), Value>,
}

impl Evidence {
    pub(super) async fn cite(
        &mut self,
        root: &Path,
        client: &Client,
        current: &Item,
        earlier: &Item,
        examples: &mut [Value],
    ) -> Result<()> {
        for example in examples {
            for (side, item) in [("current", current), ("earlier", earlier)] {
                let after = example[side]["pin"]["after"].as_str();
                // An unchanged ordinal can refer to both start and edge.
                let role = match example[side]["role"]
                    .as_str()
                    .or_else(|| example["kind"].as_str())
                {
                    Some("claim" | "source" | "target" | "edge") => "edge",
                    Some("record") => "record",
                    Some("start") => "start",
                    _ => anyhow::bail!("unknown replay role"),
                };
                let key = (
                    item.id().to_owned(),
                    after.map(str::to_owned),
                    role.to_owned(),
                );
                let ranges = match self.ranges.entry(key) {
                    Entry::Occupied(entry) => entry.into_mut(),
                    Entry::Vacant(entry) => {
                        let replay = Box::pin(item.replay(root, client, after, 1)).await?;
                        entry.insert(citations::collect(&replay, role)?)
                    }
                };
                example[side]["citations"] = ranges.clone();
            }
        }
        Ok(())
    }
}

#[derive(clap::Args)]
pub(crate) struct VerifyReport {
    /// Local regular file containing the reassessment-report output (at most 1 MiB).
    #[arg(long)]
    file: PathBuf,
    /// Compare with an independently retained digest of the report.
    #[arg(long)]
    expect_sha256: Option<String>,
    /// Print a human-readable evidence summary after successful verification.
    #[arg(long)]
    text: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Export {
    report: Unique,
    sha256: String,
    // Live navigation only. This value is never used to reconstruct history.
    #[serde(rename = "next_after")]
    _next_after: Option<String>,
}

#[derive(Deserialize)]
struct Revision<'a> {
    item_id: &'a str,
    revision_id: &'a str,
    review_count: usize,
}

impl VerifyReport {
    pub(in crate::datasets) fn validate(&self) -> Result<()> {
        ensure!(
            self.expect_sha256.as_deref().is_none_or(is_digest),
            "invalid expected report SHA-256"
        );
        Ok(())
    }

    fn read(&self, owner: &str) -> Result<(Value, String)> {
        let mut bytes = Vec::new();
        platform::regular(&self.file)?
            .take(store::MAX_INLINE as u64 + 1)
            .read_to_end(&mut bytes)?;
        ensure!(bytes.len() <= store::MAX_INLINE, "report exceeds 1 MiB");
        let Export {
            report: Unique(mut report),
            sha256,
            ..
        } = serde_json::from_slice(&bytes).map_err(|e| json_error("reassessment export", e))?;
        report.sort_all_objects();
        ensure!(
            report["format"] == FORMAT && report["engagement_id"] == owner,
            "wrong report format or engagement"
        );
        ensure!(
            self.expect_sha256
                .as_ref()
                .is_none_or(|digest| digest == &sha256)
                && report_digest(&report)? == sha256,
            "report digest mismatch"
        );
        Ok((report, sha256))
    }

    pub(in crate::datasets) async fn apply(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Vec<u8>> {
        let (report, digest) = self.read(owner)?;
        let mut record = report["research"].clone();
        record
            .as_object_mut()
            .context("missing research")?
            .remove("sha256");
        let target: Request =
            serde_json::from_value(record).map_err(|e| json_error("research target", e))?;
        target.validate()?;
        let reasons = report["reasons"]
            .as_array()
            .context("missing report reasons")?;
        ensure!((1..=8).contains(&reasons.len()), "expected 1 to 8 reasons");

        // Require one consistent revision of each item across the selection.
        let mut revisions = BTreeMap::new();
        for reason in reasons {
            for key in ["current", "earlier"] {
                let r = Revision::deserialize(&reason[key])
                    .map_err(|e| json_error("inbox reference", e))?;
                ensure!(
                    is_digest(r.item_id) && is_digest(r.revision_id),
                    "invalid inbox digest"
                );
                let item = match revisions.entry(r.item_id) {
                    Entry::Occupied(row) => row.into_mut(),
                    Entry::Vacant(row) => {
                        let mut item = storage::get_item(client, owner, r.item_id).await?;
                        item.reviews.truncate(r.review_count);
                        row.insert(item)
                    }
                };
                ensure!(
                    item.reviews.len() == r.review_count && item.revision_id()? == r.revision_id,
                    "inbox review history mismatch"
                );
            }
        }

        let mut pairs = Vec::new();
        let mut last = None;
        for reason in reasons {
            let fetch = |side: &str| -> Result<&Item> {
                revisions
                    .get(
                        reason[side]["item_id"]
                            .as_str()
                            .context("missing item ID")?,
                    )
                    .context("missing inbox item")
            };
            let current = fetch("current")?;
            let earlier = fetch("earlier")?;
            ensure!(
                matches!(current.status(), "new" | "acknowledged" | "investigating")
                    && earlier.change.checked_unix_ms < current.change.checked_unix_ms,
                "expected an open change and a strictly earlier review"
            );
            let key = (current.key(), std::cmp::Reverse(earlier.key()));
            ensure!(
                last.as_ref().is_none_or(|prev| prev < &key),
                "duplicate or unordered report pair"
            );
            last = Some(key);
            pairs.push((current, earlier));
        }

        let mut page = QueuePage::for_report();
        for group in pairs.chunk_by(|a, b| a.0.id() == b.0.id()) {
            let earlier: Vec<_> = group.iter().map(|&(_, item)| item).collect();
            page.collect(root, client, group[0].0, earlier, Some(&target))
                .await?;
        }
        ensure!(
            page.document(owner)?.as_ref() == Some(&report),
            "replayed report does not match retained evidence"
        );
        if self.text {
            return text::render(&report, &digest);
        }
        Ok(serde_json::to_vec(
            &json!({"verified":true, "sha256":digest, "engagement_id":owner, "scope":"selected_pairs",
            "reasons":reasons.len(), "publisher_authenticated":false}),
        )?)
    }
}
