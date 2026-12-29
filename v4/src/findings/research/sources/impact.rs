//! Start at an imported original and follow its citations back to decisions.
//! A page boundary never separates two interpretations of the same record.
use super::super::{links, window};
use super::{Citation, DecisionRef, Relation, is_digest, provenance, storage, store};
use anyhow::{Result, ensure};
use clap::Args;
use helix_db::Client;
use provenance::{Edition, Status};
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    path::Path,
};

const FORMAT: &str = "tinybrain.research.source-impact.v1";

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Impact {
    /// Local snapshot cited by the decisions to check.
    #[arg(long, allow_hyphen_values = true)]
    snapshot_id: String,
    /// Another imported snapshot from the same source.
    #[arg(long, allow_hyphen_values = true)]
    against: String,
    #[arg(long)]
    expect_snapshot_sha256: Option<String>,
    #[arg(long)]
    expect_against_sha256: Option<String>,
    /// Require the same editions and complete citation set as a previous check.
    #[arg(long)]
    expect_impact_id: Option<String>,
    /// Continue a previous page for the same comparison.
    #[arg(long)]
    after: Option<String>,
    /// Changed or absent records per page, including all their citations (default 10).
    #[arg(long)]
    #[schemars(range(min = 1, max = 20))]
    limit: Option<usize>,
}

type Decisions<'a> = BTreeMap<&'a DecisionRef, Vec<(&'a str, &'a Citation)>>;

fn decisions(groups: &Decisions<'_>) -> Vec<Value> {
    groups
        .iter()
        .map(|(research, rows)| {
            let mut supports = false;
            let mut contradicts = false;
            let citations = rows
                .iter()
                .map(|(id, c)| {
                    let s = &c.statement;
                    supports |= s.relation == Relation::Supports;
                    contradicts |= s.relation == Relation::Contradicts;
                    json!({"citation_id":id,"author":s.author,"role":s.role,"relation":s.relation,
                   "recorded_unix_ms":c.recorded_unix_ms})
                })
                .collect::<Vec<_>>();
            json!({"research":research,"opposed":supports && contradicts,"citations":citations})
        })
        .collect()
}

impl Impact {
    pub(in crate::findings::research) fn validate(&self) -> Result<()> {
        store::validate_id(&self.snapshot_id)?;
        store::validate_id(&self.against)?;
        ensure!(
            self.snapshot_id != self.against,
            "select two distinct snapshots"
        );
        ensure!(
            self.after.as_ref().is_none_or(|s| s.len() <= 80),
            "invalid source impact cursor"
        );
        for guard in [
            &self.expect_snapshot_sha256,
            &self.expect_against_sha256,
            &self.expect_impact_id,
        ] {
            ensure!(
                guard.as_deref().is_none_or(is_digest),
                "invalid source impact SHA-256"
            );
        }
        ensure!(
            self.limit.is_none_or(|n| (1..=20).contains(&n)),
            "limit must be 1 to 20"
        );
        Ok(())
    }

