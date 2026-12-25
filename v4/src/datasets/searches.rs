//! Save immutable query definitions, replay their original pins and explicitly
//! substitute selected editions for a comparison. No automatic query logging.
use super::{
    SearchAcross, Trace, across, changes::Page, is_digest, json_error, query, saved, selection,
    trace,
};
use crate::store;
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{collections::BTreeMap, path::Path};

#[derive(clap::Subcommand)]
pub(super) enum Query {
    /// Save a record query across selected editions.
    SearchAcross(SearchAcross),
    /// Save a relationship walk from a selected record.
    Trace(Trace),
}

impl Query {
    pub(super) fn from_saved(data: &Value) -> Result<Self> {
        Self::from_pin(
            data["kind"].as_str().context("missing search kind")?,
            &data["pin"],
        )
    }

    /// Saved definitions and inbox captures must describe a complete, pinned query.
    pub(super) fn from_pin(kind: &str, pin: &Value) -> Result<Self> {
        ensure!(
            pin.get("after").is_none() && pin.get("limit").is_none(),
            "saved searches cannot contain pagination"
        );
        let (query, expected) = match kind {
            "search-across" => {
                let query =
                    SearchAcross::deserialize(pin).map_err(|e| json_error("saved search", e))?;
                query.validate()?;
                (Self::SearchAcross(query), "expect_search_id")
            }
            "trace" => {
                let query = Trace::deserialize(pin).map_err(|e| json_error("saved trace", e))?;
                query.validate()?;
                (Self::Trace(query), "expect_trace_id")
            }
            _ => anyhow::bail!("unsupported saved search kind"),
        };
        ensure!(
            pin[expected].as_str().is_some_and(is_digest),
            "invalid saved replay pin"
        );
        Ok(query)
    }

    pub(super) fn ids(&self) -> &[String] {
        match self {
            Self::SearchAcross(q) => &q.snapshot_ids,
            Self::Trace(q) => &q.snapshot_ids,
        }
    }

    /// Move exactly one slot in a working copy. The original query and its
    /// receipt pin stay intact. A subscription checks each subsequent pin
    /// against the previous accepted result.
    pub(super) fn substitute(&mut self, slot: usize, snapshot_id: &str) -> Result<()> {
        if self.ids()[slot] == snapshot_id {
            return Ok(());
        }
        match self {
            Self::SearchAcross(q) => {
                q.snapshot_ids[slot] = snapshot_id.to_owned();
                q.expect_search_id = None;
                q.validate()
            }
            Self::Trace(q) => {
                if q.start_snapshot == q.snapshot_ids[slot] {
                    q.start_snapshot = snapshot_id.to_owned();
                }
                q.snapshot_ids[slot] = snapshot_id.to_owned();
                q.expect_trace_id = None;
                q.validate()
            }
        }
    }

    pub(super) async fn compare(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
        ids: Vec<String>,
        page: Page<'_, '_>,
    ) -> Result<Value> {
        ensure!(ids.len() == self.ids().len(), "selection size changed");
        selection::validate(&ids)?;
        let report = match self {
            Query::SearchAcross(old) => {
                let mut new = old.clone();
                new.snapshot_ids = ids;
                new.expect_search_id = None;
                across::diff(root, client, owner, old, new, page).await?
            }
            Query::Trace(old) => {
                let mut new = old.clone();
                let start = old
                    .snapshot_ids
                    .iter()
                    .position(|id| *id == old.start_snapshot)
                    .context("missing trace start slot")?;
                new.start_snapshot = ids[start].clone();
                new.snapshot_ids = ids;
                new.expect_trace_id = None;
                trace::diff(root, client, owner, old, new, page).await?
            }
        };
        let snapshots = |side: &str| {
            report[side]["snapshots"]
                .as_array()
                .context("missing comparison snapshots")
        };
        for (old, new) in snapshots("before")?.iter().zip(snapshots("after")?) {
            let a = old.get("snapshot").unwrap_or(old);
            let b = new.get("snapshot").unwrap_or(new);
            ensure!(
                ["parser", "namespace", "kind"]
                    .iter()
                    .all(|key| a[*key] == b[*key]),
                "incompatible dataset editions"
            );
        }
        Ok(report)
    }

