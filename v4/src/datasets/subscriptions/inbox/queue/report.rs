//! A portable selection of verified review pairs. A live queue cursor cannot
//! reproduce history after triage, so replay each pinned review prefix instead.
mod citations;
mod text;

use super::{Item, QueuePage, ReassessmentQueue, Request, storage};
use crate::{
    datasets::{changes::Page, is_digest, json_error, selection, unique::Unique},
    platform, store,
};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet, btree_map::Entry},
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
        let report = page.document(root, client, owner).await?;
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

    async fn document(
        mut self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Option<Value>> {
        ensure!(self.groups.len() <= 1, "inconsistent research digests");
        let evidence = self.evidence.take().context("missing report evidence")?;
        let Some(reasons) = self.groups.values_mut().next() else {
            return Ok(None);
        };
        evidence.cite(root, client, reasons).await?;
        let mut item = self.into_items().pop().context("missing research group")?;
        item["format"] = json!(FORMAT);
        item["scope"] = json!("selected_pairs");
        item["engagement_id"] = json!(owner);
        item["publisher_authenticated"] = json!(false);
        item.sort_all_objects();
        Ok(Some(item))
    }
}

fn report_digest(report: &Value) -> Result<String> {
    Ok(store::sha256_hex(&serde_json::to_vec(report)?))
}

// Hold just the immutable comparison descriptions until all pairs are known.
// The same item can occur on either side of several reasons. Reopen its
// evidence once, project the cited ranges, then drop that replay.
#[derive(Default)]
pub(super) struct Evidence(BTreeMap<String, super::super::Change>);

impl Evidence {
    pub(super) fn remember(&mut self, item: &Item) {
        self.0
            .entry(item.id().to_owned())
            .or_insert_with(|| item.change.clone());
    }

    async fn cite(self, root: &Path, client: &Client, reasons: &mut [Value]) -> Result<()> {
        for (id, change) in self.0 {
            let requests = requests(&id, reasons)?;
            let ordinals: BTreeSet<_> = requests.keys().flatten().copied().collect();
            let replay = Box::pin(change.compare(root, client, Page::Selected(&ordinals))).await?;
            let mut rows = replay["changes"]
                .as_array()
                .context("missing changes")?
                .iter();
            // Both iterators are ordered by change ordinal. The start has
            // no ordinal of its own and never consumes the first edge.
            for (ordinal, witnesses) in requests {
                let (role, row) = match ordinal {
                    None => ("start", &Value::Null),
                    Some(_) => {
                        let role = if change.kind() == "trace" {
                            "edge"
                        } else {
                            "record"
                        };
                        (role, rows.next().context("missing cited change")?)
                    }
                };
                let ranges = citations::collect(&replay, row, role)?;
                for witness in witnesses {
                    witness["citations"] = ranges.clone();
                }
            }
            ensure!(rows.next().is_none(), "unexpected cited change");
        }
        Ok(())
    }
}

// At most eight pairs of three examples. Keep the original reason and
// example order even if another search encountered the same rows backwards.
fn requests<'a>(
    id: &str,
    reasons: &'a mut [Value],
) -> Result<BTreeMap<Option<usize>, Vec<&'a mut Value>>> {
    let mut requests = BTreeMap::<_, Vec<_>>::new();
    for reason in reasons {
        let Some(side) = ["current", "earlier"]
            .into_iter()
            .find(|&side| reason[side]["item_id"] == id)
        else {
            continue;
        };
        for example in reason["examples"]
            .as_array_mut()
            .context("missing examples")?
        {
            let pin = &example[side]["pin"];
            ensure!(pin["item_id"] == id, "wrong citation item");
            let offset = selection::offset(id, pin["after"].as_str())?;
            let ordinal = match example[side]["role"]
                .as_str()
                .or_else(|| example["kind"].as_str())
            {
                Some("start") if offset == 0 => None,
                Some("claim" | "source" | "target" | "edge" | "record") => Some(offset),
                _ => anyhow::bail!("unknown replay role"),
            };
            requests
                .entry(ordinal)
                .or_default()
                .push(&mut example[side]);
        }
    }
    Ok(requests)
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
    /// Include live status and any recorded outcome for each current item.
    #[arg(long, conflicts_with = "text")]
    outcomes: bool,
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

