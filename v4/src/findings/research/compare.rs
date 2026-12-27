//! Compare two explicitly selected decisions under one engagement lock.
//! Only the CLI may discover the digests instead of supplying saved ones.
use super::{Command, hypotheses, is_digest, links};
use crate::{findings::Reference, store};
use anyhow::{Result, ensure};
use clap::{Args, ValueEnum};
use helix_db::Client;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{collections::BTreeMap, path::Path};

mod render;
pub(crate) use render::markdown;

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
enum Target {
    Finding,
    Hypothesis,
}

#[derive(Args)]
pub(crate) struct Compare {
    #[arg(long, value_enum)]
    target: Target,
    #[arg(long, allow_hyphen_values = true)]
    id: String,
    /// Earlier finding revision or hypothesis review sequence.
    #[arg(long)]
    before: u32,
    /// Later revision or sequence. The two need not be adjacent.
    #[arg(long)]
    after: u32,
    /// Check both saved research digests before returning either decision.
    #[arg(long, requires = "expect_after_sha256")]
    expect_before_sha256: Option<String>,
    #[arg(long, requires = "expect_before_sha256")]
    expect_after_sha256: Option<String>,
    /// Print a side-by-side Markdown table instead of JSON.
    #[arg(long)]
    pub(crate) markdown: bool,
}

// The wire shape matches Verify. Narrow its schema for clients so a report,
// observation or missing revision is rejected before opening the notebook.
#[derive(Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
struct DecisionRef {
    target: Target,
    id: String,
    #[schemars(range(min = 1))]
    revision: u32,
    sha256: String,
}

#[derive(Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Pair {
    /// Earlier finding or hypothesis reference, including its research SHA-256.
    before: DecisionRef,
    /// Later reference for the same record, including its research SHA-256.
    after: DecisionRef,
}

impl Pair {
    pub(crate) fn command(self) -> Result<Command> {
        let Self { before, after } = self;
        ensure!(
            before.target == after.target && before.id == after.id,
            "compare two decisions for the same research record"
        );
        Ok(Command::Compare(Compare {
            target: before.target,
            id: before.id,
            before: before.revision,
            after: after.revision,
            expect_before_sha256: Some(before.sha256),
            expect_after_sha256: Some(after.sha256),
            markdown: false,
        }))
    }
}

impl Compare {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.id)?;
        ensure!(
            self.before > 0 && self.before < self.after,
            "expected two increasing positive revisions"
        );
        match (&self.expect_before_sha256, &self.expect_after_sha256) {
            (None, None) => {}
            (Some(a), Some(b)) if is_digest(a) && is_digest(b) => {}
            _ => anyhow::bail!("supply two valid research SHA-256 digests or neither"),
        }
        Ok(())
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let id = &self.id;
        let mut comparison = json!({
            "format":"tinybrain.research.compare.v1", "engagement_id":owner, "id":id
        });
        let (before, after, digests) = match self.target {
            Target::Finding => {
                let mut originals = BTreeMap::new();
                let target = |revision| Reference {
                    finding_id: id.clone(),
                    revision,
                };
                let a = target(self.before)
                    .verify(root, client, owner, &mut originals)
                    .await?;
                let b = target(self.after)
                    .verify(root, client, owner, &mut originals)
                    .await?;
                let digests = [
                    links::finding_digest(owner, id, &a)?,
                    links::finding_digest(owner, id, &b)?,
                ];
                (json!(a), json!(b), digests)
            }
            Target::Hypothesis => {
                let (claim, a, _) =
                    hypotheses::verified_review(root, client, owner, id, self.before).await?;
                let (later_claim, b, _) =
                    hypotheses::verified_review(root, client, owner, id, self.after).await?;
                ensure!(claim == later_claim, "inconsistent hypothesis claim");
                let digests = [
                    links::hypothesis_digest(owner, id, &claim, &a)?,
                    links::hypothesis_digest(owner, id, &claim, &b)?,
                ];
                let (relation, citations) = a.compare(&b)?;
                comparison["claim"] = json!(claim);
                comparison["stance_relation"] = json!(relation);
                comparison["citations"] = json!(citations);
                (json!(a), json!(b), digests)
            }
        };
        if let (Some(a), Some(b)) = (self.expect_before_sha256, self.expect_after_sha256) {
            ensure!([a, b] == digests, "research digest mismatch");
        }
        let pin = |revision, sha256: String| DecisionRef {
            target: self.target,
            id: id.clone(),
            revision,
            sha256,
        };
        let [a, b] = digests;
        comparison["target"] = json!(self.target);
        comparison["changed_fields"] =
            json!(changed_fields(&before, &after, &comparison["citations"]));
        comparison["before"] = json!({"research":pin(self.before,a),"decision":before});
        comparison["after"] = json!({"research":pin(self.after,b),"decision":after});
        Ok(comparison)
    }
}