    pub(in crate::findings::research) async fn apply(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Value> {
        let rows = storage::for_snapshot(client, owner, &self.snapshot_id).await?;
        let mut citations = BTreeMap::new();
        for citation in rows {
            ensure!(
                citations.insert(citation.id()?, citation).is_none(),
                "duplicate source citation"
            );
        }
        let mut groups = BTreeMap::<&str, Decisions>::new();
        let mut pins = BTreeSet::new();
        for (id, c) in &citations {
            let s = &c.statement;
            pins.insert(&s.research);
            groups
                .entry(&s.record_id)
                .or_default()
                .entry(&s.research)
                .or_default()
                .push((id, c));
        }

        let (old, new) = provenance::pair(
            root,
            client,
            owner,
            &self.snapshot_id,
            &self.against,
            groups.keys().copied().collect(),
        )
        .await?;
        old.expect(self.expect_snapshot_sha256.as_deref())?;
        new.expect(self.expect_against_sha256.as_deref())?;
        // Totals describe the entire comparison. Recheck even unchanged rows
        // and decisions outside the page, once per distinct research pin.
        let mut originals = BTreeMap::new();
        for pin in pins {
            Box::pin(pin.check(root, client, owner, &mut originals)).await?;
        }
        self.report(owner, &old, &new, &citations, &groups)
    }

    fn report(
        &self,
        owner: &str,
        old: &Edition,
        new: &Edition,
        citations: &BTreeMap<String, Citation>,
        groups: &BTreeMap<&str, Decisions<'_>>,
    ) -> Result<Value> {
        let mut changes = Vec::new();
        let mut affected = BTreeSet::new();
        let mut changed = 0;
        for (&key, group) in groups {
            let digest = old.pin(key)?;
            ensure!(
                group
                    .values()
                    .flatten()
                    .all(|(_, c)| c.source_digest == digest),
                "cited source integrity mismatch"
            );
            let status = old.status(new, key)?;
            if status == Status::Unchanged {
                continue;
            }
            if status == Status::Changed {
                changed += 1;
            }
            affected.extend(group.keys().copied());
            changes.push((key, status));
        }

        // Include every citation ID, even when its record didn't change.
        // Each ID binds the exact decision, author, relation, note and source.
        let impact_id = links::digest_document(json!({"format":FORMAT,"engagement_id":owner,
            "snapshot":old.snapshot(),"against":new.snapshot(),
            "citations":citations.keys().collect::<Vec<_>>(),"changes":changes}))?;
        ensure!(
            self.expect_impact_id
                .as_ref()
                .is_none_or(|id| id == &impact_id),
            "source impact ID mismatch"
        );
        let (page, next_after) = window(
            &impact_id,
            changes.len(),
            self.after.as_deref(),
            self.limit.unwrap_or(10),
        )?;
        let impacts = changes[page]
            .iter()
            .map(|&(key, status)| {
                json!({"record_id":key,"status":status, "before":old.record_evidence(key),
                "after":new.record_evidence(key),"decisions":decisions(&groups[key])})
            })
            .collect::<Vec<_>>();
        Ok(
            json!({"format":FORMAT,"engagement_id":owner,"impact_id":impact_id,
            "snapshot":old.snapshot(),"against":new.snapshot(),
            "summary":{"citations":citations.len(),"records":groups.len(),"changed":changed,
                "absent":changes.len()-changed,"unchanged":groups.len()-changes.len(),
                "affected_decisions":affected.len()},
            "impacts":impacts,"next_after":next_after}),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn require_distinct_local_editions_and_bounded_pages() -> Result<()> {
        let pair = json!({"snapshot_id":"jan","against":"feb"});
        Impact::deserialize(&pair)?.validate()?;
        for (key, value) in [
            ("against", json!("jan")),
            ("snapshot_id", json!("../file")),
            ("against", json!("")),
            ("expect_snapshot_sha256", json!("short")),
            ("expect_against_sha256", json!("A".repeat(64))),
            ("expect_impact_id", json!("bad")),
            ("after", json!("x".repeat(81))),
            ("limit", json!(0)),
            ("limit", json!(21)),
            ("data_dir", json!("other")),
            ("author", json!("sam")),
        ] {
            let mut args = pair.clone();
            args[key] = value;
            assert!(
                serde_json::from_value::<Impact>(args)
                    .map_or(true, |read| read.validate().is_err())
            );
        }
        Ok(())
    }

    #[test]
    fn continuations_cannot_skip_to_an_empty_or_foreign_result() -> Result<()> {
        let (range, next) = window("a", 3, None, 2)?;
        assert_eq!(range, 0..2);
        let cursor = next.as_deref();
        assert_eq!(window("a", 3, cursor, 20)?, (2..3, None));
        assert!(window("a", 2, cursor, 20).is_err());
        assert!(window("b", 3, cursor, 20).is_err());
        assert!(window("a", 3, Some("18446744073709551615:bad"), 20).is_err());
        assert_eq!(window("a", 0, None, 1)?, (0..0, None));
        Ok(())
    }
}
