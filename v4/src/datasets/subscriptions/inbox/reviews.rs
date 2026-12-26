//! CLI-only review decisions. Attribution is self-reported, as for findings.
pub(super) mod history;

use super::{Item, VerifyReport, storage, validate_id};
use crate::{
    datasets::{is_digest, subscriptions::state::now_ms},
    findings::{
        Role,
        links::{Request, Selector},
        validate_author,
    },
    store,
};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    path::{Path, PathBuf},
};

const MAX_REVIEWS: usize = 32;

#[derive(Clone, Copy, PartialEq, clap::ValueEnum, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
enum Status {
    Acknowledged,
    Investigating,
    Dismissed,
    Resolved,
}

impl Status {
    fn closed(self) -> bool {
        matches!(self, Self::Dismissed | Self::Resolved)
    }
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Observation {
    observation_id: String,
    sha256: String,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Research {
    #[serde(flatten)]
    record: Request,
    sha256: String,
}

#[derive(Clone, Copy, PartialEq, clap::ValueEnum, Serialize, Deserialize, schemars::JsonSchema)]
#[serde(rename_all = "lowercase")]
enum Outcome {
    Unchanged,
    Revise,
    Inconclusive,
}

#[derive(PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Reassessment {
    report_sha256: String,
    outcome: Outcome,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Decision {
    reviewed_unix_ms: i64,
    status: Status,
    author: String,
    role: Role,
    note: String,
    observation: Option<Observation>,
    // Preserve Beta 5 revision guards for all earlier decisions.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    research: Option<Research>,
    // Omit on older and ordinary reviews to preserve their revision IDs.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    reassessment: Option<Reassessment>,
}

impl Decision {
    pub(super) fn status(&self) -> &'static str {
        match self.status {
            Status::Acknowledged => "acknowledged",
            Status::Investigating => "investigating",
            Status::Dismissed => "dismissed",
            Status::Resolved => "resolved",
        }
    }

    fn matches(
        &self,
        review: &Review,
        record: Option<&Request>,
        reassessment: Option<&Reassessment>,
    ) -> bool {
        self.status == review.status
            && self.research.as_ref().map(|pin| &pin.record) == record
            && self.reassessment.as_ref() == reassessment
            && self.author == review.author
            && self.role == review.role
            && self.note == review.note
            && self.observation.as_ref().map(|o| &o.observation_id)
                == review.observation_id.as_ref()
    }
}

impl Item {
    pub(super) fn outcome_status(
        &self,
        count: usize,
        digest: &str,
        target: &Request,
    ) -> Result<Value> {
        let mut row = json!({"item_id": self.id(), "revision_id": self.revision_id()?, "status": self.status(),
            "state": "pending"});
        // Only the very next review could have used the exported revision guard.
        if let Some(review) = self.reviews.get(count) {
            row["state"] = json!("stale");
            if let Some(pin) = &review.reassessment
                && pin.report_sha256 == digest
            {
                ensure!(
                    review
                        .research
                        .as_ref()
                        .is_some_and(|r| &r.record == target),
                    "reassessment research mismatch"
                );
                row["state"] = json!("recorded");
                row["review_number"] = json!(count + 1);
                row["author"] = json!(review.author);
                row["role"] = json!(review.role);
                row["outcome"] = json!(pin.outcome);
            }
        }
        Ok(row)
    }

    pub(in crate::datasets::subscriptions) fn cites(&self, record: &Request) -> bool {
        self.reviews.iter().any(|review| {
            review
                .research
                .as_ref()
                .is_some_and(|pin| &pin.record == record)
        })
    }

    /// Preserve attribution by position in the verified review history.
    /// Do not duplicate private notes or count repeated links as new leads.
    pub(super) fn citations(&self) -> BTreeMap<(&Request, &str), Vec<usize>> {
        let mut groups = BTreeMap::new();
        for (i, decision) in self.reviews.iter().enumerate() {
            if let Some(pin) = &decision.research {
                groups
                    .entry((&pin.record, pin.sha256.as_str()))
                    .or_insert_with(Vec::new)
                    .push(i + 1);
            }
        }
        groups
    }

    pub(super) fn research_links(&self) -> Vec<Value> {
        self.citations()
            .into_iter()
            .map(|((record, sha256), numbers)| {
                let mut link = json!(record);
                link["sha256"] = json!(sha256);
                link["review_numbers"] = json!(numbers);
                link
            })
            .collect()
    }