    pub(super) async fn run(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
        after: Option<String>,
        limit: Option<u32>,
    ) -> Result<Value> {
        match self {
            Self::SearchAcross(mut q) => {
                q.after = after;
                q.limit = limit;
                q.apply(root, client, owner).await
            }
            Self::Trace(mut q) => {
                q.after = after;
                q.limit = limit;
                q.apply(root, client, owner).await
            }
        }
    }
}

#[derive(clap::Args)]
pub(crate) struct Save {
    /// A new engagement-local name.
    #[arg(long)]
    name: String,
    /// Retain up to this many explicit --remember comparisons (0 disables history).
    #[arg(long, default_value_t = 0, value_parser=clap::value_parser!(u32).range(0..=20))]
    history_limit: u32,
    #[command(subcommand)]
    query: Query,
}

#[derive(clap::Args)]
pub(crate) struct Delete {
    name: String,
    /// Current saved_id from list-searches.
    #[arg(long)]
    expect_saved_id: String,
}

pub(crate) enum Write {
    Save(Save),
    Delete(Delete),
    Remember(DiffSearch),
}

impl Write {
    pub fn validate(&self) -> Result<()> {
        match self {
            Self::Save(save) => {
                store::validate_id(&save.name)?;
                let (after, limit) = match &save.query {
                    Query::SearchAcross(q) => {
                        q.validate()?;
                        (&q.after, q.limit)
                    }
                    Query::Trace(q) => {
                        q.validate()?;
                        (&q.after, q.limit)
                    }
                };
                ensure!(
                    after.is_none() && limit.is_none(),
                    "save a whole query without --after or --limit"
                );
                Ok(())
            }
            Self::Delete(del) => validate_name(&del.name, Some(&del.expect_saved_id)),
            Self::Remember(diff) => diff.validate(),
        }
    }

    pub async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        match self {
            Self::Save(save) => {
                let kind = match save.query {
                    Query::SearchAcross(_) => "search-across",
                    Query::Trace(_) => "trace",
                };
                // A single-page execution verifies all originals and the supplied
                // replay ID. Only the pin is persisted, never the resulting rows.
                let mut result = save.query.run(root, client, owner, None, Some(1)).await?;
                saved::save(
                    client,
                    owner,
                    &save.name,
                    kind,
                    result["pin"].take(),
                    save.history_limit,
                )
                .await
            }
            Self::Delete(del) => {
                saved::delete(client, owner, &del.name, &del.expect_saved_id).await
            }
            Self::Remember(diff) => Box::pin(diff.apply(root, client, owner, true)).await,
        }
    }
}

