//! Local monitoring. Acquisition is a separate operation. A check verifies
//! every watched query before publishing one new engagement-owned state.
pub(super) mod inbox;
mod state;
mod storage;

use super::{
    List,
    across::MAX_COMPARISON_MATCHES,
    changes::Page,
    is_digest, query, saved,
    searches::{Query, finish_page},
    selection,
};
use crate::store;
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use state::{Edition, Origin, State, Summary, Update, Watch, now_ms};
use std::{collections::BTreeSet, path::Path};
use uuid::Uuid;

/// Apply the same source identity rules to explicit decision comparisons.
pub(super) fn same_origin(left: &Value, right: &Value) -> Result<bool> {
    Ok(Origin::deserialize(left)? == Origin::deserialize(right)?)
}

#[derive(clap::Args)]
pub(crate) struct Subscribe {
    name: String,
    /// Original snapshot selected in each saved query.
    #[arg(long, allow_hyphen_values = true)]
    snapshot_id: String,
    /// Repeat for each saved search or trace.
    #[arg(long = "search", required = true, allow_hyphen_values = true)]
    searches: Vec<String>,
    /// When the next local check is due. No scheduler or background fetch.
    #[arg(long,default_value_t=24,value_parser=clap::value_parser!(u32).range(1..=8760))]
    interval_hours: u32,
    /// Retain a review item (including query terms) for each changed search, even after unsubscribe.
    #[arg(long)]
    inbox: bool,
}

