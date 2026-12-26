//! A live view of open changes and the exact research records cited on earlier
//! reviews. Only the existing inbox actions can change what is open.
pub(super) mod report;
use super::{Filter, Item, List, storage, valid_key};
use crate::{
    findings::links::{Request, Selector},
    store,
};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{collections::BTreeMap, path::Path};

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct ReassessmentQueue {
    /// Restrict the open changes to this subscription.
    #[arg(long, allow_hyphen_values = true)]
    subscription: Option<String>,
    /// Restrict the open changes to this saved search name.
    #[arg(long, allow_hyphen_values = true)]
    search: Option<String>,
    #[command(flatten)]
    #[serde(flatten)]
    research: Selector,
    /// Continue with the same filters until next_after is null, even on empty pages.
    #[arg(long)]
    after: Option<String>,
    /// Candidate reviews to scan (1–8, default 4). An open change with none costs one.
    #[arg(long)]
    #[schemars(range(min = 1, max = 8))]
    limit: Option<u32>,
}

impl ReassessmentQueue {
    pub(in crate::datasets) fn validate(&self) -> Result<()> {
        for name in [&self.subscription, &self.search].into_iter().flatten() {
            store::validate_id(name)?;
        }
        self.research.request()?;
        ensure!(
            self.limit.is_none_or(|n| (1..=8).contains(&n)),
            "reassessment limit must be 1 to 8"
        );
        // Two 84-byte inbox keys, separators and a hex digest.
        ensure!(
            self.after.as_ref().is_none_or(|s| s.len() <= 234),
            "invalid reassessment continuation"
        );
        Ok(())
    }

    // The outer key advances oldest first. A nonempty inner key means the
    // current change still has earlier reviews to scan, newest first.
    fn token(&self, owner: &str, current: &str, earlier: &str) -> Result<String> {
        let bytes = serde_json::to_vec(&(
            "reassessment-queue.v1",
            owner,
            &self.subscription,
            &self.search,
            self.research.request()?,
            current,
            earlier,
        ))?;
        Ok(format!("{current}:{earlier}:{}", store::sha256_hex(&bytes)))
    }

    fn cursor(&self, owner: &str) -> Result<(Option<&str>, Option<&str>)> {
        let Some(token) = &self.after else {
            return Ok((None, None));
        };
        let mut parts = token.split(':');
        let current = parts.next().unwrap_or_default();
        let earlier = parts.next().context("invalid reassessment continuation")?;
        ensure!(
            valid_key(current)
                && (earlier.is_empty() || (valid_key(earlier) && earlier < &current[..19]))
                && *token == self.token(owner, current, earlier)?,
            "reassessment cursor does not match this notebook and selection"
        );
        Ok((Some(current), (!earlier.is_empty()).then_some(earlier)))
    }

    pub(in crate::datasets) async fn apply(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Value> {
        let (page, next) = self.scan(root, client, owner, QueuePage::default()).await?;
        let (scanned, compared) = (page.scanned, page.compared);
        let items = page.into_items();
        Ok(
            json!({"engagement_id":owner, "publisher_authenticated":false, "scanned":scanned,
                  "compared":compared, "items":items, "next_after":next}),
        )
    }

    async fn scan(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
        mut page: QueuePage,
    ) -> Result<(QueuePage, Option<String>)> {
        let target = self.research.request()?;
        let limit = self.limit.unwrap_or(4) as usize;
        let (anchor, resume) = self.cursor(owner)?;
        let selection = List {
            status: Filter::Open,
            subscription: self.subscription.clone(),
            search: self.search.clone(),
            research: Selector::default(),
            after: anchor.map(str::to_owned),
            limit: None,
        };
        let open =
            storage::list_items(client, owner, &selection, resume.is_some(), limit + 1).await?;
        let mut next = None;
        for (i, current) in open.iter().enumerate() {
            let key = current.key();
            // A resolved, dismissed or deleted anchor may have disappeared
            // since the last read. Never carry its inner bound to a new item.
            let cutoff = format!("{:019}", current.change.checked_unix_ms);
            let before = resume.filter(|_| anchor == Some(&key)).unwrap_or(&cutoff);
            let budget = limit - page.scanned;
            let mut rows =
                storage::earlier_reviews(client, owner, None, before, budget + 1).await?;
            let more = rows.len() > budget;
            rows.truncate(budget);
            page.scanned += rows.len().max(1);
            page.collect(root, client, current, &rows, target.as_ref())
                .await?;
            if more {
                next = Some(self.token(owner, &key, &rows[budget - 1].key())?);
                break;
            }
            if page.scanned == limit {
                if i + 1 < open.len() {
                    next = Some(self.token(owner, &key, "")?);
                }
                break;
            }
        }
        Ok((page, next))
    }
}

#[derive(Default)]
struct QueuePage {
    scanned: usize,
    compared: usize,
    groups: BTreeMap<(Request, String), Vec<Value>>,
    evidence: Option<report::Evidence>,
}

impl QueuePage {
    fn into_items(self) -> Vec<Value> {
        self.groups
            .into_iter()
            .map(|((record, digest), reasons)| {
                let mut research = json!(record);
                research["sha256"] = json!(digest);
                json!({"research":research, "reasons":reasons})
            })
            .collect()
    }

