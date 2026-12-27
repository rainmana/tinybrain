//! One immutable comparison per changed query, plus an independent review history.
//! Replay uses the captured before pin, never a live subscription or saved name.
mod impact;
pub(crate) use impact::Impact;
mod queue;
pub(crate) use queue::{ReassessmentQueue, report::VerifyReport};
mod reviews;
pub(crate) use reviews::history::History;

use super::{
    Edition, Origin, Page, Query, State, Summary, Watch, finish_page, is_digest, query, selection,
    storage,
};
use crate::store;
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use reviews::Decision;
pub(crate) use reviews::{Delete, Review};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::path::Path;

#[derive(Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Change {
    engagement_id: String,
    subscription: String,
    state_id: String,
    checked_unix_ms: i64,
    origin: Origin,
    from: Edition,
    to: Edition,
    result: Summary,
    pin: Value,
}

impl Change {
    fn id(&self) -> Result<String> {
        Ok(store::sha256_hex(&serde_json::to_vec(&(
            "inbox-change.v1",
            self,
        ))?))
    }

    fn kind(&self) -> &'static str {
        if self.result.start_change.is_some() {
            "trace"
        } else {
            "search-across"
        }
    }

    fn query(&self) -> Result<(Query, usize)> {
        let query = Query::from_pin(self.kind(), &self.pin)?;
        let slot = query
            .ids()
            .iter()
            .position(|s| s == &self.from.snapshot_id)
            .context("inbox source missing from query")?;
        ensure!(
            !query.ids().contains(&self.to.snapshot_id),
            "duplicate inbox snapshot"
        );
        let expected = self
            .pin
            .get("expect_search_id")
            .or_else(|| self.pin.get("expect_trace_id"));
        ensure!(
            expected.and_then(Value::as_str) == Some(&self.result.from_id),
            "inbox query pin mismatch"
        );
        Ok((query, slot))
    }
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Item {
    item_id: String,
    change: Change,
    reviews: Vec<Decision>,
}

/// Called inside publication. The state digest distinguishes repeated transitions
/// (including reversals at the same clock time) and subscription generations.
pub(super) fn enqueue(state: &State, id: &str, pins: &[Value]) -> Result<Vec<Item>> {
    if !state.inbox || !state.updated {
        ensure!(pins.is_empty(), "unexpected inbox pins");
        return Ok(Vec::new());
    }
    let last = state.last_update.as_ref().context("missing inbox update")?;
    let changed = last.results.iter().filter(|s| s.changed());
    ensure!(
        changed.clone().count() == pins.len(),
        "incomplete inbox update"
    );
    changed
        .zip(pins)
        .map(|(result, pin)| {
            let change = Change {
                engagement_id: state.engagement_id.clone(),
                subscription: state.name.clone(),
                state_id: id.to_owned(),
                checked_unix_ms: last.checked_unix_ms,
                origin: state.origin.clone(),
                from: last.from.clone(),
                to: last.to.clone(),
                result: result.clone(),
                pin: pin.clone(),
            };
            Ok(Item {
                item_id: change.id()?,
                change,
                reviews: Vec::new(),
            })
        })
        .collect()
}

