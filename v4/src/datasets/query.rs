//! Keyset pagination over immutable editions. Checksums bind continuations
//! to their exact query. Engagement authorization is enforced by the reader.
use super::{Edition, catalog::valid_id, summary};
use crate::{artifacts, kev, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::collections::BTreeSet;

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    /// Last snapshot ID from the previous page.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Search {
    pub(super) snapshot_id: String,
    /// Match this exact record ID.
    #[arg(long, allow_hyphen_values = true)]
    id: Option<String>,
    /// Match a literal substring in record text, ignoring ASCII case.
    #[arg(long, allow_hyphen_values = true)]
    text: Option<String>,
    #[arg(long, allow_hyphen_values = true)]
    kind: Option<String>,
    /// Match this exact relation on an explicit link.
    #[arg(long, allow_hyphen_values = true)]
    relation: Option<String>,
    /// Match the target of the same link as the optional relation filter.
    #[arg(long, allow_hyphen_values = true)]
    target: Option<String>,
    /// Repeat the same filters with next_after from the preceding page.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Diff {
    pub(super) before_id: String,
    pub(super) after_id: String,
    /// Continue this comparison using next_after from the preceding page.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

fn validate_page(after: Option<&str>, limit: Option<u32>) -> Result<()> {
    ensure!(
        limit.is_none_or(|n| (1..=100).contains(&n)),
        "limit must be 1 to 100"
    );
    ensure!(after.is_none_or(|s| s.len() <= 193), "invalid continuation");
    Ok(())
}

impl List {
    pub(super) fn validate(&self) -> Result<()> {
        if let Some(id) = &self.after {
            store::validate_id(id)?;
        }
        validate_page(None, self.limit)
    }

    pub(super) async fn apply(self, client: &Client, owner: &str) -> Result<Value> {
        let limit = self.limit.unwrap_or(20) as usize;
        let rows = artifacts::datasets(client, owner, self.after.as_deref(), limit + 1).await?;
        let snapshots = rows
            .iter()
            .take(limit)
            .map(summary)
            .collect::<Result<Vec<_>>>()?;
        let next = (rows.len() > limit).then(|| &snapshots[limit - 1]["snapshot_id"]);
        Ok(json!({"engagement_id":owner,"snapshots":snapshots,"next_after":next}))
    }
}

fn page<'a>(
    items: impl Iterator<Item = (&'a str, Value)>,
    scope: Value,
    after: Option<&str>,
    limit: Option<u32>,
) -> Result<(Vec<Value>, Option<String>)> {
    let token = |id: &str| -> Result<String> {
        let data = serde_json::to_vec(&(&scope, id))?;
        Ok(format!("{id}.{}", store::sha256_hex(&data)))
    };
    let mut start = "";
    if let Some(cursor) = after {
        let (id, _) = cursor.rsplit_once('.').context("invalid dataset cursor")?;
        ensure!(
            valid_id(id) && token(id)? == cursor,
            "dataset cursor does not match this query"
        );
        start = id;
    }
    let mut hits = items.filter(|(id, _)| *id > start);
    let result: Vec<_> = hits.by_ref().take(limit.unwrap_or(20) as usize).collect();
    let next = if hits.next().is_some() {
        Some(token(result.last().context("empty dataset page")?.0)?)
    } else {
        None
    };
    Ok((result.into_iter().map(|(_, record)| record).collect(), next))
}

impl Search {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.snapshot_id)?;
        ensure!(
            self.id.is_none() || self.text.is_none(),
            "choose either id or text"
        );
        ensure!(
            self.text
                .as_ref()
                .is_none_or(|s| !s.is_empty() && s.len() <= 256),
            "expected 1 to 256 bytes of text"
        );
        for id in [&self.id, &self.target].into_iter().flatten() {
            ensure!(valid_id(id), "invalid reference ID");
        }
        for key in [&self.kind, &self.relation].into_iter().flatten() {
            store::validate_id(key)?;
        }
        validate_page(self.after.as_deref(), self.limit)
    }

    pub(super) fn apply(&self, edition: Edition) -> Result<Value> {
        ensure!(
            edition.snapshot["parser"] != kev::PARSER,
            "use kev search for KEV snapshots"
        );
        let scope = json!([
            "search",
            edition.snapshot,
            self.id,
            self.text,
            self.kind,
            self.relation,
            self.target
        ]);
        let text = self.text.as_deref().map(str::to_ascii_lowercase);
        let matches = edition
            .records
            .iter()
            .filter(|(id, row)| {
                self.id.as_ref().is_none_or(|key| key == *id)
                    && self.kind.as_ref().is_none_or(|kind| row["kind"] == *kind)
                    && text.as_ref().is_none_or(|q| {
                        row["text"]
                            .as_str()
                            .is_some_and(|s| s.to_ascii_lowercase().contains(q))
                    })
                    && ((self.relation.is_none() && self.target.is_none())
                        || row["links"].as_array().is_some_and(|links| {
                            links.iter().any(|link| {
                                self.relation
                                    .as_ref()
                                    .is_none_or(|r| link["relation"] == *r)
                                    && self.target.as_ref().is_none_or(|t| link["target"] == *t)
                            })
                        }))
            })
            .map(|(id, row)| (id.as_str(), row.clone()));
        let (records, next) = page(matches, scope, self.after.as_deref(), self.limit)?;
        Ok(json!({"snapshot":edition.snapshot,"records":records,"next_after":next}))
    }
}

impl Diff {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.before_id)?;
        store::validate_id(&self.after_id)?;
        validate_page(self.after.as_deref(), self.limit)
    }

    pub(super) fn apply(&self, before: Edition, after: Edition) -> Result<Value> {
        ensure!(
            ["parser", "namespace", "kind"]
                .iter()
                .all(|key| before.snapshot[key] == after.snapshot[key]),
            "incompatible dataset editions"
        );
        let ids: BTreeSet<_> = before.records.keys().chain(after.records.keys()).collect();
        let (mut added, mut removed, mut changed, mut unchanged) = (0, 0, 0, 0);
        let mut changes = Vec::new();
        for id in ids {
            let change = match (before.records.get(id), after.records.get(id)) {
                (None, Some(_)) => {
                    added += 1;
                    "added"
                }
                (Some(_), None) => {
                    removed += 1;
                    "removed"
                }
                (Some(a), Some(b)) if a != b => {
                    changed += 1;
                    "changed"
                }
                (Some(_), Some(_)) => {
                    unchanged += 1;
                    continue;
                }
                (None, None) => unreachable!(),
            };
            changes.push((id.as_str(), change));
        }
        let scope = json!(["diff", before.snapshot, after.snapshot]);
        let items = changes
            .into_iter()
            .map(|(id, change)| (id, json!({"id":id,"change":change})));
        let (records, next) = page(items, scope, self.after.as_deref(), self.limit)?;
        Ok(json!({"before":before.snapshot,"after":after.snapshot,
            "counts":{"added":added,"removed":removed,"changed":changed,"unchanged":unchanged},
            "changes":records,"next_after":next}))
    }
}
