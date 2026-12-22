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
        let rows =
            artifacts::datasets(client, owner, self.after.as_deref(), limit + 1, None).await?;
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
    items: impl Iterator<Item = &'a str>,
    mut get: impl FnMut(&str) -> Result<Option<Value>>,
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
    let limit = limit.unwrap_or(20) as usize;
    let mut result = Vec::new();
    let mut last = None;
    for id in items.filter(|id| *id > start) {
        if let Some(row) = get(id)? {
            if result.len() == limit {
                return Ok((result, Some(token(last.context("empty dataset page")?)?)));
            }
            result.push(row);
            last = Some(id);
        }
    }
    Ok((result, None))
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
        self.filtered(&edition.snapshot, edition.records.keys(), |id| {
            Ok(edition.records[id].clone())
        })
    }

    pub(super) fn feed(&self, mut data: super::feed::Published) -> Result<Value> {
        let mut result = self.filtered(&data.snapshot, data.entries.keys(), |id| {
            data.reader.read(id, &data.entries[id])
        })?;
        let mut citations = Vec::new();
        for row in result["records"].as_array().context("missing records")? {
            let id = row["id"].as_str().context("missing record ID")?;
            let (offset, bytes, sha256) = &data.entries[id];
            citations.push(json!({"id":id,"offset":offset,"bytes":bytes,"sha256":sha256}));
        }
        result["citations"] = Value::Array(citations);
        Ok(result)
    }

    fn filtered<'a>(
        &self,
        snapshot: &Value,
        ids: impl Iterator<Item = &'a String>,
        get: impl FnMut(&str) -> Result<Value>,
    ) -> Result<Value> {
        let scope = json!([
            "search",
            snapshot,
            self.id,
            self.text,
            self.kind,
            self.relation,
            self.target
        ]);
        let text = self.text.as_deref().map(str::to_ascii_lowercase);
        let mut get = get;
        let matches = |id: &str| {
            if self.id.as_ref().is_some_and(|key| key != id) {
                return Ok(None);
            }
            let row = get(id)?;
            let matched = self.kind.as_ref().is_none_or(|kind| row["kind"] == *kind)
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
                    }));
            Ok(matched.then_some(row))
        };
        let (records, next) = page(
            ids.map(String::as_str),
            matches,
            scope,
            self.after.as_deref(),
            self.limit,
        )?;
        Ok(json!({"snapshot":snapshot,"records":records,"next_after":next}))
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
        // A CWE citation can move when a preceding entry is edited.
        // Compare complete element bytes, including fields outside the projection.
        let changed_record = |a: &Value, b: &Value| {
            if before.snapshot["parser"] == super::cwe::PARSER {
                a["citation"]["sha256"] != b["citation"]["sha256"]
            } else {
                a != b
            }
        };
        let ids: BTreeSet<_> = before.records.keys().chain(after.records.keys()).collect();
        let (mut added, mut removed, mut changed, mut unchanged) = (0, 0, 0, 0);
        let mut changes = std::collections::BTreeMap::new();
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
                (Some(a), Some(b)) if changed_record(a, b) => {
                    changed += 1;
                    "changed"
                }
                (Some(_), Some(_)) => {
                    unchanged += 1;
                    continue;
                }
                (None, None) => unreachable!(),
            };
            changes.insert(id.as_str(), change);
        }
        let scope = json!(["diff", before.snapshot, after.snapshot]);
        let (records, next) = page(
            changes.keys().copied(),
            |id| Ok(Some(json!({"id":id,"change":changes[id]}))),
            scope,
            self.after.as_deref(),
            self.limit,
        )?;
        Ok(json!({"before":before.snapshot,"after":after.snapshot,
            "counts":{"added":added,"removed":removed,"changed":changed,"unchanged":unchanged},
            "changes":records,"next_after":next}))
    }
}