    async fn collect<'a>(
        &mut self,
        root: &Path,
        client: &Client,
        current: &Item,
        rows: impl IntoIterator<Item = &'a Item>,
        target: Option<&Request>,
    ) -> Result<()> {
        // Only replay comparable pairs that can contribute a research link.
        // Build each of the two index types at most once for this open item.
        let mut indexes = [None, None];
        for earlier in rows {
            let mut links = earlier.citations();
            if let Some(target) = target {
                links.retain(|(record, _), _| *record == target);
            }
            let across = earlier.search() != current.search();
            if links.is_empty() || !current.comparable(earlier, across)? {
                continue;
            }
            if indexes.iter().all(Option::is_none) {
                current.verify_links(root, client).await?;
            }
            let slot = &mut indexes[usize::from(across)];
            let index = match slot {
                Some(index) => index,
                None => slot.insert(current.index_changes(root, client, across).await?),
            };
            let (count, mut examples) = current.overlap(root, client, earlier, index).await?;
            self.compared += 1;
            if count == 0 {
                continue;
            }
            let basis = if across {
                "shared_record"
            } else {
                "same_query"
            };
            if let Some(evidence) = &mut self.evidence {
                evidence
                    .cite(root, client, current, earlier, &mut examples)
                    .await?;
            }
            let now = current.queue_summary(self.evidence.is_some())?;
            let prior = earlier.queue_summary(self.evidence.is_some())?;
            for ((record, digest), numbers) in links {
                self.groups
                    .entry((record.clone(), digest.to_owned()))
                    .or_default()
                    .push(json!({
                        "current":now, "earlier":prior, "basis":basis, "review_numbers":numbers,
                        "overlap_count":count, "examples":examples
                    }));
            }
        }
        Ok(())
    }
}

impl Item {
    fn queue_summary(&self, with_evidence: bool) -> Result<Value> {
        let mut summary = json!({
            "item_id":self.id(), "revision_id":self.revision_id()?, "subscription":self.subscription(),
            "search":self.search(), "status":self.status(), "checked_unix_ms":self.change.checked_unix_ms
        });
        if with_evidence {
            summary["kind"] = json!(self.change.kind());
            summary["from"] = json!(self.change.from);
            summary["to"] = json!(self.change.to);
            summary["review_count"] = json!(self.reviews.len());
        }
        Ok(summary)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn continuation_binds_both_positions_to_the_engagement_and_filters() -> Result<()> {
        let mut queue: ReassessmentQueue = serde_json::from_value(json!({"search":"policy"}))?;
        let key = |ms| format!("{ms:019}-{}", "a".repeat(64));
        let current = key(3);
        let older = key(2);
        queue.after = Some(queue.token("one", &current, &older)?);
        queue.limit = Some(1);
        queue.validate()?;
        assert_eq!(
            queue.cursor("one")?,
            (Some(current.as_str()), Some(older.as_str()))
        );
        assert!(queue.cursor("two").is_err());
        queue.search = None;
        assert!(queue.cursor("one").is_err());
        for invalid in [key(3), key(4), "bad".to_owned()] {
            queue.after = Some(queue.token("one", &current, &invalid)?);
            assert!(queue.cursor("one").is_err());
        }
        queue.after = Some(queue.token("one", &current, "")?);
        assert_eq!(queue.cursor("one")?, (Some(current.as_str()), None));
        Ok(())
    }
}
