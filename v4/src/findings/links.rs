//! Bind an inbox review to one immutable research record. Later decisions,
//! reviews and timeline edits must never change the bytes being checked.
use super::{Reference, hypotheses, reports};
use crate::store;
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{collections::BTreeMap, path::Path};

#[derive(
    Clone,
    Copy,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    clap::ValueEnum,
    Serialize,
    Deserialize,
    JsonSchema,
)]
#[serde(rename_all = "lowercase")]
pub(crate) enum Target {
    Finding,
    Hypothesis,
    Report,
}

/// CLI and MCP accept either no selector or one complete reference.
#[derive(Default, clap::Args, Deserialize, JsonSchema)]
pub(crate) struct Selector {
    /// Research record to link or look up. Also supply target-id.
    #[arg(long, value_enum)]
    target: Option<Target>,
    #[arg(long, allow_hyphen_values = true)]
    target_id: Option<String>,
    /// Finding revision or hypothesis review sequence. Omit for reports.
    #[arg(long)]
    #[schemars(range(min = 1))]
    target_revision: Option<u32>,
}

impl Selector {
    pub(crate) fn request(&self) -> Result<Option<Request>> {
        if self.target.is_none() && self.target_id.is_none() && self.target_revision.is_none() {
            return Ok(None);
        }
        let request = Request {
            target: self.target.context("missing research target type")?,
            id: self
                .target_id
                .clone()
                .context("missing research target ID")?,
            revision: self.target_revision,
        };
        request.validate()?;
        Ok(Some(request))
    }
}

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Request {
    pub(super) target: Target,
    pub(super) id: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) revision: Option<u32>,
}

impl Request {
    pub(crate) fn validate(&self) -> Result<()> {
        store::validate_id(&self.id)?;
        match self.target {
            Target::Finding | Target::Hypothesis => ensure!(
                self.revision.is_some_and(|r| r > 0),
                "specify a positive finding revision or hypothesis review sequence"
            ),
            Target::Report => ensure!(self.revision.is_none(), "reports have no revision"),
        }
        Ok(())
    }

    /// As in the history readers, the batch binds "owner" to this engagement.
    pub(crate) fn node(&self) -> Result<Traversal<OnNodes, ReadOnly>> {
        self.validate()?;
        Ok(match self.target {
            Target::Finding => super::finding(&self.id)
                .out(Some("HAS_FINDING_EVENT"))
                .has_label("FindingEventV1")
                .has(
                    "revision",
                    i64::from(self.revision.context("missing finding revision")?),
                ),
            Target::Hypothesis => hypotheses::hypotheses()
                .has("hypothesis_id", self.id.as_str())
                .out(Some("HAS_HYPOTHESIS_REVIEW"))
                .has_label("HypothesisReviewV1")
                .has(
                    "sequence",
                    i64::from(self.revision.context("missing review sequence")?),
                ),
            Target::Report => reports::reports().has("report_id", self.id.as_str()),
        })
    }

    /// Check the original evidence even when re-reading an existing pin.
    pub(crate) async fn digest(&self, root: &Path, client: &Client, owner: &str) -> Result<String> {
        self.digest_with_originals(root, client, owner, &mut BTreeMap::new())
            .await
    }

    /// Share verified acquisition digests only within one locked engagement read.
    pub(super) async fn digest_with_originals(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        originals: &mut BTreeMap<String, String>,
    ) -> Result<String> {
        self.validate()?;
        match self.target {
            Target::Finding => {
                let target = Reference {
                    finding_id: self.id.clone(),
                    revision: self.revision.context("missing finding revision")?,
                };
                let event = target.verify(root, client, owner, originals).await?;
                finding_digest(owner, &self.id, &event)
            }
            Target::Hypothesis => {
                let sequence = self
                    .revision
                    .context("missing hypothesis review sequence")?;
                let (claim, review) =
                    hypotheses::verified_review(root, client, owner, &self.id, sequence, originals)
                        .await?;
                hypothesis_digest(owner, &self.id, &claim, &review)
            }
            Target::Report => {
                Box::pin(reports::verified_digest(root, client, owner, &self.id)).await
            }
        }
    }
}

// All readers use the same engagement-bound encoding as the inbox.
pub(super) fn finding_digest(owner: &str, id: &str, event: &super::Event) -> Result<String> {
    digest_document(
        json!({"format":"tinybrain.finding.pin.v1","engagement_id":owner,
        "finding_id":id,"event":event}),
    )
}

pub(super) fn hypothesis_digest(
    owner: &str,
    id: &str,
    claim: &str,
    review: &hypotheses::Review,
) -> Result<String> {
    digest_document(
        json!({"format":"tinybrain.hypothesis.pin.v1","engagement_id":owner,
        "hypothesis_id":id,"claim":claim,"review":review}),
    )
}

pub(super) fn digest_document(mut document: Value) -> Result<String> {
    // Match the deterministic encoding used by report export.
    document.sort_all_objects();
    let mut bytes = serde_json::to_vec(&document)?;
    bytes.push(b'\n');
    Ok(store::sha256_hex(&bytes))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn research_links_require_an_exact_record() {
        for target in [Target::Finding, Target::Hypothesis, Target::Report] {
            for revision in [None, Some(0), Some(1), Some(u32::MAX)] {
                let mut request = Request {
                    target,
                    id: "record".into(),
                    revision,
                };
                let valid = match target {
                    Target::Report => revision.is_none(),
                    _ => revision.is_some_and(|r| r > 0),
                };
                assert_eq!(request.validate().is_ok(), valid);
                request.id = "../another".into();
                assert!(request.validate().is_err());
            }
        }
    }
}