    fn closed(&self) -> bool {
        self.reviews.last().is_some_and(|d| d.status.closed())
    }

    pub(super) fn validate_reviews(&self) -> Result<()> {
        ensure!(
            self.reviews.len() <= MAX_REVIEWS,
            "inbox review limit reached"
        );
        ensure!(
            self.reviews.len() < MAX_REVIEWS || self.closed(),
            "the final review must resolve or dismiss the item"
        );
        for review in &self.reviews {
            validate_author(&review.author)?;
            store::validate_source(&review.note)?;
            if let Some(pin) = &review.research {
                pin.record.validate()?;
                ensure!(is_digest(&pin.sha256), "invalid inbox research digest");
            }
            if let Some(pin) = &review.reassessment {
                ensure!(
                    review.research.is_some() && is_digest(&pin.report_sha256),
                    "invalid inbox reassessment link"
                );
            }
            if let Some(link) = &review.observation {
                store::validate_id(&link.observation_id)?;
                ensure!(is_digest(&link.sha256), "invalid inbox observation digest");
            }
        }
        Ok(())
    }

    pub(super) async fn verify_links(&self, root: &Path, client: &Client) -> Result<()> {
        let mut checked = BTreeSet::new();
        for pin in self.reviews.iter().filter_map(|d| d.research.as_ref()) {
            if checked.insert((&pin.record, &pin.sha256)) {
                ensure!(
                    Box::pin(pin.record.digest(root, client, &self.change.engagement_id)).await?
                        == pin.sha256,
                    "linked research changed"
                );
            }
        }
        let mut seen = BTreeSet::new();
        for link in self.reviews.iter().filter_map(|d| d.observation.as_ref()) {
            if seen.insert((&link.observation_id, &link.sha256)) {
                ensure!(
                    store::observation_digest(client, &link.observation_id).await? == link.sha256,
                    "linked observation changed"
                );
            }
        }
        Ok(())
    }
}

fn guard(id: &str, revision: &str) -> Result<()> {
    validate_id(id)?;
    ensure!(
        is_digest(revision),
        "expected a lowercase inbox revision SHA-256"
    );
    Ok(())
}

#[derive(clap::Args)]
pub(crate) struct Review {
    item_id: String,
    /// Current revision_id from inbox-item.
    #[arg(long)]
    expect_revision_id: String,
    #[arg(long, value_enum)]
    status: Status,
    /// Stable lowercase local actor ID.
    #[arg(long)]
    author: String,
    #[arg(long, value_enum)]
    role: Role,
    /// Reason for this decision, up to 2048 bytes.
    #[arg(long)]
    note: String,
    /// Link a verified observation from this notebook.
    #[arg(long, allow_hyphen_values = true)]
    observation_id: Option<String>,
    /// Verify this report and link its exact research target automatically.
    #[arg(long, requires_all = ["expect_report_sha256", "outcome"], conflicts_with_all = ["target", "target_id", "target_revision"])]
    reassessment_report: Option<PathBuf>,
    /// Independently retained report digest.
    #[arg(long, requires = "reassessment_report")]
    expect_report_sha256: Option<String>,
    /// Conclusion about the cited research, separate from inbox status.
    #[arg(long, value_enum, requires = "reassessment_report")]
    outcome: Option<Outcome>,
    #[command(flatten)]
    research: Selector,
}

impl Review {
    pub(in crate::datasets::subscriptions) fn validate(&self) -> Result<()> {
        guard(&self.item_id, &self.expect_revision_id)?;
        let record = self.research.request()?;
        match (
            &self.reassessment_report,
            &self.expect_report_sha256,
            self.outcome,
        ) {
            (None, None, None) => {}
            (Some(_), Some(digest), Some(_)) => {
                ensure!(
                    record.is_none(),
                    "report already specifies the research target"
                );
                ensure!(is_digest(digest), "invalid expected report SHA-256");
            }
            _ => anyhow::bail!("specify a reassessment report, digest and outcome together"),
        }
        validate_author(&self.author)?;
        if let Some(id) = &self.observation_id {
            store::validate_id(id)?;
        }
        store::validate_source(&self.note)
    }