impl Item {
    pub(super) fn id(&self) -> &str {
        &self.item_id
    }
    pub(super) fn key(&self) -> String {
        format!("{:019}-{}", self.change.checked_unix_ms, self.item_id)
    }
    pub(super) fn subscription(&self) -> &str {
        &self.change.subscription
    }
    pub(super) fn search(&self) -> &str {
        &self.change.result.name
    }
    pub(super) fn status(&self) -> &'static str {
        self.reviews.last().map_or("new", Decision::status)
    }
    pub(super) fn revision_id(&self) -> Result<String> {
        Ok(store::sha256_hex(&serde_json::to_vec(self)?))
    }

    pub(super) fn validate(&self, owner: &str) -> Result<()> {
        let change = &self.change;
        ensure!(
            change.engagement_id == owner && change.id()? == self.item_id,
            "inbox identity mismatch"
        );
        store::validate_id(self.subscription())?;
        store::validate_id(self.search())?;
        store::validate_source(&change.origin.source)?;
        change.from.validate()?;
        change.to.validate()?;
        ensure!(
            is_digest(&change.state_id)
                && is_digest(&change.result.saved_id)
                && is_digest(&change.result.to_id)
                && change.result.changed()
                && change.checked_unix_ms >= 0,
            "invalid inbox change"
        );
        change.query()?;
        self.validate_reviews()
    }

    fn summary(&self) -> Result<Value> {
        let c = &self.change;
        Ok(json!({
            "item_id": self.item_id, "revision_id": self.revision_id()?, "engagement_id": c.engagement_id,
            "subscription": c.subscription, "state_id": c.state_id, "checked_unix_ms": c.checked_unix_ms,
            "source": c.origin.source, "search": c.result.name, "kind": c.kind(), "saved_id": c.result.saved_id,
            "from": c.from, "to": c.to, "counts": c.result.counts, "start_change": c.result.start_change,
            "status": self.status(), "review_count": self.reviews.len()
        }))
    }

    fn detail(&self) -> Result<Value> {
        let mut data = self.summary()?;
        data["origin"] = json!(self.change.origin);
        data["publisher_authenticated"] = json!(false);
        data["query_pin"] = self.change.pin.clone();
        data["reviews"] = json!(self.reviews);
        Ok(data)
    }

    async fn replay(
        &self,
        root: &Path,
        client: &Client,
        after: Option<&str>,
        limit: usize,
    ) -> Result<Value> {
        // Bound to this change, independent of subsequent review decisions.
        let offset = selection::offset(self.id(), after)?;
        let mut report = self
            .change
            .compare(root, client, Page::new(offset, limit))
            .await?;
        finish_page(&mut report, self.id(), offset)?;
        report["engagement_id"] = json!(self.change.engagement_id);
        report["pin"] = json!({"item_id": self.item_id});
        Ok(report)
    }
}

impl Change {
    async fn compare(&self, root: &Path, client: &Client, page: Page<'_, '_>) -> Result<Value> {
        let (query, slot) = self.query()?;
        let mut target = query.ids().to_vec();
        target[slot] = self.to.snapshot_id.clone();
        let report = query
            .compare(root, client, &self.engagement_id, target, page)
            .await?;
        let (before, from) = Origin::identify(&report["before"], slot, &self.from.snapshot_id)?;
        let (after, to) = Origin::identify(&report["after"], slot, &self.to.snapshot_id)?;
        let watch = Watch {
            name: self.result.name.clone(),
            saved_id: self.result.saved_id.clone(),
        };
        ensure!(
            before == self.origin
                && after == self.origin
                && from == self.from
                && to == self.to
                && Summary::new(&watch, &report)? == self.result,
            "inbox comparison changed"
        );
        Ok(report)
    }
}

#[derive(Clone, Copy, Default, clap::ValueEnum, Deserialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
pub(super) enum Filter {
    #[default]
    Open,
    All,
    New,
    Acknowledged,
    Investigating,
    Dismissed,
    Resolved,
}

impl Filter {
    pub(super) fn as_str(self) -> &'static str {
        match self {
            Self::Open => "open",
            Self::All => "all",
            Self::New => "new",
            Self::Acknowledged => "acknowledged",
            Self::Investigating => "investigating",
            Self::Dismissed => "dismissed",
            Self::Resolved => "resolved",
        }
    }
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    /// Open includes new, acknowledged and investigating items.
    #[arg(long, value_enum, default_value = "open")]
    #[serde(default)]
    pub(super) status: Filter,
    #[arg(long, allow_hyphen_values = true)]
    pub(super) subscription: Option<String>,
    #[arg(long, allow_hyphen_values = true)]
    pub(super) search: Option<String>,
    #[command(flatten)]
    #[serde(flatten)]
    pub(super) research: crate::findings::links::Selector,
    /// Continue after the previous page's next_after key.
    #[arg(long)]
    pub(super) after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