fn validate_name(name: &str, expected: Option<&str>) -> Result<()> {
    store::validate_id(name)?;
    ensure!(
        expected.is_none_or(is_digest),
        "expected a lowercase saved search SHA-256"
    );
    Ok(())
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct RunSearch {
    name: String,
    /// Refuse to run a different saved definition with this name.
    #[arg(long)]
    expect_saved_id: Option<String>,
    /// Continuation from the original search or trace.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

impl RunSearch {
    pub(super) fn validate(&self) -> Result<()> {
        validate_name(&self.name, self.expect_saved_id.as_deref())?;
        query::validate_page(self.after.as_deref(), self.limit)
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let data = saved::get(client, owner, &self.name, self.expect_saved_id.as_deref()).await?;
        let mut result = Query::from_saved(&data)?
            .run(root, client, owner, self.after, self.limit)
            .await?;
        result["saved"] = data;
        Ok(result)
    }
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct DiffSearch {
    name: String,
    /// Repeat OLD=NEW for each snapshot to substitute, keeping all other selections fixed.
    #[arg(long, required = true, allow_hyphen_values = true)]
    #[schemars(length(min = 1, max = 8))]
    replace: Vec<String>,
    /// Pin the saved definition even if the name is later reused.
    #[arg(long)]
    expect_saved_id: Option<String>,
    /// Verify the comparison pin before accepting results.
    #[arg(long)]
    expect_diff_id: Option<String>,
    /// Repeat the comparison with next_after.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

impl DiffSearch {
    fn pairs(&self) -> Result<BTreeMap<&str, &str>> {
        ensure!(
            (1..=8).contains(&self.replace.len()),
            "supply 1 to 8 replacements"
        );
        let mut pairs = BTreeMap::new();
        for pair in &self.replace {
            let (old, new) = pair
                .split_once('=')
                .context("expected OLD=NEW replacement")?;
            store::validate_id(old)?;
            store::validate_id(new)?;
            ensure!(old != new, "expected a different snapshot ID");
            ensure!(pairs.insert(old, new).is_none(), "duplicate replacement");
        }
        Ok(pairs)
    }

    pub(super) fn validate(&self) -> Result<()> {
        validate_name(&self.name, self.expect_saved_id.as_deref())?;
        ensure!(
            self.expect_diff_id.as_deref().is_none_or(is_digest),
            "expected a lowercase comparison SHA-256"
        );
        self.pairs()?;
        query::validate_page(self.after.as_deref(), self.limit)
    }

    pub(super) async fn apply(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
        remember: bool,
    ) -> Result<Value> {
        let data = saved::get(client, owner, &self.name, self.expect_saved_id.as_deref()).await?;
        ensure!(
            !remember || data["history_limit"] != 0,
            "saved search history is disabled"
        );
        let saved_id = data["saved_id"].as_str().context("missing saved ID")?;
        let before = Query::from_saved(&data)?;
        let pairs = self.pairs()?;
        ensure!(
            pairs.keys().all(|s| before.ids().iter().any(|id| id == s)),
            "replacement not in saved selection"
        );
        let replace = |id: &String| pairs.get(id.as_str()).copied().unwrap_or(id).to_owned();
        let ids: Vec<_> = before.ids().iter().map(replace).collect();
        selection::validate(&ids)?;
        // The saved ID commits to the original owner, generation and replay
        // pin. Bind the new ordered receipts as well, independent of page size.
        let receipts = selection::receipts(client, owner, &ids).await?;
        let scope = store::sha256_hex(&serde_json::to_vec(&(
            "diff-search.v1",
            owner,
            saved_id,
            &receipts,
        ))?);
        ensure!(
            self.expect_diff_id.as_ref().is_none_or(|id| id == &scope),
            "comparison ID mismatch"
        );
        let offset = selection::offset(&scope, self.after.as_deref())?;
        let limit = self.limit.unwrap_or(20) as usize;
        let mut report = before
            .compare(root, client, owner, ids, Page::new(offset, limit))
            .await?;
        finish_page(&mut report, &scope, offset)?;
        let replacements: Vec<_> = pairs
            .iter()
            .map(|(old, new)| format!("{old}={new}"))
            .collect();
        let pin = json!({"name":self.name,"replace":replacements,"expect_saved_id":saved_id,"expect_diff_id":scope});
        report["saved"] = if remember {
            let mut entry = json!({"pin":pin,"counts":report["counts"]});
            if let Some(change) = report.get("start_change") {
                entry["start_change"] = change.clone();
            }
            saved::remember(client, owner, &self.name, saved_id, entry).await?
        } else {
            data
        };
        report["engagement_id"] = json!(owner);
        report["pin"] = pin;
        Ok(report)
    }
}

pub(super) fn finish_page(report: &mut Value, scope: &str, offset: usize) -> Result<()> {
    let total = ["added", "removed", "changed"]
        .iter()
        .map(|key| report["counts"][*key].as_u64().unwrap_or_default())
        .sum::<u64>() as usize;
    let end = offset
        + report["changes"]
            .as_array()
            .context("missing changes")?
            .len();
    let next = (end < total).then(|| selection::token(scope, end));
    report["next_after"] = json!(next);
    Ok(())
}