#[derive(clap::Subcommand)]
pub(crate) enum Write {
    /// Watch a local source and one to eight saved queries that select it.
    Subscribe(Subscribe),
    /// Record an attributed review and optional observation or research citation.
    ReviewInboxItem(inbox::Review),
    /// Remove a resolved or dismissed inbox item and its review history.
    DeleteInboxItem(inbox::Delete),
    /// Check a verified local snapshot against the last accepted edition.
    RefreshSubscription {
        name: String,
        /// Already imported candidate from this source.
        #[arg(long, allow_hyphen_values = true)]
        snapshot_id: String,
        /// Current state_id from subscription-status.
        #[arg(long)]
        expect_state_id: String,
    },
    /// Stop monitoring. Keep imported snapshots and saved queries.
    Unsubscribe {
        name: String,
        #[arg(long)]
        expect_state_id: String,
    },
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Status {
    name: String,
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Diff {
    name: String,
    /// Name of a saved query in this subscription.
    #[arg(long, allow_hyphen_values = true)]
    search: String,
    /// Current state_id from subscription_status.
    #[arg(long)]
    expect_state_id: String,
    /// Repeat this comparison with next_after.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

fn guard(name: &str, id: &str) -> Result<()> {
    store::validate_id(name)?;
    ensure!(
        is_digest(id),
        "expected a lowercase subscription state SHA-256"
    );
    Ok(())
}

async fn get(client: &Client, owner: &str, name: &str) -> Result<(String, State)> {
    storage::find(client, owner, name)
        .await?
        .context("subscription not found")
}

pub(super) async fn ensure_unused(client: &Client, owner: &str, saved_id: &str) -> Result<()> {
    storage::ensure_unused(client, owner, saved_id).await
}

impl Write {
    pub fn validate(&self) -> Result<()> {
        match self {
            Self::ReviewInboxItem(input) => input.validate(),
            Self::DeleteInboxItem(input) => input.validate(),
            Self::Subscribe(Subscribe {
                name,
                snapshot_id,
                searches,
                ..
            }) => {
                store::validate_id(name)?;
                store::validate_id(snapshot_id)?;
                ensure!(
                    (1..=8).contains(&searches.len()),
                    "select 1 to 8 saved searches"
                );
                let mut seen = BTreeSet::new();
                for search in searches {
                    store::validate_id(search)?;
                    ensure!(seen.insert(search), "duplicate saved search");
                }
                Ok(())
            }
            Self::RefreshSubscription {
                name,
                snapshot_id,
                expect_state_id,
            } => {
                store::validate_id(snapshot_id)?;
                guard(name, expect_state_id)
            }
            Self::Unsubscribe {
                name,
                expect_state_id,
            } => guard(name, expect_state_id),
        }
    }

    pub async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        match self {
            Self::ReviewInboxItem(input) => Box::pin(input.apply(root, client, owner)).await,
            Self::DeleteInboxItem(input) => input.apply(client, owner).await,
            Self::Subscribe(input) => subscribe(root, client, owner, input).await,
            Self::RefreshSubscription {
                name,
                snapshot_id,
                expect_state_id,
            } => {
                let (id, state) = get(client, owner, &name).await?;
                Box::pin(state.refresh(root, client, &id, &expect_state_id, &snapshot_id)).await
            }
            Self::Unsubscribe {
                name,
                expect_state_id,
            } => {
                let (id, _) = get(client, owner, &name).await?;
                ensure!(id == expect_state_id, "subscription state mismatch");
                storage::remove(client, owner, &name, &id).await?;
                Ok(json!({"name":name,"engagement_id":owner,"state_id":id,"deleted":true}))
            }
        }
    }
}

async fn subscribe(root: &Path, client: &Client, owner: &str, input: Subscribe) -> Result<Value> {
    let Subscribe {
        name,
        snapshot_id,
        searches,
        interval_hours,
        inbox,
    } = input;
    if let Some((id, state)) = storage::find(client, owner, &name).await? {
        // Retrying registration never resets an advanced cursor.
        ensure!(
            state.baseline.snapshot_id == snapshot_id
                && state.interval_hours == interval_hours
                && state.inbox == inbox
                && state.searches.iter().map(|w| &w.name).eq(&searches),
            "subscription name already exists"
        );
        let mut result = state.status(&id, now_ms())?;
        result["created"] = json!(false);
        return Ok(result);
    }
    let mut watches = Vec::new();
    let mut source = None;
    for name in searches {
        let data = saved::get(client, owner, &name, None).await?;
        let query = Query::from_saved(&data)?;
        let slot = query
            .ids()
            .iter()
            .position(|s| s == &snapshot_id)
            .context("saved search does not select this snapshot")?;
        let records = matches!(query, Query::SearchAcross(_));
        let result = query.run(root, client, owner, None, Some(1)).await?;
        if records {
            let count = result["total_matches"]
                .as_u64()
                .context("missing match count")?;
            ensure!(
                count <= MAX_COMPARISON_MATCHES as u64,
                "comparison exceeds {MAX_COMPARISON_MATCHES} matches"
            );
        }
        source = Some(Origin::identify(&result, slot, &snapshot_id)?);
        watches.push(Watch {
            name,
            saved_id: data["saved_id"]
                .as_str()
                .context("missing saved ID")?
                .to_owned(),
        });
    }
    let (origin, baseline) = source.context("no watched searches")?;
    let state = State {
        name,
        engagement_id: owner.to_owned(),
        generation: Uuid::new_v4().to_string(),
        origin,
        current: baseline.clone(),
        baseline,
        interval_hours,
        inbox,
        searches: watches,
        previous_state_id: None,
        updated: false,
        checked_unix_ms: None,
        last_update: None,
    };
    let id = storage::put(client, &state, None, &[]).await?;
    let mut result = state.status(&id, now_ms())?;
    result["created"] = json!(true);
    Ok(result)
}

impl State {
    async fn compare(
        &self,
        root: &Path,
        client: &Client,
        watch: &Watch,
        from: &Edition,
        to: &str,
        page: (usize, usize),
    ) -> Result<(Edition, Summary, Value)> {
        let owner = &self.engagement_id;
        let data = saved::get(client, owner, &watch.name, Some(&watch.saved_id)).await?;
        let mut query = Query::from_saved(&data)?;
        let slot = query
            .ids()
            .iter()
            .position(|id| id == &self.baseline.snapshot_id)
            .context("subscription baseline not selected")?;
        query.substitute(slot, &from.snapshot_id)?;
        let mut target = query.ids().to_vec();
        target[slot] = to.to_owned();
        let report = query
            .compare(root, client, owner, target, Page::new(page.0, page.1))
            .await?;
        let (before, old) = Origin::identify(&report["before"], slot, &from.snapshot_id)?;
        let (after, new) = Origin::identify(&report["after"], slot, to)?;
        ensure!(
            old == *from && before == self.origin && after == self.origin,
            "subscription source or dataset metadata mismatch"
        );
        let summary = Summary::new(watch, &report)?;
        Ok((new, summary, report))
    }

    async fn refresh(
        mut self,
        root: &Path,
        client: &Client,
        id: &str,
        expected: &str,
        candidate: &str,
    ) -> Result<Value> {
        // An exact retry after a lost reply rechecks the accepted bytes without
        // moving the local check time or publishing a second state.
        let retry = expected != id;
        ensure!(
            !retry
                || (self.previous_state_id.as_deref() == Some(expected)
                    && candidate == self.current.snapshot_id),
            "subscription state mismatch"
        );
        let mut results = Vec::new();
        let mut pins = Vec::new();
        let mut next = None;
        for (i, watch) in self.searches.iter().enumerate() {
            let (new, result, mut report) = self
                .compare(root, client, watch, &self.current, candidate, (0, 1))
                .await?;
            if let Some(last) = &self.last_update {
                ensure!(
                    result.from_id == last.results[i].to_id,
                    "previous subscription query pin changed"
                );
            }
            if self.inbox && !retry && self.current != new && result.changed() {
                pins.push(report["before"]["pin"].take());
            }
            results.push(result);
            next = Some(new);
        }
        let next = next.context("no watched searches")?;
        let now = now_ms();
        if retry {
            let mut status = self.status(id, now)?;
            status["applied"] = json!(false);
            return Ok(status);
        }
        self.updated = next != self.current;
        if self.updated {
            let from = std::mem::replace(&mut self.current, next);
            self.last_update = Some(Update {
                from,
                to: self.current.clone(),
                results,
                checked_unix_ms: now,
            });
        }
        self.checked_unix_ms = Some(now);
        self.previous_state_id = Some(id.to_owned());
        let updated = storage::put(client, &self, Some(id), &pins).await?;
        let mut status = self.status(&updated, now)?;
        status["applied"] = json!(true);
        Ok(status)
    }
}

impl Status {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.name)
    }