    pub(in crate::datasets::subscriptions) async fn apply(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Value> {
        let mut item = storage::get_item(client, owner, &self.item_id).await?;
        let (record, reassessment) = if let Some(file) = &self.reassessment_report {
            let report_sha256 = self
                .expect_report_sha256
                .clone()
                .context("missing report digest")?;
            let outcome = self.outcome.context("missing outcome")?;
            let target = Box::pin(VerifyReport::review_target(
                root,
                client,
                owner,
                file,
                &report_sha256,
                &self.item_id,
                &self.expect_revision_id,
            ))
            .await?;
            (
                Some(target),
                Some(Reassessment {
                    report_sha256,
                    outcome,
                }),
            )
        } else {
            (self.research.request()?, None)
        };
        let current = item.revision_id()?;
        let retry = self.expect_revision_id != current;
        if retry {
            // Reconstruct the preceding revision to distinguish a lost reply
            // from repeating the same note against an unrelated stale guard.
            let last = item.reviews.pop().context("inbox revision mismatch")?;
            ensure!(
                last.matches(&self, record.as_ref(), reassessment.as_ref())
                    && item.revision_id()? == self.expect_revision_id,
                "inbox revision mismatch"
            );
            item.reviews.push(last);
        }
        // Keep original evidence verification and the guarded write under one lock.
        item.verify_links(root, client).await?;
        item.replay(root, client, None, 1).await?;
        if !retry {
            let observation = if let Some(id) = self.observation_id {
                Some(Observation {
                    sha256: store::observation_digest(client, &id).await?,
                    observation_id: id,
                })
            } else {
                None
            };
            let new_edge = record.as_ref().filter(|r| !item.cites(r));
            let research = if let Some(record) = &record {
                Some(Research {
                    sha256: Box::pin(record.digest(root, client, owner)).await?,
                    record: record.clone(),
                })
            } else {
                None
            };
            item.reviews.push(Decision {
                reviewed_unix_ms: now_ms(),
                status: self.status,
                author: self.author,
                role: self.role,
                note: self.note,
                observation,
                research,
                reassessment,
            });
            storage::update_item(client, owner, &item, &current, new_edge).await?;
        }
        let mut result = item.detail()?;
        result["applied"] = json!(!retry);
        Ok(result)
    }
}

#[derive(clap::Args)]
pub(crate) struct Delete {
    item_id: String,
    /// Current revision_id of a dismissed or resolved item.
    #[arg(long)]
    expect_revision_id: String,
}

impl Delete {
    pub(in crate::datasets::subscriptions) fn validate(&self) -> Result<()> {
        guard(&self.item_id, &self.expect_revision_id)
    }

    pub(in crate::datasets::subscriptions) async fn apply(
        self,
        client: &Client,
        owner: &str,
    ) -> Result<Value> {
        let item = storage::get_item(client, owner, &self.item_id).await?;
        ensure!(
            item.revision_id()? == self.expect_revision_id,
            "inbox revision mismatch"
        );
        ensure!(
            item.closed(),
            "resolve or dismiss the inbox item before deleting"
        );
        storage::delete_item(client, owner, &self.item_id, &self.expect_revision_id).await?;
        Ok(
            json!({"engagement_id": owner, "item_id":self.item_id, "revision_id":self.expect_revision_id, "deleted":true}),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn existing_decisions_keep_their_revision_bytes() -> Result<()> {
        let legacy = r#"{"reviewed_unix_ms":1,"status":"resolved","author":"test","role":"human","note":"Done","observation":null}"#;
        let linked = format!(
            r#"{},"research":{{"target":"finding","id":"memo","revision":1,"sha256":"{}"}}}}"#,
            legacy.trim_end_matches('}'),
            "a".repeat(64)
        );
        for bytes in [legacy, &linked] {
            let decision: Decision = serde_json::from_str(bytes)?;
            assert_eq!(serde_json::to_string(&decision)?, bytes);
        }
        Ok(())
    }

    #[test]
    fn reassessment_pin_rejects_extra_fields_and_unknown_conclusions() {
        let mut pin = json!({"report_sha256": "a".repeat(64), "outcome": "revise"});
        assert!(Reassessment::deserialize(&pin).is_ok());
        pin["file"] = json!("private.json");
        assert!(Reassessment::deserialize(&pin).is_err());
        pin.as_object_mut().unwrap().remove("file");
        pin["outcome"] = json!("resolved");
        assert!(Reassessment::deserialize(&pin).is_err());
    }
}
