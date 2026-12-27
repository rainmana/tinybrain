//! A research link applies to an entire review. Shared changes identify
//! decisions worth inspecting, never the reason for a decision or its validity.
use super::{Item, Page, query, storage, validate_id};
use crate::{datasets::changes::Identities, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::path::Path;

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Impact {
    /// Retained change to check against earlier reviews.
    item_id: String,
    /// Look in other saved queries for records from the exact same imported snapshots.
    #[arg(long)]
    #[serde(default)]
    across_queries: bool,
    /// Continue even after a page without matches, until next_after is null.
    #[arg(long)]
    after: Option<String>,
    /// Earlier reviewed items to scan, newest first (1–8, default 4).
    #[arg(long)]
    #[schemars(range(min = 1, max = 8))]
    limit: Option<u32>,
}

impl Impact {
    pub(in crate::datasets) fn validate(&self) -> Result<()> {
        validate_id(&self.item_id)?;
        ensure!(
            self.limit.is_none_or(|n| (1..=8).contains(&n)),
            "impact limit must be 1 to 8"
        );
        query::validate_page(self.after.as_deref(), self.limit)?;
        self.cursor()?;
        Ok(())
    }

    // Keyset pagination over live reviews. The anchor can be deleted between
    // reads. A cursor for another item or a regular diff must never carry over.
    fn token(&self, key: &str) -> String {
        let scope = if self.across_queries {
            "inbox-cross-query.v1"
        } else {
            "inbox-impact.v1"
        };
        let digest = store::sha256_hex(format!("{scope}.{}.{key}", self.item_id).as_bytes());
        format!("{key}.{digest}")
    }

    fn cursor(&self) -> Result<Option<&str>> {
        self.after
            .as_deref()
            .map(|token| {
                let (key, _) = token
                    .split_once('.')
                    .context("invalid impact continuation")?;
                ensure!(
                    super::valid_key(key) && token == self.token(key),
                    "impact cursor does not match this item"
                );
                Ok(key)
            })
            .transpose()
    }

    pub(in crate::datasets) async fn apply(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Value> {
        let item = storage::get_item(client, owner, &self.item_id).await?;
        // Never order simultaneous refreshes by hash and call one earlier.
        let cutoff = format!("{:019}", item.change.checked_unix_ms);
        let bound = self.cursor()?.unwrap_or(&cutoff);
        ensure!(
            bound <= cutoff.as_str(),
            "impact cursor beyond current change"
        );
        let limit = self.limit.unwrap_or(4) as usize;
        let mut rows = storage::earlier_reviews(
            client,
            owner,
            Some((item.search(), self.across_queries)),
            bound,
            limit + 1,
        )
        .await?;
        let next = (rows.len() > limit).then(|| self.token(&rows[limit - 1].key()));
        rows.truncate(limit);

        item.verify_links(root, client).await?;
        let current = item
            .index_changes(root, client, self.across_queries)
            .await?;
        let mut matches = Vec::new();
        let mut compared = 0;
        for earlier in &rows {
            if !item.comparable(earlier, self.across_queries)? {
                continue;
            }
            let research = earlier.research_links();
            if research.is_empty() {
                continue;
            }
            let (count, examples) = item.overlap(root, client, earlier, &current).await?;
            compared += 1;
            if count != 0 {
                let mut entry = earlier.summary()?;
                entry["research"] = Value::Array(research);
                entry["overlap_count"] = json!(count);
                entry["examples"] = Value::Array(examples);
                matches.push(entry);
            }
        }
        let mut result = item.summary()?;
        if self.across_queries {
            result["across_queries"] = json!(true);
        }
        result["publisher_authenticated"] = json!(false);
        result["scanned"] = json!(rows.len());
        result["compared"] = json!(compared);
        result["matches"] = Value::Array(matches);
        result["next_after"] = json!(next);
        Ok(result)
    }
}

impl Item {
    pub(super) async fn index_changes(
        &self,
        root: &Path,
        client: &Client,
        across: bool,
    ) -> Result<Identities<'static>> {
        let mut index = Identities::new(across);
        self.change
            .compare(root, client, Page::collect(&mut index))
            .await?;
        Ok(index)
    }

    pub(super) async fn overlap(
        &self,
        root: &Path,
        client: &Client,
        earlier: &Item,
        current: &Identities<'_>,
    ) -> Result<(usize, Vec<Value>)> {
        let mut shared = current.intersect();
        earlier.verify_links(root, client).await?;
        earlier
            .change
            .compare(root, client, Page::collect(&mut shared))
            .await?;
        Ok((
            shared.overlap_count,
            shared.examples(earlier.id(), self.id()),
        ))
    }

    pub(super) fn comparable(&self, earlier: &Item, across_queries: bool) -> Result<bool> {
        // Different subscriptions may monitor different slots in the same
        // saved query. A recreated search with identical terms gets a new ID.
        let a = &self.change;
        let b = &earlier.change;
        if across_queries {
            // Ignore disjoint queries before replaying any unrelated files.
            // The pin covers the before selection. Include each replacement too.
            let (left, _) = a.query()?;
            let (right, _) = b.query()?;
            return Ok(left
                .ids()
                .iter()
                .chain([&a.to.snapshot_id])
                .any(|id| right.ids().contains(id) || id == &b.to.snapshot_id));
        }
        Ok(a.result.saved_id == b.result.saved_id
            && a.origin == b.origin
            && a.query()?.1 == b.query()?.1)
    }
}