fn valid_key(key: &str) -> bool {
    key.split_once('-').is_some_and(|(ms, id)| {
        ms.len() == 19 && ms.bytes().all(|b| b.is_ascii_digit()) && is_digest(id)
    })
}

impl List {
    pub(in crate::datasets) fn validate(&self) -> Result<()> {
        self.research.request()?;
        for name in [&self.subscription, &self.search].into_iter().flatten() {
            store::validate_id(name)?;
        }
        if let Some(key) = &self.after {
            ensure!(valid_key(key), "invalid inbox continuation");
        }
        query::validate_page(self.after.as_deref(), self.limit)
    }

    pub(in crate::datasets) async fn apply(self, client: &Client, owner: &str) -> Result<Value> {
        let limit = self.limit.unwrap_or(20) as usize;
        let rows = storage::list_items(client, owner, &self, false, limit + 1).await?;
        let next = (rows.len() > limit).then(|| rows[limit - 1].key());
        let items = rows
            .iter()
            .take(limit)
            .map(Item::summary)
            .collect::<Result<Vec<_>>>()?;
        Ok(json!({"engagement_id":owner, "items": items, "next_after":next}))
    }
}

fn validate_id(id: &str) -> Result<()> {
    ensure!(is_digest(id), "expected a lowercase inbox item SHA-256");
    Ok(())
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Detail {
    item_id: String,
}

impl Detail {
    pub(in crate::datasets) fn validate(&self) -> Result<()> {
        validate_id(&self.item_id)
    }

    pub(in crate::datasets) async fn apply(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Value> {
        let item = storage::get_item(client, owner, &self.item_id).await?;
        item.verify_links(root, client).await?;
        item.detail()
    }
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Diff {
    item_id: String,
    #[arg(long)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

impl Diff {
    pub(in crate::datasets) fn validate(&self) -> Result<()> {
        validate_id(&self.item_id)?;
        query::validate_page(self.after.as_deref(), self.limit)
    }

    pub(in crate::datasets) async fn apply(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Value> {
        let item = storage::get_item(client, owner, &self.item_id).await?;
        item.verify_links(root, client).await?;
        item.replay(
            root,
            client,
            self.after.as_deref(),
            self.limit.unwrap_or(20) as usize,
        )
        .await
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn capture_requires_a_complete_pinned_query_and_an_unambiguous_replacement() -> Result<()> {
        let pin = json!({"snapshot_ids":["fixed","before"], "text":"review", "expect_search_id":"a".repeat(64)});
        let mut change: Change = serde_json::from_value(json!({
            "engagement_id":"local","subscription":"daily","state_id":"d".repeat(64),
            "checked_unix_ms":1000,
            "origin":{"source":"test","parser":"tinybrain.catalog.v1","license":"Internal"},
            "from":{"snapshot_id":"before","sha256":"1".repeat(64)},
            "to":{"snapshot_id":"after","sha256":"2".repeat(64)},
            "result":{"name":"reviews","saved_id":"e".repeat(64),
                "from_id":"a".repeat(64),"to_id":"b".repeat(64),
                "counts":{"added":1,"changed":0,"removed":0,"unchanged":1}},
            "pin":pin
        }))?;
        let id = change.id()?;
        assert_eq!(change.query()?.1, 1);
        change.state_id = "f".repeat(64);
        assert_ne!(change.id()?, id);
        change.pin["after"] = json!("cursor");
        assert!(change.query().is_err());
        change.pin = pin;
        change.to.snapshot_id = "fixed".into();
        assert!(change.query().is_err());
        change.to.snapshot_id = "after".into();
        change.pin["expect_search_id"] = json!("c".repeat(64));
        assert!(change.query().is_err());
        Ok(())
    }
}