const FIELDS: [(&str, &str); 12] = [
    ("author", "Author"),
    ("role", "Role"),
    ("action", "Action"),
    ("outcome", "Retest"),
    ("asset", "Asset"),
    ("title", "Title"),
    ("location", "Location"),
    ("stance", "Stance"),
    ("confidence", "Confidence"),
    ("note", "Reason"),
    ("evidence_id", "Evidence"),
    ("evidence_sha256", "Evidence SHA-256"),
];

// Keep revision, time and supersession metadata on each side. A citation
// reorder alone does not change the evidence a reviewer relied on.
fn changed_fields(before: &Value, after: &Value, citations: &Value) -> Vec<&'static str> {
    let mut fields: Vec<_> = FIELDS
        .into_iter()
        .map(|(key, _)| key)
        .filter(|&key| before[key] != after[key])
        .collect();
    if citations
        .as_array()
        .is_some_and(|rows| rows.iter().any(|row| row["change"] != "unchanged"))
    {
        fields.push("citations");
    }
    fields
}

#[cfg(test)]
mod tests {
    use super::*;

    fn reference(target: &str, id: &str, revision: u32) -> Value {
        json!({"target":target,"id":id,"revision":revision,"sha256":"f".repeat(64)})
    }

    #[test]
    fn accepts_only_ordered_decisions_for_one_record() {
        let valid = |before: Value, after: Value| -> Result<()> {
            let pair: Pair = serde_json::from_value(json!({"before":before,"after":after}))?;
            pair.command()?.validate()
        };
        for target in ["finding", "hypothesis", "report", "observation"] {
            let first = reference(target, "same", 1);
            assert_eq!(
                valid(first.clone(), reference(target, "same", u32::MAX)).is_ok(),
                matches!(target, "finding" | "hypothesis")
            );
            assert!(valid(first.clone(), reference(target, "other", 2)).is_err());
            assert!(valid(first.clone(), first.clone()).is_err());
            assert!(valid(reference(target, "same", 0), first.clone()).is_err());
            assert!(valid(reference(target, "same", 3), first).is_err());
        }
        assert!(
            valid(
                reference("finding", "same", 1),
                reference("hypothesis", "same", 2)
            )
            .is_err()
        );
        let mut invalid = reference("finding", "same", 2);
        invalid["sha256"] = json!("bogus");
        assert!(valid(reference("finding", "same", 1), invalid).is_err());
    }

    #[test]
    fn changed_fields_ignore_timestamps_and_citation_order() {
        let a = json!({"sequence":1,"recorded_unix_ms":10,"citations":[1,2],"stance":"supports"});
        let b = json!({"sequence":2,"recorded_unix_ms":11,"citations":[2,1],"stance":"supports"});
        assert!(changed_fields(&a, &b, &json!([{"change":"unchanged"}])).is_empty());
        assert_eq!(
            changed_fields(&a, &b, &json!([{"change":"reversed"}])),
            ["citations"]
        );
    }
}