    pub(super) async fn apply(self, client: &Client, owner: &str) -> Result<Value> {
        let (id, state) = get(client, owner, &self.name).await?;
        state.status(&id, now_ms())
    }
}

pub(super) async fn list(client: &Client, owner: &str, input: List) -> Result<Value> {
    let limit = input.limit.unwrap_or(20) as usize;
    let rows = storage::list(client, owner, input.after.as_deref(), limit + 1).await?;
    let next = (rows.len() > limit).then(|| &rows[limit - 1].1.name);
    let now = now_ms();
    let subscriptions = rows
        .iter()
        .take(limit)
        .map(|(id, state)| state.status(id, now))
        .collect::<Result<Vec<_>>>()?;
    Ok(json!({"engagement_id":owner,"subscriptions":subscriptions,"next_after":next}))
}

impl Diff {
    pub(super) fn validate(&self) -> Result<()> {
        guard(&self.name, &self.expect_state_id)?;
        store::validate_id(&self.search)?;
        query::validate_page(self.after.as_deref(), self.limit)
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let (id, state) = get(client, owner, &self.name).await?;
        ensure!(id == self.expect_state_id, "subscription state mismatch");
        let last = state
            .last_update
            .as_ref()
            .context("no subscription update to compare")?;
        let slot = state
            .searches
            .iter()
            .position(|w| w.name == self.search)
            .context("search not watched by subscription")?;
        let watch = &state.searches[slot];
        let scope = store::sha256_hex(&serde_json::to_vec(&(
            "subscription-diff.v1",
            owner,
            &id,
            &watch.saved_id,
        ))?);
        let offset = selection::offset(&scope, self.after.as_deref())?;
        let (to, summary, mut report) = state
            .compare(
                root,
                client,
                watch,
                &last.from,
                &last.to.snapshot_id,
                (offset, self.limit.unwrap_or(20) as usize),
            )
            .await?;
        ensure!(
            to == last.to && summary == last.results[slot],
            "subscription comparison changed"
        );
        finish_page(&mut report, &scope, offset)?;
        report["engagement_id"] = json!(owner);
        report["pin"] = json!({"name":self.name,"search":self.search,"expect_state_id":id});
        Ok(report)
    }
}