struct Current {
    item_id: String,
    revision_id: String,
    review_count: usize,
}

struct Verified {
    report: Value,
    digest: String,
    target: Request,
    current: Vec<Current>,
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

    async fn verify(&self, root: &Path, client: &Client, owner: &str) -> Result<Verified> {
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
        let mut current = Vec::new();
        for group in pairs.chunk_by(|a, b| a.0.id() == b.0.id()) {
            let item = group[0].0;
            current.push(Current {
                item_id: item.id().to_owned(),
                revision_id: item.revision_id()?,
                review_count: item.reviews.len(),
            });
            let earlier: Vec<_> = group.iter().map(|&(_, item)| item).collect();
            page.collect(root, client, item, earlier, Some(&target))
                .await?;
        }
        ensure!(
            page.document(root, client, owner).await?.as_ref() == Some(&report),
            "replayed report does not match retained evidence"
        );
        Ok(Verified {
            report,
            digest,
            target,
            current,
        })
    }

    /// Only a current side of the verified selection may receive an outcome.
    /// The caller also checks the live guard (or an exact retry) under the lock.
    pub(in crate::datasets::subscriptions::inbox) async fn review_target(
        root: &Path,
        client: &Client,
        owner: &str,
        file: &Path,
        expected: &str,
        item_id: &str,
        revision_id: &str,
    ) -> Result<Request> {
        let verifier = Self {
            file: file.into(),
            expect_sha256: Some(expected.to_owned()),
            text: false,
            outcomes: false,
        };
        let verified = verifier.verify(root, client, owner).await?;
        ensure!(
            verified
                .current
                .iter()
                .any(|r| r.item_id == item_id && r.revision_id == revision_id),
            "report does not cover this current inbox item at the expected revision"
        );
        Ok(verified.target)
    }

    pub(in crate::datasets) async fn apply(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Vec<u8>> {
        let Verified {
            report,
            digest,
            target,
            current,
        } = self.verify(root, client, owner).await?;
        if self.text {
            return text::render(&report, &digest);
        }
        let mut result = json!({"verified":true, "sha256":digest, "engagement_id":owner, "scope":"selected_pairs",
            "reasons":report["reasons"].as_array().context("missing report reasons")?.len(), "publisher_authenticated":false});
        if self.outcomes {
            // Keep live triage separate from the historical proof and its digest.
            let mut rows = Vec::new();
            for pin in current {
                let live = storage::get_item(client, owner, &pin.item_id).await?;
                live.verify_links(root, client).await?;
                rows.push(live.outcome_status(pin.review_count, &digest, &target)?);
            }
            result["outcomes"] = Value::Array(rows);
        }
        Ok(serde_json::to_vec(&result)?)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn one_item_can_be_cited_on_both_sides_in_different_orders() -> Result<()> {
        let pin = |n| json!({"item_id":"a", "after":selection::token("a",n)});
        let mut reasons = [
            json!({"current":{"item_id":"a"}, "earlier":{"item_id":"b"}, "examples":[
                {"kind":"edge", "current":{"pin":pin(9)}},
                {"kind":"edge", "current":{"pin":pin(2)}}]}),
            json!({"current":{"item_id":"c"}, "earlier":{"item_id":"a"}, "examples":[
                {"kind":"shared_record", "earlier":{"role":"source","pin":pin(2)}},
                {"kind":"shared_record", "earlier":{"role":"start","pin":{"item_id":"a"}}},
                {"kind":"shared_record", "earlier":{"role":"target","pin":{"item_id":"a"}}}]}),
        ];
        let grouped = requests("a", &mut reasons)?;
        assert_eq!(
            grouped.keys().copied().collect::<Vec<_>>(),
            [None, Some(0), Some(2), Some(9)]
        );
        assert_eq!(grouped[&Some(2)].len(), 2);
        reasons[1]["examples"][0]["earlier"]["pin"]["after"] = json!(selection::token("b", 2));
        assert!(requests("a", &mut reasons).is_err());
        Ok(())
    }
}
